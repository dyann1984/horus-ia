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
    _focus_tools(workers, required, files)
    _focus_tools(readers, required, files)
    policy = POLICY.format(roles=", ".join(tri.active), briefs=tri.brief()) + (PTAH_POLICY if engine else "") \
        + OSIRIS_POLICY
    if checklist:
        policy += "\n\n" + checklist
    await session.log(f"OSIRIS: {len(required)} deliverable(s) required; tier={tri.tier} roles={','.join(tri.active)}")
    await cp.save("inspected" if not resumed else None, required=required)

    # 3 plan
    plan = cp.get("plan") or ""
    if not plan:
        try:
            plan = await agent(session, conversation(PLANNER, session, task + policy, mcp_text), readers,
                               share(1 - PLAN_SHARE))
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
    findings = await verify.verify(session, required, list(evidence.files_written), ignore=ignore)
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
        findings = await verify.verify(session, required, list(evidence.files_written), ignore=ignore)
        await cp.save("verified", work=work, summary=summary, repairs=rounds, findings=findings)
    await cp.save("verified", work=work, summary=summary, repairs=rounds, findings=findings)

    # 6 AEGIS review (fresh context) and one repair round
    gaps = ""
    if not cp.get("reviewed") and has_time(share(WORK_RESERVE / 6)):
        await osiris_check(session, evidence, (time.monotonic() - started) / 60, thoth)
        record = evidence.digest() + (("\n" + engine.digest()) if engine and engine.digest() else "")
        review = (f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's summary\n{summary}\n\n"
                  f"## Session record\n{record}\n\n## Deterministic file checks\n"
                  f"{verify.report(findings) or 'every deliverable opened cleanly'}"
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
                                              "opened cleanly"))
    final = compose_final(summary or session.final_message, gaps, evidence)
    if open_items:
        final += "\n\nDeliverable checks still failing at delivery:\n" + open_items
    return final


WRITER_FOR = {"write_xlsx": ("xlsx", "xlsm"), "write_docx": ("docx",), "write_dxf": ("dxf",), "build_ifc": ("ifc",),
              "package_zip": ("zip",)}


def _focus_tools(box, required, files):
    """Offers only the ANUBIS writers for the formats the task asks for (and inspect_file when the task has input
    files): every tool spec is sent with every request, and a free-tier provider counts them against its
    per-minute token limit. The model still chooses among the tools that fit the task."""
    exts = {p.rsplit(".", 1)[-1].lower() for p in required}
    full = box.specs

    def specs():
        out = []
        for spec in full():
            name = spec.get("function", {}).get("name", "")
            if name in WRITER_FOR and not exts & set(WRITER_FOR[name]):
                continue
            if name == "inspect_file" and not files:
                continue
            out.append(spec)
        return out
    box.specs = specs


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
