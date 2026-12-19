"""Builds HORUS_V4_BENCHMARK.json (V3 vs V4) from the PHARAOH result files; no number is typed by hand."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXP = os.path.join(ROOT, "bench", "experimental")


def load(name):
    with open(os.path.join(EXP, name), encoding="utf-8") as f:
        return json.load(f)


def pct(a, b):
    return None if not a else round((b - a) / a * 100, 1)


def main(extra: dict | None = None):
    e3, e4 = load("pharaoh_engine_v3.json"), load("pharaoh_engine_v4.json")
    l3, l4 = load("pharaoh_live_v3.json"), load("pharaoh_live_v4.json")
    s3, s4 = e3["summary"], e4["summary"]
    m3, m4 = l3["summary"], l4["summary"]
    ids3 = [p["id"] for p in l3["problems"]]
    assert ids3 == [p["id"] for p in l4["problems"]], "live runs must cover the same problems"
    eng = {k: {"v3": s3[k], "v4": s4[k]} for k in (
        "ptah_within_1e-4", "claims_true_values_pass_gate2", "claims_5pct_off_fail_gate2",
        "fault_5pct_detected_by_aegis", "formula_audit_applied", "physics_rules_applied", "aegis_overall",
        "tool_tokens_first_total", "tool_tokens_repeat_total", "engine_ms_median")}
    eng["tool_tokens_first_change_pct"] = pct(s3["tool_tokens_first_total"], s4["tool_tokens_first_total"])
    eng["tool_tokens_repeat_change_pct"] = pct(s3["tool_tokens_repeat_total"], s4["tool_tokens_repeat_total"])
    misses = [{"id": p["id"], "checks": {k: {"ptah": c["ptah"], "reference": c["expected"], "rel_err": c["rel_err"]}
                                         for k, c in p["checks"].items() if not c["ok"]}}
              for p in e4["problems"] if not p.get("ok")]
    live = {"model": m4["model"], "problems": ids3, "order": "V3 pass first, then V4 after a 75 s pause"}
    for k in ("passed", "ran", "model_calls", "ok_calls", "http_429", "tokens_in", "tokens_out",
              "tokens_per_solved_problem", "latency_ms_median", "seconds_total", "cost_usd"):
        live[k] = {"v3": m3[k], "v4": m4[k]}
    t3, t4 = m3["tokens_in"] + m3["tokens_out"], m4["tokens_in"] + m4["tokens_out"]
    live["tokens_total"] = {"v3": t3, "v4": t4, "change_pct": pct(t3, t4)}
    live["per_problem"] = [{"id": a["id"], "v3": a["pass"], "v4": b["pass"]} for a, b in zip(l3["problems"], l4["problems"])]
    doc = {"official": False, "label": "EXPERIMENTAL - internal HORUS benchmark, not a PLE result",
           "operation": "HORUS V4 PHARAOH", "benchmark": "PHARAOH (bench/pharaoh/problems.py)",
           "problem_set": {"problems": s4["problems"], "families": s4["families"], "by_discipline":
                           {d: v["problems"] for d, v in s4["by_discipline"].items()},
                           "references": "closed-form textbook expressions computed independently of PTAH"},
           "commits": {"v3": e3["horus_commit"], "v4": e4["horus_commit"], "live_v3": l3["horus_commit"],
                       "live_v4": l4["horus_commit"]},
           "where": "GitHub Codespace (2 cores, 8 GB), Python 3.12",
           "engine_mode": eng, "engine_mode_misses_v4": misses, "live_mode": live}
    if extra:
        doc.update(extra)
    out = os.path.join(ROOT, "HORUS_V4_BENCHMARK.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(json.dumps({"engine": {k: v for k, v in eng.items() if "pct" in k or k.startswith("fault")},
                      "live_tokens": live["tokens_total"], "live_429": live["http_429"]}, indent=1))


if __name__ == "__main__":
    main(json.loads(sys.argv[1]) if len(sys.argv) > 1 else None)
