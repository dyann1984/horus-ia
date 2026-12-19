"""AMUN extreme-case analysis: every dimensional input scaled over 12 orders of magnitude.

For each sample of tests/test_amun_v5_audit.py and each factor in 1e-6 .. 1e6, all quantities written as
"<number> <unit>" are multiplied by the factor (one input at a time, then all at once). A calculation may
refuse the input (PtahError/UnitError: counted as 'refused'); if it answers, its outputs must be finite and
the independent formula audit must not raise a false alarm. Prints a JSON summary; writes it with --out.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from ptah import aegis, formulas  # noqa: E402
from ptah.base import PtahError  # noqa: E402
from ptah.units import UnitError  # noqa: E402
from tests.test_amun_v5_audit import SAMPLES, run  # noqa: E402

QTY = re.compile(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s+(\S.*)$")
FACTORS = [10.0 ** k for k in range(-6, 7)]


def paths(node, prefix=()):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from paths(v, prefix + (k,))
    elif isinstance(node, list):
        for k, v in enumerate(node):
            yield from paths(v, prefix + (k,))
    elif isinstance(node, str) and QTY.match(node):
        yield prefix


def scaled(inputs, which, f):
    out = copy.deepcopy(inputs)
    for p in which:
        node = out
        for k in p[:-1]:
            node = node[k]
        m = QTY.match(node[p[-1]])
        node[p[-1]] = f"{float(m.group(1)) * f!r} {m.group(2)}"
    return out


def finite(node):
    if isinstance(node, dict):
        return all(finite(v) for v in node.values())
    if isinstance(node, list):
        return all(finite(v) for v in node)
    if isinstance(node, float):
        return math.isfinite(node)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    tally = {"cases": 0, "answered": 0, "refused": 0, "non_finite": 0, "audit_false_alarms": 0, "review_fail": 0,
             "crashes": 0}
    bad = []
    for calc, inputs, _ in SAMPLES:
        ps = list(paths(inputs))
        for which in [[p] for p in ps] + [ps]:
            for f in FACTORS:
                tally["cases"] += 1
                try:
                    res = run(calc, scaled(inputs, which, f))
                except (PtahError, UnitError, ValueError):
                    tally["refused"] += 1
                    continue
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    tally["crashes"] += 1
                    bad.append({"calc": calc, "inputs": which, "factor": f, "crash": f"{type(exc).__name__}: {exc}"})
                    continue
                tally["answered"] += 1
                if not finite(res.outputs):
                    tally["non_finite"] += 1
                    bad.append({"calc": calc, "inputs": [list(map(str, p)) for p in which], "factor": f,
                                "problem": "non-finite output"})
                fails = [t for s, t in formulas.audit(res) if s == "FAIL"]
                if fails:
                    tally["audit_false_alarms"] += 1
                    bad.append({"calc": calc, "inputs": [list(map(str, p)) for p in which], "factor": f,
                                "audit": fails[:2]})
                if calc != "equilibrium" and aegis.review(res)["overall"] == "FAIL":
                    tally["review_fail"] += 1
    doc = {"official": False, "label": "EXPERIMENTAL - internal HORUS check, not a PLE result",
           "factors": [f"{f:g}" for f in FACTORS], "summary": tally, "findings": bad[:50]}
    print(json.dumps(doc["summary"]))
    for b in bad[:10]:
        print(json.dumps(b, default=str)[:300])
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, default=str)


if __name__ == "__main__":
    main()
