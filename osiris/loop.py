"""The OSIRIS cycle (HORUS V6): requirements, inspection, plan, work, verified delivery.

Phases and their share of the task's time (the rest is the final reserve):
  1 requirements  deterministic checklist of the files and named results the task asks for
  2 inspection    file inventory, MCP discovery, triage (as V5)
  3 plan          planner (read-only tools), given the checklist                     ~15 %
  4 work          worker: the model chooses the tools (PTAH calculations, ANUBIS writers, bash, MCP); a
                  checkpoint after every turn                                         until 30 % is left
  5 verification  deterministic: every required/written deliverable opened with the ANUBIS readers, Python
                  run, GATE 6; findings go back to the worker as a repair list (bounded rounds)
  6 review        AEGIS verifier (fresh context, read-only) -> gaps -> repair round
  7 delivery      one last deterministic verification; the final message states what still fails
A failed model call is retried by the V5 recovery (backoff, context shortening); if a phase still fails, the
cycle saves its checkpoint and moves on with what exists. A run started again on the same container resumes
from the checkpoint (phase, plan, worker conversation).
"""
from __future__ import annotations

import json
import re
import time

import openai

import harness
from harness import (PLANNER, POLICY, PTAH_POLICY, VERIFIER, WORKER, WRAP_UP_SEC, agent, compose_final, conversation,
                     inventory, is_pass, osiris_check)
from horus_evidence import Evidence
from horus_llm import StreamBadRequest, StreamCut
from horus_mcp import MCPHub
from horus_router import triage
from horus_tools import ToolBox
from osiris import requirements, verify
from osiris.checkpoint import Checkpoint
from ptah.oracle import Engine
from thoth import Thoth

PLAN_SHARE = 0.15
WORK_RESERVE = 0.30
REPAIR_ROUNDS = 2
MIN_PHASE_SEC = 90
MODEL_ERRORS = (openai.APIError, StreamCut, StreamBadRequest)

OSIRIS_POLICY = """

OSIRIS cycle: you choose the tools. Every deliverable is opened and checked before the work is accepted; problems \
come back to you. ptah_calc gives unit-checked standard calculations. The write_* / build_ifc / package_zip tools \
write files readers open without recalculation (spreadsheets keep computed values). Scripts must run with python3 \
from the work directory and exit 0."""

PLAN_LIMIT = "\n\nKeep the plan short: at most 12 numbered steps, no restated task text."

REVIEW_REUSE = """

The contents above were read from the files by external readers. Check the numbers against the task, \
recomputing them yourself; open a file with a tool only for something these contents do not show."""

REPAIR = """The delivered files were opened and checked. These problems were found:
{findings}

Fix every one of them (rewrite the files where needed), open them again to confirm, then reply with your updated \
summary."""


def _model_error(exc) -> str:
    return f"{type(exc).__name__}: {str(exc)[:160]}"


