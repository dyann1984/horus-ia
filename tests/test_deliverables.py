"""GATE 6 for binary deliverables (docx, xlsx, zip, ifc, pdf) and OSIRIS discovery of script-written files."""
import io
import json
import unittest
import zipfile
from unittest import mock

import harness
from fakes import FakeSession, ScriptedModel, step
from ptah.deliverables import binary_integrity

CT = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
WNS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
SNS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def pack(parts: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return buf.getvalue()


def docx(body: str) -> bytes:
    return pack({"[Content_Types].xml": CT,
                 "word/document.xml": f'<w:document {WNS}><w:body>{body}</w:body></w:document>'})


def xlsx(cells: str, shared=None) -> bytes:
    parts = {"[Content_Types].xml": CT, "xl/workbook.xml": f"<workbook {SNS}/>",
             "xl/worksheets/sheet1.xml": f"<worksheet {SNS}><sheetData><row r=\"1\">{cells}</row></sheetData></worksheet>"}
    if shared is not None:
        parts["xl/sharedStrings.xml"] = f"<sst {SNS}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>"
    return pack(parts)


IFC_OK = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition'),'2;1');
FILE_NAME('a.ifc','2026-12-18',(''),(''),'','','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('0000000000000000000abc',$,'P',$,$,$,$,(#2),#3);
#2=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#4,$);
#3=IFCUNITASSIGNMENT((#7));
#7=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);
#4=IFCAXIS2PLACEMENT3D(#5,$,$);
#5=IFCCARTESIANPOINT((0.,0.,0.));
#6=IFCWALL('10000000000000000000wx',$,'name with #99 inside a string',$,$,$,$,$,$);
ENDSEC;
END-ISO-10303-21;
"""


def g6(path, data):
    return binary_integrity(path, len(data), data)


class Docx(unittest.TestCase):
    def test_valid(self):
        r = g6("m.docx", docx("<w:p><w:r><w:t>Settlement is 24 mm.</w:t></w:r></w:p>"))
        self.assertEqual(r["status"], "PASS", r)

    def test_empty_text_and_placeholder(self):
        self.assertEqual(g6("m.docx", docx("<w:p/>"))["status"], "FAIL")
        r = g6("m.docx", docx("<w:p><w:r><w:t>Capacity [insert value] kPa</w:t></w:r></w:p>"))
        self.assertEqual(r["status"], "UNKNOWN")

    def test_entity_expansion_rejected(self):
        bomb = ('<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'
                f'<w:document {WNS}><w:body><w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>')
        r = g6("m.docx", pack({"[Content_Types].xml": CT, "word/document.xml": bomb}))
        self.assertEqual(r["status"], "FAIL")
        self.assertIn("DTD", " ".join(r["findings"]))

    def test_corrupt(self):
        self.assertEqual(g6("m.docx", b"PK\x03\x04garbage")["status"], "FAIL")
        bad = pack({"[Content_Types].xml": CT, "word/document.xml": "<w:document"})
        self.assertEqual(g6("m.docx", bad)["status"], "FAIL")
        self.assertEqual(g6("m.docx", pack({"word/document.xml": "<a/>"}))["status"], "FAIL")


class Xlsx(unittest.TestCase):
    def test_values(self):
        r = g6("c.xlsx", xlsx('<c r="A1"><v>3.5</v></c><c r="B1" t="s"><v>0</v></c>', ["Cable"]))
        self.assertEqual(r["status"], "PASS", r)

    def test_error_cells_fail(self):
        r = g6("c.xlsx", xlsx('<c r="A1" t="e"><v>#DIV/0!</v></c><c r="B1" t="s"><v>0</v></c>', ["#REF!"]))
        self.assertEqual(r["status"], "FAIL")
        self.assertIn("2 error cells", " ".join(r["findings"]))

    def test_formulas_without_cached_values(self):
        r = g6("c.xlsx", xlsx('<c r="A1"><v>2</v></c><c r="B1"><f>A1*2</f></c>'))
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertIn("no cached value", " ".join(r["findings"]))
        cached = g6("c.xlsx", xlsx('<c r="A1"><v>2</v></c><c r="B1"><f>A1*2</f><v>4</v></c>'))
        self.assertEqual(cached["status"], "PASS")


class Zips(unittest.TestCase):
    def test_zip_slip_and_empty(self):
        self.assertEqual(g6("s.zip", pack({"../evil.txt": "x"}))["status"], "FAIL")
        self.assertEqual(g6("s.zip", pack({}))["status"], "FAIL")
        self.assertEqual(g6("s.zip", pack({"out/a.txt": "x"}))["status"], "PASS")

    def test_zip_bomb_not_inspected(self):
        r = g6("b.zip", pack({"big.txt": "0" * (5 << 20)}))
        self.assertEqual(r["status"], "UNKNOWN")


class Ifc(unittest.TestCase):
    def test_valid(self):
        r = g6("m.ifc", IFC_OK.encode())
        self.assertEqual(r["status"], "PASS", r)
        self.assertIn("IFC4", r["findings"][-1])

    def test_defects(self):
        self.assertEqual(g6("m.ifc", IFC_OK.replace("#5=", "#9=").encode())["status"], "FAIL")  # dangling #5
        self.assertEqual(g6("m.ifc", IFC_OK.replace("#6=", "#5=").encode())["status"], "FAIL")  # duplicate id
        self.assertEqual(g6("m.ifc", IFC_OK.replace("#1=IFCPROJECT", "#1=IFCSITE").encode())["status"], "FAIL")
        self.assertEqual(g6("m.ifc", IFC_OK.replace("END-ISO-10303-21;", "").encode())["status"], "FAIL")
        self.assertEqual(g6("m.ifc", b"hello")["status"], "FAIL")


class Pdf(unittest.TestCase):
    def test_pdf(self):
        self.assertEqual(g6("r.pdf", b"%PDF-1.7\n1 0 obj<</Type /Page>>endobj\n%%EOF\n")["status"], "PASS")
        self.assertEqual(g6("r.pdf", b"%PDF-1.7\n1 0 obj")["status"], "FAIL")
        self.assertEqual(g6("r.pdf", b"<html>")["status"], "FAIL")


class Discovery(unittest.IsolatedAsyncioTestCase):
    """OSIRIS checks files a script produced, not only those written with write_file."""

    async def test_script_written_xlsx_is_checked(self):
        patcher = mock.patch.object(harness, "RETRY_WAITS", (0, 0, 0))
        patcher.start()
        self.addCleanup(patcher.stop)
        model = ScriptedModel([step("plan"), step(calls=[("bash", {"command": "python make_book.py"})]),
                               step("done"), step("PASS")])
        harness.set_client(model)
        self.addCleanup(harness.set_client, None)
        session = FakeSession(instruction="Produce the cable schedule workbook.")
        book = xlsx('<c r="A1" t="e"><v>#REF!</v></c>')

        def hook(command, _timeout):
            if "make_book.py" in command:
                session.fs["/app/out/schedule.xlsx"] = book
                session.modified.add("/app/out/schedule.xlsx")
                return {"exit_code": 0, "output": "", "truncated": False, "timed_out": False}
            return None
        session.exec_hook = hook
        await harness.solve(session)
        review = model.requests[3]["messages"][1]["content"]
        self.assertIn("/app/out/schedule.xlsx", review)
        self.assertIn("FAIL", review)
        self.assertIn("error cells", review)

    async def test_discovery_command_is_read_only_and_bounded(self):
        cmd = []

        class S:
            async def exec(self, command, timeout):
                cmd.append(command)
                return {"output": "12\t/app/files/a.docx\nbad line\n7\trelative.txt"}
        found = await harness.discover(S(), 3.2)
        self.assertEqual(found, {"/app/files/a.docx": 12})
        self.assertIn("-mmin -4", cmd[0])
        self.assertIn("head -n 200", cmd[0])
        for word in (" rm ", " > ", "touch", "-delete", "-exec"):
            self.assertNotIn(word, cmd[0])


if __name__ == "__main__":
    unittest.main()
