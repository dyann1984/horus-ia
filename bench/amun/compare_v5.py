"""Builds HORUS_V5_BENCHMARK.json (V3 vs V4 vs V5) from the AMUN result files; no number is typed by hand.

    python bench/amun/compare_v5.py [extra.json]
"""
from __future__ import annotations

import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXP = os.path.join(ROOT, "bench", "experimental", "amun")
CAMP = os.path.join(EXP, "campaign")
V = ("v3", "v4", "v5")


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def engine():
    out = {}
    keys = ("problems", "ptah_within_1e-4", "claims_true_values_pass_gate2", "claims_5pct_off_fail_gate2",
            "fault_5pct_detected_by_aegis", "aegis_fail_on_correct_results", "formula_audit_applied",
            "physics_rules_applied", "tool_tokens_first_total", "tool_tokens_repeat_total", "engine_ms_median",
            "aegis_integrity_fail_on_correct_results", "aegis_normative_fail_only")
    for s in ("pharaoh", "dev", "holdout"):
        row = {}
        for v in V + ("v5_1", "v5_2"):  # v5 = frozen da1f9b6; v5_1 aefbe97; v5_2 d7fc815 (code under certification)
            d = load(os.path.join(EXP, f"engine_{s}_{v}.json"))
            if d:
                row[v] = {k: d["summary"].get(k) for k in keys}
                row[v]["commit"] = d["horus_commit"]
                row[v]["misses"] = [p["id"] for p in d["problems"] if not p.get("ok")]
                row[v]["faults_missed"] = [p["id"] for p in d["problems"] if not p.get("fault_detected")]
        out[s] = row
    return out


def wilson(k, n, z=1.96):
    """95 % Wilson score interval for k successes in n trials (None if n = 0)."""
    if not n:
        return None
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return [round(mid - half, 3), round(mid + half, 3)]


def campaign_rows(v):
    rows, vdir = {}, os.path.join(CAMP, v)
    if not os.path.isdir(vdir):
        return rows, []
    commits = set()
    for name in sorted(os.listdir(vdir)):
        if name.startswith("chunk_") and name.endswith(".json"):
            d = load(os.path.join(vdir, name))
            commits.add(d["horus_commit"])
            for r in d["problems"]:
                if "usage" in r or "error" in r:
                    rows[r["id"]] = dict(r, _date=d["date"], _model=d["summary"].get("model"))
    return rows, sorted(commits)


def trace_stats(v):
    lat, st = [], []
    path = os.path.join(CAMP, v, "trace.jsonl")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                x = json.loads(line)
                st.append(x["status"])
                if x["status"] == "ok":
                    lat.append(x["latency_ms"])
    return {"model_calls": len(st), "ok_calls": st.count("ok"), "http_429": st.count("error 429"),
            "other_errors": sum(1 for s in st if s not in ("ok", "error 429")),
            "latency_ms_median": round(statistics.median(lat), 1) if lat else None}


def live(vs=V):
    per = {v: campaign_rows(v) for v in vs}
    common = sorted(set.intersection(*(set(per[v][0]) for v in vs))) if all(per[v][0] for v in vs) else []
    out = {"problems_compared": len(common), "selection": "one reserved (holdout) problem per family",
           "dates": sorted({per[v][0][i]["_date"][:10] for v in vs for i in common}),
           "model": sorted({per[v][0][i]["_model"] for v in vs for i in common}), "by_version": {}}
    for v in vs:
        rows, commits = per[v]
        rs = [rows[i] for i in common]
        u = [r.get("usage", {}) for r in rs]
        passed = sum(r["pass"] for r in rs)
        tok = sum(x.get("tokens_in", 0) + x.get("tokens_out", 0) for x in u)
        b = {"commits": commits, "passed": passed, "ran": len(rs), "errors": sum("error" in r for r in rs),
             "accuracy": round(passed / len(rs), 4) if rs else None, "model_calls": sum(x.get("calls", 0) for x in u),
             "tokens": tok, "tokens_per_problem": round(tok / len(rs)) if rs else None,
             "seconds_total": round(sum(r.get("seconds", 0) for r in rs), 1), "cost_usd": 0.0,
             "by_discipline": {}, "trace_all_runs": trace_stats(v)}
        b["accuracy_wilson95"] = wilson(passed, len(rs))
        tc = [t for r in rs for t in r.get("tool_calls", [])]
        b["tool_calls"] = {"total": len(tc), "errors": sum(bool(t.get("error")) for t in tc),
                           "per_problem": round(len(tc) / len(rs), 2) if rs else None}
        secs = [r.get("seconds", 0) for r in rs]
        b["seconds_per_problem_median"] = round(statistics.median(secs), 1) if secs else None
        for r in rs:
            d = b["by_discipline"].setdefault(r["discipline"], {"n": 0, "passed": 0})
            d["n"] += 1
            d["passed"] += r["pass"]
        am = [r["amun"] for r in rs if "amun" in r]
        if am:
            cert = [r for r in rs if r.get("amun", {}).get("status") == "CERTIFIED"]
            b["amun"] = {"certified": len(cert), "certified_correct": sum(r["pass"] for r in cert),
                         "unverified": sum(a["status"] == "UNVERIFIED" for a in am),
                         "abstained": sum(a["status"] == "ABSTAIN" for a in am),
                         "correction_rounds": sum(a["rounds"] for a in am),
                         "deterministic_repairs": sum(len(a["repairs"]) for a in am),
                         "cache_hits": sum(a["cache"]["hits"] for a in am)}
        out["by_version"][v] = b
    out["per_problem"] = [{"id": i, **{v: per[v][0][i]["pass"] for v in vs}} for i in common]
    return out


def thoth():
    out = {}
    for v in V:
        d = load(os.path.join(CAMP, f"thoth_{v}.json"))
        if d is None:
            out[v] = None
        elif not d.get("applicable", True):
            out[v] = {"applicable": False, "reason": d.get("reason")}
        else:
            out[v] = {"commit": d["horus_commit"], **d["summary"],
                      "per_case": [{"id": r["id"], "kind": r["kind"], "pass": r["pass"],
                                    "status": (r.get("parsed") or {}).get("status") if r.get("parsed") else None}
                                   for r in d["problems"]]}
    return out


def main(extra=None):
    ext = load(os.path.join(EXP, "extremes_v5.json"))
    doc = {"official": False, "label": "EXPERIMENTAL - internal HORUS benchmark, not a PLE result",
           "operation": "HORUS V5 AMUN",
           "benchmark": {"sets": {"pharaoh": 135, "dev": 200, "holdout": 120},
                         "commitment": "bench/amun/HOLDOUT_COMMITMENT.md",
                         "references": "closed-form expressions computed in bench/pharaoh/problems.py, not by PTAH"},
           "engine_mode": engine(), "live_mode": live(), "live_mode_v4_v5": live(("v4", "v5")), "thoth_live": thoth(),
           "extremes_v5": ext["summary"] if ext else None,
           "maat": {v: load(os.path.join(EXP, f"maat_{v}.json")) for v in V}}
    if extra:
        doc.update(extra)
    with open(os.path.join(ROOT, "HORUS_V5_BENCHMARK.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    lm = doc["live_mode"]
    print(json.dumps({"live_compared": lm["problems_compared"],
                      "live": {v: {k: lm["by_version"][v].get(k) for k in ("passed", "ran", "tokens_per_problem")}
                               for v in lm["by_version"]},
                      "thoth": {v: (t or {}).get("passed") for v, t in doc["thoth_live"].items()}}, indent=1))


if __name__ == "__main__":
    main(load(sys.argv[1]) if len(sys.argv) > 1 else None)
