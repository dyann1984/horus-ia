"""ANUBIS external check: files written by anubis are opened with independent readers.

openpyxl (data_only=True, i.e. the cached values a grader's pandas/openpyxl would see) for the xlsx, and
IfcOpenShell (when importable) for the IFC: schema, entity counts, spatial containment and geometry of every
element. Writes a JSON report. Usage: python bench/anubis/external_check.py --out <report.json> [--keep <dir>]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anubis import ifc, ooxml, package  # noqa: E402

SPEC = {"project": "ANUBIS sample", "units": "mm", "storeys": [
    {"name": "N+0.00", "elevation": 0, "elements": [
        {"kind": "wall", "name": "W1", "x": 0, "y": 0, "length": 6000, "width": 200, "height": 3000},
        {"kind": "wall", "name": "W2", "x": 0, "y": 0, "length": 4000, "width": 200, "height": 3000,
         "rotation_deg": 90},
        {"kind": "column", "name": "C1", "x": 5700, "y": 3700, "length": 300, "width": 300, "height": 3000},
        {"kind": "beam", "name": "B1", "x": 0, "y": 3850, "z": 3000, "length": 6000, "width": 250, "height": 500},
        {"kind": "footing", "name": "F1", "x": 5400, "y": 3400, "z": -600, "length": 900, "width": 900,
         "height": 600}]},
    {"name": "N+3.00", "elevation": 3000, "elements": [
        {"kind": "slab", "name": "S1", "x": 0, "y": 0, "length": 6000, "width": 4000, "height": 150}]}]}
SHEETS = {"APU": [["Insumo", "Unidad", "Cantidad", "Precio", "Importe"],
                  ["Cemento", "t", 0.35, 3200, "=C2*D2"], ["Arena", "m3", 0.5, 420, "=C3*D3"],
                  ["Grava", "m3", 0.7, 460, "=C4*D4"], ["Agua", "m3", 0.2, 45, "=C5*D5"],
                  ["Directo", None, None, None, "=SUM(E2:E5)"], ["Indirectos 12%", None, None, None, "=E6*12%"],
                  ["Total", None, None, None, "=ROUND(E6+E7,2)"]]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--keep", help="directory to keep the generated files in")
    a = ap.parse_args(argv)
    report = {}
    xlsx, xrep = ooxml.write_xlsx(SHEETS)
    ifc_bytes, irep = ifc.build_ifc(SPEC)
    zbytes, zrep = package.build_zip({"calculos/apu.xlsx": xlsx, "modelo/estructura.ifc": ifc_bytes,
                                      "LEEME.txt": "Entregables de muestra ANUBIS."})
    report["anubis"] = {"xlsx": {k: xrep[k] for k in ("formulas", "cached", "uncached")},
                        "ifc": {k: irep[k] for k in ("status", "elements", "storeys", "findings")},
                        "zip": {"gate6": zrep["gate6"]["status"], "members": zrep["gate6"]["members"]}}
    try:
        import openpyxl  # pylint: disable=import-outside-toplevel
        wb = openpyxl.load_workbook(io.BytesIO(xlsx), data_only=True)
        ws = wb["APU"]
        values = {f"E{r}": ws[f"E{r}"].value for r in range(2, 9)}
        expected = {"E2": 1120, "E3": 210, "E4": 322, "E5": 9, "E6": 1661, "E7": 199.32, "E8": 1860.32}
        report["openpyxl"] = {"version": openpyxl.__version__, "cached_values": values,
                              "all_match": all(abs((values[k] or 0) - v) < 1e-9 for k, v in expected.items())}
    except ImportError:
        report["openpyxl"] = {"skipped": "openpyxl not installed"}
    try:
        import ifcopenshell  # pylint: disable=import-outside-toplevel
        import ifcopenshell.util.element as eu  # pylint: disable=import-outside-toplevel
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.ifc")
            with open(p, "wb") as f:
                f.write(ifc_bytes)
            m = ifcopenshell.open(p)
            elements = m.by_type("IfcElement")
            geo = {}
            try:
                import ifcopenshell.geom  # pylint: disable=import-outside-toplevel
                s = ifcopenshell.geom.settings()
                for e in elements:
                    shape = ifcopenshell.geom.create_shape(s, e)
                    vs = shape.geometry.verts
                    xs, ys, zs = vs[0::3], vs[1::3], vs[2::3]
                    geo[e.Name] = [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)]
            except Exception as exc:  # pylint: disable=broad-exception-caught
                geo = {"error": f"{type(exc).__name__}: {exc}"}
            report["ifcopenshell"] = {
                "version": ifcopenshell.version, "schema": m.schema, "projects": len(m.by_type("IfcProject")),
                "elements": sorted(f"{e.is_a()}:{e.Name}" for e in elements),
                "contained": {e.Name: (eu.get_container(e).Name if eu.get_container(e) else None) for e in elements},
                "bbox_m": geo}
            try:
                import ifcopenshell.validate as iv  # pylint: disable=import-outside-toplevel
                log = iv.json_logger()
                iv.validate(m, log)
                report["ifcopenshell"]["schema_validation_issues"] = [str(x.get("message"))[:200]
                                                                      for x in log.statements][:20]
            except Exception as exc:  # pylint: disable=broad-exception-caught
                report["ifcopenshell"]["schema_validation_issues"] = f"not run: {type(exc).__name__}: {exc}"
    except ImportError:
        report["ifcopenshell"] = {"skipped": "ifcopenshell not installed"}
    zipfile.ZipFile(io.BytesIO(zbytes)).testzip()
    if a.keep:
        os.makedirs(a.keep, exist_ok=True)
        for name, data in (("apu.xlsx", xlsx), ("estructura.ifc", ifc_bytes), ("entrega.zip", zbytes)):
            with open(os.path.join(a.keep, name), "wb") as f:
                f.write(data)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(json.dumps(report, indent=1, ensure_ascii=False)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
