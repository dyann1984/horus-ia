"""HORUS BENCHMARK LAB for PTAH (HELIOS methodology). No model calls, no network, no cost.

1. Accuracy on synthetic cases with closed-form solutions: development set and a
   held-out validation set (bench/ptah_dev.json, bench/ptah_val.json).
2. Incompatible-unit cases (must be refused) and extreme/boundary cases.
3. Metamorphic relations (scaling, mirror, unit-system and ordering invariance).
4. Claim mutations: AEGIS GATE 2 must flag wrong reported values and accept right ones.
5. Ablations: fault injection with and without cross-checks; mesh budget; ORACLE cache.
6. Resources: latency per calculator, Python allocations, process peak memory, tool-spec size.
7. Comparison with KHEPRI-1 (git commit 26978c3 had only calculate_apu).

Writes bench/results/ptah_<stamp>.json, appends to experiments/registro.jsonl and compares
with bench/ptah_baseline.json (--save-baseline to create it).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import platform
import statistics
import sys
import time
import tracemalloc
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "bench")]

import run_bench  # noqa: E402  (peak memory and git helpers)
from horus_tools import APU, BASH, EDIT, READ, WRITE, ptah_spec  # noqa: E402
from ptah import CALCS, atlas, base, tesla, vulcan  # noqa: E402
from ptah.aegis import _output_si, review  # noqa: E402
from ptah.oracle import Engine  # noqa: E402

BASELINE = os.path.join(ROOT, "bench", "ptah_baseline.json")
SAFE = {k: getattr(math, k) for k in ("sqrt", "exp", "log", "log10", "sin", "cos", "tan", "acos", "atan", "pi")}
KHEPRI1_CALCS = {"apu_matrix"}  # the only deterministic engineering calculation KHEPRI-1 had (calculate_apu)


def expected(expr, vars_):
    return float(eval(expr, {"__builtins__": {}}, {**SAFE, **vars_}))  # noqa: S307 (own case files only)


def run_case(case, budget=None):
    spec = CALCS[case["calc"]]
    if spec.budgeted:
        return spec.fn(case["inputs"], budget or "normal")
    return spec.fn(case["inputs"])


def accuracy(cases):
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        try:
            r = run_case(c)
            ms = (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001 - recorded as a failed case
            rows.append({"id": c["id"], "calc": c["calc"], "pass": False, "error": f"{type(exc).__name__}: {exc}"})
            continue
        errs = {}
        for name, expr in c["expect"].items():
            got = _output_si(r, name)
            exp = expected(expr, c.get("vars", {}))
            errs[name] = None if got is None else abs(got[0] - exp) / max(abs(exp), 1e-12)
        tol = c.get("tol", 1e-6)
        ok = all(e is not None and e <= tol for e in errs.values())
        rows.append({"id": c["id"], "calc": c["calc"], "pass": ok, "max_rel_err": max((e for e in errs.values()
                     if e is not None), default=None), "ms": round(ms, 3),
                     "physics_and_cross_checks_pass": all(x["status"] == "PASS" for x in r.checks.values()
                                                          if not x["status"] == "UNKNOWN") and
                     all(x["status"] == "PASS" for x in r.cross_checks)})
    return {"cases": len(rows), "passed": sum(r["pass"] for r in rows), "rows": rows,
            "max_rel_err": max((r.get("max_rel_err") or 0) for r in rows)}


def unit_errors(cases):
    rows = []
    for c in cases:
        try:
            run_case(c)
            rows.append({"id": c["id"], "refused": False})
        except ValueError as exc:
            rows.append({"id": c["id"], "refused": True, "by": type(exc).__name__})
    return {"cases": len(rows), "refused": sum(r["refused"] for r in rows), "rows": rows}


def extremes(cases):
    rows = []
    for c in cases:
        want = c["expect"]
        try:
            r = run_case(c)
            finite = json.dumps(r.to_dict(), allow_nan=False) is not None
            if want == "error":
                ok, got = False, "no error"
            elif want == "ok":
                ok, got = finite, "ok"
            elif want.startswith("check:"):
                name, status = want[6:].rsplit("=", 1)
                got = r.checks.get(name, {}).get("status")
                ok = got == status
            else:
                name, status = want[5:].rsplit("=", 1)
                got = review(r)["gates"][name]["status"]
                ok = got == status
        except ValueError as exc:
            ok, got = want == "error", f"{type(exc).__name__}"
        rows.append({"id": c["id"], "expect": want, "got": got, "pass": ok})
    return {"cases": len(rows), "passed": sum(r["pass"] for r in rows), "rows": rows}


def metamorphic():
    rel = []

    def close(a, b, tol=1e-9):
        return abs(a - b) <= tol * max(abs(a), abs(b), 1e-12)

    base_beam = {"L": "6 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
                 "loads": [{"type": "udl", "w": "10 kN/m"}, {"type": "point", "x": "2 m", "P": "7 kN"}]}
    a = atlas.beam(base_beam, "normal")
    scaled = json.loads(json.dumps(base_beam))
    scaled["loads"] = [{"type": "udl", "w": "25 kN/m"}, {"type": "point", "x": "2 m", "P": "17.5 kN"}]
    b = atlas.beam(scaled, "normal")
    rel.append(("beam: loads x2.5 -> M, V, deflection x2.5", all(close(b.value(k), 2.5 * a.value(k)) for k in
                                                                ("M_max", "V_abs_max", "deflection_max"))))
    stiff = dict(base_beam, EI="40000 kN*m^2")
    c = atlas.beam(stiff, "normal")
    rel.append(("beam: EI x2 -> deflection /2, moments unchanged", close(c.value("deflection_max"), a.value("deflection_max") / 2)
                and close(c.value("M_max"), a.value("M_max"))))
    mirror = dict(base_beam, loads=[{"type": "udl", "w": "10 kN/m"}, {"type": "point", "x": "4 m", "P": "7 kN"}])
    d = atlas.beam(mirror, "normal")
    ra = [x["force"]["si"] for x in a.outputs["reactions"]]
    rd = [x["force"]["si"] for x in d.outputs["reactions"]]
    rel.append(("beam: mirrored load -> reactions swap", close(ra[0], rd[-1], 1e-8) and close(ra[-1], rd[0], 1e-8)))
    us = {"L": f"{6 / 0.3048} ft", "EI": f"{2e7 / (4.4482216152605 * 0.3048 ** 2)} lbf*ft^2",
          "supports": [{"x": "0 ft", "type": "pin"}, {"x": f"{6 / 0.3048} ft", "type": "roller"}],
          "loads": [{"type": "udl", "w": f"{10e3 / 4.4482216152605 * 0.3048} lbf/ft"},
                    {"type": "point", "x": f"{2 / 0.3048} ft", "P": f"{7e3 / 4.4482216152605} lbf"}]}
    e = atlas.beam(us, "normal")
    rel.append(("beam: SI vs US customary inputs -> same SI results", close(e.value("M_max"), a.value("M_max"), 1e-9)))
    w1 = vulcan.heat_conduction({"geometry": "plane", "T_in": "20 degC", "T_out": "0 degC", "area": "5 m^2",
                                 "layers": [{"thickness": "0.1 m", "k": "0.5 W/(m*K)"}, {"thickness": "0.05 m", "k": "0.04 W/(m*K)"}]})
    w2 = vulcan.heat_conduction({"geometry": "plane", "T_in": "20 degC", "T_out": "0 degC", "area": "5 m^2",
                                 "layers": [{"thickness": "0.05 m", "k": "0.04 W/(m*K)"}, {"thickness": "0.1 m", "k": "0.5 W/(m*K)"}]})
    rel.append(("conduction: layer order -> same heat flow", close(w1.value("Q"), w2.value("Q"), 1e-12)))
    n1 = tesla.dc_network({"resistors": [{"a": "1", "b": "2", "R": "3 ohm"}, {"a": "2", "b": "0", "R": "6 ohm"}],
                           "voltage_sources": [{"plus": "1", "minus": "0", "V": "9 V"}]})
    n2 = tesla.dc_network({"resistors": [{"a": "1", "b": "2", "R": "3 ohm"}, {"a": "2", "b": "0", "R": "6 ohm"}],
                           "voltage_sources": [{"plus": "1", "minus": "0", "V": "18 V"}]})
    rel.append(("DC network: source x2 -> power x4", close(n2.value("power_dissipated"), 4 * n1.value("power_dissipated"))))
    p1 = vulcan.pipe_flow({"D": "0.1 m", "L": "50 m", "roughness": "0.05 mm", "rho": "998 kg/m^3", "mu": "1e-3 Pa*s",
                           "Q": "0.01 m^3/s"}, "normal")
    p2 = vulcan.pipe_flow({"D": "0.1 m", "L": "100 m", "roughness": "0.05 mm", "rho": "998 kg/m^3", "mu": "1e-3 Pa*s",
                           "Q": "0.01 m^3/s"}, "normal")
    rel.append(("pipe: length x2 -> friction loss x2", close(p2.value("dp_friction"), 2 * p1.value("dp_friction"))))
    x1 = vulcan.heat_exchanger({"flow": "counterflow", "T_hot_in": "90 degC", "T_cold_in": "10 degC", "C_hot": "800 W/K",
                                "C_cold": "1200 W/K", "UA": "900 W/K"})
    x2 = vulcan.heat_exchanger({"flow": "counterflow", "T_hot_in": "170 degC", "T_cold_in": "10 degC", "C_hot": "800 W/K",
                                "C_cold": "1200 W/K", "UA": "900 W/K"})
    rel.append(("heat exchanger: inlet difference x2 -> duty x2", close(x2.value("Q"), 2 * x1.value("Q"))))
    from ptah import midas
    alts = [{"name": "A", "initial": 1000, "annual": 100, "scores": {"q": 8}},
            {"name": "B", "initial": 800, "annual": 150, "scores": {"q": 6}},
            {"name": "C", "initial": 900, "annual": 120, "scores": {"q": 7}}]
    m1 = midas.compare_alternatives({"discount_pct": 5, "years": 10, "alternatives": alts, "weights": {"cost": 0.6, "q": 0.4}})
    m2 = midas.compare_alternatives({"discount_pct": 5, "years": 10, "alternatives": alts[::-1], "weights": {"cost": 0.6, "q": 0.4}})
    rel.append(("alternatives: input order -> same ranking", m1.outputs["ranking_by_weighted_score"] == m2.outputs["ranking_by_weighted_score"]))
    return {"relations": len(rel), "held": sum(ok for _, ok in rel), "rows": [{"relation": n, "holds": ok} for n, ok in rel]}


def mutations(cases):
    """Claims equal to the truth must pass GATE 2; claims off by typical error factors must fail."""
    factors = (2.0, 0.5, 1.1, 0.9, 1.01, -1.0)
    tp = fn = tn = fp = 0
    for c in cases:
        r = run_case(c)
        for name in c["expect"]:
            got = _output_si(r, name)
            if got is None:
                continue
            value, unit = got
            u = "" if unit == "1" else f" {unit}"
            ok_gate = review(r, claims={name: f"{value!r}{u}"})["gates"]["GATE 2 formulas and units"]["status"]
            tn, fp = tn + (ok_gate == "PASS"), fp + (ok_gate != "PASS")
            for f in factors:
                if value == 0:
                    continue
                g = review(r, claims={name: f"{value * f!r}{u}"})["gates"]["GATE 2 formulas and units"]["status"]
                tp, fn = tp + (g == "FAIL"), fn + (g != "FAIL")
    return {"wrong_claims": tp + fn, "detected": tp, "missed": fn, "right_claims": tn + fp, "false_alarms": fp,
            "detection_rate": round(tp / max(tp + fn, 1), 4), "false_alarm_rate": round(fp / max(tn + fp, 1), 4)}


FAULTS = {
    "colebrook x1.15": ("pipe_flow", {"D": "0.1 m", "L": "100 m", "roughness": "0.045 mm", "rho": "998 kg/m^3",
                                      "mu": "1.002e-3 Pa*s", "Q": "0.01 m^3/s"},
                        lambda: mock.patch.object(vulcan, "friction_factor",
                                                  (lambda f0: lambda *a: (lambda t: (t[0] * 1.15,) + t[1:])(f0(*a)))(vulcan.friction_factor))),
    "e-NTU uses parallel formula": ("heat_exchanger", {"flow": "counterflow", "T_hot_in": "150 degC", "T_cold_in": "20 degC",
                                                        "C_hot": "2000 W/K", "C_cold": "3000 W/K", "UA": "4000 W/K"},
                                    lambda: mock.patch.object(vulcan, "_eps_ntu",
                                                              (lambda g: lambda ntu, cr, flow: g(ntu, cr, "parallel"))(vulcan._eps_ntu))),
    "beam solver displacement x1.1": ("beam", {"L": "6 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"},
                                               {"x": "6 m", "type": "roller"}], "loads": [{"type": "udl", "w": "10 kN/m"}]},
                                      lambda: mock.patch.object(atlas, "solve_banded",
                                                                (lambda s: lambda *a: [v * 1.1 for v in s(*a)])(base.solve_banded))),
    "MNA solution perturbed 5 %": ("dc_network", {"resistors": [{"a": "1", "b": "2", "R": "10 ohm"}, {"a": "2", "b": "0", "R": "20 ohm"}],
                                                  "voltage_sources": [{"plus": "1", "minus": "0", "V": "30 V"}]},
                                   lambda: mock.patch.object(tesla, "solve_dense",
                                                             (lambda s: lambda *a: [v * (1.05 if k == 1 else 1) for k, v in enumerate(s(*a))])(base.solve_dense))),
    "bearing Nq x1.2 (shared by all methods)": ("bearing_capacity", {"shape": "strip", "B": "2 m", "Df": "1 m", "phi": "30 deg",
                                                                     "gamma": "18 kN/m^3"},
                                                lambda: mock.patch("ptah.imhotep.bearing_factors",
                                                                   (lambda g: lambda phi: (lambda t: (t[0] * 1.2,) + t[1:])(g(phi)))(
                                                                       __import__("ptah.imhotep", fromlist=["x"]).bearing_factors))),
    "section inertia x1.1": ("section_properties", {"shape": "rectangle", "b": "100 mm", "h": "200 mm"},
                             lambda: mock.patch.object(atlas, "_props",
                                                       (lambda g: lambda *a: {**g(*a), "I": g(*a)["I"] * 1.1})(atlas._props))),
}


def ablation_faults():
    rows = []
    for name, (calc, inputs, patch) in FAULTS.items():
        with patch():
            try:
                r = run_case({"calc": calc, "inputs": inputs})
            except ValueError as exc:
                rows.append({"fault": name, "full_aegis": "FAIL (input/solver error)", "without_cross_checks": "FAIL",
                             "detail": str(exc)[:80]})
                continue
        g3 = review(r)["gates"]["GATE 3 physical consistency"]["status"]
        saved = r.cross_checks
        r.cross_checks = []
        g3_nox = review(r)["gates"]["GATE 3 physical consistency"]["status"]
        r.cross_checks = saved
        rows.append({"fault": name, "full_aegis": g3, "without_cross_checks": g3_nox})
    det = sum(r["full_aegis"].startswith("FAIL") for r in rows)
    det_nox = sum(r["without_cross_checks"].startswith("FAIL") for r in rows)
    return {"faults": len(rows), "detected_full": det, "detected_without_cross_checks": det_nox, "rows": rows}


def ablation_budget():
    case = {"calc": "beam", "inputs": {"L": "9 m", "EI": "40000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"},
            {"x": "7 m", "type": "roller"}], "loads": [{"type": "linear", "w1": "2 kN/m", "w2": "11 kN/m", "a": "0.7 m", "b": "8.3 m"},
                                                       {"type": "point", "x": "8.6 m", "P": "4 kN"}]}}
    ref = atlas.beam(case["inputs"], "high")
    rows = []
    for b in ("low", "normal", "high"):
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            r = atlas.beam(case["inputs"], b)
            times.append((time.perf_counter() - t0) * 1000)
        rows.append({"budget": b, "elements": r.outputs["elements"], "ms_median": round(statistics.median(times), 2),
                     "M_max_rel_diff_vs_high": abs(r.value("M_max") - ref.value("M_max")) / abs(ref.value("M_max")),
                     "deflection_rel_diff_vs_high": abs(r.value("deflection_max") - ref.value("deflection_max")) /
                     abs(ref.value("deflection_max"))})
    return rows


def ablation_cache(n=50):
    inputs = {"L": "6 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
              "loads": [{"type": "udl", "w": "10 kN/m"}]}
    on = Engine()
    t0 = time.perf_counter()
    for _ in range(n):
        on.run("beam", inputs)
    t_on = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    for _ in range(n):
        Engine().run("beam", inputs)
    t_off = (time.perf_counter() - t0) * 1000
    return {"repeated_calls": n, "ms_with_cache": round(t_on, 1), "ms_without_cache": round(t_off, 1),
            "cache_hits": on.stats["cache_hits"]}


def resources(cases):
    lat = {}
    for c in cases:
        ts = []
        for _ in range(5):
            t0 = time.perf_counter()
            run_case(c)
            ts.append((time.perf_counter() - t0) * 1000)
        lat.setdefault(c["calc"], []).append(statistics.median(ts))
    tracemalloc.start()
    for c in cases:
        run_case(c)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    roles_sets = {"ATLAS only": ["ATLAS"], "IMHOTEP+ATLAS+MIDAS": ["IMHOTEP", "ATLAS", "MIDAS"],
                  "all five": ["IMHOTEP", "ATLAS", "TESLA", "VULCAN", "MIDAS"]}
    khepri_tools = len(json.dumps([BASH, READ, WRITE, EDIT, APU]))
    spec_chars = {k: len(json.dumps(ptah_spec(Engine(v)))) for k, v in roles_sets.items()}
    return {"latency_ms_median_by_calc": {k: round(statistics.median(v), 3) for k, v in sorted(lat.items())},
            "latency_ms_max": round(max(max(v) for v in lat.values()), 3),
            "python_alloc_peak_mb": round(peak / 2 ** 20, 2), "process_peak_mb": run_bench.peak_rss_mb(),
            "tool_spec_chars": {"KHEPRI-1 worker tools": khepri_tools, **{f"PTAH spec, {k}": v for k, v in spec_chars.items()}},
            "approx_extra_prompt_tokens_all_roles": spec_chars["all five"] // 4}


def khepri_comparison(dev, val, lab):
    all_cases = dev["analytic"] + val["analytic"]
    k1 = sum(c["calc"] in KHEPRI1_CALCS for c in all_cases)
    ptah_ok = lab["dev"]["passed"] + lab["val"]["passed"]
    return {"deterministic_calculators": {"KHEPRI-1": 1, "PTAH": len(CALCS)},
            "analytic_cases_solvable_deterministically": {"KHEPRI-1": k1, "PTAH_passed": ptah_ok, "total": len(all_cases)},
            "unit_errors_refused": {"KHEPRI-1": "no unit system (inputs are plain numbers)",
                                    "PTAH": f"{lab['unit_errors_dev']['refused'] + lab['unit_errors_val']['refused']}/"
                                            f"{lab['unit_errors_dev']['cases'] + lab['unit_errors_val']['cases']}"},
            "verification_of_reported_numbers": {"KHEPRI-1": "LLM reviewer only", "PTAH": "AEGIS GATE 2 claims, "
                                                 f"detection {lab['mutations']['detection_rate']}"},
            "note": "Harness overhead, router and APU regressions vs KHEPRI-1 come from bench/run_bench.py against "
                    "bench/baseline.json (KHEPRI-1). Engineering score vs KHEPRI-1 needs the official evaluator."}


def compare(result, baseline):
    flags = []
    for key in ("dev", "val"):
        if result[key]["passed"] < baseline[key]["passed"]:
            flags.append(f"{key} accuracy regression")
    if result["mutations"]["detection_rate"] < baseline["mutations"]["detection_rate"]:
        flags.append("claim detection regression")
    if result["mutations"]["false_alarm_rate"] > baseline["mutations"]["false_alarm_rate"]:
        flags.append("claim false-alarm regression")
    if result["metamorphic"]["held"] < baseline["metamorphic"]["held"]:
        flags.append("metamorphic regression")
    if result["ablation_faults"]["detected_full"] < baseline["ablation_faults"]["detected_full"]:
        flags.append("fault detection regression")
    return flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--save-baseline", action="store_true")
    args = ap.parse_args()
    with open(os.path.join(ROOT, "bench", "ptah_dev.json"), encoding="utf-8") as f:
        dev = json.load(f)
    with open(os.path.join(ROOT, "bench", "ptah_val.json"), encoding="utf-8") as f:
        val = json.load(f)
    t0 = time.perf_counter()
    lab = {"dev": accuracy(dev["analytic"]), "val": accuracy(val["analytic"]),
           "unit_errors_dev": unit_errors(dev["unit_errors"]), "unit_errors_val": unit_errors(val["unit_errors"]),
           "extremes_dev": extremes(dev["extremes"]), "extremes_val": extremes(val["extremes"]),
           "metamorphic": metamorphic(), "mutations": mutations(dev["analytic"] + val["analytic"]),
           "ablation_faults": ablation_faults(), "ablation_budget": ablation_budget(), "ablation_cache": ablation_cache(),
           "resources": resources(dev["analytic"] + val["analytic"])}
    lab["khepri1_vs_ptah"] = khepri_comparison(dev, val, lab)
    result = {"created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "git_sha": run_bench.git_sha(),
              "git_dirty": run_bench.git_dirty(), "python": platform.python_version(), "platform": platform.platform(),
              "lab_seconds": round(time.perf_counter() - t0, 2), **lab}
    if os.path.exists(BASELINE) and not args.save_baseline:
        with open(BASELINE, encoding="utf-8") as f:
            result["regression_flags"] = compare(result, json.load(f))
    os.makedirs(os.path.join(ROOT, "bench", "results"), exist_ok=True)
    stamp = result["created"].replace(":", "").replace("-", "")[:15]
    with open(os.path.join(ROOT, "bench", "results", f"ptah_{stamp}.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2)
    if args.save_baseline:
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, indent=2)
    line = {"created": result["created"], "experiment": "PTAH lab", "git_sha": result["git_sha"],
            "dev": f"{lab['dev']['passed']}/{lab['dev']['cases']}", "val": f"{lab['val']['passed']}/{lab['val']['cases']}",
            "units_refused": lab["unit_errors_dev"]["refused"] + lab["unit_errors_val"]["refused"],
            "metamorphic": f"{lab['metamorphic']['held']}/{lab['metamorphic']['relations']}",
            "claim_detection": lab["mutations"]["detection_rate"], "false_alarms": lab["mutations"]["false_alarm_rate"],
            "faults_detected": f"{lab['ablation_faults']['detected_full']}/{lab['ablation_faults']['faults']}",
            "process_peak_mb": lab["resources"]["process_peak_mb"], "regression_flags": result.get("regression_flags")}
    with open(run_bench.REGISTRY, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line) + "\n")
    summary = {k: v for k, v in line.items() if k not in ("created", "git_sha")}
    print(json.dumps(summary, indent=2))
    for key in ("dev", "val"):
        for row in lab[key]["rows"]:
            if not row["pass"]:
                print("FAILED", key, row)
    for key in ("extremes_dev", "extremes_val"):
        for row in lab[key]["rows"]:
            if not row["pass"]:
                print("FAILED", key, row)
    for key in ("unit_errors_dev", "unit_errors_val"):
        for row in lab[key]["rows"]:
            if not row["refused"]:
                print("NOT REFUSED", key, row)
    for row in lab["metamorphic"]["rows"]:
        if not row["holds"]:
            print("BROKEN", row)
    print(json.dumps({"ablation_faults": lab["ablation_faults"]["rows"], "budget": lab["ablation_budget"],
                      "cache": lab["ablation_cache"], "resources": lab["resources"]}, indent=1))
    return 1 if result.get("regression_flags") else 0


if __name__ == "__main__":
    sys.exit(main())
