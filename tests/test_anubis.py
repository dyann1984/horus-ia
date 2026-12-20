"""ANUBIS capabilities: formulas, Office files, PDF, drawings, IFC, packages, advanced MCP and the tools.

Synthetic files only (built in the tests); no benchmark task content.
"""
import asyncio
import base64
import io
import json
import os
import unittest
import zipfile
import zlib

import taskbridge
from anubis import drawings, formula as fx, ifc, mcpx, ooxml, package, pdf
from fakes import FakeSession
from horus_evidence import Evidence
from horus_tools import ToolBox
from ptah import deliverables


def _lookup(cells):
    return lambda sheet, ref: cells.get(ref)


class TestFormula(unittest.TestCase):
    def test_arithmetic_precedence_and_percent(self):
        self.assertEqual(fx.evaluate("=1+2*3^2", _lookup({})), 19.0)
        self.assertEqual(fx.evaluate("=-2^2", _lookup({})), 4.0)  # Excel: unary minus binds first
        self.assertAlmostEqual(fx.evaluate("=200*8%", _lookup({})), 16.0)

    def test_refs_ranges_functions(self):
        cells = {"A1": 2.0, "A2": 3.0, "A3": "text", "B1": 4.0, "B2": 5.0}
        self.assertEqual(fx.evaluate("=SUM(A1:A3)", _lookup(cells)), 5.0)
        self.assertEqual(fx.evaluate("=SUMPRODUCT(A1:A2,B1:B2)", _lookup(cells)), 23.0)
        self.assertEqual(fx.evaluate("=ROUND(2.345,2)", _lookup(cells)), 2.35)
        self.assertEqual(fx.evaluate('=IF(A1>1,"big","small")', _lookup(cells)), "big")
        self.assertEqual(fx.evaluate("=A1&\"-\"&B1", _lookup(cells)), "2-4")

    def test_errors_are_values(self):
        self.assertEqual(fx.evaluate("=1/0", _lookup({})), fx.DIV0)
        self.assertEqual(fx.evaluate("=IF(TRUE,1,1/0)", _lookup({})), 1.0)  # branch not taken
        with self.assertRaises(fx.FormulaError):
            fx.evaluate("=VLOOKUP(1,A1:B2,2)", _lookup({}))
        with self.assertRaises(fx.FormulaError):
            fx.evaluate("=__import__('os')", _lookup({}))


class TestXlsx(unittest.TestCase):
    def test_write_caches_every_supported_formula_and_reads_back(self):
        data, rep = ooxml.write_xlsx({"APU": [["item", "qty", "price", "total"], ["cement", 7.5, 180, "=B2*C2"],
                                              ["sand", 0.5, 300, "=B3*C3"], ["sum", None, None, "=SUM(D2:D3)"]],
                                      "Notes": [["=APU!D4*1.16"]]})
        self.assertEqual((rep["formulas"], rep["cached"], rep["uncached"]), (4, 4, []))
        self.assertEqual(deliverables.binary_integrity("a.xlsx", len(data), data)["status"], "PASS")
        book = ooxml.read_xlsx(data)
        apu = book["sheets"][0]
        self.assertEqual(apu["formulas"], 3)
        row4 = next(r for r in apu["rows"] if r["row"] == 4)["cells"]
        self.assertEqual(row4["D4"], {"v": 1500, "f": "=SUM(D2:D3)"})
        audit = book["formula_audit"]
        self.assertEqual((audit["checked"], audit["mismatch"], audit["uncached"]), (4, [], []))

    def test_audit_finds_stale_cached_value(self):
        data, _ = ooxml.write_xlsx({"S": [[2, 3, "=A1*B1"]]})
        z = zipfile.ZipFile(io.BytesIO(data))
        parts = {n: z.read(n) for n in z.namelist()}
        parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(b"<v>6</v>", b"<v>7</v>")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as out:
            for n, b in parts.items():
                out.writestr(n, b)
        audit = ooxml.read_xlsx(buf.getvalue())["formula_audit"]
        self.assertEqual(audit["mismatch"][0]["cell"], "S!C1")
        self.assertEqual(audit["mismatch"][0]["recomputed"], 6.0)

    def test_unsupported_formula_is_reported_not_faked(self):
        _, rep = ooxml.write_xlsx({"S": [[1, "=VLOOKUP(A1,A1:A1,1)"]]})
        self.assertEqual(rep["uncached"], ["S!B1"])
        self.assertTrue(rep["unsupported"])

    def test_bad_input(self):
        for bad in ({}, {"a/b": [[1]]}, {"S": "x"}, {"S": [[{"x": 1}]]}):
            with self.assertRaises(ooxml.OoxmlError):
                ooxml.write_xlsx(bad)


