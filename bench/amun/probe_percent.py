"""Percent-reading probe on NEW development problems (never the reserved holdout).

    python bench/amun/probe_percent.py --n 200 --out bench/experimental/amun/probe_percent.json

Reproduces the live failure H-fina-lcc_salvage-1 (a model passed `discount_pct: 0.08` meaning 8 %; PTAH read
0.08 % and AMUN certified the wrong present value) with problems built here from the seed "anubis-pct-dev". Each
problem states its discount rate one way (percent, decimal fraction, basis points, or a base rate plus percentage
points) and is run with every input a model could plausibly send for it. Per input form it records whether PTAH
gave the closed-form present value, refused the input as ambiguous, or computed a wrong value, and whether AMUN
certified a model answer built from that PTAH output. `--legacy` reads every percent as before ANUBIS (bare number
= percent) to show the failure the fix removes.
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SEED = "anubis-pct-dev"
TOL = 1e-6


def pv(c0, a, s, i, n):
    return c0 + a * (1 - (1 + i) ** -n) / i - s / (1 + i) ** n


def problem(g, k):
    c0, a, s = round(g.uniform(2e4, 4e5), -1), round(g.uniform(1e3, 3e4), -1), round(g.uniform(0, 4e4), -1)
    n = g.choice([8, 10, 12, 15, 20, 25])
    style = ("percent", "fraction", "basis", "points")[k % 4]
    if style == "points":
        base, pp = g.choice([4, 5, 6]), g.choice([1, 2, 3])
        i = (base + pp) / 100
        rate_text = f"a discount rate {pp} percentage points above the {base}% base rate"
        forms = {"explicit percent": f"{base + pp}%", "points as level": f"{base + pp} pp"}
    else:
        pct = g.choice([3, 4, 5, 6, 7, 8, 9, 10, 12])
        i = pct / 100
        rate_text = {"percent": f"a discount rate of {pct}% per year",
                     "fraction": f"a discount rate of {i:g} per year (as a decimal)",
                     "basis": f"a discount rate of {pct * 100} basis points per year"}[style]
        forms = {"explicit percent": f"{pct}%", "bare percent": pct,
                 "fraction with unit": {"value": i, "unit": "fraction"}, "basis points": f"{pct * 100} bp"}
    forms["bare fraction"] = round(i, 6)  # the live failure: 0.08 meaning 8 %
    statement = (f"[{SEED}] A pump station costs {c0:g} now and {a:g} per year at each year end for {n} years, with a "
                 f"residual value of {s:g} at the end. Using {rate_text}, find the present value of the life-cycle cost.")
    return {"id": f"P-{style}-{k}", "style": style, "statement": statement, "expected": pv(c0, a, s, i, n),
            "inputs": {"initial": c0, "annual": a, "years": n, "salvage": s}, "forms": forms, "i": i}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", required=True)
    ap.add_argument("--legacy", action="store_true", help="read percents as before ANUBIS (bare number = percent)")
    a = ap.parse_args(argv)
    sys.path.insert(0, ROOT)
    spec = importlib.util.spec_from_file_location("pp", os.path.join(ROOT, "bench", "pharaoh", "problems.py"))
    pp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp)
    spec = importlib.util.spec_from_file_location("runner", os.path.join(ROOT, "bench", "pharaoh", "run.py"))
    rn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rn)
    from amun import selfcheck as sc
    from ptah import ratios
    from ptah.base import PtahError
    from ptah.oracle import Engine
    if a.legacy:
        from horus_core import ApuError, amount

        def legacy(value, field, *, signed=False):  # exactly what MIDAS called before ANUBIS
            try:
                return amount(value, field, pct=True)
            except ApuError as exc:
                raise PtahError(str(exc)) from exc
        ratios.percent = legacy
        ratios.parse = lambda value, field, signed=False: (legacy(value, field), "legacy")
    g = random.Random(SEED)
    probs = [problem(g, k) for k in range(a.n)]
    hold = {p["statement"] for p in pp.amun_sets()["holdout"]}
    assert not any(p["statement"] in hold for p in probs), "probe overlaps the holdout"
    ans = {"present_value": "1"}
    rows, tally = [], collections.defaultdict(collections.Counter)
    for p in probs:
        for form, value in p["forms"].items():
            try:
                out = Engine().run("lifecycle_cost", {**p["inputs"], "discount_pct": value})
                got = float(out["result"]["outputs"]["present_value"])
                outcome = "correct" if abs(got - p["expected"]) <= TOL * max(1.0, abs(p["expected"])) else "wrong"
                text = json.dumps(out, default=str)
            except ratios.Ambiguous:
                got, outcome, text = None, "refused ambiguous", None
            except PtahError as exc:
                got, outcome, text = None, "input rejected", None
            certified = None
            if got is not None:  # a model answer that repeats what PTAH returned
                v = sc.validate(json.dumps({"present_value": got}), ans)
                certified = sc.status(v, sc.diagnose(v["values"], ans, sc.evidence([text]), 0.005)) == sc.CERTIFIED
            tally[form][outcome] += 1
            if certified and outcome == "wrong":
                tally[form]["CERTIFIED WRONG"] += 1
            rows.append({"id": p["id"], "form": form, "outcome": outcome, "certified": certified})
    summary = {form: dict(c) for form, c in tally.items()}
    doc = {"official": False, "label": rn.LABEL, "seed": SEED, "legacy_reading": a.legacy, "n_problems": len(probs),
           "summary": summary, "rows": rows}
    with open(rn.guard_output(a.out), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(json.dumps({"legacy_reading": a.legacy, "summary": summary}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
