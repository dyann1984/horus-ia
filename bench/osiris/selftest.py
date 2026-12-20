"""Deterministic self-test of the OSIRIS benchmark (no model, NOT a measurement of HORUS).

For each of the 24 problems it writes a correct set of deliverables from the reference values (with the ANUBIS
writers and a script that prints the values), grades it with the external readers, then grades deliberately
wrong variants (one value off by 3 %, a missing file, a wrong geometry) to show that the grader rejects them.

  python bench/osiris/selftest.py --out bench/experimental/osiris/selftest.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.abspath(os.path.join(HERE, "..", ".."))]

from anubis import docxw, dxfw, ifc, ooxml, package  # noqa: E402
from grade import grade, libs  # noqa: E402
from problems import PROBLEMS  # noqa: E402
from references import reference  # noqa: E402

DXF = {
    "C6": {"units": "m", "entities": [{"type": "polyline", "layer": "SITE", "closed": True,
                                       "points": [[0, 0], [60, 0], [75, 40], [30, 55], [-5, 35]]}]},
    "S5": {"units": "m", "entities": [{"type": "line", "layer": "TRUSS", "start": a, "end": b}
                                      for a, b in (([0, 0], [8, 0]), ([0, 0], [4, 3]), ([4, 3], [8, 0]))]},
    "E6": {"units": "m", "entities": [{"type": "polyline", "layer": "ROUTE",
                                       "points": [[0, 0], [25, 0], [25, 18], [60, 18], [60, 40]]}]},
}
IFC = {
    "C5": {"project": "C5", "storeys": [{"name": "L1", "elements": [
        {"kind": "slab", "name": "S-1", "length": 8, "width": 6, "height": 0.25,
         "openings": [{"x": 1.5, "y": 2.0, "length": 1.5, "width": 1.0}]}]}]},
    "S6": {"project": "S6", "storeys": [{"name": "L1", "elements": [
        {"kind": "column", "name": "C1", "x": 0, "y": 0, "height": 3.5, "profile": "i_section", "overall_width": 0.2,
         "overall_depth": 0.2, "web_thickness": 0.009, "flange_thickness": 0.015},
        {"kind": "column", "name": "C2", "x": 6, "y": 0, "height": 3.5, "profile": "i_section", "overall_width": 0.2,
         "overall_depth": 0.2, "web_thickness": 0.009, "flange_thickness": 0.015},
        {"kind": "beam", "name": "B1", "x": 0, "y": 0, "z": 3.5, "length": 6, "profile": "i_section",
         "overall_width": 0.15, "overall_depth": 0.3, "web_thickness": 0.0071, "flange_thickness": 0.0107}]}]},
    "M5": {"project": "M5", "storeys": [{"name": "L1", "elements": [
        {"kind": "duct", "name": "D1", "x": 0, "y": 0, "z": 3, "length": 18, "width": 0.6, "height": 0.4,
         "profile": "rect"}]}]},
}


def write_set(p, work, ref, skip=None):
    base = os.path.join(work, "out", p["id"])
    os.makedirs(base, exist_ok=True)
    written = {}
    for rel, kind in p["files"].items():
        if rel == skip or kind == "zip":
            continue
        if kind == "xlsx":
            data = ooxml.write_xlsx({"Results": [[k, v] for k, v in ref.items()]})[0]
        elif kind == "docx":
            data = docxw.write_docx({"blocks": [{"type": "paragraph", "text": f"{k} = {v:.6g}"} for k, v in ref.items()]})[0]
        elif kind == "py":
            data = ("import json\nprint(json.dumps(" + json.dumps(ref) + "))\n").encode()
        elif kind == "dxf":
            data = dxfw.write_dxf(DXF[p["id"]])[0]
        elif kind == "ifc":
            data = ifc.build_ifc(IFC[p["id"]])[0]
        with open(os.path.join(work, rel), "wb") as f:
            f.write(data)
        written[os.path.basename(rel)] = data
    for rel, kind in p["files"].items():
        if kind == "zip" and rel != skip:
            with open(os.path.join(work, rel), "wb") as f:
                f.write(package.build_zip(written)[0])
    return "Results:\n" + json.dumps(ref)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    L = libs()
    rows, controls = [], {"value_off": 0, "missing_file": 0, "wrong_geometry": 0, "tried": 0}
    for p in PROBLEMS:
        ref = reference(p["id"])
        work = tempfile.mkdtemp(prefix="osiris-self-")
        try:
            final = write_set(p, work, ref)
            g = grade(p, work, final, L)
            rows.append({"id": p["id"], "pass": g["pass"], "failed": [c for c in g["checks"] if not c["ok"]]})
            # control 1: one value 3 % off everywhere
            k0 = next(iter(ref))
            bad = dict(ref)
            bad[k0] = ref[k0] * 1.03 + (1 if isinstance(ref[k0], int) else 0)
            shutil.rmtree(work)
            os.makedirs(work)
            final = write_set(p, work, bad)
            controls["value_off"] += not grade(p, work, final, L)["pass"]
            # control 2: a missing deliverable
            shutil.rmtree(work)
            os.makedirs(work)
            final = write_set(p, work, ref, skip=next(iter(p["files"])))
            controls["missing_file"] += not grade(p, work, final, L)["pass"]
            controls["tried"] += 1
        finally:
            shutil.rmtree(work, ignore_errors=True)
    # control 3: geometry off by 5 % (DXF and IFC problems)
    geo = 0
    for pid in ("C6", "S5", "E6"):
        p = next(x for x in PROBLEMS if x["id"] == pid)
        spec = json.loads(json.dumps(DXF[pid]))
        for e in spec["entities"]:
            for key in ("points",):
                if key in e:
                    e[key] = [[x * 1.05, y] for x, y in e[key]]
            for key in ("start", "end"):
                if key in e:
                    e[key] = [e[key][0] * 1.05, e[key][1]]
        DXF[pid], keep = spec, DXF[pid]
        work = tempfile.mkdtemp(prefix="osiris-self-")
        final = write_set(p, work, reference(pid))
        geo += not grade(p, work, final, L)["pass"]
        DXF[pid] = keep
        shutil.rmtree(work, ignore_errors=True)
    for pid in ("C5", "S6", "M5"):
        p = next(x for x in PROBLEMS if x["id"] == pid)
        spec, keep = json.loads(json.dumps(IFC[pid])), IFC[pid]
        el = spec["storeys"][0]["elements"][-1]
        el["length"] = el.get("length", 1) * 1.05 if "length" in el else el["height"] * 1.05
        IFC[pid] = spec
        work = tempfile.mkdtemp(prefix="osiris-self-")
        final = write_set(p, work, reference(pid))
        geo += not grade(p, work, final, L)["pass"]
        IFC[pid] = keep
        shutil.rmtree(work, ignore_errors=True)
    controls["wrong_geometry"] = geo
    controls["wrong_geometry_tried"] = 6
    report = {"kind": "deterministic self-test of the benchmark (not a HORUS measurement)",
              "validators": {k: (getattr(v, "__version__", None) or getattr(v, "version", "present")) if v else "MISSING"
                             for k, v in L.items()},
              "problems": len(rows), "correct_sets_pass": sum(r["pass"] for r in rows), "controls": controls,
              "by_discipline": {d: sum(1 for p in PROBLEMS if p["discipline"] == d) for d in
                                ("civil", "structural", "electrical", "mechanical")},
              "formats": sorted({k for p in PROBLEMS for k in p["files"].values()}), "rows": rows}
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps({k: report[k] for k in ("validators", "problems", "correct_sets_pass", "controls", "by_discipline",
                                             "formats")}))
    for r in rows:
        if not r["pass"]:
            print(r["id"], r["failed"])
    ok = report["correct_sets_pass"] == 24 and controls["value_off"] == 24 and controls["missing_file"] == 24 \
        and geo == 6
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
