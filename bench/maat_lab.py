"""MAAT lab (mission 004): held-out validation, adversarial tests, ablations, regression and traceability.

    python bench/maat_lab.py            # runs everything, writes bench/results/maat_<stamp>.json
    python bench/maat_lab.py --skip-val # everything except the held-out MAAT validation set

- Held-out validation: bench/maat_val.json was written in full before its single
  run and is never used to tune the engine (the run is logged with git sha).
- Regression: the PTAH dev and validation sets (bench/ptah_*.json) are now
  regression sets; compared against bench/ptah_baseline.json (PTAH, commit 65d361f).
- Adversarial: the seeded fuzzer (bench/ptah_fuzz.py) over 5 seeds, plus an
  extended fault-injection battery including small (0.1 %-1 %) faults.
- Ablations: cross-checks on/off, canonical vs raw cache key, LRU vs fill-and-stop,
  cost of the new second methods.
- Traceability: every output file records the git sha, a dirty flag, Python
  version, platform and SHA-256 of the case files it used.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import platform
import statistics
import sys
import time
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))

import ptah_fuzz  # noqa: E402
import ptah_lab  # noqa: E402
import run_bench  # noqa: E402
from ptah import atlas, imhotep, oracle  # noqa: E402
from ptah.aegis import review  # noqa: E402
from ptah.oracle import Engine  # noqa: E402

SEEDS = (7, 11, 23, 101, 202)
G3 = "GATE 3 physical consistency"


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _scaled(fn, key, factor):
    """Patch helper: the wrapped function returns the same result with one entry scaled."""
    def wrapper(*a):
        out = fn(*a)
        if isinstance(out, tuple):
            return tuple(v * factor if k == key else v for k, v in enumerate(out))
        return {**out, key: out[key] * factor}
    return wrapper


STRIP = {"shape": "strip", "B": "2 m", "Df": "1 m", "phi": "30 deg", "c": "5 kPa", "gamma": "18 kN/m^3"}
ISEC = {"shape": "i_section", "bf": "250 mm", "tf": "16 mm", "d": "450 mm", "tw": "10 mm"}
TSEC = {"shape": "t_section", "bf": "400 mm", "tf": "25 mm", "d": "300 mm", "tw": "15 mm"}
RING = {"shape": "hollow_circle", "D": "400 mm", "Di": "380 mm"}

EXTRA_FAULTS = {
    "Nq x1.01": ("bearing_capacity", STRIP, lambda: mock.patch.object(imhotep, "bearing_factors",
                                                                      _scaled(imhotep.bearing_factors, 0, 1.01))),
    "Nc x0.99": ("bearing_capacity", STRIP, lambda: mock.patch.object(imhotep, "bearing_factors",
                                                                      _scaled(imhotep.bearing_factors, 1, 0.99))),
    "I-section inertia x1.001": ("section_properties", ISEC, lambda: mock.patch.object(atlas, "_props",
                                                                                     _scaled(atlas._props, "I", 1.001))),
    "T-section centroid x1.01": ("section_properties", TSEC, lambda: mock.patch.object(atlas, "_props",
                                                                                     _scaled(atlas._props, "yc", 1.01))),
    "ring area x0.995": ("section_properties", RING, lambda: mock.patch.object(atlas, "_props",
                                                                             _scaled(atlas._props, "A", 0.995))),
    "plastic modulus x1.05": ("section_properties", ISEC, lambda: mock.patch.object(
        atlas, "_props", _scaled(atlas._props, "Z", 1.05))),
}


def fault_battery():
    rows = list(ptah_lab.ablation_faults()["rows"])
    for name, (calc, inputs, patch) in EXTRA_FAULTS.items():
        with patch():
            r = ptah_lab.run_case({"calc": calc, "inputs": inputs})
        full = review(r)["gates"][G3]["status"]
        saved, r.cross_checks = r.cross_checks, []
        nox = review(r)["gates"][G3]["status"]
        r.cross_checks = saved
        rows.append({"fault": name, "full_aegis": full, "without_cross_checks": nox})
    det = sum(x["full_aegis"].startswith("FAIL") for x in rows)
    return {"faults": len(rows), "detected_full": det,
            "detected_without_cross_checks": sum(x["without_cross_checks"].startswith("FAIL") for x in rows),
            "missed": [x["fault"] for x in rows if not x["full_aegis"].startswith("FAIL")], "rows": rows}


def _trace():
    """A realistic call trace: 10 distinct quantities, each written 4 ways (as a model may)."""
    calls = []
    for k in range(10):
        b, h = 100 + 10 * k, 200 + 20 * k
        for form in (("{} mm", 1), ("{} m", 1e-3), ("{} cm", 0.1), ("{}mm", 1)):
            fmt_, f = form
            calls.append({"shape": "rectangle", "b": fmt_.format(round(b * f, 6)), "h": fmt_.format(round(h * f, 6))})
    return calls


def ablation_cache_key():
    calls = _trace()
    out = {}
    for label, canon in (("canonical SI key (MAAT)", oracle._canon), ("raw JSON key (PTAH)", lambda x: x)):
        with mock.patch.object(oracle, "_canon", canon):
            eng = Engine()
            t0 = time.perf_counter()
            results = [eng.run("section_properties", c)["result"]["outputs"]["I"]["si"] for c in calls]
            ms = (time.perf_counter() - t0) * 1000
        out[label] = {"calls": len(calls), "cache_hits": eng.stats["cache_hits"], "ms": round(ms, 2),
                      "distinct_results": len(set(results))}
    return out


def ablation_lru():
    """Working set larger than the cache, with a hot entry reused every 20 calls."""
    hot = {"shape": "rectangle", "b": "1 mm", "h": "1 mm"}
    seq = [{"shape": "rectangle", "b": f"{k} mm", "h": "2 mm"} for k in range(2, 400)]  # fills the cache first
    for k in range(2, 400):  # then a hot entry first seen late, reused every 20 calls
        seq.append({"shape": "rectangle", "b": f"{k} mm", "h": "1 mm"})
        if k % 20 == 0:
            seq.append(hot)
    out = {}
    for label, lru in (("LRU (MAAT)", True), ("fill and stop (PTAH)", False)):
        eng = Engine()
        if not lru:
            class Stop(collections.OrderedDict):
                def move_to_end(self, *a, **k):
                    pass

                def __setitem__(self, key, value):
                    if len(self) < oracle.MAX_CACHE or key in self:
                        super().__setitem__(key, value)
            eng.cache = Stop()
        hot_hits = 0
        for c in seq:
            r = eng.run("section_properties", c)
            hot_hits += c is hot and r["oracle"]["cache_hit"]
        out[label] = {"calls": len(seq) + 1, "hot_calls": sum(c is hot for c in seq), "hot_hits": hot_hits,
                      "cache_hits": eng.stats["cache_hits"]}
    return out


def ablation_second_methods(reps=200):
    """Latency cost of the MAAT second methods (section integration, Reissner N factors)."""
    out = {}
    cases = {"section_properties (I-section)": ("section_properties", ISEC, mock.patch.object(atlas, "_cross_section",
                                                                                              lambda *a: None)),
             "section_properties (ring)": ("section_properties", RING, mock.patch.object(atlas, "_cross_section",
                                                                                         lambda *a: None)),
             "bearing_capacity": ("bearing_capacity", STRIP, mock.patch.object(
                 imhotep, "bearing_factors_reissner", lambda p: imhotep.bearing_factors(p)[:2]))}

    def med(calc, inputs):
        ts = []
        for _ in range(reps):
            t0 = time.perf_counter()
            ptah_lab.run_case({"calc": calc, "inputs": inputs})
            ts.append((time.perf_counter() - t0) * 1000)
        return statistics.median(ts)
    for label, (calc, inputs, off) in cases.items():
        with_ms = med(calc, inputs)
        with off:
            without_ms = med(calc, inputs)
        out[label] = {"ms_with": round(with_ms, 4), "ms_without": round(without_ms, 4)}
    return out


def fuzz():
    rows = []
    for s in SEEDS:
        rep = ptah_fuzz.run(seed=s, rounds=3)
        rows.append({"seed": s, **rep["totals"], "uncovered": len(rep["uncovered"]),
                     "max_ms": max(c["max_ms"] for c in rep["calcs"].values())})
    return {"seeds": list(SEEDS), "calls": sum(r["calls"] for r in rows), "defects": sum(r["defects"] for r in rows),
            "rows": rows}


def regression():
    with open(os.path.join(ROOT, "bench", "ptah_dev.json"), encoding="utf-8") as f:
        dev = json.load(f)
    with open(os.path.join(ROOT, "bench", "ptah_val.json"), encoding="utf-8") as f:
        val = json.load(f)
    with open(ptah_lab.BASELINE, encoding="utf-8") as f:
        base = json.load(f)
    now = {"dev": ptah_lab.accuracy(dev["analytic"]), "val": ptah_lab.accuracy(val["analytic"]),
           "extremes": ptah_lab.extremes(dev["extremes"] + val["extremes"]),
           "units": ptah_lab.unit_errors(dev["unit_errors"] + val["unit_errors"]),
           "metamorphic": ptah_lab.metamorphic(), "mutations": ptah_lab.mutations(dev["analytic"] + val["analytic"]),
           "ablation_faults": ptah_lab.ablation_faults()}
    flags = ptah_lab.compare(now, base)
    cmp = {"dev": f"{now['dev']['passed']}/{now['dev']['cases']} (PTAH {base['dev']['passed']})",
           "val": f"{now['val']['passed']}/{now['val']['cases']} (PTAH {base['val']['passed']})",
           "extremes": f"{now['extremes']['passed']}/{now['extremes']['cases']}",
           "units_refused": f"{now['units']['refused']}/{now['units']['cases']}",
           "metamorphic": f"{now['metamorphic']['held']}/{now['metamorphic']['relations']} (PTAH {base['metamorphic']['held']})",
           "claim_detection": f"{now['mutations']['detection_rate']} (PTAH {base['mutations']['detection_rate']})",
           "false_alarms": f"{now['mutations']['false_alarm_rate']} (PTAH {base['mutations']['false_alarm_rate']})",
           "faults_detected": f"{now['ablation_faults']['detected_full']}/{now['ablation_faults']['faults']} "
                              f"(PTAH {base['ablation_faults']['detected_full']})",
           "max_rel_err": {"dev": now["dev"]["max_rel_err"], "val": now["val"]["max_rel_err"]},
           "physics_checks_all_pass": all(r.get("physics_and_cross_checks_pass", True)
                                          for r in now["dev"]["rows"] + now["val"]["rows"])}
    return {"vs_ptah_baseline": cmp, "regression_flags": flags,
            "baseline_git_sha": base.get("git_sha")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-val", action="store_true")
    args = ap.parse_args()
    val_path = os.path.join(ROOT, "bench", "maat_val.json")
    t0 = time.perf_counter()
    lab = {}
    if not args.skip_val:
        with open(val_path, encoding="utf-8") as f:
            mv = json.load(f)
        lab["maat_validation"] = {"analytic": ptah_lab.accuracy(mv["analytic"]),
                                  "unit_errors": ptah_lab.unit_errors(mv["unit_errors"]),
                                  "extremes": ptah_lab.extremes(mv["extremes"])}
    lab["regression"] = regression()
    lab["fault_battery"] = fault_battery()
    lab["fuzz"] = fuzz()
    lab["ablation_cache_key"] = ablation_cache_key()
    lab["ablation_lru"] = ablation_lru()
    lab["ablation_second_methods"] = ablation_second_methods()
    files = ["bench/ptah_dev.json", "bench/ptah_val.json", "bench/maat_val.json", "bench/ptah_baseline.json"]
    result = {"created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "git_sha": run_bench.git_sha(), "git_dirty": run_bench.git_dirty(),
              "python": platform.python_version(), "platform": platform.platform(),
              "case_files_sha256": {p: sha256(os.path.join(ROOT, p)) for p in files},
              "lab_seconds": round(time.perf_counter() - t0, 2), **lab}
    os.makedirs(os.path.join(ROOT, "bench", "results"), exist_ok=True)
    stamp = result["created"].replace(":", "").replace("-", "")[:15]
    out = os.path.join(ROOT, "bench", "results", f"maat_{stamp}.json")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2)
    mvs = lab.get("maat_validation")
    line = {"created": result["created"], "experiment": "MAAT lab", "git_sha": result["git_sha"],
            "git_dirty": result["git_dirty"],
            "maat_val": None if not mvs else f"{mvs['analytic']['passed']}/{mvs['analytic']['cases']}",
            "regression_flags": lab["regression"]["regression_flags"],
            "faults_detected": f"{lab['fault_battery']['detected_full']}/{lab['fault_battery']['faults']}",
            "fuzz_defects": lab["fuzz"]["defects"], "fuzz_calls": lab["fuzz"]["calls"], "result_file": os.path.basename(out)}
    with open(run_bench.REGISTRY, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line) + "\n")
    summary = {"file": os.path.relpath(out, ROOT), **line}
    if mvs:
        summary["maat_val_detail"] = {"max_rel_err": mvs["analytic"]["max_rel_err"],
                                      "failed": [r for r in mvs["analytic"]["rows"] if not r["pass"]],
                                      "units_refused": f"{mvs['unit_errors']['refused']}/{mvs['unit_errors']['cases']}",
                                      "extremes": f"{mvs['extremes']['passed']}/{mvs['extremes']['cases']}",
                                      "extremes_failed": [r for r in mvs["extremes"]["rows"] if not r["pass"]]}
    summary.update({k: lab[k] for k in ("ablation_cache_key", "ablation_lru", "ablation_second_methods")})
    summary["regression"] = lab["regression"]
    summary["fault_missed"] = lab["fault_battery"]["missed"]
    print(json.dumps(summary, indent=1, default=str))
    bad = lab["regression"]["regression_flags"] or lab["fuzz"]["defects"] or (
        mvs and mvs["analytic"]["passed"] < mvs["analytic"]["cases"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