def make_docx(body_xml: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"/>')
        z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
                   f'wordprocessingml/2006/main"><w:body>{body_xml}</w:body></w:document>')
    return buf.getvalue()


class TestDocx(unittest.TestCase):
    def test_headings_paragraphs_tables(self):
        data = make_docx('<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Scope</w:t></w:r></w:p>'
                         '<w:p><w:r><w:t>Beam span 6 m.</w:t></w:r></w:p>'
                         '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Load</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>12 kN'
                         '</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
        out = ooxml.read_docx(data)
        self.assertEqual(out["headings"], [{"level": 1, "text": "Scope"}])
        self.assertEqual(out["tables"], [[["Load", "12 kN"]]])
        self.assertIn("Beam span 6 m.", out["text"])

    def test_doctype_refused(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x/>')
        with self.assertRaises(ooxml.OoxmlError):
            ooxml.read_docx(buf.getvalue())


def make_pdf(content: bytes, flate=False) -> bytes:
    body = zlib.compress(content) if flate else content
    filt = b"/Filter /FlateDecode " if flate else b""
    return (b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n2 0 obj << " + filt + b"/Length " + str(len(body)).encode()
            + b" >>\nstream\n" + body + b"\nendstream\nendobj\ntrailer << >>\n%%EOF\n")


class TestPdf(unittest.TestCase):
    def test_fallback_reads_tj_and_tj_arrays(self):
        for flate in (False, True):
            data = make_pdf(b"BT /F1 12 Tf (Design load: 12 kN) Tj T* [(Span ) -250 (6 m)] TJ ET", flate)
            out = pdf._fallback(data, 10_000)  # pylint: disable=protected-access
            self.assertIn("Design load: 12 kN", out["text"])
            self.assertIn("Span 6 m", out["text"])
            self.assertEqual(out["confidence"], "high")

    def test_not_pdf(self):
        with self.assertRaises(ValueError):
            pdf.read_pdf(b"hello")


DXF = """0
SECTION
2
HEADER
9
$INSUNITS
70
4
0
ENDSEC
0
SECTION
2
TABLES
0
TABLE
2
LAYER
0
LAYER
2
WALLS
62
1
6
CONTINUOUS
0
ENDTAB
0
ENDSEC
0
SECTION
2
ENTITIES
0
LINE
8
WALLS
10
0
20
0
11
3000
21
4000
0
LWPOLYLINE
8
SLAB
90
4
70
1
10
0
20
0
10
1000
20
0
10
1000
20
1000
10
0
20
1000
0
MTEXT
8
NOTES
10
5
20
5
1
{\\fArial|b1;BEAM B-1}\\P300x500
0
DIMENSION
8
DIMS
1
4900
42
5000
0
ENDSEC
0
EOF
"""


class TestDrawings(unittest.TestCase):
    def test_dxf(self):
        out = drawings.read_dxf(DXF.encode())
        self.assertEqual(out["units"], "mm")
        self.assertEqual(out["layers"], {"WALLS": {"color": 1, "linetype": "CONTINUOUS"}})
        self.assertEqual(out["entities"], {"LINE": 1, "LWPOLYLINE": 1, "MTEXT": 1, "DIMENSION": 1})
        self.assertEqual(out["length_per_layer"], {"WALLS": 5000.0, "SLAB": 4000.0})
        self.assertEqual(out["texts"][0]["text"], "BEAM B-1\n300x500")
        self.assertEqual(out["dimensions"][0]["measured"], 5000.0)
        self.assertTrue(out["dimensions"][0]["overridden"])
        self.assertTrue(out["flags"])  # a dimension text that disagrees with the geometry is flagged

    def test_svg(self):
        svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50" viewBox="0 0 100 50"><title>Plan</title>'
               b'<rect x="0" y="0" width="10" height="5"/><text x="1" y="2">Room 1</text></svg>')
        out = drawings.read_svg(svg)
        self.assertEqual(out["texts"], [{"text": "Room 1", "x": "1", "y": "2"}])
        self.assertEqual(out["elements"]["rect"], 1)
        with self.assertRaises(ValueError):
            drawings.read_svg(b'<!DOCTYPE svg [<!ENTITY x "y">]><svg/>')

    def test_png_header(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (640).to_bytes(4, "big") + (480).to_bytes(4, "big") + b"\x08\x02"
        out = drawings.image_info(png + b"\x00" * 20)
        self.assertEqual((out["width"], out["height"], out["color"]), (640, 480, "rgb"))


SPEC = {"project": "Bodega", "units": "m", "storeys": [{"name": "N+0.00", "elevation": 0, "elements": [
    {"kind": "wall", "name": "W1", "x": 0, "y": 0, "length": 6, "width": 0.2, "height": 3},
    {"kind": "column", "name": "C1", "x": 0, "y": 0, "length": 0.3, "width": 0.3, "height": 3},
    {"kind": "beam", "name": "B1", "x": 0, "y": 0, "z": 3, "length": 6, "width": 0.25, "height": 0.5}]},
    {"name": "N+3.00", "elevation": 3, "elements": [
        {"kind": "slab", "name": "S1", "x": 0, "y": 0, "length": 6, "width": 4, "height": 0.15}]}]}


class TestIfc(unittest.TestCase):
    def test_build_is_valid_and_deterministic(self):
        data, rep = ifc.build_ifc(SPEC)
        self.assertEqual(rep["status"], "PASS", rep["findings"])
        self.assertEqual(rep["elements"], {"IFCWALL": 1, "IFCCOLUMN": 1, "IFCBEAM": 1, "IFCSLAB": 1})
        self.assertEqual(rep["storeys"], 2)
        self.assertEqual(ifc.build_ifc(SPEC)[0], data)
        self.assertEqual(deliverables.binary_integrity("m.ifc", len(data), data)["status"], "PASS")

    def test_guid_alphabet(self):
        g = ifc.guid("x")
        self.assertEqual(len(g), 22)
        self.assertIn(g[0], "0123")

    def test_validator_catches_defects(self):
        data, _ = ifc.build_ifc(SPEC)
        text = data.decode()
        cut = text.replace("END-ISO-10303-21;", "")
        self.assertEqual(ifc.validate_ifc(cut.encode())["status"], "FAIL")
        dangling = text.replace("IFCPERSONANDORGANIZATION(#1,", "IFCPERSONANDORGANIZATION(#99999,", 1)
        self.assertNotEqual(dangling, text)
        self.assertIn("missing", " ".join(ifc.validate_ifc(dangling.encode())["findings"]))
        loose = "\n".join(l for l in text.splitlines() if "IFCRELCONTAINEDINSPATIALSTRUCTURE" not in l)
        rep = ifc.validate_ifc(loose.encode())
        self.assertEqual(rep["status"], "UNKNOWN")
        self.assertIn("not contained", " ".join(rep["findings"]))

    def test_bad_spec(self):
        with self.assertRaises(ValueError):
            ifc.build_ifc({"storeys": [{"elements": [{"kind": "wall", "length": 0, "width": 1, "height": 1}]}]})
        with self.assertRaises(ValueError):
            ifc.build_ifc({"storeys": [{"elements": [{"kind": "window", "length": 1, "width": 1, "height": 1}]}]})


class TestPackage(unittest.TestCase):
    def test_zip_with_manifest(self):
        xlsx, _ = ooxml.write_xlsx({"S": [[1, "=A1*2"]]})
        data, rep = package.build_zip({"calc/apu.xlsx": xlsx, "README.md": "Entrega"})
        self.assertEqual(rep["gate6"]["status"], "PASS", rep["gate6"])
        self.assertEqual(package.build_zip({"calc/apu.xlsx": xlsx, "README.md": "Entrega"})[0], data)
        z = zipfile.ZipFile(io.BytesIO(data))
        self.assertEqual(sorted(z.namelist()), ["MANIFEST.json", "README.md", "calc/apu.xlsx"])

    def test_tampered_member_fails(self):
        data, _ = package.build_zip({"a.txt": "one"})
        z = zipfile.ZipFile(io.BytesIO(data))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as out:
            out.writestr("MANIFEST.json", z.read("MANIFEST.json"))
            out.writestr("a.txt", "two")
        self.assertEqual(package.check_zip(buf.getvalue())["status"], "FAIL")

    def test_unsafe_paths(self):
        for bad in ("../x", "/etc/x", "C:/x", "a\\b", "a/../../b"):
            with self.assertRaises(ValueError):
                package.build_zip({bad: "x"})
        with self.assertRaises(ValueError):
            package.build_zip({"A.txt": "x", "a.txt": "y"})


class TestMcpx(unittest.TestCase):
    SCHEMA = {"type": "object", "required": ["sheet", "cells"], "additionalProperties": False, "properties": {
        "sheet": {"type": "string", "minLength": 1},
        "cells": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/cell"}}},
        "$defs": {"cell": {"type": "object", "required": ["ref"], "properties": {
            "ref": {"type": "string", "pattern": "^[A-Z]+[0-9]+$"}, "value": {"anyOf": [{"type": "number"},
                                                                                       {"type": "string"}]}}}}}

    def test_nested_validation(self):
        self.assertEqual(mcpx.validate(self.SCHEMA, {"sheet": "S", "cells": [{"ref": "A1", "value": 2}]}), [])
        probs = mcpx.validate(self.SCHEMA, {"sheet": "", "cells": [{"ref": "a1", "value": [1]}], "x": 1})
        text = " ".join(probs)
        for part in ("at least 1 characters", "pattern", "none of the allowed", "unknown key"):
            self.assertIn(part, text)

    def test_save_blobs(self):
        session = FakeSession()
        res = {"content": [{"type": "text", "text": "ok"},
                           {"type": "image", "mimeType": "image/png", "data": base64.b64encode(b"PNGDATA").decode()}]}
        out = asyncio.run(mcpx.save_blobs(session, res, [0]))
        self.assertEqual(session.fs["/tmp/horus_mcp/blob_001.png"], b"PNGDATA")
        self.assertIn("saved to /tmp/horus_mcp/blob_001.png", out["content"][1]["text"])

    def test_retry_only_read_only_on_transient(self):
        class Client:
            headers = {}

            def __init__(self, fails):
                self.fails, self.calls = fails, 0

            async def call_tool(self, name, args):
                self.calls += 1
                if self.calls <= self.fails:
                    raise taskbridge.TaskError("tools/call: HTTP 503: busy")
                return {"content": []}

        c = Client(1)
        asyncio.run(mcpx.call_with_retry(c, "get_x", {}, read_only=True, timeout=5))
        self.assertEqual(c.calls, 2)
        c = Client(1)
        with self.assertRaises(taskbridge.TaskError):
            asyncio.run(mcpx.call_with_retry(c, "set_x", {}, read_only=False, timeout=5))
        self.assertEqual(c.calls, 1)


class TestToolBox(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._old = os.environ.get("HORUS_ANUBIS")
        os.environ["HORUS_ANUBIS"] = "1"
        self.session = FakeSession(files={"/app/plan.dxf": DXF.encode(), "/app/notes.txt": b"hi"})
        self.rw = ToolBox(self.session, Evidence(), writable=True)
        self.ro = ToolBox(self.session, Evidence(), writable=False)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("HORUS_ANUBIS", None)
        else:
            os.environ["HORUS_ANUBIS"] = self._old

    async def test_specs_follow_the_flag_and_role(self):
        names = {s["function"]["name"] for s in self.rw.specs()}
        self.assertTrue({"inspect_file", "check_deliverable", "write_xlsx", "build_ifc", "package_zip"} <= names)
        ro = {s["function"]["name"] for s in self.ro.specs()}
        self.assertNotIn("write_xlsx", ro)
        os.environ["HORUS_ANUBIS"] = "0"
        self.assertNotIn("inspect_file", {s["function"]["name"] for s in self.rw.specs()})

    async def test_round_trip_through_the_container(self):
        out, _ = await self.rw.run("inspect_file", {"path": "plan.dxf"})
        self.assertEqual(json.loads(out)["units"], "mm")
        out, _ = await self.rw.run("write_xlsx", {"path": "out/apu.xlsx", "sheets": {"S": [[2, "=A1*3"]]}})
        self.assertEqual(json.loads(out)["cached"], 1)
        out, _ = await self.rw.run("build_ifc", {"path": "out/model.ifc", "spec": SPEC})
        self.assertEqual(json.loads(out)["status"], "PASS")
        out, _ = await self.rw.run("package_zip", {"path": "out/entrega.zip", "files": ["out/apu.xlsx",
                                                                                       "out/model.ifc"]})
        rep = json.loads(out)
        self.assertEqual(rep["gate6"]["status"], "PASS", rep)
        self.assertEqual([f["path"] for f in rep["files"]], ["out/apu.xlsx", "out/model.ifc"])
        out, _ = await self.rw.run("check_deliverable", {"path": "out/entrega.zip"})
        self.assertEqual(json.loads(out)["package"]["status"], "PASS")
        out, _ = await self.ro.run("write_xlsx", {"path": "x.xlsx", "sheets": {"S": [[1]]}})
        self.assertTrue(out.startswith("error: this stage is read-only"))

    async def test_image_shown_only_with_vision(self):
        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (4).to_bytes(4, "big") * 2 + b"\x08\x02" + b"\x00" * 20
        self.session.fs["/app/p.png"] = png
        out, _ = await self.rw.run("inspect_file", {"path": "p.png", "show_image": True})
        self.assertIn("no: the model in use does not take images", out)
        os.environ["HORUS_VISION"] = "1"
        try:
            out, _ = await self.rw.run("inspect_file", {"path": "p.png", "show_image": True})
        finally:
            os.environ.pop("HORUS_VISION", None)
        self.assertIn("yes", json.loads(out)["shown"])
        self.assertEqual(len(self.rw.pending_images), 1)


if __name__ == "__main__":
    unittest.main()
