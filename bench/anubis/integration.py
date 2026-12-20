"""ANUBIS integration benchmark: original engineering problems with complete deliverables.

Each problem is written for this benchmark (no PLE or dataset content). A deterministic solver (no language
model) produces its deliverables through the real HORUS tool path (horus_tools.ToolBox with HORUS_ANUBIS=1 on
an in-memory task container): calculation workbook (.xlsx with formulas), memo (.docx), drawing (.dxf), model
(.ifc) and the hand-in package (.zip). The grader then opens every file with INDEPENDENT readers and compares
the numbers with closed-form reference values computed here, not by PTAH or ANUBIS:

  openpyxl (cached values, data_only=True) | python-docx | ezdxf (read + audit) | IfcOpenShell (schema
  validation, geometry volumes) | zipfile (CRC, MANIFEST.json SHA-256)

What it measures: that HORUS can turn correct numbers into correct, readable deliverables. It does not
measure a model's engineering judgement (no model is called). Usage:
  python bench/anubis/integration.py --out <report.json> [--keep <dir>]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import json
import math
import os
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ["HORUS_ANUBIS"] = "1"

from fakes import FakeSession  # noqa: E402
from horus_evidence import Evidence  # noqa: E402
from horus_tools import ToolBox  # noqa: E402
from anubis import raster  # noqa: E402

REL = 1e-6


# ---------------------------------------------------------------- problems (reference values in closed form)

def p_beam():
    L, w, E, I = 6.0, 12.0, 200e6, 8356e-8  # m, kN/m, kPa, m4 (I-section 300x150, I = 8356 cm4)
    ref = {"M": w * L ** 2 / 8, "V": w * L / 2, "delta_mm": 5 * w * L ** 4 / (384 * E * I) * 1000}
    xlsx = {"Calc": [["L (m)", L], ["w (kN/m)", w], ["E (kPa)", E], ["I (m4)", I],
                     ["M max (kN m)", "=B2*B1^2/8"], ["V max (kN)", "=B2*B1/2"],
                     ["delta (mm)", "=5*B2*B1^4/(384*B3*B4)*1000"], ["delta limit L/360 (mm)", "=B1/360*1000"],
                     ["Check", '=IF(B7<=B8,"OK","NOT OK")']]}
    cells = {"B5": ref["M"], "B6": ref["V"], "B7": ref["delta_mm"], "B9": "OK" if ref["delta_mm"] <= L / 360 * 1000
             else "NOT OK"}
    ifc = {"project": "Beam B-1", "units": "m", "storeys": [{"name": "L1", "elevation": 0, "elements": [
        {"kind": "beam", "name": "B-1", "x": 0, "y": 0, "z": 3, "length": L, "profile": "i_section",
         "overall_width": 0.15, "overall_depth": 0.3, "web_thickness": 0.0071, "flange_thickness": 0.0107,
         "material": "S355"}]}]}
    vol = (2 * 0.15 * 0.0107 + (0.3 - 2 * 0.0107) * 0.0071) * L
    dxf = {"units": "mm", "entities": [
        {"type": "polyline", "layer": "BEAM", "points": [[0, 0], [6000, 0], [6000, 300], [0, 300]], "closed": True},
        {"type": "dimension", "layer": "DIM", "start": [0, 0], "end": [6000, 0], "offset": -500},
        {"type": "text", "layer": "TEXT", "insert": [0, 600], "height": 150, "text": "B-1 I 300x150 S355"}]}
    memo = [f"Maximum moment {ref['M']:.2f} kN m", f"Maximum shear {ref['V']:.2f} kN",
            f"Midspan deflection {ref['delta_mm']:.2f} mm"]
    return {"id": "beam-simply-supported", "xlsx": xlsx, "cells": cells, "ifc": ifc, "ifc_volumes": {"B-1": vol},
            "dxf": dxf, "dxf_dims": ["6000"], "memo": memo}


def p_apu():
    items = [("Cement", "t", 0.35, 3200.0), ("Sand", "m3", 0.52, 420.0), ("Gravel", "m3", 0.71, 460.0),
             ("Water", "m3", 0.21, 45.0), ("Labour crew", "day", 0.125, 2400.0)]
    direct = sum(q * p for _, _, q, p in items)
    ind = direct * 0.12
    profit = (direct + ind) * 0.10
    total = round(direct + ind + profit, 2)
    rows = [["Item", "Unit", "Qty", "Price", "Amount"]] + [[a, b, q, p, f"=C{r}*D{r}"]
                                                          for r, (a, b, q, p) in enumerate(items, 2)]
    n = len(items) + 1
    rows += [["Direct", None, None, None, f"=SUM(E2:E{n})"], ["Indirect 12 %", None, None, None, f"=E{n + 1}*12%"],
             ["Profit 10 %", None, None, None, f"=(E{n + 1}+E{n + 2})*0.10"],
             ["Unit price per m3", None, None, None, f"=ROUND(E{n + 1}+E{n + 2}+E{n + 3},2)"]]
    return {"id": "apu-concrete-m3", "xlsx": {"APU": rows},
            "cells": {f"E{n + 1}": direct, f"E{n + 2}": ind, f"E{n + 4}": total},
            "memo": [f"Direct cost {direct:.2f}", f"Unit price {total:.2f} per m3"]}


def p_cable():
    I, L, V, R, X, pf = 100.0, 80.0, 400.0, 0.193, 0.08, 0.9  # A, m, V, ohm/km, ohm/km
    sin = math.sqrt(1 - pf ** 2)
    dv = math.sqrt(3) * I * L / 1000 * (R * pf + X * sin)
    pct = dv / V * 100
    xlsx = {"VD": [["I (A)", I], ["L (m)", L], ["V (V)", V], ["R (ohm/km)", R], ["X (ohm/km)", X], ["pf", pf],
                   ["dV (V)", "=SQRT(3)*B1*B2/1000*(B4*B6+B5*SQRT(1-B6^2))"], ["dV (%)", "=B7/B3*100"],
                   ["Limit (%)", 3], ["Check", '=IF(B8<=B9,"OK","NOT OK")']]}
    return {"id": "lv-cable-voltage-drop", "xlsx": xlsx, "cells": {"B7": dv, "B8": pct, "B10": "OK" if pct <= 3
                                                                   else "NOT OK"},
            "memo": [f"Voltage drop {dv:.2f} V ({pct:.2f} %)"]}


def p_slab():
    ifc = {"project": "Slab S-1", "units": "m", "storeys": [{"name": "L1", "elevation": 3, "elements": [
        {"kind": "slab", "name": "S-1", "x": 0, "y": 0, "length": 6, "width": 4, "height": 0.2, "material": "C30",
         "openings": [{"x": 1, "y": 1, "length": 1.0, "width": 1.0}]},
        {"kind": "slab", "name": "S-2", "x": 6, "y": 0, "height": 0.2, "profile": "polygon",
         "points": [[0, 0], [3, 0], [3, 4], [1.5, 5], [0, 4]], "material": "C30"}]}]}
    v1, v2 = (6 * 4 - 1) * 0.2, (12 + 1.5 * 1 / 2 * 2) * 0.2
    xlsx = {"Takeoff": [["Element", "Volume (m3)"], ["S-1", v1], ["S-2", v2], ["Total", "=SUM(B2:B3)"]]}
    dxf = {"units": "m", "entities": [
        {"type": "polyline", "layer": "SLAB", "points": [[0, 0], [6, 0], [6, 4], [0, 4]], "closed": True},
        {"type": "polyline", "layer": "OPENING", "points": [[1, 1], [2, 1], [2, 2], [1, 2]], "closed": True},
        {"type": "polyline", "layer": "SLAB", "points": [[6, 0], [9, 0], [9, 4], [7.5, 5], [6, 4]], "closed": True},
        {"type": "dimension", "layer": "DIM", "start": [0, 0], "end": [9, 0], "offset": -0.8, "text_height": 0.2}]}
    return {"id": "slab-takeoff-with-opening", "xlsx": xlsx, "cells": {"B4": v1 + v2}, "ifc": ifc,
            "ifc_volumes": {"S-1": v1, "S-2": v2}, "dxf": dxf, "dxf_dims": ["9"],
            "memo": [f"Concrete volume {v1 + v2:.2f} m3"]}


def p_pipe():
    Q, D, t, L = 0.012, 0.1, 0.004, 25.0  # m3/s, outside diameter m, wall m, length m
    di = D - 2 * t
    v = Q / (math.pi * di ** 2 / 4)
    ifc = {"project": "Pipe P-1", "units": "m", "storeys": [{"name": "L0", "elevation": 0, "elements": [
        {"kind": "pipe", "name": "P-1", "x": 0, "y": 0, "z": 2.5, "length": L, "radius": D / 2, "wall_thickness": t,
         "material": "Steel"}]}]}
    xlsx = {"Pipe": [["Q (m3/s)", Q], ["D outside (m)", D], ["t (m)", t], ["D inside (m)", "=B2-2*B3"],
                     ["v (m/s)", "=B1/(PI()*B4^2/4)"]]}
    return {"id": "pipe-velocity", "xlsx": xlsx, "cells": {"B4": di, "B5": v}, "ifc": ifc,
            "ifc_volumes": {"P-1": math.pi * ((D / 2) ** 2 - (D / 2 - t) ** 2) * L}, "memo": [f"Velocity {v:.3f} m/s"]}


def p_footing():
    P, q = 600.0, 200.0
    B_req = math.sqrt(P / q)
    B = math.ceil(B_req * 10) / 10
    ifc = {"project": "Footing F-1", "units": "m", "storeys": [{"name": "Foundation", "elevation": -1.5, "elements": [
        {"kind": "footing", "name": "F-1", "x": 0, "y": 0, "length": B, "width": B, "height": 0.5, "material": "C25"},
        {"kind": "column", "name": "C-1", "x": B / 2, "y": B / 2, "z": 0.5, "height": 1.0, "profile": "circle",
         "radius": 0.2}]}]}
    xlsx = {"Footing": [["P (kN)", P], ["q allow (kPa)", q], ["B required (m)", "=SQRT(B1/B2)"],
                        ["B chosen (m)", "=ROUNDUP(B3,1)"], ["q actual (kPa)", "=B1/B4^2"]]}
    return {"id": "pad-footing-sizing", "xlsx": xlsx, "cells": {"B3": B_req, "B4": B, "B5": P / B ** 2}, "ifc": ifc,
            "ifc_volumes": {"F-1": B * B * 0.5, "C-1": math.pi * 0.04 * 1.0}, "memo": [f"Footing {B:.1f} m square"]}


def p_lcc():
    cost, maint, years, rate = 250000.0, 12000.0, 20, 0.08  # rate stated as "8 %" in the problem
    pv = cost + maint * (1 - (1 + rate) ** -years) / rate
    xlsx = {"LCC": [["Initial cost", cost], ["Annual maintenance", maint], ["Years", years],
                    ["Discount rate", "=8%"], ["PV maintenance", "=B2*(1-(1+B4)^-B3)/B4"],
                    ["Life-cycle cost", "=B1+B5"]]}
    return {"id": "life-cycle-cost-8pct", "xlsx": xlsx, "cells": {"B4": 0.08, "B6": pv},
            "memo": [f"Life-cycle cost {pv:,.0f}"]}


def p_raster():
    """A scanned-style plan of a 6.00 m x 3.50 m room at 0.02 m/px, walls 0.20 m (10 px)."""
    upp, w, h = 0.02, 400, 260
    g = bytearray([255]) * (w * h)

    def rect(x0, y0, x1, y1):
        for y in range(y0, y1):
            g[y * w + x0:y * w + x1] = bytes(x1 - x0)
    x0, y0, X, Y, t = 50, 50, 300, 175, 10  # inner 300 x 175 px = 6.00 x 3.50 m
    rect(x0 - t, y0 - t, x0 + X + t, y0)
    rect(x0 - t, y0 + Y, x0 + X + t, y0 + Y + t)
    rect(x0 - t, y0, x0, y0 + Y)
    rect(x0 + X, y0, x0 + X + t, y0 + Y)
    png = raster.write_png_grey(w, h, g)
    return {"id": "raster-room-takeoff", "png": png, "upp": upp,
            "ref": {"outer_length_m": (X + 2 * t) * upp, "outer_width_m": (Y + 2 * t) * upp, "wall_m": t * upp}}


PROBLEMS = [p_beam, p_apu, p_cable, p_slab, p_pipe, p_footing, p_lcc]


# ---------------------------------------------------------------- solver (tool path) and grader

async def solve(spec, box):
    pid, files = spec["id"], []

    async def call(name, args):
        out, _ = await box.run(name, args)
        if out.startswith("error"):
            raise RuntimeError(f"{pid}: {name}: {out[:300]}")
        return json.loads(out)
    await call("write_xlsx", {"path": f"{pid}/calc.xlsx", "sheets": spec["xlsx"]})
    files.append(f"{pid}/calc.xlsx")
    blocks = [{"type": "heading", "level": 1, "text": pid}, {"type": "paragraph", "text": "Results"},
              {"type": "list", "items": spec["memo"]},
              {"type": "table", "rows": [["Cell", "Value"]] + [[k, f"{v:.6g}" if isinstance(v, float) else str(v)]
                                                               for k, v in spec["cells"].items()]}]
    await call("write_docx", {"path": f"{pid}/memo.docx", "spec": {"title": pid, "blocks": blocks}})
    files.append(f"{pid}/memo.docx")
    if "dxf" in spec:
        await call("write_dxf", {"path": f"{pid}/drawing.dxf", "spec": spec["dxf"]})
        files.append(f"{pid}/drawing.dxf")
    if "ifc" in spec:
        rep = await call("build_ifc", {"path": f"{pid}/model.ifc", "spec": spec["ifc"]})
        if rep["status"] != "PASS":
            raise RuntimeError(f"{pid}: own IFC check {rep['status']}")
        files.append(f"{pid}/model.ifc")
    pkg = await call("package_zip", {"path": f"{pid}/submission.zip", "files": files, "base": pid})
    return pkg


def _close(a, b):
    if isinstance(b, str):
        return str(a) == b
    return isinstance(a, (int, float)) and abs(a - b) <= REL * max(1.0, abs(b))


def grade(spec, fs, libs):
    pid, checks = spec["id"], []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), **({"detail": detail} if detail else {})})
    zdata = fs[f"/app/{pid}/submission.zip"]
    z = zipfile.ZipFile(io.BytesIO(zdata))
    check("zip CRC", z.testzip() is None)
    man = json.loads(z.read("MANIFEST.json"))
    check("manifest hashes", all(hashlib.sha256(z.read(f["path"])).hexdigest() == f["sha256"] for f in man["files"]))
    expected = {"calc.xlsx", "memo.docx"} | ({"drawing.dxf"} if "dxf" in spec else set()) | (
        {"model.ifc"} if "ifc" in spec else set())
    check("package complete", set(z.namelist()) == expected | {"MANIFEST.json"}, sorted(z.namelist()))
    if libs.get("openpyxl"):
        wb = libs["openpyxl"].load_workbook(io.BytesIO(z.read("calc.xlsx")), data_only=True)
        ws = wb[wb.sheetnames[0]]
        bad = {k: ws[k].value for k, v in spec["cells"].items() if not _close(ws[k].value, v)}
        check("openpyxl cached values = reference", not bad, bad)
    if libs.get("docx"):
        doc = libs["docx"].Document(io.BytesIO(z.read("memo.docx")))
        text = "\n".join(p.text for p in doc.paragraphs)
        missing = [m for m in spec["memo"] if m not in text]
        check("python-docx memo has the results", not missing, missing)
    if "dxf" in spec and libs.get("ezdxf"):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "d.dxf")
            with open(p, "wb") as f:
                f.write(z.read("drawing.dxf"))
            doc = libs["ezdxf"].readfile(p)
            audit = doc.audit()
            texts = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
            check("ezdxf opens and audits without errors", not audit.has_errors,
                  [str(x.message) for x in audit.errors][:5])
            check("ezdxf dimension texts", all(t in texts for t in spec["dxf_dims"]), texts)
    if "ifc" in spec and libs.get("ifcopenshell"):
        ios = libs["ifcopenshell"]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.ifc")
            with open(p, "wb") as f:
                f.write(z.read("model.ifc"))
            m = ios.open(p)
            log = ios.validate.json_logger()
            ios.validate.validate(m, log)
            check("IfcOpenShell schema validation", not log.statements, [str(s.get("message"))[:120]
                                                                         for s in log.statements[:3]])
            settings = ios.geom.settings()
            vols = {}
            for e in m.by_type("IfcElement"):
                if e.is_a("IfcOpeningElement"):
                    continue
                vols[e.Name] = _volume(ios.geom.create_shape(settings, e))
            bad = {k: round(vols.get(k, -1), 6) for k, v in spec["ifc_volumes"].items()
                   if abs(vols.get(k, -1) - v) > 0.01 * v}  # 1 %: curved faces are tessellated
            check("IfcOpenShell volumes = reference (1 %)", not bad, bad)
    return {"id": pid, "passed": all(c["ok"] for c in checks), "checks": checks}


def _volume(shape):
    v, f = shape.geometry.verts, shape.geometry.faces
    t = 0.0
    for i in range(0, len(f), 3):
        a, b, c = (v[3 * f[i + k]:3 * f[i + k] + 3] for k in range(3))
        t += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return abs(t) / 6


async def raster_problem(box, fs):
    spec = p_raster()
    fs["/app/plan.png"] = spec["png"]
    out, _ = await box.run("inspect_file", {"path": "plan.png", "units_per_pixel": spec["upp"]})
    lines = json.loads(out)["analysis"]["lines"]
    h = sorted((l for l in lines if l["orientation"] == "horizontal"), key=lambda l: -l["length"])
    v = sorted((l for l in lines if l["orientation"] == "vertical"), key=lambda l: -l["length"])
    ref = spec["ref"]
    checks = [{"check": "outer length from the scan", "ok": bool(h) and abs(h[0]["length"] - ref["outer_length_m"]) < 0.021,
               "detail": h[0]["length"] if h else None},
              {"check": "wall thickness from the scan", "ok": bool(h) and abs(h[0]["thickness"] - ref["wall_m"]) < 0.021,
               "detail": h[0]["thickness"] if h else None},
              {"check": "outer width from the scan", "ok": bool(v) and abs(v[0]["length"] - ref["outer_width_m"]) < 0.021,
               "detail": v[0]["length"] if v else None}]
    return {"id": spec["id"], "passed": all(c["ok"] for c in checks), "checks": checks}


async def negative_controls(libs):
    """The grader must fail deliberately wrong deliverables: a value off by 1 %, an IFC volume off by 5 % and a
    package whose memo was swapped for another file."""
    session = FakeSession()
    box = ToolBox(session, Evidence(), writable=True)
    out = {}
    spec = p_beam()
    await solve(spec, box)
    spec["cells"]["B5"] *= 1.01
    spec["ifc_volumes"]["B-1"] *= 1.05
    r = grade(spec, session.fs, libs)
    out["value_off_1pct_detected"] = not next(c["ok"] for c in r["checks"] if c["check"].startswith("openpyxl"))
    out["ifc_volume_off_5pct_detected"] = not next(c["ok"] for c in r["checks"] if "volumes" in c["check"])
    spec = p_apu()
    await solve(spec, box)
    path = f"/app/{spec['id']}/submission.zip"
    z = zipfile.ZipFile(io.BytesIO(session.fs[path]))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as o:
        for n in z.namelist():
            o.writestr(n, z.read("calc.xlsx") if n == "memo.docx" else z.read(n))
    session.fs[path] = buf.getvalue()
    try:
        out["swapped_member_detected"] = not grade(spec, session.fs, libs)["passed"]
    except Exception:  # pylint: disable=broad-exception-caught  # an unreadable memo is a detection too
        out["swapped_member_detected"] = True
    out["all_detected"] = all(out.values())
    return out


def load_libs():
    libs = {}
    for name in ("openpyxl", "docx", "ezdxf"):
        try:
            libs[name] = __import__(name)
        except ImportError:
            libs[name] = None
    try:
        import ifcopenshell  # pylint: disable=import-outside-toplevel
        import ifcopenshell.geom  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
        import ifcopenshell.validate  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
        libs["ifcopenshell"] = ifcopenshell
    except ImportError:
        libs["ifcopenshell"] = None
    return libs


async def main_async(a):
    libs = load_libs()
    session = FakeSession()
    box = ToolBox(session, Evidence(), writable=True)
    results = []
    for make in PROBLEMS:
        spec = make()
        try:
            await solve(spec, box)
            results.append(grade(spec, session.fs, libs))
        except Exception as exc:  # pylint: disable=broad-exception-caught  # a failed problem is a result
            results.append({"id": spec["id"], "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    results.append(await raster_problem(box, session.fs))
    controls = await negative_controls(libs)
    report = {"validators": {k: (getattr(v, "__version__", None) or getattr(v, "version", "present")) if v else
                             "MISSING" for k, v in libs.items()},
              "problems": len(results), "passed": sum(r["passed"] for r in results),
              "checks": sum(len(r.get("checks", [])) for r in results),
              "checks_passed": sum(c["ok"] for r in results for c in r.get("checks", [])),
              "negative_controls": controls, "results": results}
    if a.keep:
        for path, data in session.fs.items():
            if path.endswith("submission.zip"):
                dest = os.path.join(a.keep, os.path.basename(os.path.dirname(path)) + ".zip")
                os.makedirs(a.keep, exist_ok=True)
                with open(dest, "wb") as f:
                    f.write(data)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)
    print(json.dumps({k: report[k] for k in ("validators", "problems", "passed", "checks", "checks_passed",
                                                       "negative_controls")}))
    for r in results:
        print(r["id"], "PASS" if r["passed"] else "FAIL", r.get("error", "") or [c["check"] for c in r["checks"]
                                                                              if not c["ok"]])
    return 0 if report["passed"] == report["problems"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--keep")
    return asyncio.run(main_async(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
