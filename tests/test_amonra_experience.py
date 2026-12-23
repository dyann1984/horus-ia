"""V7 RA experience: problem reading, numerical maths, trace of events, workspaces, reports and accounts."""
import asyncio
import base64
import hashlib
import io
import json
import math
import os
import time
import types
import unittest
import zipfile
from unittest import mock

try:
    import fastapi  # noqa: F401
    import httpx
except ImportError:  # the PLE entry's environment has no web dependencies
    raise unittest.SkipTest("requirements-api.txt is not installed") from None
import openai

from amonra import accounts, apu, chat, integrity, mathlab, reader, report, spaces, worksheet
from anubis import ooxml
from phoenix.providers import Budget, Provider
from test_amonra import SID, Base, call, chunk, sse


SLAB_TEXT = ("Elabora el análisis de precio unitario (APU) por m² y el presupuesto total de una losa maciza de concreto armado de 120 m² y 12 cm de "
             "espesor. Por cada m²: concreto premezclado 0.12 m³ a 2450 MXN/m³ con 5 % de desperdicio; acero de refuerzo 9.5 kg a 24.5 MXN/kg con 3 % de "
             "desperdicio; cimbra 1 m² a 145 MXN/m²; curado 0.2 L a 38 MXN/L. Cuadrilla: 1 oficial albañil a 850 MXN por jornada, 1 fierrero a 900 MXN "
             "por jornada y 2 ayudantes a 550 MXN por jornada cada uno. Equipo: 1 vibrador a 450 MXN por jornada. Rendimiento: 15 m² por jornada. "
             "Herramienta menor 3 % de la mano de obra. Indirectos 15 %, financiamiento 1 % y utilidad 10 %.")
SLAB = {"output_unit": "m2", "productivity": {"value": 15, "per": "day"},
        "materials": [{"description": "Concreto premezclado", "unit": "m3", "quantity": 0.12, "unit_price": 2450, "waste_pct": 5},
                      {"description": "Acero de refuerzo", "unit": "kg", "quantity": 9.5, "unit_price": 24.5, "waste_pct": 3},
                      {"description": "Cimbra", "unit": "m2", "quantity": 1, "unit_price": 145},
                      {"description": "Curado", "unit": "L", "quantity": 0.2, "unit_price": 38}],
        "labor": [{"description": "Oficial albañil", "quantity": 1, "rate": 850, "rate_per": "day"},
                  {"description": "Fierrero", "quantity": 1, "rate": 900, "rate_per": "day"},
                  {"description": "Ayudante", "quantity": 2, "rate": 550, "rate_per": "day"}],
        "equipment": [{"description": "Vibrador", "quantity": 1, "rate": 450, "rate_per": "day"}],
        "minor_tools_pct": 3, "indirect_pct": 15, "financing_pct": 1, "profit_pct": 10}