async def solve(session):
    total = session.time_left()
    started = time.monotonic()

    def share(fraction):
        return 0 if total is None else total * fraction

    def has_time(reserve):
        left = session.time_left()
        return left is None or left - reserve >= MIN_PHASE_SEC

    task = session.instruction
    cp = Checkpoint(session, task)
    resumed = await cp.load()
    if resumed:
        await session.log(f"OSIRIS: resuming from checkpoint at phase '{cp.get('phase')}' (resume {cp.get('resumed')})")

    # 1-2 requirements and inspection (deterministic; repeated on resume, it is cheap)
    required = requirements.deliverables(task)
    checklist = requirements.checklist(task)
    evidence = Evidence()
    files = await inventory(session)
    hub = MCPHub(session)
    if session.mcp_servers:
        await hub.connect()
    tri = triage(task, files, hub.tool_names())
    hub.select(task, tri.active)
    mcp_text = hub.prompt()
    engine = Engine(tri.active, tri.tier, session.time_left)
    if not engine.allowed:
        engine = None
    thoth = Thoth(session, files)
    use_apu = "MIDAS" in tri.active
    readers = ToolBox(session, evidence, hub, writable=False, apu=use_apu, engine=engine, thoth=thoth)
    workers = ToolBox(session, evidence, hub, writable=True, apu=use_apu, engine=engine, thoth=thoth)
    own_files = [f for f in files if "/.horus_osiris/" not in f[1]]
    _focus_tools(workers, required, own_files, task, early=True)
    _focus_tools(readers, required, own_files, task)
    if engine is not None:
        _focus_catalog(engine, task)
    checks = {"early": 0, "early_findings": 0}
    _early_validation(session, workers, required, checks)
    policy = POLICY.format(roles=", ".join(tri.active), briefs=tri.brief()) + (PTAH_POLICY if engine else "") \
        + OSIRIS_POLICY
    if checklist:
        policy += "\n\n" + checklist
    await session.log(f"OSIRIS: {len(required)} deliverable(s) required; tier={tri.tier} roles={','.join(tri.active)}")
    await cp.save("inspected" if not resumed else None, required=required)

    # 3 plan
    plan = cp.get("plan") or ""
    if not plan and not own_files and tri.tier != "COMPLEX":
        # nothing to inspect: a separate planning conversation would only restate the task (and its plan would be
        # sent again with every worker request); the worker plans as it goes
        await session.log("OSIRIS: no input files; planning folded into the work phase")
        plan = "(no input files: plan briefly, then work)"
        await cp.save("planned", plan=plan)
    if not plan:
        try:
            plan = await agent(session, conversation(PLANNER, session, task + policy + PLAN_LIMIT, mcp_text),
                               readers, share(1 - PLAN_SHARE))
        except MODEL_ERRORS as exc:
            await session.log(f"OSIRIS: planner failed ({_model_error(exc)}); working without a plan")
        await cp.save("planned", plan=plan)

    # 4 work
    work = cp.get("work")
    if work:
        work.append({"role": "user", "content": "The session was interrupted and has been resumed. Check which "
                     "deliverables already exist before you continue, and do not redo finished work."})
    else:
        work = conversation(WORKER, session, f"{task}{policy}\n\n## Plan\n{plan or '(no plan: inspect the files first)'}",
                            mcp_text)

    async def turn(messages):
        await cp.save(work=messages)
    summary = cp.get("summary") or ""
    if cp.get("phase") in ("start", "inspected", "planned", "working"):
        await cp.save("working", work=work)
        try:
            summary = await agent(session, work, workers, share(WORK_RESERVE), final=True, on_turn=turn)
        except MODEL_ERRORS as exc:
            await cp.save(work=work)
            if not session.final_message and not evidence.files_written and not await _any_present(session, required):
                raise  # nothing produced: the evaluator may run the task again (and the checkpoint resumes it)
            await session.log(f"OSIRIS: worker stopped ({_model_error(exc)}); verifying what exists")
        await cp.save("worked", work=work, summary=summary)

    # 5 deterministic verification and repair
    ignore = {cp.path}
    contents: dict = {}
    findings = await verify.verify(session, required, list(evidence.files_written), ignore=ignore, contents=contents)
    rounds = cp.get("repairs", 0)
    while verify.report(findings) and rounds < REPAIR_ROUNDS and has_time(share(WORK_RESERVE / 3)):
        rounds += 1
        await session.log(f"OSIRIS: repair round {rounds}: {sum(1 for f in findings.values() if f)} file(s) with findings")
        work.append({"role": "user", "content": REPAIR.format(findings=verify.report(findings))})
        try:
            summary = await agent(session, work, workers, share(WORK_RESERVE / 3), final=True, on_turn=turn) or summary
        except MODEL_ERRORS as exc:
            await session.log(f"OSIRIS: repair round failed ({_model_error(exc)})")
            break
        contents = {}
        findings = await verify.verify(session, required, list(evidence.files_written), ignore=ignore,
                                       contents=contents)
        await cp.save("verified", work=work, summary=summary, repairs=rounds, findings=findings)
    await cp.save("verified", work=work, summary=summary, repairs=rounds, findings=findings)

    # 6 AEGIS review (fresh context) and one repair round
    gaps = ""
    if not cp.get("reviewed") and has_time(share(WORK_RESERVE / 6)):
        await osiris_check(session, evidence, (time.monotonic() - started) / 60, thoth)
        record = evidence.digest() + (("\n" + engine.digest()) if engine and engine.digest() else "")
        review = (f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's summary\n{summary}\n\n"
                  f"## Session record\n{record}\n\n## Deterministic file checks\n"
                  f"{verify.report(findings) or 'every deliverable opened cleanly'}\n\n"
                  f"## Deliverable contents (read back by deterministic readers; scripts were run)\n"
                  f"{_contents(contents)}{REVIEW_REUSE}"
                  + POLICY.format(roles=", ".join(tri.active), briefs=tri.brief(("AEGIS", "OSIRIS"))))
        try:
            verdict = await agent(session, conversation(VERIFIER, session, review, mcp_text), readers,
                                  share(WORK_RESERVE / 6))
        except MODEL_ERRORS as exc:
            verdict = ""
            await session.log(f"OSIRIS: reviewer unavailable ({_model_error(exc)})")
        await cp.save(reviewed=True)
        if verdict.strip() and not is_pass(verdict) and has_time(WRAP_UP_SEC):
            gaps = verdict
            work.append({"role": "user", "content": f"A reviewer checked your files and found these gaps:\n{verdict}\n\n"
                         "Fix them, then reply with your updated summary."})
            try:
                summary = await agent(session, work, workers, WRAP_UP_SEC, final=True, on_turn=turn) or summary
                gaps = ""  # answered; the final check below says what still fails
            except MODEL_ERRORS as exc:
                await session.log(f"OSIRIS: fix round failed ({_model_error(exc)})")
        elif is_pass(verdict):
            evidence.note("Independent review: PASS")

    # 7 verified delivery
    findings = await verify.verify(session, required, list(evidence.files_written), ignore=ignore)
    open_items = verify.report(findings)
    await cp.save("delivered", summary=summary, findings=findings)
    await session.log("OSIRIS: delivery " + ("with open findings" if open_items else "verified: every deliverable "
                                              "opened cleanly")
                      + f"; early checks {checks['early']} ({checks['early_findings']} with findings)")
    final = compose_final(summary or session.final_message, gaps, evidence)
    if open_items:
        final += "\n\nDeliverable checks still failing at delivery:\n" + open_items
    return final


