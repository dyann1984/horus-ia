"""PHARAOH runner: one benchmark, any HORUS checkout (V3 or V4), deterministic or live.

    python bench/pharaoh/run.py engine --root <horus checkout> --out bench/experimental/x.json
    python bench/pharaoh/run.py live   --root <horus checkout> --out ... [--per-discipline 2] [--ids a,b]

The problems and their references come from this file's folder (problems.py); PTAH, AEGIS, ORACLE, the tool
layer and the provider router are imported from --root, so the same runner measures V3 and V4.

EXPERIMENTAL: results are internal evidence about HORUS, never PLE results. The output records official=false,
and the runner refuses to write under an artifacts/ folder.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL = "EXPERIMENTAL - internal HORUS benchmark, not a PLE result"
ENGINE_TOL = 1e-4
PERTURB = 1.05
ROLE = {"beam": "ATLAS", "section_properties": "ATLAS", "member_stress": "ATLAS", "elastic_settlement": "IMHOTEP",
        "consolidation_settlement": "IMHOTEP", "ac_power": "TESLA", "voltage_drop": "TESLA", "dc_network": "TESLA",
        "manning": "IMHOTEP", "hazen_williams": "IMHOTEP", "pipe_flow": "VULCAN", "ideal_gas": "VULCAN",
        "sensible_heat": "VULCAN", "carnot_limits": "VULCAN", "heat_conduction": "VULCAN",
        "heat_exchanger": "VULCAN", "lifecycle_cost": "MIDAS"}


def load_problems(which: str = "pharaoh"):
    spec = importlib.util.spec_from_file_location("pharaoh_problems", os.path.join(HERE, "problems.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if which == "pharaoh":
        return mod.problems()
    sets = mod.amun_sets()
    return sets["dev"] + sets["holdout"] if which == "all" else sets[which]


def guard_output(path: str) -> str:
    parts = re.split(r"[\\/]+", os.path.abspath(path).lower())
    if "artifacts" in parts:
        raise SystemExit("refused: experimental results are never written under artifacts/ (official PLE results)")
    return path


def commit_of(root: str) -> str:
    try:
        return subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def resolve(outputs: dict, path: str):
    """Display value (and unit) of an output path; a leading '-' negates it."""
    neg = path.startswith("-")
    node = outputs
    for part in path.lstrip("-").split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit():
            node = node[int(part)]
        else:
            return None, None
    unit = None
    if isinstance(node, dict) and "value" in node:
        unit, node = node.get("unit"), node["value"]
    try:
        v = float(node)
    except (TypeError, ValueError):
        return None, unit
    return (-v if neg else v), unit


def rel(a, b):
    return abs(a - b) / max(abs(a), abs(b), 1e-12)


def ntokens(text: str) -> int:
    try:
        import tiktoken  # optional
        return len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:  # pylint: disable=broad-exception-caught
        return round(len(text) / 4)


# ------------------------------------------------------------------ engine mode (no model)
def claim_text(value, unit):
    return value if unit in ("1", "currency", None) else f"{value!r} {unit}"


def engine_mode(problems, root):
    import ptah
    from ptah import aegis
    from ptah.oracle import Engine, compact
    v4 = "seen" in compact.__code__.co_varnames
    rows = []
    for p in problems:
        calc, inputs = p["ptah"]["calc"], p["ptah"]["inputs"]
        row = {"id": p["id"], "discipline": p["discipline"], "family": p["family"], "calc": calc}
        eng = Engine()
        try:
            t0 = time.perf_counter()
            out = eng.run(calc, copy.deepcopy(inputs))
            row["engine_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            row.update(ok=False, error=f"{type(exc).__name__}: {exc}")
            rows.append(row)
            continue
        outs = out["result"]["outputs"]
        checks = {}
        for name, path in p["map"].items():
            got, unit = resolve(outs, path)
            exp = p["expected"][name]
            checks[name] = {"expected": exp, "ptah": got, "unit": unit,
                            "ok": got is not None and rel(got, exp) <= p.get("tol_engine", ENGINE_TOL),
                            "rel_err": None if got is None else float(f"{rel(got, exp):.3g}")}
        row["checks"] = checks
        row["ok"] = all(c["ok"] for c in checks.values())
        row["aegis"] = out["aegis"]["overall"]
        row["gates"] = {g.split(" ", 2)[1]: v["status"] for g, v in out["aegis"]["gates"].items()}
        row["formula_audit_findings"] = sum("formula audit" in f for f in out["aegis"]["gates"][aegis.GATES[1]]["findings"])
        row["physics_findings"] = sum(f.startswith("physics:") for f in out["aegis"]["gates"][aegis.GATES[2]]["findings"])
        # claims: true values must pass GATE 2, values 5 % off must fail it
        true_c, false_c = {}, {}
        for name, path in p["map"].items():
            if p["answers"][name] == "%":
                continue
            key = path.lstrip("-")
            exp = p["expected"][name] * (-1 if path.startswith("-") else 1)
            true_c[key] = claim_text(exp, p["answers"][name])
            false_c[key] = claim_text(exp * PERTURB, p["answers"][name])
        g2 = aegis.GATES[1]
        row["claims_true_pass"] = Engine().run(calc, copy.deepcopy(inputs), claims=true_c)["aegis"]["gates"][g2]["status"] == "PASS"
        row["claims_false_fail"] = Engine().run(calc, copy.deepcopy(inputs), claims=false_c)["aegis"]["gates"][g2]["status"] == "FAIL"
        # fault injection: an engine bug that scales one reported output by 5 % (cross-checks left as computed)
        spec = ptah.CALCS[calc]
        res = spec.fn(copy.deepcopy(inputs), "normal") if spec.budgeted else spec.fn(copy.deepcopy(inputs))
        first = p["map"][next(iter(p["map"]))].lstrip("-")
        node = res.outputs
        for part in first.split(".")[:-1]:
            node = node[int(part)] if isinstance(node, list) else node[part]
        leaf = first.split(".")[-1]
        tgt = node[int(leaf)] if isinstance(node, list) else node[leaf]
        if isinstance(tgt, dict) and "value" in tgt:
            tgt["value"] = tgt["value"] * PERTURB
            if "si" in tgt:
                tgt["si"] = tgt["si"] * PERTURB
        elif isinstance(node, dict):
            node[leaf] = str(float(tgt) * PERTURB) if isinstance(tgt, str) else tgt * PERTURB
        # detected = GATE 2 (formulas) fails on the corrupted result; a result already FAIL for a physical or
        # normative reason (unbalanced forces, overloaded cable) must not count as a detection
        row["fault_detected"] = aegis.review(res)["gates"][aegis.GATES[1]]["status"] == "FAIL"
        row["aegis_fail_on_correct_result"] = row["aegis"] == "FAIL"
        # split: a FAIL in a gate that judges the calculation (false alarm) vs only GATE 4 (the design misses a limit)
        row["aegis_integrity_fail_on_correct_result"] = any(s == "FAIL" for g, s in row["gates"].items() if g != "4")
        row["aegis_normative_fail_only"] = row["aegis"] == "FAIL" and not row["aegis_integrity_fail_on_correct_result"]
        # tokens of the tool result the model reads: first call, and a second call of the same calculation
        seen = {} if v4 else None
        first_view = compact(out, seen) if v4 else compact(out)
        again = eng.run(calc, copy.deepcopy(inputs))
        second_view = compact(again, seen) if v4 else compact(again)
        dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"), default=str)
        row["tool_tokens_first"] = ntokens(dump(first_view))
        row["tool_tokens_repeat"] = ntokens(dump(second_view))
        rows.append(row)
    return rows, engine_summary(rows)


def engine_summary(rows):
    def rate(key, sub=None):
        xs = [r for r in rows if key in r and (sub is None or sub(r))]
        return {"n": len(xs), "true": sum(bool(r[key]) for r in xs)}
    by = {}
    for r in rows:
        d = by.setdefault(r["discipline"], {"problems": 0, "ptah_exact": 0, "fault_detected": 0})
        d["problems"] += 1
        d["ptah_exact"] += bool(r.get("ok"))
        d["fault_detected"] += bool(r.get("fault_detected"))
    return {"problems": len(rows), "families": len({r["family"] for r in rows}), "ptah_within_1e-4": rate("ok"),
            "aegis_overall": {s: sum(r.get("aegis") == s for r in rows) for s in ("PASS", "FAIL", "UNKNOWN")},
            "claims_true_values_pass_gate2": rate("claims_true_pass"),
            "claims_5pct_off_fail_gate2": rate("claims_false_fail"),
            "fault_5pct_detected_by_aegis": rate("fault_detected"),
            "aegis_fail_on_correct_results": sum(bool(r.get("aegis_fail_on_correct_result")) for r in rows),
            "aegis_integrity_fail_on_correct_results": sum(bool(r.get("aegis_integrity_fail_on_correct_result"))
                                                           for r in rows),
            "aegis_normative_fail_only": sum(bool(r.get("aegis_normative_fail_only")) for r in rows),
            "formula_audit_applied": sum(r.get("formula_audit_findings", 0) > 0 for r in rows),
            "physics_rules_applied": sum(r.get("physics_findings", 0) > 0 for r in rows),
            "tool_tokens_first_total": sum(r.get("tool_tokens_first", 0) for r in rows),
            "tool_tokens_repeat_total": sum(r.get("tool_tokens_repeat", 0) for r in rows),
            "engine_ms_median": statistics.median([r["engine_ms"] for r in rows if "engine_ms" in r] or [0]),
            "by_discipline": by}


# ------------------------------------------------------------------ live mode (real model)
SYSTEM = ("You are an expert engineer. Use the ptah_calc tool when one of its calculations fits the problem. "
          "When you are done, reply with only a JSON object that maps each requested key to its numeric value in the "
          "requested unit (4 or more significant figures), and nothing else.")


class _Session:
    workdir = "/tmp"  # nosec B108 - never used: only ptah_calc is exposed

    def time_left(self):
        return None

    async def log(self, _text):
        return None


def pick(problems, per_discipline, ids):
    if ids:
        want = set(ids)
        return [p for p in problems if p["id"] in want]
    out = []
    for d in ("structural", "electrical", "hydraulic", "mechanical", "financial"):
        fams, seen = [], set()
        for p in problems:
            if p["discipline"] == d and p["family"] not in seen:
                seen.add(p["family"])
                fams.append(p)
        out += fams[:per_discipline]
    return out


def parse_answer(text: str):
    text = (text or "").strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def to_num(x):
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    if isinstance(x, dict) and "value" in x:
        return to_num(x["value"])
    if isinstance(x, str):
        m = re.match(r"\s*([-+]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?)", x)
        if m:
            return float(m.group(1).replace(",", ""))
    return None


def has_amun(root: str) -> bool:
    """V5 AMUN features (self-correction, per-task cache) are used only when the checkout under test has them."""
    return os.path.isfile(os.path.join(root, "amun", "selfcheck.py"))


async def live_problem(p, router, model, waits, effort, root="", transcript=None):
    from horus_evidence import Evidence
    from horus_tools import ToolBox, ptah_spec
    import ptah
    from ptah.oracle import Engine
    amun = has_amun(root)
    role = ROLE.get(p["ptah"]["calc"]) or ptah.CALCS[p["ptah"]["calc"]].role
    engine = Engine([role])
    box = ToolBox(_Session(), Evidence(), writable=False, apu=False, engine=engine)
    specs = [ptah_spec(engine)]
    keys = ", ".join(f"{k} ({u})" for k, u in p["answers"].items())
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"{p['statement']}\n\nAnswer keys and units: {keys}"}]
    usage = {"calls": 0, "tokens_in": 0, "tokens_out": 0, "retries": 0, "statuses": []}
    tool_calls, final, t0 = [], "", time.monotonic()
    create, cache, ctl, tool_texts, record = router.chat.completions.create, None, None, [], None
    if amun:
        from amun.cache import TaskCache
        from amun.selfcheck import Controller
        cache = TaskCache(create)
        create = cache.create
        ctl = Controller(p["answers"], p["tol"])
    for _turn in range(6 + (ctl.max_rounds if ctl else 0)):
        it = iter(waits)
        while True:
            try:
                res = await create(model=model, messages=messages, tools=specs, tool_choice="auto",
                                   reasoning_effort=effort, max_completion_tokens=4096)
                break
            except Exception as exc:  # pylint: disable=broad-exception-caught
                status = getattr(exc, "status_code", None)
                usage["statuses"].append(status)
                text = str(exc)
                if status == 402 or ("per day" in text and status == 429):
                    raise QuotaStop(text[:300]) from exc
                wait = next(it, None)
                if wait is None or not (status is None or status in (408, 409, 422, 429) or status >= 500):
                    raise
                usage["retries"] += 1
                await asyncio.sleep(wait)
        usage["calls"] += 1
        u = getattr(res, "usage", None)
        usage["tokens_in"] += getattr(u, "prompt_tokens", 0) or 0
        usage["tokens_out"] += getattr(u, "completion_tokens", 0) or 0
        msg = res.choices[0].message
        calls = getattr(msg, "tool_calls", None) or []
        if transcript is not None:
            transcript.append({"turn": _turn, "content": msg.content or "",
                               "tool_calls": [{"name": c.function.name, "arguments": c.function.arguments}
                                              for c in calls]})
        if not calls:
            final = msg.content or ""
            if ctl is None:
                break
            fix, record = ctl.review(final, tool_texts, usage["tokens_in"] + usage["tokens_out"])
            if fix is None:
                break
            messages += [{"role": "assistant", "content": final}, {"role": "user", "content": fix}]
            if transcript is not None:
                transcript.append({"turn": _turn, "correction": fix})
            continue
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [{"id": c.id, "type": "function",
                                         "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                        for c in calls]})
        for c in calls:
            content, _ = await box.run(c.function.name, c.function.arguments)
            tool_calls.append({"name": c.function.name, "error": content.startswith("error:")})
            tool_texts.append(content)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": content})
            if transcript is not None:
                transcript.append({"turn": _turn, "tool_result": content[:3000]})
    if ctl is not None and record is None:  # turns ran out before a final reply was reviewed
        _fix, record = ctl.review(final, tool_texts, usage["tokens_in"] + usage["tokens_out"], last=True)
    checks = {}
    if record is not None:
        values = record["values"]
        for k, exp in p["expected"].items():
            got = values.get(k)
            checks[k] = {"expected": exp, "got": got, "ok": got is not None and rel(got, exp) <= p["tol"]}
        ans = values or None
    else:
        ans = parse_answer(final)
        for k, exp in p["expected"].items():
            got = to_num(ans.get(k)) if ans else None
            checks[k] = {"expected": exp, "got": got, "ok": got is not None and rel(got, exp) <= p["tol"]}
    row = {"id": p["id"], "discipline": p["discipline"], "family": p["family"],
           "pass": bool(checks) and all(c["ok"] for c in checks.values()), "checks": checks,
           "tool_calls": tool_calls, "usage": usage, "seconds": round(time.monotonic() - t0, 1),
           "answer_parsed": ans is not None, "answer": final}
    if record is not None:
        row["amun"] = {k: record[k] for k in ("status", "rounds", "repairs", "abstain_reason", "log")}
        row["amun"]["cache"] = {"hits": cache.hits, "misses": cache.misses}
    return row


class QuotaStop(Exception):
    pass


async def live_mode(problems, root, trace, effort, transcripts=None):
    import harness
    from phoenix.providers import RouterClient
    router = RouterClient(trace_path=trace)
    tfile = open(transcripts, "a", encoding="utf-8") if transcripts else None  # pylint: disable=consider-using-with
    model = router.providers[0].model if router.providers else "unknown"
    rows, stopped = [], None
    for p in problems:
        if stopped:
            rows.append({"id": p["id"], "discipline": p["discipline"], "family": p["family"], "pass": False,
                         "not_run": f"stopped: {stopped}"})
            continue
        tr = [] if tfile else None
        try:
            rows.append(await live_problem(p, router, model, harness.RETRY_WAITS, effort, root, tr))
        except QuotaStop as exc:
            stopped = f"daily quota reached ({str(exc)[:160]})"
            rows.append({"id": p["id"], "discipline": p["discipline"], "family": p["family"], "pass": False,
                         "not_run": stopped})
        except Exception as exc:  # pylint: disable=broad-exception-caught
            rows.append({"id": p["id"], "discipline": p["discipline"], "family": p["family"], "pass": False,
                         "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        if tfile:
            tfile.write(json.dumps({"id": p["id"], "model": model, "root_commit": commit_of(root), "transcript": tr},
                                   ensure_ascii=False) + "\n")
            tfile.flush()
    if tfile:
        tfile.close()
    ran = [r for r in rows if "usage" in r]
    lat = [x["latency_ms"] for x in router.tracer.records if x["status"] == "ok"]
    st = [x["status"] for x in router.tracer.records]
    summary = {"model": model, "selected": len(rows), "ran": len(ran), "passed": sum(r["pass"] for r in rows),
               "not_run": sum("not_run" in r for r in rows), "errors": sum("error" in r for r in rows),
               "model_calls": len(st), "ok_calls": st.count("ok"),
               "http_429": sum(s == "error 429" for s in st),
               "tokens_in": sum(r["usage"]["tokens_in"] for r in ran),
               "tokens_out": sum(r["usage"]["tokens_out"] for r in ran),
               "tokens_per_solved_problem": None,
               "latency_ms_median": round(statistics.median(lat), 1) if lat else None,
               "seconds_total": round(sum(r["seconds"] for r in ran), 1),
               "cost_usd": round(router.budget.spent_usd, 6), "router": router.status()}
    amun_rows = [r["amun"] for r in rows if "amun" in r]
    if amun_rows:
        st = [a["status"] for a in amun_rows]
        cert = [r for r in rows if r.get("amun", {}).get("status") == "CERTIFIED"]
        summary["amun"] = {"certified": st.count("CERTIFIED"), "unverified": st.count("UNVERIFIED"),
                           "abstained": st.count("ABSTAIN"),
                           "certified_correct": sum(r["pass"] for r in cert),
                           "correction_rounds": sum(a["rounds"] for a in amun_rows),
                           "deterministic_repairs": sum(len(a["repairs"]) for a in amun_rows),
                           "cache_hits": sum(a["cache"]["hits"] for a in amun_rows)}
    solved = summary["passed"]
    if solved:
        summary["tokens_per_solved_problem"] = round((summary["tokens_in"] + summary["tokens_out"]) / solved)
    return rows, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("engine", "live"))
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-discipline", type=int, default=2)
    ap.add_argument("--ids", default="")
    ap.add_argument("--set", default="pharaoh", choices=("pharaoh", "dev", "holdout", "all"),
                    help="pharaoh: the V4 set (135); dev / holdout: the V5 AMUN sets (200 / 120)")
    ap.add_argument("--trace", default="")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--transcripts", default="", help="JSONL file that keeps every reply, tool call and tool result")
    a = ap.parse_args(argv)
    out = guard_output(a.out)
    root = os.path.abspath(a.root)
    sys.path.insert(0, root)
    problems = load_problems(a.set)
    started = time.time()
    if a.mode == "engine":
        rows, summary = engine_mode(problems, root)
    else:
        sel = pick(problems, a.per_discipline, [x for x in a.ids.split(",") if x])
        rows, summary = asyncio.run(live_mode(sel, root, a.trace or None, a.effort, a.transcripts or None))
    doc = {"official": False, "label": LABEL, "benchmark": "PHARAOH" if a.set == "pharaoh" else f"AMUN-{a.set}",
           "mode": a.mode, "horus_root": root,
           "horus_commit": commit_of(root), "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
           "wall_s": round(time.time() - started, 1), "summary": summary, "problems": rows}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("router", "by_discipline")}, default=str))


if __name__ == "__main__":
    main()