class UnitPrice(unittest.TestCase):
    """The slab problem, worked by hand: 701.0325 + 190 + 30 + 5.7 = 926.7325 direct; 1184.0398 MXN/m2; 142 084.77 MXN for 120 m2."""

    def test_ptah_gives_the_hand_result(self):
        out = chat.engine.calculate("apu_matrix", SLAB)
        self.assertAlmostEqual(float(out["result"]["outputs"]["direct"]), 926.7325, 9)
        self.assertAlmostEqual(float(out["result"]["outputs"]["unit_price_before_tax"]) * 120, 142084.77343, 4)

    def test_invented_prices_are_named(self):
        self.assertEqual(chat.not_given(SLAB, SLAB_TEXT), [])
        wrong = json.loads(json.dumps(SLAB))
        wrong["materials"][0]["unit_price"] = 2100
        self.assertEqual(chat.not_given(wrong, SLAB_TEXT), ["Concreto premezclado unit_price: 2100"])
        self.assertIn("Acero de refuerzo unit_price: 24.5", chat.not_given(SLAB, "APU de una losa de 120 m² de 12 cm"))

    def test_a_grade_nobody_gave_is_named(self):
        wrong = json.loads(json.dumps(SLAB))
        wrong["materials"][0]["description"] = "Concreto premezclado f'c=250 kg/cm²"
        self.assertEqual(chat.not_given(wrong, SLAB_TEXT), ["Concreto premezclado f'c=250 kg/cm²: texto añadido (250)"])

    def test_the_words_of_the_trade_are_read(self):
        said = json.loads(json.dumps(SLAB))
        for row in said["labor"] + said["equipment"]:
            row["rate_per"], row["description"] = "jornada", f"{row['quantity']} {row['description'].lower()}"
        for row in said["materials"]:
            row["description"] += f" {row['quantity']} {row.pop('unit').replace('3', '³').replace('2', '²')}"
        raw, job = chat.split_job(json.dumps({"calc": "apu_matrix", "inputs": said}), SLAB_TEXT + " Acabado pulido aparte.")
        got = json.loads(raw)["inputs"]
        self.assertEqual([m["unit"] for m in got["materials"]], ["m³", "kg", "m²", "L"])
        self.assertEqual([m["description"] for g in ("materials", "labor", "equipment") for m in got[g]],
                         [m["description"] for g in ("materials", "labor", "equipment") for m in SLAB[g]])
        self.assertEqual({m["rate_per"] for m in got["labor"]}, {"day"})
        self.assertIsNone(job)

    def test_the_statement_wins_over_a_bad_copy(self):
        copied = {**SLAB, "productivity": {"value": "15 m²/day", "per": "day"}, "equipment": [{"description": "Vibrador", "quantity": 1, "rate": 500}], "job_quantity": "120 m2"}
        raw, job = chat.split_job(json.dumps({"calc": "apu_matrix", "inputs": copied}), SLAB_TEXT)
        self.assertEqual((json.loads(raw)["inputs"], job), (reader.apu(SLAB_TEXT), "120 m2"))
        self.assertEqual(json.loads(chat.split_job(json.dumps({"calc": "apu_matrix", "inputs": copied}), "otro texto")[0])["inputs"]["productivity"], {"value": "15", "per": "day"})

    def test_figures_with_their_units_are_read(self):
        said = json.loads(json.dumps(SLAB))
        for row in said["materials"]:  # what a real run sent, and PTAH refuses
            unit = row.pop("unit")
            row["unit_price"], row["quantity"] = f"{row['unit_price']:,} MXN/{unit}", f"{row['quantity']} {unit}"
        for row in said["labor"] + said["equipment"]:
            row["rate"] = f"${row['rate']} MXN por jornada"
            del row["rate_per"]
        said["productivity"] = "15 m²/jornada"
        got = json.loads(chat.split_job(json.dumps({"calc": "apu_matrix", "inputs": said}), SLAB_TEXT + " Acabado pulido aparte.")[0])["inputs"]
        self.assertEqual([m["unit"] for m in got["materials"]], ["m3", "kg", "m2", "L"])
        self.assertAlmostEqual(float(chat.engine.calculate("apu_matrix", got)["result"]["outputs"]["direct"]), 926.7325, 9)
        self.assertEqual(chat.not_given(got, SLAB_TEXT), [])

    def test_the_job_total_comes_with_the_unit_price(self):
        raw, job = chat.split_job(json.dumps({"calc": "apu_matrix", "inputs": {**SLAB, "job_quantity": "120 m2"}}))
        self.assertEqual((json.loads(raw)["inputs"], job), (SLAB, "120 m2"))
        content = json.dumps({"calc": "apu_matrix", "result": chat.engine.calculate("apu_matrix", SLAB)["result"]})
        for amount in ("120 m2", "120 m²", 120, "120"):
            step = chat.job_total(content, amount, SLAB_TEXT)["steps"][-1]
            self.assertAlmostEqual(step["value"], 142084.773435, 4)
            self.assertEqual(step["unit"], "MXN")
        self.assertIsNone(chat.job_total(content, "120 m3", SLAB_TEXT))

    def test_the_amount_of_work_is_read_only_when_it_is_clear(self):
        self.assertEqual(chat.job_in(SLAB_TEXT, "m2"), "120 m²")
        self.assertEqual(chat.job_in(SLAB_TEXT, "m²"), "120 m²")
        self.assertIsNone(chat.job_in("Losa de 120 m² y muro de 40 m²", "m2"))
        self.assertIsNone(chat.job_in("Rendimiento de 15 m² por jornada; cimbra 1 m² a 145 MXN/m²", "m2"))
        self.assertIsNone(chat.job_in(SLAB_TEXT, "pza"))

    def test_the_total_rests_on_the_unit_price(self):
        content = [json.dumps(chat.engine.calculate("apu_matrix", SLAB)["result"])]
        for shown in ("1184.039778625 MXN/m²", "1184.04 MXN"):
            sheet = {"values": [{"name": "APU", "value": shown}, {"name": "otro", "value": "777 MXN"}], "steps": []}
            chat.mark_given(sheet, SLAB_TEXT, content)
            self.assertEqual([v["given"] for v in sheet["values"]], [True, False])
        g = chat.grounding("0.1260 m³/m² de concreto y 9.785 kg de acero: 926.73 MXN; otros 5 MXN y 7.7 kg.", content, "")
        self.assertEqual((g["quantities"], g["untraced"]), (5, ["7.7 kg", "5 MXN"]))

    def test_the_terms_of_the_job_are_read_and_never_guessed(self):
        said = lambda t: {k: v for k, v in apu.terms(t).items() if v is not None}
        self.assertEqual(said(SLAB_TEXT + " Factor de salario real (FSR) de 1.65. IVA del 16 %."), {"currency": "MXN", "wage_factor": 1.65, "vat_pct": 16.0})
        self.assertEqual(said("FSR: 1.72; más 8 % de IVA"), {"wage_factor": 1.72, "vat_pct": 8.0})
        for text in ("Precio sin IVA, indirectos 15 %", "utilidad 10 % IVA aparte", "salarios con FSR 1.65 ya incluido", "Los salarios incluyen el FSR 1.65", "FSR y rendimiento 1.5"):
            self.assertEqual(said(text), {}, text)

    def test_the_wage_factor_is_applied_once_and_only_to_given_wages(self):
        raw = json.dumps({"calc": "apu_matrix", "inputs": SLAB})
        self.assertEqual(chat.real_wages(raw, SLAB_TEXT), (raw, None))
        got, factor = chat.real_wages(raw, SLAB_TEXT + " FSR 1.65")
        inputs = json.loads(got)["inputs"]
        self.assertEqual((factor, [r["rate"] for r in inputs["labor"]], inputs["equipment"]), (1.65, [1402.5, 1485.0, 907.5], SLAB["equipment"]))
        self.assertEqual(chat.not_given(apu.base_wages(inputs, factor), SLAB_TEXT), [])
        self.assertEqual(chat.real_wages(got, SLAB_TEXT + " FSR 1.65"), (got, None))  # the model had already applied it

    def test_vat_enters_the_total_only_when_given(self):
        content = json.dumps({"calc": "apu_matrix", "result": chat.engine.calculate("apu_matrix", SLAB)["result"]})
        self.assertEqual(chat.job_total(content, "120 m2", SLAB_TEXT)["steps"][-1]["name"], "total_obra")
        last = chat.job_total(content, "120 m2", SLAB_TEXT, 16.0)["steps"][-1]
        self.assertEqual(last["name"], "total_con_iva")
        self.assertAlmostEqual(last["value"], 142084.773435 * 1.16, 4)

    def test_each_variation_is_a_new_calculation(self):
        study = chat.engine.calculate("apu_matrix", SLAB)["study"]
        self.assertAlmostEqual(sum(d["cost"] for d in study["distribution"]), 1184.039778625, 8)
        self.assertAlmostEqual(sum(d["share"] for d in study["distribution"]), 1, 6)
        rows = {r["name"]: r["prices"] for r in study["sensitivity"]}
        self.assertEqual(study["steps"], [-0.2, -0.1, 0.1, 0.2])
        self.assertAlmostEqual(rows["Concreto premezclado"][2], (926.7325 + 30.87) * 1.15 * 1.01 * 1.10, 8)
        self.assertAlmostEqual(rows["Salarios"][2], (926.7325 + 19.57) * 1.15 * 1.01 * 1.10, 8)
        self.assertAlmostEqual(rows["Rendimiento"][3], (701.0325 + 225.7 / 1.2) * 1.15 * 1.01 * 1.10, 8)

    def reports(self, text=SLAB_TEXT, **calc):
        messages = [{"role": "user", "text": text}, {"role": "assistant", "text": "Listo", "calcs": [{"calc": "apu_matrix", "inputs": SLAB, **calc}]}]
        return {f: report.checked("Losa", messages, f) for f in ("docx", "xlsx")}

    def test_matrix_in_word_and_excel(self):
        files = self.reports(assumed=["Curado unit_price: 38"])
        word, book = ooxml.read_docx(files["docx"][0])["text"], ooxml.read_xlsx(files["xlsx"][0], max_rows=500)
        self.assertEqual([s["name"] for s in book["sheets"]], ["Presupuesto", "Datos", "Matriz APU", "Sensibilidad", "Gráficas", "Verificación", "Consulta"])
        audit = book["formula_audit"]
        self.assertGreater(audit["checked"], 200)
        self.assertFalse(audit["mismatch"] or audit["errors"] or audit["uncached"] or audit["unsupported"] or audit["risky"])
        self.assertIn("Supuesto del modelo: confírmalo", json.dumps(book, ensure_ascii=False, default=str))
        for shown in ("$926.73 MXN", "$1,184.04 MXN", "$142,084.77 MXN", "Sensibilidad de precios", "ANURYX SYSTEMS", "supuestos del modelo", "La consulta no indica la tasa de IVA"):
            self.assertIn(shown, word)
        self.assertNotIn("con IVA (", word)
        for data, seal in files.values():
            self.assertEqual((seal["sha256"], seal["passed"]), (hashlib.sha256(data).hexdigest(), seal["of"]))

    def test_vat_and_wage_factor_reach_the_documents(self):
        inputs = apu.with_wage_factor(SLAB, 1.65, [850, 900, 550])[0]
        price = float(chat.engine.calculate("apu_matrix", inputs)["result"]["outputs"]["unit_price_before_tax"])
        files = self.reports(inputs=inputs, job={"quantity": 120, "currency": "MXN", "wage_factor": 1.65, "vat_pct": 16})
        net = round(price * 120, 2)
        self.assertIn(f"${net + round(net * 0.16, 2):,.2f} MXN", ooxml.read_docx(files["docx"][0])["text"])
        cells = integrity.Cells(files["xlsx"][0])
        self.assertEqual((cells.value("Datos", "B12"), cells.value("Datos", "E29")), (1.65, 850))  # the wage as the visitor wrote it
        self.assertAlmostEqual(cells.value("Presupuesto", "B9"), price, 8)
        self.assertAlmostEqual(cells.value("Presupuesto", "B9", {("Datos", "B12"): 1.0}), 1184.039778625, 8)  # and the book answers to a change

    def test_a_damaged_workbook_is_refused(self):
        data = self.reports()["xlsx"][0]
        src, out = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for n in src.namelist():
                z.writestr(n, src.read(n).replace(b"<v>2450</v>", b"<v>2400</v>") if n == "xl/worksheets/sheet2.xml" else src.read(n))
        found = integrity.workbook(out.getvalue(), [("precio", ("Presupuesto", "B9"), 1184.039778625)], [], 3)
        self.assertEqual({c["check"] for c in found if c["status"] == integrity.FAIL}, {"Fórmulas recalculadas al abrir el archivo", "Importes iguales a los de PTAH"})

    def test_other_shapes_of_a_price(self):
        hourly = {"output_unit": "m3", "productivity": {"value": "2.5", "per": "hour"}, "hours_per_day": 8, "labor": [{"description": "Peón", "quantity": 3, "rate": "500", "rate_per": "day"}],
                  "equipment": [{"description": "Retroexcavadora", "quantity": 1, "rate": 700, "rate_per": "hour"}], "indirect_pct": "12%"}
        materials = {"output_unit": "pza", "productivity": {"value": 1, "per": "day"}, "materials": [{"description": "=1+1", "unit": "kg", "quantity": 2, "unit_price": 10}]}
        for inputs in (hourly, materials):
            for fmt in ("docx", "xlsx"):
                data, seal = report.single({"calc": "apu_matrix", "inputs": inputs, "format": fmt})
                self.assertEqual(seal["passed"], seal["of"])