WRITER_FOR = {"write_xlsx": ("xlsx", "xlsm"), "write_docx": ("docx",), "write_dxf": ("dxf",), "build_ifc": ("ifc",),
              "package_zip": ("zip",)}


COST_WORDS = re.compile(r"\bAPU\b|unit[- ]price|\bcost|\bprice|budget|precio|costo|presupuesto|\$|\bUSD\b|\bEUR\b",
                        re.I)
WORD = re.compile(r"[a-z]{4,}")
CATALOG_DETAIL = 5


def _focus_tools(box, required, files, task="", early=False):
    """Dynamic tool selection. Every tool spec is sent with every request (and a free-tier provider counts it
    against its token limits), so OSIRIS offers the ANUBIS writers only for the formats the task asks for,
    inspect_file only when the task has input files, calculate_apu only when the task speaks of costs, and
    (for the worker, whose writes are checked as they happen) no check_deliverable.
    The model still chooses among the tools that fit the task."""
    exts = {p.rsplit(".", 1)[-1].lower() for p in required}
    costs = bool(COST_WORDS.search(task or ""))
    full = box.specs

    def specs():
        out = []
        for spec in full():
            name = spec.get("function", {}).get("name", "")
            if name in WRITER_FOR and not exts & set(WRITER_FOR[name]):
                continue
            if name == "inspect_file" and not files:
                continue
            if name == "calculate_apu" and not costs:
                continue
            if name == "check_deliverable" and early:
                continue  # the worker's writes are checked as they happen (early validation)
            out.append(spec)
        return out
    box.specs = specs


def _focus_catalog(engine, task):
    """The PTAH catalog describes in full the calculations whose words best match the task, and lists the others
    by name (all stay callable; a call with missing inputs is answered with the inputs it needs)."""
    full = engine.catalog()
    lines = full.splitlines()
    if len(lines) <= CATALOG_DETAIL:
        return
    words = set(WORD.findall((task or "").lower()))
    scored = sorted(((len(words & set(WORD.findall(line.lower().replace("_", " ")))), n) for n, line in enumerate(lines)),
                    reverse=True)
    keep = {n for score, n in scored[:CATALOG_DETAIL] if score > 0}
    names = [line[2:].split(":", 1)[0] for n, line in enumerate(lines) if n not in keep and line.startswith("- ")]
    text = "\n".join(line for n, line in enumerate(lines) if n in keep)
    if names:
        text += "\n- also available (inputs on request): " + ", ".join(names)
    engine.catalog = lambda: text


def _contents(contents: dict) -> str:
    return "\n".join(f"- {p}: {c}" for p, c in contents.items() if c) or "(none read)"


EARLY_TOOLS = {"write_file", "edit_file", "write_xlsx", "write_docx", "write_dxf", "build_ifc", "package_zip"}


def _early_validation(session, box, required, checks):
    """Early deliverable validation: right after a tool writes a required deliverable it is opened (a script is
    run) and the result is added to that tool's reply, so a defect is fixed in the same turn instead of in a
    later repair round, and the model needs no separate call to check it."""
    run = box.run

    async def checked(name, raw_arguments):
        content, canonical = await run(name, raw_arguments)
        if name not in EARLY_TOOLS or content.startswith("error"):
            return content, canonical
        try:
            path = json.loads(canonical).get("path", "")
        except (ValueError, AttributeError):
            return content, canonical
        match = next((r for r in required if path == r or path.endswith("/" + r)), None)
        if not match or (name in ("write_file", "edit_file") and json.loads(canonical).get("append")):
            return content, canonical
        found: dict = {}
        results = await verify.verify(session, {path: required[match]}, contents=found)
        checks["early"] += 1
        problems = results.get(path) or []
        if problems:
            checks["early_findings"] += 1
            content += "\n[OSIRIS check of " + match + ": " + " | ".join(problems) + (
                " (expected if it reads files not written yet)" if match.endswith(".py") else "") + "]"
        else:
            shown = found.get(path, "") if match.endswith(".py") else ""
            content += f"\n[OSIRIS check of {match}: opens cleanly{'; ' + shown[-300:] if shown else ''}]"
        return content, canonical
    box.run = checked


async def _any_present(session, required) -> bool:
    for path in required:
        try:
            if await session.read_file(path):
                return True
        except harness.taskbridge.Cancelled:
            raise
        except harness.taskbridge.TaskError:
            continue
    return False
