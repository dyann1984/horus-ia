"""Hostile inputs written by ANUBIS, then read back by INDEPENDENT readers: the outside reader must see the
hostile text as plain data (no injected entity, instance, paragraph or formula). Usage:
  python bench/anubis/adversarial_external.py --out <report.json>
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from anubis import docxw, dxfw, ifc, ooxml, package  # noqa: E402

HOSTILE = "W');#1=IFCPROJECT('x',$,$,$,$,$,$,$,$);/* </w:t><w:p>\n  0\nLINE\n =cmd|' /C calc'!A0 Ñ 中 \\"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = []

    def rec(name, ok, detail=None):
        res.append({"case": name, "ok": bool(ok), "detail": detail})

    import openpyxl  # pylint: disable=import-outside-toplevel
    import docx  # pylint: disable=import-outside-toplevel
    import ezdxf  # pylint: disable=import-outside-toplevel
    import ifcopenshell  # pylint: disable=import-outside-toplevel
    import ifcopenshell.validate  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import

    # IFC: the hostile name is one string, one project, schema-valid
    data, _ = ifc.build_ifc({"project": HOSTILE, "storeys": [{"name": HOSTILE, "elements": [
        {"kind": "wall", "name": HOSTILE, "length": 1, "width": 0.2, "height": 3}]}]})
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "h.ifc")
        with open(p, "wb") as f:
            f.write(data)
        m = ifcopenshell.open(p)
        log = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(m, log)
        wall = m.by_type("IfcWall")[0]
        rec("IfcOpenShell: one project, name intact, schema valid",
            len(m.by_type("IfcProject")) == 1 and wall.Name == HOSTILE and not log.statements,
            {"projects": len(m.by_type("IfcProject")), "issues": len(log.statements), "name_equal": wall.Name == HOSTILE})

    # DOCX: one paragraph, text intact
    data, _ = docxw.write_docx({"blocks": [{"type": "paragraph", "text": HOSTILE.replace("\n", " ")}]})
    d = docx.Document(io.BytesIO(data))
    rec("python-docx: one paragraph, text intact", len(d.paragraphs) == 1 and d.paragraphs[0].text ==
        HOSTILE.replace("\n", " "), len(d.paragraphs))

    # DXF: one TEXT entity, no LINE injected
    data, _ = dxfw.write_dxf({"entities": [{"type": "text", "insert": [0, 0], "height": 1, "text": HOSTILE}]})
    with tempfile.TemporaryDirectory() as dd:
        p = os.path.join(dd, "h.dxf")
        with open(p, "wb") as f:
            f.write(data)
        doc = ezdxf.readfile(p)
        kinds = [e.dxftype() for e in doc.modelspace()]
        rec("ezdxf: only the TEXT entity, audit clean", kinds == ["TEXT"] and not doc.audit().has_errors, kinds)

    # XLSX: DDE formula refused; apostrophe text stays text
    try:
        ooxml.write_xlsx({"S": [["=cmd|' /C calc'!A0"]]})
        rec("DDE formula refused by the writer", False)
    except ooxml.OoxmlError:
        rec("DDE formula refused by the writer", True)
    data, _ = ooxml.write_xlsx({"S": [["'=cmd|' /C calc'!A0"]]})
    c = openpyxl.load_workbook(io.BytesIO(data))["S"]["A1"]
    rec("openpyxl: apostrophe text is a string cell, not a formula", c.data_type == "s" and c.value.startswith("="),
        {"type": c.data_type})

    # ZIP: package member names stay inside, independent zipfile view
    import zipfile  # pylint: disable=import-outside-toplevel
    data, _ = package.build_zip({"a/b.txt": "x", "c.txt": "y"})
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    rec("zipfile: no absolute or parent paths", all(not n.startswith("/") and ".." not in n for n in names), names)

    report = {"cases": len(res), "passed": sum(r["ok"] for r in res), "results": res,
              "readers": {"openpyxl": openpyxl.__version__, "python-docx": getattr(docx, "__version__", "?"),
                          "ezdxf": ezdxf.__version__, "ifcopenshell": ifcopenshell.version}}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(json.dumps(report, ensure_ascii=False)[:1500])
    return 0 if report["passed"] == report["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