class Reader(unittest.TestCase):
    def test_a_complete_unit_price_is_read_exactly(self):
        read = json.loads(json.dumps(SLAB))
        read["labor"][2]["description"] = "Ayudantes"  # the word of the statement
        for more in ("", " Factor de salario real 1.65. IVA 16 %.", " FSR 1.65 e IVA 16 %."):
            self.assertEqual(reader.apu(SLAB_TEXT + more), read, more)

    def test_a_unit_price_with_anything_unread_is_not_guessed(self):
        for a, b in (("Rendimiento: 15 m² por jornada. ", ""), ("a 145 MXN/m²", ""), ("2450 MXN/m³", "2450 MXN/kg"), ("curado 0.2 L a 38 MXN/L", "curado incluido"),
                     ("Rendimiento: 15 m²", "Rendimiento: 15 m³"), ("concreto premezclado", "concreto f'c 250"), ("Indirectos 15 %", "Indirectos 15 % y descuento 5 %"),
                     ("Equipo: 1 vibrador a 450 MXN por jornada", "Equipo: 1 vibrador a 450 MXN por hora")):
            self.assertIn(a, SLAB_TEXT)
            self.assertIsNone(reader.apu(SLAB_TEXT.replace(a, b)), b or a)
        self.assertIsNone(reader.apu("Dame el precio unitario por m² de una losa"))

    def test_reads_complete_problems(self):
        r = reader.read("Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?")
        self.assertEqual((r["calc"], r["inputs"]["L"], r["inputs"]["loads"]), ("beam", "6 m", [{"type": "udl", "w": "12 kN/m"}]))
        r = reader.read("Voladizo de 2,5 m con 10 kN en el extremo libre")
        self.assertEqual((r["inputs"]["supports"], r["inputs"]["loads"][0]["x"]), ([{"x": "0 m", "type": "fixed"}], "2.5 m"))
        r = reader.read("Potencia de un motor trifásico de 480 V y 125 A con factor de potencia 0.86")
        self.assertEqual(r["inputs"], {"phases": 3, "V": "480 V", "I": "125 A", "pf": 0.86})

    def test_never_guesses(self):
        for text in ("Una viga simplemente apoyada de 6 m lleva 12 kN/m y 5 kN en el centro",  # a load it does not place
                     "Una viga simplemente apoyada de 6 m lleva 10 kN",  # where is the load?
                     "Una viga de 6 m lleva 12 kN/m",  # supports not given
                     "Una viga simplemente apoyada de 6 m lleva 12 kN/m con EI de 20000 kN·m²",
                     "Una viga simplemente apoyada de 6 m no lleva 12 kN/m",
                     "Una viga simplemente apoyada de 6 m lleva 1,500 N/m",
                     "Una viga simplemente apoyada de 6 m lleva 12 kN/m a 2",
                     "Voladizo de 3 m con 5 kN en el centro",
                     "Potencia trifásica de 480 V y 125 A", "Hola"):
            with self.subTest(text):
                self.assertIsNone(reader.read(text))

    def test_curves(self):
        self.assertEqual(reader.read_curve("Grafica x^2 - 4 entre -5 y 5"), {"expression": "x^2 - 4", "a": -5.0, "b": 5.0, "given": True})
        self.assertFalse(reader.read_curve("Grafica la función f(x) = sen(x)")["given"])
        self.assertIsNone(reader.read_curve("Grafica x^2 entre hoy y mañana"))
        self.assertIsNone(reader.read_curve("Grafica las ventas"))


