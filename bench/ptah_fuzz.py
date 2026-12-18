"""MAAT adversarial fuzzer for the PTAH engine (deterministic, seeded, no network).

Starting from the development cases only (bench/ptah_dev.json, never the
validation set), each input is replaced by hostile values: non-finite numbers,
wrong units, wrong types, empty or huge containers, zero and negative
magnitudes. A calculator passes when every mutated call either returns a
result whose JSON is finite and serialisable, or raises ValueError (PtahError /
UnitError) with a message. Anything else (TypeError, KeyError, ZeroDivisionError,
OverflowError, RecursionError, a hang, NaN in the output) is a defect.

    python bench/ptah_fuzz.py [--seed 7] [--rounds 3] [--out bench/results]
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import random
import sys
import time
import traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ptah import CALCS  # noqa: E402
from ptah.oracle import Engine  # noqa: E402

HOSTILE = ["nan m", "inf kN", "-inf Pa", "NaN", "1e400 m", "-1 m", "0 m", "0", "-5", "1e-320 m", 1e308, -1e308,
           float("nan"), float("inf"), None, True, False, [], {}, [1, 2, 3], {"value": "x", "unit": "m"},
           {"value": 1}, {"unit": "m"}, "", " ", "12 (m", "3 m^^2", "5 furlong", "5 kg", "1e5 s", "x" * 5000,
           "1 m/0", "2 m^(1/0)", "-0 m", [[[[[]]]]], "1" * 400]


# Seeds for calculators without a development case (taken from the unit tests, not from validation)
EXTRA_SEEDS = {
    "elastic_settlement": {"q": "150 kPa", "B": "2 m", "E": "20 MPa", "nu": 0.3, "influence_factor": 1.12},
    "material_quantities": {"elements": [{"kind": "box", "length": "2 m", "width": "2 m", "height": "0.5 m", "count": 4},
                                         {"kind": "cylinder", "diameter": "0.4 m", "height": "3 m"}],
                            "waste_pct": 5, "density": "2400 kg/m^3"},
    "truss2d": {"nodes": {"A": [0, 0], "B": [4, 0], "C": [2, 3]},
                "members": [{"i": "A", "j": "B"}, {"i": "A", "j": "C"}, {"i": "B", "j": "C"}],
                "E": "200 GPa", "A": "1000 mm^2", "supports": {"A": "pin", "B": "roller_x"}, "loads": {"C": [0, -10000]}},
    "equilibrium": {"forces": [{"Fy": "5 kN", "x": "0 m"}, {"Fy": "5 kN", "x": "4 m"}, {"Fy": "-10 kN", "x": "2 m"}]},
    "cable_capacity": {"Ib": "80 A", "I_table": "100 A", "correction_factors": [{"name": "t", "value": 0.9}], "In": "90 A"},
    "sensible_heat": {"cp": "4186 J/(kg*K)", "T1": "10 degC", "T2": "20 degC", "m": "1 kg"},
    "psychrometrics": {"T_db": "25 degC", "p": "101.325 kPa", "RH": 50},
    "air_process": {"p": "101.325 kPa", "T1": "30 degC", "T2": "14 degC", "state1_RH": 60, "state2_RH": 90,
                    "mdot_da": "2 kg/s"},
    "compare_alternatives": {"discount_pct": 5, "years": 10, "alternatives": [
        {"name": "A", "initial": 1000, "annual": 100, "scores": {"q": 8}},
        {"name": "B", "initial": 1200, "annual": 120, "scores": {"q": 7}}], "weights": {"cost": 0.5, "q": 0.5}},
}


def base_cases():
    dev = json.loads((ROOT / "bench" / "ptah_dev.json").read_text(encoding="utf-8"))
    seen = collections.OrderedDict()
    for case in dev["analytic"] + dev["extremes"]:
        seen.setdefault(case["calc"], []).append(case["inputs"])
    for calc, inputs in EXTRA_SEEDS.items():
        seen.setdefault(calc, []).append(inputs)
    return seen


def mutate(inputs, rng, rounds):
    """Yields (label, mutated inputs): every top-level key x every hostile value, plus random nested hits."""
    for key in list(inputs):
        dropped = {k: v for k, v in inputs.items() if k != key}
        yield f"drop {key}", dropped
        for h in HOSTILE:
            yield f"{key}={h!r}"[:80], {**inputs, key: h}
    for _ in range(rounds * 20):
        doc = json.loads(json.dumps(inputs))
        paths = []

        def walk(node, path):
            if isinstance(node, dict):
                for k, v in node.items():
                    paths.append(path + [k])
                    walk(v, path + [k])
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    paths.append(path + [i])
                    walk(v, path + [i])
        walk(doc, [])
        if not paths:
            continue
        path = rng.choice(paths)
        node = doc
        for p in path[:-1]:
            node = node[p]
        h = rng.choice(HOSTILE)
        node[path[-1]] = h
        yield f"{'.'.join(map(str, path))}={h!r}"[:80], doc


def finite_json(obj) -> bool:
    try:
        json.dumps(obj, allow_nan=False, default=str)
        return True
    except ValueError:
        return False


def run(seed: int, rounds: int):
    rng = random.Random(seed)
    cases = base_cases()
    report = {"seed": seed, "calcs": {}, "defects": []}
    for calc in CALCS:
        stats = {"calls": 0, "results": 0, "rejected": 0, "defects": 0, "max_ms": 0.0}
        for base in cases.get(calc, [])[:2]:
            for label, inputs in mutate(base, rng, rounds):
                eng = Engine()
                stats["calls"] += 1
                t0 = time.perf_counter()
                try:
                    out = eng.run(calc, inputs)
                    if not finite_json(out):
                        raise AssertionError("non-finite or unserialisable output")
                    stats["results"] += 1
                except ValueError as exc:
                    if not str(exc).strip():
                        stats["defects"] += 1
                        report["defects"].append({"calc": calc, "mutation": label, "error": "empty error message"})
                    else:
                        stats["rejected"] += 1
                except Exception as exc:  # noqa: BLE001 - this is what the fuzzer looks for
                    stats["defects"] += 1
                    tb = traceback.extract_tb(exc.__traceback__)[-1]
                    report["defects"].append({"calc": calc, "mutation": label,
                                              "error": f"{type(exc).__name__}: {str(exc)[:160]}",
                                              "at": f"{pathlib.Path(tb.filename).name}:{tb.lineno}"})
                stats["max_ms"] = max(stats["max_ms"], round((time.perf_counter() - t0) * 1000, 2))
        report["calcs"][calc] = stats
    report["totals"] = {k: sum(s[k] for s in report["calcs"].values()) for k in ("calls", "results", "rejected", "defects")}
    report["uncovered"] = [c for c, s in report["calcs"].items() if s["calls"] == 0]
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    sys.setrecursionlimit(2000)
    rep = run(a.seed, a.rounds)
    by = collections.Counter((d["calc"], d["error"].split(":")[0], d.get("at", "")) for d in rep["defects"])
    print(json.dumps({"totals": rep["totals"], "uncovered": rep["uncovered"],
                      "defect_kinds": [f"{c} {e} {at} x{n}" for (c, e, at), n in by.most_common(40)]}, indent=1))
    if a.out:
        p = pathlib.Path(a.out)
        p.mkdir(parents=True, exist_ok=True)
        (p / f"ptah_fuzz_seed{a.seed}.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    return 1 if rep["defects"] else 0


if __name__ == "__main__":
    sys.exit(main())
