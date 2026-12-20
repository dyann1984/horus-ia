"""ANUBIS mission 011: Word and DXF writers, advanced IFC geometry, raster plan analysis. Synthetic data only."""
import io
import json
import math
import os
import unittest
import zipfile

from anubis import docxw, drawings, dxfw, ifc, ooxml, raster
from fakes import FakeSession
from horus_evidence import Evidence
from horus_tools import ToolBox
from ptah import deliverables


class TestDocxWriter(unittest.TestCase):
    SPEC = {"title": "Memoria de cálculo", "author": "HORUS", "blocks": [
        {"type": "heading", "level": 1, "text": "Alcance"},
        {"type": "paragraph", "text": "Viga de 6 m con carga uniforme de 12 kN/m.\nSegunda línea."},
        {"type": "list", "items": ["Carga muerta", "Carga viva"], "ordered": True},
        {"type": "table", "rows": [["Magnitud", "Valor"], ["M máx", "54 kN·m"]]},
        {"type": "page_break"}, {"type": "heading", "level": 2, "text": "Conclusión"},
        {"type": "paragraph", "text": "Cumple.", "bold": True}]}

    def test_round_trip_and_gate6(self):
        data, rep = docxw.write_docx(self.SPEC)
        self.assertEqual(rep["placeholders"], [])
        self.assertEqual(deliverables.binary_integrity("m.docx", len(data), data)["status"], "PASS")
        back = ooxml.read_docx(data)
        self.assertEqual(back["headings"], [{"level": 1, "text": "Alcance"}, {"level": 2, "text": "Conclusión"}])
        self.assertEqual(back["tables"], [[["Magnitud", "Valor"], ["M máx", "54 kN·m"]]])
        self.assertIn("Viga de 6 m", back["text"])
        self.assertEqual(docxw.write_docx(self.SPEC)[0], data)  # deterministic

    def test_placeholders_and_control_characters(self):
        data, rep = docxw.write_docx({"blocks": [{"type": "paragraph", "text": "Valor TBD \x01\x0b [insert load]"}]})
        self.assertEqual(rep["placeholders"], ["TBD", "[insert load]"])
        self.assertNotIn("\x01", ooxml.read_docx(data)["text"])

    def test_bad_specs(self):
        for bad in ({}, {"blocks": []}, {"blocks": [{"type": "video"}]}, {"blocks": [{"type": "heading", "level": 7,
                                                                                       "text": "x"}]},
                    {"blocks": [{"type": "table", "rows": "x"}]}, {"blocks": [{"type": "page_break"}]}):
            with self.assertRaises(docxw.DocxError):
                docxw.write_docx(bad)


class TestDxfWriter(unittest.TestCase):
    SPEC = {"units": "mm", "layers": {"MUROS": {"color": 1}, "COTAS": {"color": 3}}, "entities": [
        {"type": "polyline", "layer": "MUROS", "points": [[0, 0], [6000, 0], [6000, 4000], [0, 4000]], "closed": True},
        {"type": "line", "layer": "EJES", "start": [3000, -500], "end": [3000, 4500]},
        {"type": "circle", "layer": "MUROS", "center": [3000, 2000], "radius": 150},
        {"type": "arc", "layer": "MUROS", "center": [0, 0], "radius": 900, "start_angle": 0, "end_angle": 90},
        {"type": "text", "layer": "TEXTOS", "insert": [100, 100], "height": 150, "text": "SALA ELÉCTRICA"},
        {"type": "dimension", "layer": "COTAS", "start": [0, 0], "end": [6000, 0], "offset": -600}]}

    def test_written_drawing_reads_back(self):
        data, rep = dxfw.write_dxf(self.SPEC)
        self.assertEqual(rep["dimensions"][0]["measured"], 6000.0)
        back = drawings.read_dxf(data)
        self.assertEqual(back["units"], "mm")
        self.assertAlmostEqual(back["length_per_layer"]["MUROS"], 20000 + 2 * math.pi * 150 + math.pi * 900 / 2, 3)
        self.assertIn("SALA ELÉCTRICA", [t["text"] for t in back["texts"]])
        self.assertIn("6000", [t["text"] for t in back["texts"]])
        self.assertEqual(set(back["layers"]), {"MUROS", "COTAS", "EJES", "TEXTOS"})

    def test_bad_specs(self):
        for bad in ({"entities": []}, {"units": "furlong", "entities": [{"type": "line", "start": [0, 0], "end": [1, 1]}]},
                    {"entities": [{"type": "circle", "center": [0, 0], "radius": -1}]},
                    {"entities": [{"type": "line", "layer": "a b", "start": [0, 0], "end": [1, 1]}]},
                    {"entities": [{"type": "line", "start": [0, "nan"], "end": [1, 1]}]},
                    {"entities": [{"type": "dimension", "start": [1, 1], "end": [1, 1]}]}):
            with self.assertRaises(dxfw.DxfError):
                dxfw.write_dxf(bad)

    def test_newlines_cannot_inject_group_codes(self):
        data, _ = dxfw.write_dxf({"entities": [{"type": "text", "insert": [0, 0], "height": 1,
                                                "text": "A\n  0\nLINE\n  8\nHACK"}]})
        back = drawings.read_dxf(data)
        self.assertEqual(back["entities"], {"TEXT": 1})