class Maths(unittest.TestCase):
    def test_values_match_known_results(self):
        s = mathlab.study("x^2 - 4", -5, 5)
        self.assertEqual([round(r, 9) for r in s["roots"]], [-2, 2])
        self.assertAlmostEqual(s["integral"], 250 / 3 - 40, places=8)
        self.assertAlmostEqual(mathlab.study("sin(x)", 0, math.pi)["integral"], 2, places=9)
        fn, _ = mathlab.compile_expr("-2^2 + 3x")
        self.assertEqual(fn(1.0), -1.0)  # the power goes before the sign, as in mathematics
        self.assertAlmostEqual(mathlab.compile_expr("2sen(x) + 1.5e-3")[0](math.pi / 2), 2.0015)

    def test_poles_are_not_roots_and_have_no_integral(self):
        s = mathlab.study("1/(x-0.3)", -1, 1)
        self.assertEqual((s["roots"], s["integral"]), ([], None))
        self.assertIsNone(mathlab.study("ln(x)", -1, 1)["integral"])
        self.assertEqual(mathlab.study("tan(x)", 1, 2)["roots"], [])

    def test_hostile_expressions(self):
        for bad in ("__import__('os')", "x.real", "9**9**9**9**9", "(lambda: 1)()", "y+1", "x if x else 1", "[x]", "x" * 300,
                    "open(x)", "1" + "+1" * 99, "", "x = 2", "sin(x, x)"):
            with self.subTest(bad), self.assertRaises(mathlab.MathError):
                mathlab.study(bad)


