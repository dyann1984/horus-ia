"""GATE 3 false-alarm probe on NEW development problems (never the reserved holdout).

    python bench/amun/probe_gate3.py --n 200 --out bench/experimental/amun/probe_gate3.json

Families: cantilever_point and bearing_strip, regenerated from the seed "amun-gate3-dev" (not used by the PHARAOH,
dev or holdout sets). For each problem: is PTAH within 1e-4 of the closed-form reference, AEGIS GATE 3 status
and its findings. A GATE 3 FAIL on a result that matches the reference is a false alarm.
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SEED = "amun-gate3-dev"
FAMS = ("cantilever_point", "bearing_strip")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    sys.path.insert(0, ROOT)
    spec = importlib.util.spec_from_file_location("pp", os.path.join(ROOT, "bench", "pharaoh", "problems.py"))
    pp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp)
    spec = importlib.util.spec_from_file_location("runner", os.path.join(ROOT, "bench", "pharaoh", "run.py"))
    rn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rn)
    from ptah import aegis
    from ptah.oracle import Engine
    fams = [f for f in pp.FAMILIES + pp.AMUN_FAMILIES if f[1] in FAMS]
    probs = pp._build(fams, SEED, a.n, tag="G3-")  # pylint: disable=protected-access
    hold = {p["statement"] for p in pp.amun_sets()["holdout"]}
    assert not any(p["statement"] in hold for p in probs), "probe overlaps the holdout"
    g3 = aegis.GATES[2]
    rows, findings = [], collections.Counter()
    for p in probs:
        out = Engine().run(p["ptah"]["calc"], json.loads(json.dumps(p["ptah"]["inputs"])))
        outs = out["result"]["outputs"]
        ok = True
        for name, path in p["map"].items():
            got, _ = rn.resolve(outs, path)
            ok &= got is not None and rn.rel(got, p["expected"][name]) <= rn.ENGINE_TOL
        gate = out["aegis"]["gates"][g3]
        row = {"id": p["id"], "family": p["family"], "ptah_ok": ok, "gate3": gate["status"]}
        if gate["status"] == "FAIL":
            row["findings"] = [f for f in gate["findings"] if "FAIL" in f.upper() or "outside" in f or "violat" in f] \
                or gate["findings"]
            row["inputs"] = p["ptah"]["inputs"]
            for f in row["findings"]:
                findings[(p["family"], f.split(":")[0] + ":" + f.split(":")[1][:60] if ":" in f else f[:80])] += 1
        rows.append(row)
    summ = {}
    for fam in FAMS:
        rs = [r for r in rows if r["family"] == fam]
        summ[fam] = {"n": len(rs), "ptah_ok": sum(r["ptah_ok"] for r in rs),
                     "gate3_fail_on_correct": sum(r["ptah_ok"] and r["gate3"] == "FAIL" for r in rs)}
    doc = {"official": False, "label": rn.LABEL, "seed": SEED, "summary": summ,
           "top_findings": [[k[0], k[1], v] for k, v in findings.most_common(10)], "problems": rows}
    with open(rn.guard_output(a.out), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(json.dumps({"summary": summ, "top_findings": doc["top_findings"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