ADV = {"project": "Adv", "units": "m", "storeys": [{"name": "L0", "elevation": 0, "elements": [
    {"kind": "wall", "name": "W", "x": 0, "y": 0, "length": 6, "width": 0.2, "height": 3, "material": "C30",
     "properties": {"FireRating": "REI 90", "LoadBearing": True},
     "openings": [{"x": 1, "z": 0.9, "length": 1.2, "height": 1.2}, {"x": 4, "length": 0.9, "height": 2.1}]},
    {"kind": "column", "name": "C", "x": 3, "y": 3, "height": 3, "profile": "circle", "radius": 0.2},
    {"kind": "beam", "name": "B", "x": 0, "y": 3, "z": 3, "length": 6, "profile": "i_section", "overall_width": 0.15,
     "overall_depth": 0.3, "web_thickness": 0.0071, "flange_thickness": 0.0107, "material": "S355"},
    {"kind": "pipe", "name": "P", "x": 0, "y": 1, "z": 2.5, "length": 6, "radius": 0.05, "wall_thickness": 0.004},
    {"kind": "slab", "name": "S", "z": 3, "height": 0.2, "profile": "polygon",
     "points": [[0, 0], [6, 0], [6, 4], [3, 5], [0, 4]]}]}]}


class TestIfcAdvanced(unittest.TestCase):
    def test_profiles_openings_materials_psets(self):
        data, rep = ifc.build_ifc(ADV)
        self.assertEqual(rep["status"], "PASS", rep["findings"])
        self.assertEqual(rep["elements_written"]["IFCOPENINGELEMENT"], 2)
        text = data.decode()
        for token in ("IFCCIRCLEPROFILEDEF", "IFCISHAPEPROFILEDEF", "IFCCIRCLEHOLLOWPROFILEDEF",
                      "IFCARBITRARYCLOSEDPROFILEDEF", "IFCRELVOIDSELEMENT", "IFCRELASSOCIATESMATERIAL",
                      "IFCRELDEFINESBYPROPERTIES", "IFCPIPESEGMENT"):
            self.assertIn(token, text)

    def test_opening_outside_is_reported(self):
        spec = json.loads(json.dumps(ADV))
        spec["storeys"][0]["elements"][0]["openings"] = [{"x": 5.5, "length": 1.0, "height": 2}]
        self.assertTrue(ifc.build_ifc(spec)[1]["problems_in_spec"])

    def test_bad_profiles(self):
        for el in ({"kind": "pipe", "length": 1, "radius": 0.05, "wall_thickness": 0.06},
                   {"kind": "beam", "length": 1, "profile": "i_section", "overall_width": 0.1, "overall_depth": 0.1,
                    "web_thickness": 0.2, "flange_thickness": 0.01},
                   {"kind": "slab", "height": 0.2, "profile": "polygon", "points": [[0, 0], [1, 1], [2, 2]]},
                   {"kind": "column", "height": 3, "profile": "hexagon"},
                   {"kind": "column", "height": 3, "profile": "circle", "radius": 0.2, "openings": [{"length": 1}]}):
            with self.assertRaises(ValueError):
                ifc.build_ifc({"storeys": [{"elements": [el]}]})


def synthetic_plan(w=300, h=200):
    """White sheet with a 240x140 px rectangle of 4 px walls and a 1 px partition."""
    g = bytearray([255]) * (w * h)

    def rect(x0, y0, x1, y1):
        for y in range(y0, y1):
            for x in range(x0, x1):
                g[y * w + x] = 0
    rect(30, 30, 270, 34)
    rect(30, 166, 270, 170)
    rect(30, 30, 34, 170)
    rect(266, 30, 270, 170)
    rect(150, 34, 151, 166)
    return raster.write_png_grey(w, h, g)


class TestRaster(unittest.TestCase):
    def test_lines_and_scale(self):
        out = raster.analyse_plan(synthetic_plan(), units_per_pixel=0.025)
        lines = out["lines"]
        horiz = [l for l in lines if l["orientation"] == "horizontal"]
        vert = [l for l in lines if l["orientation"] == "vertical"]
        self.assertEqual(len(horiz), 2)
        self.assertEqual(len(vert), 3)
        self.assertEqual(horiz[0]["length_px"], 240)
        self.assertEqual(horiz[0]["thickness_px"], 4)
        self.assertAlmostEqual(horiz[0]["length"], 6.0)
        self.assertEqual(out["ink_bbox"], [30, 30, 269, 169])
        self.assertEqual(out["line_thickness_classes_px"], [1, 4])

    def test_png_variants_decode(self):
        g = bytes(range(0, 256, 16)) * 4
        png = raster.write_png_grey(16, 4, g)
        w, h, back = raster.decode_png(png)
        self.assertEqual((w, h, bytes(back)), (16, 4, g))


class TestTools(unittest.IsolatedAsyncioTestCase):
    async def test_writers_through_toolbox(self):
        os.environ["HORUS_ANUBIS"] = "1"
        try:
            session = FakeSession(files={"/app/plan.png": synthetic_plan()})
            box = ToolBox(session, Evidence(), writable=True)
            out, _ = await box.run("write_docx", {"path": "memo.docx", "spec": TestDocxWriter.SPEC})
            self.assertEqual(json.loads(out)["gate6"], "PASS")
            out, _ = await box.run("write_dxf", {"path": "plan.dxf", "spec": TestDxfWriter.SPEC})
            self.assertEqual(json.loads(out)["units"], "mm")
            out, _ = await box.run("inspect_file", {"path": "plan.dxf"})
            self.assertEqual(json.loads(out)["units"], "mm")
            out, _ = await box.run("inspect_file", {"path": "plan.png", "units_per_pixel": 0.025})
            self.assertEqual(json.loads(out)["analysis"]["lines_total"], 5)
            out, _ = await box.run("build_ifc", {"path": "m.ifc", "spec": ADV})
            self.assertEqual(json.loads(out)["status"], "PASS")
        finally:
            os.environ.pop("HORUS_ANUBIS", None)


if __name__ == "__main__":
    unittest.main()