class Pace(unittest.TestCase):
    """Free limits: the allowance refills all the time, and a second free model takes over when the first is full."""

    def setUp(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test"}), mock.patch.object(chat, "_router", None):
            self.r = chat.router()
        self.now = 1000.0
        self.r.clock = lambda: self.now
        self.first, self.relief = self.r.providers[0], next(p for p in self.r.providers if p.name == "groq-relief")
        for name in ("OPENROUTER_API_KEY",):
            os.environ.pop(name, None)

    def test_refill(self):
        self.r.health["groq"].tokens = [(1000.0, 8000)]
        self.assertAlmostEqual(self.r._refill(self.first, 4000), 30.5)  # 4000 tokens come back in 30 s at 8000 a minute
        self.now = 1030.0
        self.assertEqual(self.r._refill(self.first, 4000), 0.0)

    def test_the_count_stated_by_the_provider_replaces_ours(self):
        self.r._learn(self.first, Exception("Rate limit reached on tokens per minute (TPM): Limit 8000, Used 7000, Requested 3000. Please try again in 15s."))
        self.assertAlmostEqual(self.r._refill(self.first, 3000), 15.5)

    def test_the_free_model_that_is_ready_first_answers(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test"}):
            self.r.health["groq"].tokens = [(1000.0, 8000)]
            self.assertIsNone(self.r._pace(self.first, 4000))
            self.assertEqual(self.r._pace(self.relief, 4000), 0.0)
            self.r.health["groq-relief"].tokens = [(1000.0, 6000)]
            self.assertAlmostEqual(self.r._pace(self.relief, 4000), 15.5)

    def test_a_momentary_limit_is_waited_out(self):
        waits, calls = [], []

        async def sleep(s):
            waits.append(s)
            self.now += s

        class Client:
            def __init__(self, p):
                self.chat = self.completions = self
                self.p = p

            async def create(self, **_):
                calls.append(self.p.name)
                if len(calls) < 3:
                    r = httpx.Response(429, headers={"retry-after": "4"}, request=httpx.Request("POST", "https://x"))
                    raise openai.RateLimitError("Request too large: tokens per minute (TPM): Limit 8000, Used 7000, Requested 4000", response=r, body=None)
                return mock.Mock(usage=None)
        self.r.factory, self.r.sleep, self.r._clients = Client, sleep, {}
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test"}):
            asyncio.run(self.r.create(messages=[{"role": "user", "content": "x"}]))
        self.assertEqual((sorted(calls[:2]), len(calls)), (["groq", "groq-relief"], 3))
        self.assertTrue(waits and all(0 < w <= 6 for w in waits), waits)

    def test_the_campaign_model_is_never_used(self):
        self.assertNotIn("openai/gpt-oss-120b", [p.model for p in self.r.providers])


class Worksheet(unittest.TestCase):
    PUMP = ({"rho": "1000 kg/m^3", "g": "9.81 m/s^2", "Q": "50 L/s", "H": "30 m", "nb": 0.75, "nm": 0.92, "t": "6000 h",
             "price": "2.5 MXN/kWh", "i": "8 %", "n": 10},
            [{"name": "P_eje", "expr": "rho*g*Q*H/nb", "unit": "kW"}, {"name": "P_el", "expr": "P_eje/nm", "unit": "kW"},
             {"name": "cost", "expr": "P_el*t*price", "unit": "MXN"}, {"name": "pv", "expr": "cost*(1-(1+i)^(-n))/i", "unit": "MXN"}])

    def test_a_chain_with_units_and_money(self):
        out = {r["name"]: r["value"] for r in worksheet.run(*self.PUMP)["steps"]}
        self.assertAlmostEqual(out["P_eje"], 19.62)
        self.assertAlmostEqual(out["P_el"], 21.326087, places=5)
        self.assertAlmostEqual(out["cost"], 319891.304, places=2)
        self.assertAlmostEqual(out["pv"], 319891.304 * (1 - 1.08 ** -10) / 0.08, places=1)

    def test_refuses_what_it_should(self):
        one = lambda expr, unit="", **v: worksheet.run(v or {"a": "2 m"}, [{"name": "r", "expr": expr, "unit": unit}])
        for expr in ("__import__('os')", "a.si", "a[0]", "(lambda: 1)()", "a if a else a", "10^10000", "9**9**9**9", "a + 1",
                     "1/0", "sqrt(0-1)", "exp(a)", "b", "'x'*9", "exp(9999)", "("):
            with self.subTest(expr), self.assertRaises(worksheet.SheetError):
                one(expr)
        with self.assertRaises(worksheet.SheetError):
            one("a", "kN")  # metres are not a force
        with self.assertRaises(worksheet.SheetError):
            worksheet.run({"a": "1 MXN/USD"}, [{"name": "r", "expr": "a", "unit": ""}])

    def test_assumed_values_are_named_and_the_reply_is_traced(self):
        sheet = worksheet.run(*self.PUMP)
        problem = "Una bomba mueve 50 L/s contra 30 m, eficiencias 0.75 y 0.92, 6000 h al año, 2.5 MXN/kWh, 10 años al 8 %"
        chat.mark_given(sheet, problem)
        self.assertEqual([v["name"] for v in sheet["values"] if not v["given"]], ["rho", "g"])
        content = [json.dumps(worksheet.content(sheet))]
        out = chat.grounding("Potencia 19.62 kW y 21.33 kW; costo **319,891 MXN**; valor presente 9,999,999 MXN", content, problem)
        self.assertEqual((out["quantities"], out["untraced"]), (4, ["9999999 MXN"]))

    def test_a_malformed_claim_does_not_reject_a_sound_calculation(self):
        raw = {"calc": "ac_power", "inputs": {"P": "21.33 kW", "V": "480 V", "pf": 0.86, "phases": 3}, "claims": {"I": 29.83, "P_motor": 21.33}}
        self.assertNotIn("claims", json.loads(chat.fair_claims(json.dumps(raw))))
        raw["claims"] = {"I": "50 A"}
        self.assertEqual(json.loads(chat.fair_claims(json.dumps(raw)))["claims"], {"I": "50 A"})  # a wrong claim still reaches AEGIS

    def test_a_missing_unit_names_every_bare_value(self):
        with self.assertRaisesRegex(worksheet.SheetError, "without a unit: Q, H, eta"):
            worksheet.run({"Q": 0.05, "H": 30, "eta": 0.75, "rho": "1000 kg/m^3"}, [{"name": "P", "expr": "rho*Q*H/eta", "unit": "W"}])
        self.assertEqual(worksheet.run({"pf": "0.86 {-}"}, [{"name": "r", "expr": "pf*2", "unit": "-"}])["steps"][0]["unit"], "")

    def test_an_earlier_result_is_not_an_assumption(self):
        first = worksheet.run({"V": "480 V", "I": "30 A"}, [{"name": "S", "expr": "V*I", "unit": "kW"}])
        second = worksheet.run({"S": "14.4 kW", "t": "7 h"}, [{"name": "E", "expr": "S*t", "unit": "kWh"}])
        chat.mark_given(second, "480 V y 30 A", [json.dumps(worksheet.content(first))])
        self.assertEqual([(v["given"], v.get("earlier", False)) for v in second["values"]], [(True, True), (False, False)])

    def test_a_refused_demand_for_a_tool_is_dropped(self):
        seen = []

        class Refuses:
            def __init__(self):
                self.chat = types.SimpleNamespace(completions=self)

            async def create(self, **request):
                seen.append(request["tool_choice"])
                if request["tool_choice"] == "required":
                    raise type("Glitch", (openai.APIError,), {"status_code": 503})("Tool choice is required, but model did not call a tool",
                                                                                  request=None, body=None)
                return "ok"
        with mock.patch.dict(os.environ, {"TEST_MODEL_KEY": "x"}):
            r = chat.Router([Provider("groq", "http://unused", "TEST_MODEL_KEY", "m")], budget=Budget(max_usd=0),
                            factory=lambda p: Refuses(), sleep=lambda s: asyncio.sleep(0), max_pace=40)
            out = asyncio.run(r.create(messages=[{"role": "user", "content": "x"}], tools=[], tool_choice="required"))
        self.assertEqual((out, seen), ("ok", ["required", "auto"]))

    def test_the_output_limit_of_the_relief_model_rests_it(self):
        with mock.patch.dict(os.environ, {"TEST_MODEL_KEY": "x"}):
            r = chat.Router([Provider("groq-relief", "http://unused", "TEST_MODEL_KEY", "m", tpm=8000)], budget=Budget(max_usd=0), clock=lambda: 100.0)
            r._learn(r.providers[0], Exception("Request too large on output tokens per minute (OTPM): Limit 1000, Requested 1257"))
        self.assertEqual((r.providers[0].tpm, r.health["groq-relief"].open_until), (8000, 125.0))

    def test_real_rejected_inputs_are_read(self):
        out = chat.tidy_inputs({"annual": "319890 MXN", "discount_pct": "8 %", "initial": "0 MXN", "years": "10 años", "note": "?", "pf": "0.86"})
        self.assertEqual(out, {"annual": 319890, "discount_pct": 8, "initial": 0, "years": 10, "pf": "0.86"})
        self.assertIsNotNone(chat.engine.calculate("lifecycle_cost", {k: v for k, v in out.items() if k != "pf"}))
        raw = json.dumps({"calc": "ac_power", "inputs": json.dumps({"I": "0", "P": "21.3 kW", "V": "480 V", "pf": "0.86", "pf_type": "?", "phases": "3"})})
        self.assertNotIn("pf_type", json.loads(chat.fair_claims(raw))["inputs"])
        sheet = worksheet.run({"P": "20 kW", "t": "6000 h/año", "n": "10 años", "c": "2.5 MXN/kWh"},
                              [{"name": "E", "expr": "P*t", "unit": "kWh/año"}, {"name": "C", "expr": "E*c*n", "unit": "MXN"}])
        self.assertEqual([round(x["value"]) for x in sheet["steps"]], [120000, 3000000])

    def test_units_are_completed_only_when_it_is_not_a_guess(self):
        real = {"EI": "0", "L": "7 m", "loads": [{"a": "0", "b": 7, "type": "udl", "w": "15 kN/m"}],
                "supports": [{"type": "pin", "x": "0"}, {"type": "roller", "x": "7"}]}  # as the model sent it
        self.assertEqual(chat.complete_units("beam", real), {"L": "7 m", "loads": [{"a": "0 m", "b": "7 m", "type": "udl", "w": "15 kN/m"}],
                                                             "supports": [{"type": "pin", "x": "0 m"}, {"type": "roller", "x": "7 m"}]})
        unknown = {"L": "7 m", "loads": [{"type": "point", "P": "4 kN", "x": "3"}]}
        self.assertEqual(chat.complete_units("beam", unknown)["loads"][0]["x"], "3")  # 3 what? it stays, and PTAH refuses it

    def test_an_empty_optional_input_is_dropped(self):
        self.assertEqual(json.loads(chat.fair_claims('{"calc": "beam", "inputs": {"L": "8 m", "EI": null}}'))["inputs"], {"L": "8 m"})

    def test_formulas_are_readable_in_reports(self):
        self.assertEqual(report._formula(r"P_{eje} = \frac{\rho g Q H}{\eta_{b}} = 19.62\;\text{kW}"), "P_eje = (ρ g Q H)/(η_b) = 19.62 kW")
        self.assertEqual(report._readable("---\n> Raíz $x = \\sqrt{3}$ y \\(a^{-n}\\), cuesta $50 y $60"), "Raíz x = √3 y a^-n, cuesta $50 y $60")

    def test_reports_calculate_the_sheet_again(self):
        values, steps = self.PUMP
        for fmt in ("docx", "xlsx"):
            data = report.conversation("Bomba", [{"role": "assistant", "text": "Listo", "sheets": [{"values": values, "steps": steps}]}], fmt)
            self.assertGreater(len(data), 2000)


class Grounding(unittest.TestCase):
    def test_decimal_commas_and_grouped_thousands(self):
        given = "19620 W, 21326.09 W, 29.83 A, 0.05 m^3/s, 319891.30 MXN y 12345 N"
        text = r"\(19\,620\;\text{W}\), 21 326,09 W, 29,83 A, \(0{,}05\;\text{m}^{3}/\text{s}\), 319 891,30 MXN y 12,345 N; pero 29,93 A"
        out = chat.grounding(text, [], given)
        self.assertEqual((out["quantities"], out["untraced"]), (7, []))  # 29.93 is within 0.6 % of 29.83
        self.assertEqual(chat.grounding("35,2 A", [], given)["untraced"], ["35.2 A"])

    def test_units_in_si_style_are_read(self):
        given = "15 kN/m, 91.875 kN*m, 9.81 m/s^2"
        for text in ("15 kN m⁻¹ y 91.875 kN m", r"\(15\,\text{kN}\,\text{m}^{-1}\) y \(91.875\ \text{kN m}\)", "9.81 m s⁻² y 92 kN⋅m"):
            out = chat.grounding(text, [], given)
            self.assertEqual((out["quantities"], out["untraced"]), (2, []), text)
        self.assertEqual(chat.grounding("15 kN m", [], given)["traced"], 0)  # a moment is not a load per metre

    def test_scientific_notation_is_read(self):
        given = "14715 W, 1000 kg/m^3, 0.002 m"
        text = r"\(\mathbf{1.4715\times10^4\;W}\), \(1000\;\frac{\text{kg}}{\text{m}^3}\), 1.47 × 10⁴ W y 2×10^-3 m"
        out = chat.grounding(text, [], given)
        self.assertEqual((out["quantities"], out["untraced"]), (4, []))
        self.assertEqual(chat.grounding("1.9 × 10⁴ W", [], given)["traced"], 0)

    def test_wrong_extremes_of_a_real_reply_are_caught(self):
        """The model gave 1.099 and 3.901 for this cubic on 2026-12-22 and called them verified."""
        problem = "Estudia f(x) = x^3 - 6x^2 + 11x - 6 entre 0 y 4"
        c = mathlab.study("x^3 - 6x^2 + 11x - 6", 0, 4)
        self.assertEqual(([e["kind"] for e in c["extrema"]], c["integral"]), (["max", "min"], 0.0))
        self.assertAlmostEqual(c["extrema"][0]["y"], 2 * math.sqrt(3) / 9, places=7)
        self.assertAlmostEqual(c["extrema"][1]["x"], 2 + math.sqrt(3) / 3, places=5)
        bad = chat.math_grounding("x1 = 1.422, x2 = 2.578; f(x1) = 1.099 y f(x2) = 3.901", [c], problem)
        self.assertEqual(bad["untraced"], ["1.099", "3.901"])
        good = chat.math_grounding("máximo 0.385 en 1.423; mínimo -0.3849 en 2.577", [c], problem)
        self.assertEqual((good["quantities"], good["untraced"]), (4, []))

    def test_poles_and_flat_lines_have_no_extremes(self):
        self.assertEqual(mathlab.study("1/x^2", -1, 1.1)["extrema"], [])
        self.assertEqual(mathlab.study("sin(x)^2 + cos(x)^2", 0, 5)["extrema"], [])

    def test_reads_latex_and_bold_and_document_quantities(self):
        text = r"Momento \(M = 91.875\;\text{kN}\cdot\text{m}\), carga **15 kN/m**, luz \(7\,{\rm m}\) y 99 kN"
        out = chat.grounding(text, [], "Carga: 15 kN/m. Luz 7 m. Momento 91.875 kN·m")
        self.assertEqual((out["quantities"], out["untraced"]), (4, ["99 kN"]))


class Experience(Base):
    def say(self, text, headers=None, **more):
        r = self.http.post("/api/chat", json={"messages": [{"role": "user", "content": text}], **more}, headers={**SID, **(headers or {})})
        self.assertEqual(r.status_code, 200, r.text)
        return sse(r.text)

    def test_solves_without_a_model_and_says_so(self):
        ev = self.say("Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?")
        final = dict(ev)["final"]
        self.assertEqual((final["mode"], final["verdict"], final["tokens"]), ("deterministic", "TRACED", 0))
        self.assertIn("**54 kN·m**", final["text"])
        self.assertIn("no tiene ahora un modelo", final["note"])
        self.assertEqual(final["cards"][0]["diagram"]["kind"], "beam")
        # what was streamed is exactly what the answer stores
        self.assertEqual([d for n, d in ev if n == "step"], final["steps"])
        self.assertEqual([s["phase"] for s in final["steps"]], ["receive", "classify", "select", "work", "verify", "verify", "answer"])
        self.assertEqual([s["module"] for s in final["steps"] if s["phase"] in ("work", "verify")], ["ATLAS", "AEGIS", "AMUN"])

    def test_curve_in_the_conversation(self):
        final = dict(self.say("Grafica x^2 - 4 entre -5 y 5"))["final"]
        self.assertEqual((final["verdict"], len(final["curves"]), len(final["curves"][0]["x"])), ("NUMERIC", 1, 241))

    def test_manual_specialists(self):
        final = dict(self.say("Analiza el costo de una viga", specialists=["MIDAS"]))["final"]
        self.assertTrue(final["plan"]["manual"])
        self.assertEqual(final["plan"]["agents"], ["HORUS CORE", "MIDAS", "AEGIS", "OSIRIS"])
        self.assertTrue(all(c["agent"] == "MIDAS" for c in final["plan"]["calculators"]))
        r = self.http.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}], "specialists": ["ZEUS"]})
        self.assertEqual(r.status_code, 422)

    def test_documents_are_read_and_cited_in_the_trace(self):
        doc = {"name": "memoria.txt", "data": base64.b64encode("La luz de la viga V-1 es de 6 m.".encode()).decode()}
        final = dict(self.say("¿Cuál es la luz de la viga V-1?", documents=[doc]))["final"]
        self.assertEqual(final["sources"][0]["path"], "memoria.txt")
        self.assertEqual({"ANUBIS", "THOTH"} - {s["module"] for s in final["steps"]}, set())

    def test_model_run_leaves_a_trace_with_the_full_result(self):
        head = self.operator()
        args = {"calc": "beam", "inputs": {"L": "6 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
                                           "loads": [{"type": "udl", "w": "10 kN/m"}]}}
        self.model([[chunk(calls=[call("ptah_calc", args)]), chunk(finish="tool_calls")],
                    [chunk("El momento es $45\\ \\text{kN·m}$."), chunk(finish="stop")]])
        final = dict(self.say("viga", head, space="engineering"))["final"]
        self.assertEqual(final["verdict"], "TRACED")
        self.assertEqual(final["cards"][0]["request"]["calc"], "beam")
        self.assertEqual([s["module"] for s in final["steps"]],
                         ["HORUS CORE", "HORUS CORE", "ORACLE", "HORUS CORE", "ATLAS", "AEGIS", "AMUN", "HORUS CORE", "AMUN", "HORUS CORE"])
        self.assertIn("L: 6 m", final["cards"][0]["assumed"])  # the message only said "viga"
        self.assertTrue(all(s["state"] != "running" for s in final["steps"]))

    def test_without_quota_the_engine_answers_at_once(self):
        head = self.operator()
        fake = self.model([])
        asked = []

        async def spent(**request):
            asked.append(1)
            raise openai.RateLimitError("Rate limit reached for model `m` on tokens per day (TPD): Limit 200000, Used 199000, Requested 3000. Please try again in 14m24s.",
                                        response=httpx.Response(429, request=httpx.Request("POST", "https://x")), body=None)
        fake.create = spent
        chat._router = chat.Router([Provider("groq", "http://unused", "TEST_MODEL_KEY", "test-model")], budget=Budget(max_usd=0), factory=lambda p: fake)
        t0 = time.monotonic()
        final = dict(self.say(SLAB_TEXT + " FSR 1.65. IVA 16 %.", head))["final"]
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual((len(asked), final["mode"], final["reason"], final["verdict"]), (1, "deterministic", "quota", "TRACED"))
        for shown in ("**1,346.56 MXN/m2**", "**161,587.59 MXN**", "**187,441.60 MXN**"):
            self.assertIn(shown, final["text"])
        self.assertEqual(final["cards"][0]["job"], {"currency": "MXN", "wage_factor": 1.65, "vat_pct": 16.0, "quantity": 120.0})

    def test_a_calculation_survives_a_model_that_does_not_answer(self):
        head = self.operator()
        fake = self.model([[chunk(calls=[call("ptah_calc", {"calc": "apu_matrix", "inputs": {**SLAB, "productivity": "15 m²"}})]), chunk(finish="tool_calls")]])
        first = fake.create

        async def then_silence(**request):
            if not fake.turns:
                raise openai.APITimeoutError(httpx.Request("POST", "https://x"))
            return await first(**request)
        fake.create = then_silence
        with mock.patch.object(chat.harness.asyncio, "sleep", mock.AsyncMock()):
            final = dict(self.say(SLAB_TEXT + " FSR 1.65. IVA 16 %.", head))["final"]
        for shown in ("**1,346.56 MXN/m2**", "**161,587.59 MXN**", "**187,441.60 MXN**"):
            self.assertIn(shown, final["text"])
        self.assertEqual((final["verdict"], final["cards"][0]["assumed"]), ("TRACED", []))
        self.assertEqual(final["cards"][0]["job"], {"currency": "MXN", "wage_factor": 1.65, "vat_pct": 16.0, "quantity": 120.0})
        self.assertIn("no terminó de redactar", final["note"])

    def test_a_budget_added_in_the_head_is_corrected(self):
        head = self.operator()
        self.model([[chunk(calls=[call("ptah_calc", {"calc": "apu_matrix", "inputs": SLAB})]), chunk(finish="tool_calls")],
                    [chunk("Total: 141,084.79 MXN."), chunk(finish="stop")],  # what a real run wrote
                    [chunk("Total: 142,084.77 MXN."), chunk(finish="stop")]])
        final = dict(self.say(SLAB_TEXT, head))["final"]
        self.assertEqual((final["text"], final["verdict"]), ("Total: 142,084.77 MXN.", "TRACED"))
        self.assertIn("Pide corregir importes", [s["title"] for s in final["steps"]])
        self.assertAlmostEqual(final["sheets"][0]["steps"][-1]["value"], 142084.773435, 4)

    def test_the_model_can_study_a_function(self):
        head = self.operator()
        self.model([[chunk(calls=[call("math_study", {"expression": "x^2-4", "a": 0, "b": 5})]), chunk(finish="tool_calls")],
                    [chunk("La raíz es 2."), chunk(finish="stop")]])
        final = dict(self.say("raíz de x^2-4", head))["final"]
        self.assertEqual((final["verdict"], final["curves"][0]["roots"]), ("NUMERIC", [2.0]))

    def test_modules_are_measured_and_spaces_are_honest(self):
        agents = {a["id"]: a for a in self.http.get("/api/agents").json()["agents"]}
        self.assertEqual((agents["PTAH"]["checks_passed"], len(agents["PTAH"]["tools"])), (27, 27))
        for name in ("AEGIS", "AMUN", "ANUBIS", "ORACLE", "OSIRIS", "THOTH"):
            self.assertEqual((agents[name]["state"], agents[name]["kind"]), ("ready", "deterministic"), agents[name]["failures"])
        got = self.http.get("/api/spaces").json()["spaces"]
        self.assertEqual({s["id"] for s in got}, set(spaces.SPACES))
        for c in (c for s in got for c in s["capabilities"]):
            self.assertEqual(c["available"], c["state"] == "ready")  # no model here
        self.assertTrue(set(chat.WORKERS) <= set(chat.SPECIALISTS))

    def test_conversation_reports_recalculate(self):
        calc = {"calc": "ac_power", "inputs": {"phases": 3, "V": "480 V", "I": "125 A", "pf": 0.86}}
        body = {"title": "Prueba", "messages": [{"role": "user", "text": "=2+2"}, {
            "role": "assistant", "text": "# Potencia\n\n- **89 kW**\n\n| a | b |\n|---|---|\n| 1 | 2 |", "calcs": [calc]}]}
        word = self.http.post("/api/report/conversation", json={**body, "format": "docx"})
        self.assertEqual(word.status_code, 200, word.text[:200])
        self.assertIn("Potencia CA", ooxml.read_docx(word.content)["text"])
        book = self.http.post("/api/report/conversation", json={**body, "format": "xlsx"})
        self.assertEqual(book.status_code, 200, book.text[:200])
        self.assertEqual([s["name"] for s in ooxml.read_xlsx(book.content)["sheets"]], ["1 ac_power", "Consulta", "Verificación"])
        self.assertEqual(json.loads(book.headers["x-horus-integrity"])["sha256"], hashlib.sha256(book.content).hexdigest())
        self.assertEqual(self.http.post("/api/report/conversation", json={"title": "x", "messages": []}).status_code, 422)

    def test_traffic_is_counted_without_unknown_paths(self):
        self.http.get("/api/health")
        self.http.get("/api/nope")
        routes = [t["route"] for t in self.http.get("/api/metrics").json()["traffic"]]
        self.assertIn("GET /api/health", routes)
        self.assertFalse(any("nope" in r for r in routes))


