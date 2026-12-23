"""The two languages of the service: catalogue, English requests, replies and deliverables. The figures never depend on the language."""
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HORUS_RA_DATA", tempfile.mkdtemp())
try:
    from fastapi.testclient import TestClient
except ImportError:  # the PLE entry's environment has no web dependencies
    raise unittest.SkipTest("requirements-api.txt is not installed") from None
import api.index  # noqa: E402,F401  # pylint: disable=wrong-import-position,unused-import

from amonra import app as service, chat, i18n, reader, report  # noqa: E402  # pylint: disable=wrong-import-position
from amonra.project import brief, files  # noqa: E402  # pylint: disable=wrong-import-position
from amonra.trace import Trace  # noqa: E402  # pylint: disable=wrong-import-position
from anubis import ooxml  # noqa: E402  # pylint: disable=wrong-import-position

SPANISH = re.compile(r"[áéíóúñ¿¡]|\b(?:el|la|los|las|del|de|con|por|para|una|que|se|muro|losa|obra|cantidad)\b")
NAMES = re.compile(r"Cuántos Materiales|México|Tecámac|et al\.")
BEAM = {"calc": "beam", "inputs": {"L": "6 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}], "loads": [{"type": "udl", "w": "12 kN/m"}]}}
PRICE = {"calc": "apu_matrix", "inputs": {"output_unit": "m2", "materials": [{"description": "Block", "unit": "pza", "quantity": 12.5, "unit_price": 14.5, "waste_pct": 5}],
                                          "labor": [{"description": "Mason", "quantity": 1, "rate": 650, "rate_per": "day"}], "productivity": {"value": 10, "per": "day"}, "profit_pct": 10},
         "job": {"currency": "MXN", "vat_pct": 16.0, "wage_factor": None, "quantity": 120.0}}


class Case(unittest.TestCase):
    def speak(self, lang):
        self.addCleanup(i18n.reset, i18n.use(lang))

    def english(self, texts):
        left = [t for t in texts if SPANISH.search(NAMES.sub("", t))]
        self.assertEqual(left, [])


class Catalogue(Case):
    def test_the_page_and_the_service_share_one_catalogue(self):
        for name in i18n.LANGS:
            self.assertEqual(json.loads((ROOT / "web/i18n" / f"{name}.json").read_text(encoding="utf8")), i18n.entries(name), "run: python deploy/texts.py write")

    def test_a_translation_is_not_translated_again_and_keeps_every_figure(self):
        for source in ("Vivienda de 140 m², Estado de México", "120 m² en 1 nivel, 3 recámaras, 2 baños", "Zapata corrida de 0.60 × 0.20 m, al 69 % de la capacidad del suelo"):
            once = i18n.tr(source, "en")
            self.assertNotEqual(once, source)
            self.assertEqual(i18n.tr(once, "en"), once)
            self.assertEqual(re.findall(r"\d[\d.]*", once), re.findall(r"\d[\d.]*", source))

    def test_the_language_of_a_reply_is_recognised(self):
        es, en = "La viga resiste el momento con la sección que diste, y no se comprobó el cortante de la pieza.", "The beam resists the moment with the section you gave, and the shear of the member was not checked."
        self.assertEqual([i18n.other_language(t, to) for t in (es, en) for to in ("es", "en")], [False, True, True, False])
        self.assertFalse(i18n.other_language("54 kN·m", "en"))

    def test_a_loose_pattern_does_not_eat_words(self):
        said = "un texto de alguien de fuera que nadie tradujo"
        self.assertEqual(i18n.tr(said, "en"), said)

    def test_words_of_the_visitor_stay(self):
        self.assertEqual(i18n.tr(i18n.Verbatim("Proyectos"), "en"), "Proyectos")
        self.assertEqual(i18n.tr("Proyectos", "en"), "Projects")
        self.assertEqual((i18n.pick("en-US"), i18n.pick(None), i18n.pick("fr")), ("en", "es", "es"))


class Labels(Case):
    def test_every_quantity_has_a_name_in_both_languages(self):
        from amonra import engine  # pylint: disable=import-outside-toplevel
        self.assertEqual(json.loads((ROOT / "web/i18n/labels.json").read_text(encoding="utf8")), {k: es for k, (es, _) in i18n.labels().items()}, "run: python deploy/texts.py write")

        def keys(node):
            if isinstance(node, dict) and not {"value", "unit"} <= set(node):
                for k, v in node.items():
                    yield k
                    yield from keys(v)
            elif isinstance(node, list):
                for v in node:
                    yield from keys(v)
        for calc, inputs in engine.EXAMPLES.items():
            found = {*keys(engine.calculate(calc, inputs)["result"]["outputs"]), *keys(inputs)}
            self.assertEqual(sorted(k for k in found if k not in i18n.labels() and "_" in k), [], calc)

    def test_no_name_contradicts_its_unit(self):
        """V was "Tensión" for a shear force, and the I of a section "Corriente"."""
        from amonra import engine  # pylint: disable=import-outside-toplevel
        from ptah.units import Quantity, UnitError  # pylint: disable=import-outside-toplevel
        kinds = (("Tensi[oó]n(?!es)|Caída de tensión(?! \\(%)", "V"), ("Corriente", "A"), ("Potencia aparente|Potencia reactiva|Potencia|Flujo de calor", "W"), ("Fuerza|Reacción", "N"), ("Área", "m^2"),
                 ("Longitud|Ancho|Base b|Canto|Altura|Posición|Tirante|Profundidad|Espesor", "m"), ("Temperatura", "K"), ("Esfuerzo|Presión|Capacidad de carga|Módulo E|Cohesión", "Pa"),
                 ("Momento de inercia", "m^4"), ("Momento", "N*m"), ("Caudal Q|Caudal volum", "m^3/s"), ("Volumen(?! esp)", "m^3"), ("Densidad", "kg/m^3"), ("Velocidad", "m/s"))
        seen = 0
        for calc, inputs in engine.EXAMPLES.items():
            def walk(node, path):
                nonlocal seen
                if isinstance(node, dict) and not {"value", "unit"} <= set(node):
                    for k, v in node.items():
                        walk(v, f"{path}.{k}" if path else k)
                elif isinstance(node, list):
                    for n, v in enumerate(node, 1):
                        walk(v, f"{path}[{n}]")
                else:
                    try:
                        dims = tuple(Quantity(1.0, node["unit"]).dims) if isinstance(node, dict) else tuple(Quantity(1.0, node.split(" ", 1)[1]).dims) if isinstance(node, str) and " " in node else None
                    except (UnitError, ValueError):
                        return
                    if dims is None or not any(dims):
                        return
                    name = i18n.label(path, calc).split(", ")[-1]
                    kind = next((u for words, u in kinds if re.match(words, name)), None)
                    if kind:
                        seen += 1
                        self.assertEqual(dims, tuple(Quantity(1.0, kind).dims), f"{calc}: {path} is called {name!r}")
            walk(inputs, "")
            walk(engine.calculate(calc, inputs)["result"]["outputs"], "")
        self.assertGreater(seen, 90)

    def test_the_names_a_person_gives_stay(self):
        self.assertEqual([i18n.label(p, "truss2d") for p in ("nodes.A", "reactions.D.Ry", "E")], ["Nudos, A", "Reacciones, D, Reacción Ry", "Módulo E"])

    def test_the_name_depends_on_where_the_letter_is(self):
        self.assertEqual([i18n.label(p) for p in ("section.b", "loads[1].b", "reactions[2].force", "M_max")], ["Sección, Base b", "Cargas 1, Hasta", "Reacciones 2, Fuerza", "Momento máximo"])


class Requests(Case):
    def test_an_english_brief_reads_like_the_spanish_one(self):
        for en, es in (("Two-storey house of 140 m² with 4 bedrooms and 3 bathrooms, 8 x 20 m lot in Tecámac, budget of 1.5 million",
                        "Casa de dos niveles y 140 m² con 4 recámaras y 3 baños, terreno de 8 x 20 m en Tecámac, presupuesto de 1.5 millones"),
                       ("Affordable house of 60 m² with 2 bedrooms and solid slab, soil of 80 kPa, in Puebla", "Vivienda económica de 60 m² con 2 recámaras y losa maciza, suelo de 80 kPa, en Puebla"),
                       ("A 200 m2 plot with a 90 m2 house, not brick", "Terreno de 200 m2 con una casa de 90 m2, no tabique"),
                       ("3-bedroom brick home, 95 square metres, $1.2 million budget, plot 9 m wide and 20 m deep, Mexico City", "Casa de tabique con 3 recámaras, 95 metros cuadrados, presupuesto de 1.2 millones, terreno de 9 m de frente y 20 m de fondo, Ciudad de México")):
            self.assertEqual(brief.read(en), brief.read(es), en)

    def test_what_the_flow_does_not_cover_is_said_in_english_too(self):
        self.assertEqual(brief.analyse("a warehouse of 500 m2")["kind"], "bodega")
        self.assertEqual(brief.analyse("I want to extend my house")["kind"], "obra existente")
        self.assertTrue(brief.analyse("House of 80 m2 that can be extended later")["supported"])

    def test_problems_are_read_in_both_languages(self):
        self.assertEqual(reader.read("A simply supported beam of 6 m carries 12 kN/m. What is the maximum moment?")["inputs"], reader.read("Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?")["inputs"])
        self.assertEqual(reader.read_curve("Plot x^3 - 4x + 1 between -3 and 3 and find its roots"), reader.read_curve("Grafica x^3 - 4x + 1 entre -3 y 3 y halla sus raíces"))
        self.assertIsNone(reader.read_curve("Grafica x^2 entre 0 y 3 y dime quién ganó"))

    def test_a_reply_without_model_is_in_the_chosen_language_with_the_same_figures(self):
        out = {}
        for lang in i18n.LANGS:
            self.speak(lang)
            for q in ("Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?", "Grafica x^3 - 4x + 1 entre -3 y 3 y halla sus raíces"):
                out.setdefault(q, []).append(chat.solve_local([{"role": "user", "content": q}], "no_model", None, [], Trace(lambda *_: None))["text"])
        for es, en in out.values():
            self.english([en])
            self.assertEqual(re.findall(r"-?\d+(?:\.\d+)?", es), re.findall(r"-?\d+(?:\.\d+)?", en))

    def test_the_model_is_told_the_chosen_language(self):
        for language in ("English", "Spanish"):
            self.assertIn(f"Write the whole reply in {language}", " ".join(chat.SYSTEM.format(roles="ATLAS", language=language).split()))


class Http(Case):
    def setUp(self):
        self.http = TestClient(service.app)

    def test_the_header_chooses_the_language_of_each_request(self):
        said = [self.http.post("/api/project/brief", json={"text": "casa"}, headers={"X-Horus-Lang": l}).json()["error"] for l in ("es", "en", "es")]
        self.assertEqual(said[0], said[2])
        self.assertNotEqual(said[0], said[1])
        self.english([said[1]])

    def test_the_documentation_has_both_languages(self):
        es, en = (self.http.get(f"/api/openapi.json?lang={l}").json() for l in i18n.LANGS)
        self.assertEqual(set(es["paths"]), set(en["paths"]))
        self.assertIn("API del motor", es["info"]["description"])
        self.english([en["info"]["description"], *(o[k] for p in en["paths"].values() for o in p.values() for k in ("summary", "description") if k in o)])
        self.assertIn("openapi.json?lang=en", self.http.get("/api/docs?lang=en").text)


class Deliverables(Case):
    def project(self, fmt):
        spec = brief.normal(brief.analyse("Casa de 100 m² con 2 recámaras en Puebla")["spec"])
        return files.write(spec, {}, fmt, 1)

    def test_drawings_table_and_cad_in_english(self):
        self.speak("en")
        for fmt in ("svg", "gantt"):
            data, _, name = self.project(fmt)
            self.english(re.findall(r">([^<>]+)<", data.decode()))
            self.assertRegex(name, r"^horus-house-of-100-m2-puebla-(plan|schedule)-v1\.svg$")
        self.english([c for row in self.project("csv")[0].decode("utf-8-sig").splitlines() for k, c in enumerate(row.split(",")) if k != 1])
        self.assertIn(b"BEARING", self.project("dxf")[0].upper())

    def test_word_and_pdf_in_english_have_the_same_amounts(self):
        from pypdf import PdfReader  # pylint: disable=import-outside-toplevel
        amounts, texts = {}, {}
        for lang in i18n.LANGS:
            self.speak(lang)
            texts[lang] = ooxml.read_docx(self.project("docx")[0], max_chars=2_000_000)["text"]
            pdf = " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(self.project("pdf")[0])).pages)
            amounts[lang] = [sorted(re.findall(r"\$[\d,]+\.\d\d", t)) for t in (texts[lang], pdf)]
        self.assertEqual(amounts["es"], amounts["en"])
        self.english(texts["en"].split("\n"))

    def test_the_workbook_recalculates_in_english(self):
        self.speak("en")
        data, seal, _ = self.project("xlsx")  # it raises when a formula or a trial does not match PTAH
        self.assertEqual(seal["passed"], seal["of"])
        names = [s["name"] for s in ooxml.read_xlsx(data, max_rows=5)["sheets"]]
        self.english(names)
        self.assertIn("Budget", names)

    def test_reports_of_a_conversation_translate_the_document_and_not_the_visitor(self):
        self.speak("en")
        for calc in (BEAM, PRICE):
            for fmt in ("docx", "xlsx"):
                data, seal = report.checked("Report", [{"role": "user", "text": "Mi consulta de ayer"}, {"role": "assistant", "text": "ok", "calcs": [calc]}], fmt)
                self.assertEqual(seal["passed"], seal["of"])
                if fmt == "docx":
                    lines = ooxml.read_docx(data, max_chars=2_000_000)["text"].split("\n")
                    self.assertIn("Mi consulta de ayer", lines)
                    self.english([l for l in lines if l != "Mi consulta de ayer"])


if __name__ == "__main__":
    unittest.main()