def jwt(**claims):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{part({'alg': 'none'})}.{part(claims)}.x"


class FakeSupabase:
    """The parts of Supabase the API calls, with the shapes its documentation gives."""

    def __init__(self):
        self.rows, self.used, self.seen = {}, 0, []
        self.token = jwt(sub="u1", exp=time.time() + 3600)

    def __call__(self, request):
        path, token = request.url.path, request.headers.get("authorization", "")[7:]
        self.seen.append((request.method, path, token))
        body = json.loads(request.content) if request.content else {}
        session = {"access_token": self.token, "refresh_token": "r1", "user": {"id": "u1", "email": "ana@example.com"}}
        if path == "/auth/v1/signup":
            return httpx.Response(200, json={"id": "u1"})
        if path == "/auth/v1/token":
            good = body.get("password") == "correct-horse" or body.get("refresh_token") == "r1"
            return httpx.Response(200, json=session) if good else httpx.Response(400, json={"error_code": "invalid_credentials"})
        if token != self.token:
            return httpx.Response(401, json={})
        if path == "/auth/v1/user":
            return httpx.Response(200, json=session["user"])
        if path == "/auth/v1/logout":
            return httpx.Response(204)
        if path == "/rest/v1/rpc/take_message":
            self.used += 1
            return httpx.Response(200, json=self.used <= body["allowed"])
        if request.method == "POST":
            self.rows[body["id"]] = body
            return httpx.Response(201)
        if request.method == "DELETE":
            self.rows.pop(request.url.params["id"][3:], None)
            return httpx.Response(204)
        want = request.url.params.get("id")
        return httpx.Response(200, json=[r for k, r in self.rows.items() if want in (None, f"eq.{k}")])


CID = "0b0e8f6e-3f3c-4b7e-9a61-0d0f6f3c2a11"


class Accounts(Base):
    def setUp(self):
        super().setUp()
        for k in ("SUPABASE_URL", "SUPABASE_ANON_KEY"):
            os.environ.pop(k, None)

    def turn_on(self):
        os.environ.update(SUPABASE_URL="https://demo.supabase.co", SUPABASE_ANON_KEY=jwt(role="anon"))
        fake = FakeSupabase()
        p = mock.patch.object(accounts, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake)))
        p.start()
        self.addCleanup(p.stop)
        return fake

    def login(self):
        return self.http.post("/api/account/login", json={"email": "ana@example.com", "password": "correct-horse"})

    def test_off_without_settings_and_never_with_a_service_key(self):
        self.assertEqual(self.http.get("/api/account").json(), {"configured": False, "user": None})
        self.assertEqual(self.login().status_code, 503)
        for key in (jwt(role="service_role"), "sb_secret_abc"):
            os.environ.update(SUPABASE_URL="https://demo.supabase.co", SUPABASE_ANON_KEY=key)
            self.assertFalse(accounts.configured())

    def test_session_lives_in_httponly_cookies(self):
        fake = self.turn_on()
        r = self.login()
        self.assertEqual(r.json()["user"], {"email": "ana@example.com"})
        self.assertNotIn(fake.token, r.text)
        for c in r.headers.get_list("set-cookie"):
            self.assertIn("HttpOnly", c)
            self.assertIn("SameSite=lax", c)
        self.assertEqual(self.http.get("/api/account").json()["user"], {"email": "ana@example.com"})
        self.http.delete("/api/account")
        self.assertIsNone(self.http.get("/api/account").json()["user"])

    def test_wrong_password_and_confirmation(self):
        self.turn_on()
        bad = self.http.post("/api/account/login", json={"email": "ana@example.com", "password": "wrong-password"})
        self.assertEqual((bad.status_code, "set-cookie" in bad.headers), (401, False))
        new = self.http.post("/api/account/signup", json={"email": "ana@example.com", "password": "correct-horse"})
        self.assertTrue(new.json()["confirm"])
        self.assertEqual(self.http.post("/api/account/admin", json={"email": "a@b.co", "password": "x" * 12}).status_code, 422)

    def test_the_confirmation_link_comes_back_to_this_site(self):
        fake, seen = self.turn_on(), []
        real = fake.__call__
        with mock.patch.object(accounts, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(lambda r: (seen.append(r.url), real(r))[1]))):
            for origin in ("https://horus-ia-v8.example.app", "http://localhost:3000", "https://evil.example/path?x=1", "javascript:alert(1)", None):
                self.http.post("/api/account/signup", json={"email": "ana@example.com", "password": "correct-horse"}, headers={"origin": origin} if origin else {})
        self.assertEqual([u.params.get("redirect_to") for u in seen], ["https://horus-ia-v8.example.app/consulta", "http://localhost:3000/consulta", None, None, None])

    def test_an_expired_session_is_renewed(self):
        fake = self.turn_on()
        self.http.cookies.set("horus_at", jwt(sub="u1", exp=1), path="/api")
        self.http.cookies.set("horus_rt", "r1", path="/api")
        r = self.http.get("/api/account")
        self.assertEqual(r.json()["user"], {"email": "ana@example.com"})
        self.assertIn(fake.token, " ".join(r.headers.get_list("set-cookie")))

    def test_conversations_use_the_persons_own_token(self):
        fake = self.turn_on()
        body = {"title": "Viga", "space": "general", "updated": 5, "body": {"messages": []}}
        self.assertEqual(self.http.put(f"/api/conversations/{CID}", json=body).status_code, 401)
        self.login()
        self.assertEqual(self.http.put(f"/api/conversations/{CID}", json=body).status_code, 200)
        self.assertEqual(self.http.get("/api/conversations").json()["conversations"][0]["title"], "Viga")
        self.assertEqual(self.http.get(f"/api/conversations/{CID}").json()["updated"], 5)
        self.assertTrue(all(t == fake.token for _, path, t in fake.seen if path.startswith("/rest/")))
        self.assertEqual(self.http.get("/api/conversations/x&select=*").status_code, 422)
        self.http.delete(f"/api/conversations/{CID}")
        self.assertEqual(self.http.get(f"/api/conversations/{CID}").status_code, 404)

    def test_members_have_a_daily_allowance(self):
        fake = self.turn_on()
        ask = {"messages": [{"role": "user", "content": "hola"}]}
        self.model([[chunk("Hola."), chunk(finish="stop")]])
        self.assertEqual(dict(sse(self.http.post("/api/chat", json=ask).text))["final"]["reason"], "needs_access")
        self.login()
        self.assertEqual(dict(sse(self.http.post("/api/chat", json=ask).text))["final"]["mode"], "model")
        fake.used = 1000
        self.assertEqual(dict(sse(self.http.post("/api/chat", json=ask).text))["final"]["reason"], "allowance")

    def test_a_forged_cookie_is_a_visitor(self):
        self.turn_on()
        self.model([])
        self.http.cookies.set("horus_at", jwt(sub="u1", exp=time.time() + 999, role="authenticated"), path="/api")
        self.assertFalse(self.http.get("/api/me").json()["can_chat"])


if __name__ == "__main__":
    unittest.main()
