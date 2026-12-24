"""The modules of V9 on every reference project: the weeks add up to the budget, and the drawings, opened by a reader that is not ours, measure what the plan measures."""
import io
import json
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests", "reference")]
try:
    import reportlab  # noqa: F401  pylint: disable=unused-import
except ImportError as exc:
    raise unittest.SkipTest(f"needs the packages of the API: {exc}") from exc
from amonra import i18n  # noqa: E402  pylint: disable=wrong-import-position
from amonra.project import brief, comparison, elevations, files, scenarios, takeoff  # noqa: E402  pylint: disable=wrong-import-position
from amonra.project.run import execute  # noqa: E402  pylint: disable=wrong-import-position
from make import SPECS  # noqa: E402  pylint: disable=wrong-import-position

RUNS = {k: execute(v) for k, v in SPECS.items()}


class CashFlow(unittest.TestCase):
    def test_the_weeks_add_up_to_the_budget(self):
        for name, r in RUNS.items():
            with self.subTest(name):
                c = r["cashflow"]
                self.assertEqual(round(sum(w["amount"] for w in c["weeks"]), 2), r["budget"]["total"])
                self.assertEqual(c["weeks"][-1]["cumulative"], r["budget"]["total"])
                self.assertEqual((c["weeks"][0]["from_day"], c["weeks"][-1]["to_day"]), (1, r["schedule"]["days"]))
                self.assertTrue(all(w["amount"] > 0 for w in c["weeks"]))

    def test_a_week_costs_what_its_activities_cost(self):
        r = RUNS["defaults"]
        amount = {i["id"]: i["amount"] for i in r["budget"]["items"]}
        spent = 0.0
        for a in r["schedule"]["activities"]:  # the third week again, activity by activity
            days = len([d for d in range(12, 18) if a["start"] <= d < a["end"]])
            spent += days / a["days"] * sum(p["share"] * amount[p["item"]] for p in a["parts"])
        spent += amount["campo"] * 6 / r["schedule"]["days"]
        self.assertAlmostEqual(r["cashflow"]["weeks"][2]["amount"], spent, delta=0.011)


class SingleLine(unittest.TestCase):
    def test_loads_and_protections(self):
        for name, r in RUNS.items():
            with self.subTest(name):
                d, e = r["single_line"], r["design"]["electric"]
                self.assertAlmostEqual(sum(c["va"] for c in d["circuits"]) - 750 / 0.85, e["installed_va"], delta=2)
                for c in d["circuits"]:
                    self.assertAlmostEqual(c["amps"], c["va"] / 127, delta=0.02)
                    self.assertLessEqual(c["amps"], c["breaker"])
                    self.assertLessEqual(c["breaker"], c["ampacity"])
                self.assertEqual(d["main"]["breaker"], e["breaker"])


class Elevations(unittest.TestCase):
    def test_every_check_passes_and_no_alert_is_added(self):
        for name, r in RUNS.items():
            with self.subTest(name):
                self.assertEqual([c for m in ("cashflow", "single_line", "elevations", "takeoff", "risk") for c in r[m]["checks"] if c["state"] != "ok"], [])
                self.assertEqual({t["state"] for t in r["tasks"][-5:]}, {"done"})

    def test_a_facade_is_seen_from_outside(self):
        plan = {"thickness": 0.2, "levels": 1, "width": 10, "depth": 6, "walls": [
            {"id": a, "level": 1, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "bearing": True, "exterior": True} for a, x1, y1, x2, y2 in (("f", 0, 0, 10, 0), ("b", 0, 6, 10, 6), ("l", 0, 0, 0, 6), ("r", 10, 0, 10, 6))],
            "openings": [{"kind": "ventana", "wall": w, "room": "", "level": 1, "at": 1.0, "w": 1.0, "h": 1.0, "sill": 1.0} for w in "fblr"]}
        starts = {k: next(s for s in elevations.facade({"height": 2.5}, plan, 0.2, k)["shapes"] if s[0] == "ventana")[1] for k, _ in elevations.SIDES}
        self.assertEqual(starts, {"frente": 0.5, "fondo": 8.5, "izquierda": 4.5, "derecha": 0.5})  # the back and the left run the other way

    def test_the_cut_never_runs_inside_a_wall(self):
        for name, r in RUNS.items():
            for c, own in zip(r["elevations"]["sections"], "xy"):
                for m in r["plan"]["walls"]:
                    if m[own + "1"] == m[own + "2"]:
                        self.assertGreater(abs(m[own + "1"] - c["at"]), r["plan"]["thickness"] / 2, name)


class TakeOff(unittest.TestCase):
    def test_every_item_of_the_budget_is_measured_and_agrees(self):
        for name, r in RUNS.items():
            with self.subTest(name):
                amounts = {i["id"]: i["quantity"] for i in r["budget"]["items"]}
                self.assertEqual([i["id"] for i in r["takeoff"]["items"]], list(amounts))
                for i in r["takeoff"]["items"]:
                    measured = sum(math.prod(v for v in x[2:7] if v is not None) for x in i["rows"])
                    self.assertAlmostEqual(measured, amounts[i["id"]], delta=0.01 + 3e-4 * amounts[i["id"]], msg=i["id"])

    def test_a_lost_wall_is_noticed(self):
        r = RUNS["two_storeys"]
        plan = {**r["plan"], "walls": r["plan"]["walls"][1:], "openings": [o for o in r["plan"]["openings"] if o["wall"] != r["plan"]["walls"][0]["id"]]}
        again = takeoff.build(r["spec"], plan, r["design"], r["budget"], r["schedule"]["weeks"])
        self.assertIn("falla", {c["state"] for c in again["checks"]})


class Risks(unittest.TestCase):
    def test_the_effects_are_those_of_another_calculation(self):
        """Dearer wages, the soil and a dearer supply, calculated here with the whole project and not with the register's shortcut."""
        for name in ("defaults", "two_storeys", "brick_medium"):
            r = RUNS[name]
            by = {i["id"]: i for i in r["risk"]["items"]}
            soft = execute({**SPECS[name], "soil_kpa": max(40.0, round(r["spec"]["soil_kpa"] * 0.7, 1))})
            self.assertAlmostEqual(by["suelo"]["cost"], soft["budget"]["total"] - r["budget"]["total"], delta=0.02)
            self.assertEqual(by["suelo"]["days"], soft["schedule"]["days"] - r["schedule"]["days"])

    def test_scores_reserve_and_order(self):
        for name, r in RUNS.items():
            with self.subTest(name):
                k = r["risk"]
                self.assertTrue(all(i["score"] == i["chance"] * i["impact"] and 1 <= i["chance"] <= 5 and 1 <= i["impact"] <= 5 for i in k["items"]))
                self.assertEqual([i["score"] for i in k["items"]], sorted((i["score"] for i in k["items"]), reverse=True))
                self.assertAlmostEqual(k["reserve"], sum(k["chance"][str(i["chance"])] * max(0, i["cost"] or 0) for i in k["items"] if i["id"] not in ("dinero", "insumo")), delta=0.03)
                pending = next(i for i in k["items"] if i["id"] == "estructura")
                self.assertEqual((pending["level"], pending["cost"]), ("crítico", None))  # never says that the structure is safe

    def test_a_budget_that_is_not_enough_is_a_risk(self):
        r = execute({**SPECS["defaults"], "budget": 300_000})
        short = next(i for i in r["risk"]["items"] if i["id"] == "dinero")
        self.assertEqual(short["level"], "crítico")
        self.assertAlmostEqual(short["cost"], r["budget"]["total"] - 300_000, delta=0.01)


class NewFiles(unittest.TestCase):
    def test_take_off_and_risks_pass_their_checks_in_both_languages(self):
        for lang in ("es", "en"):
            token = i18n.use(lang)
            try:
                for fmt in ("takeoff", "takeoff_csv", "risk_matrix", "xlsx"):
                    data, seal, _ = files.write(SPECS["two_storeys"], {}, fmt, 1)
                    self.assertEqual(seal["passed"], seal["of"], (fmt, lang))
                    self.assertGreater(len(data), 5000)
            finally:
                i18n.reset(token)


class Comparison(unittest.TestCase):
    """The scenario comparison as a file: the figures are those of the complete runs, whatever the page said."""
    VARIANTS = [{"name": "Losa maciza", "change": {"roof": "maciza"}}, {"name": "Imposible", "change": {"area": 400}}]

    def test_both_formats_carry_the_totals_of_the_runs(self):
        spec = SPECS["two_storeys"]
        got = scenarios.compare(spec, self.VARIANTS)
        for lang in ("es", "en"):
            token = i18n.use(lang)
            try:
                for fmt in comparison.FORMATS:
                    data, seal, name = comparison.write(spec, self.VARIANTS, fmt)
                    self.assertEqual((seal["passed"], name.endswith(f"{'scenarios' if lang == 'en' else 'escenarios'}.{fmt}")), (seal["of"], True))
                    self.assertGreater(len(data), 5000)
            finally:
                i18n.reset(token)
        text = " ".join(p.extract_text() for p in __import__("pypdf").PdfReader(io.BytesIO(comparison.write(spec, self.VARIANTS, "pdf")[0])).pages)
        self.assertIn(f"${got[1]['summary']['total']:,.2f}", text)
        self.assertIn("Imposible", text)

    def test_a_change_outside_the_scenarios_is_refused(self):
        with self.assertRaises(brief.BriefError):
            comparison.write(SPECS["two_storeys"], [{"name": "x", "change": {"name": "otro"}}], "pdf")


class EnglishReport(unittest.TestCase):
    def test_no_spanish_is_left_in_the_calculation_report(self):
        import re
        from pypdf import PdfReader
        token = i18n.use("en")
        try:
            data = files.write(SPECS["two_storeys"], {}, "pdf", 1)[0]
        finally:
            i18n.reset(token)
        text = re.sub(r"Cuántos Materiales", "", " ".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages))
        self.assertEqual(sorted(set(re.findall(r"\b(?:Resultados?|Datos|Nivel|Riesgos?|Muros?|Losa|Costo|según|para|con|los|las|del|una?)\b", text))), [])


class InternalError(unittest.TestCase):
    def test_an_unexpected_error_speaks_the_chosen_language_and_hides_its_cause(self):
        import asyncio
        from starlette.requests import Request
        from amonra import app
        ask = lambda lang: asyncio.run(app.crash(Request({"type": "http", "headers": [(b"x-horus-lang", lang)], "query_string": b""}), RuntimeError("secret"))).body.decode()
        self.assertIn("Internal error", ask(b"en"))
        self.assertIn("Error interno", ask(b"es"))
        self.assertNotIn("secret", ask(b"en"))


class ForeignReader(unittest.TestCase):
    """ezdxf is another program: it has none of our code."""

    def setUp(self):
        try:
            import ezdxf  # pylint: disable=import-outside-toplevel
        except ImportError:
            self.skipTest("ezdxf is not installed")
        self.read = lambda data: ezdxf.read(io.StringIO(data.decode("ascii")))

    def test_the_drawings_measure_what_the_plan_measures(self):
        for name, r in RUNS.items():
            with self.subTest(name):
                doc = self.read(files.write(SPECS[name], {}, "elevations_dxf", 1)[0])
                self.assertEqual(doc.audit().errors, [])
                boxes = {}
                for e in doc.modelspace().query("POLYLINE"):
                    pts = [v.dxf.location for v in e.vertices]
                    boxes.setdefault(e.dxf.layer, []).append((max(p.x for p in pts) - min(p.x for p in pts), max(p.y for p in pts) - min(p.y for p in pts), max(p.y for p in pts)))
                plan, outside = r["plan"], {m["id"] for m in r["plan"]["walls"] if m["exterior"]}
                high = plan["levels"] * (r["spec"]["height"] + r["design"]["slab"]["thickness_cm"] / 100)
                self.assertAlmostEqual(max(b[2] for b in boxes["LOSA"]), high, 3)
                wide = sorted({round(b[0], 3) for b in boxes["LOSA"]})
                self.assertEqual(wide, sorted({round(plan[k] + plan["thickness"], 3) for k in ("width", "depth")}))
                for layer, kind in (("VENTANA", True), ("PUERTA", False)):
                    drawn = sorted((round(b[0], 3), round(b[1], 3)) for b in boxes.get(layer, []))
                    for o in plan["openings"]:
                        if o["wall"] in outside and (o["kind"] == "ventana") is kind:
                            self.assertIn((round(o["w"], 3), round(o["h"], 3)), drawn)
                self.assertAlmostEqual(max(b[0] for b in boxes["CIMENTACION"]), r["design"]["foundation"]["width"], 3)

    def test_the_other_drawings_open_too(self):
        for fmt in ("dxf", "single_line_dxf"):
            for lang in ("es", "en"):
                token = i18n.use(lang)
                try:
                    doc = self.read(files.write(SPECS["two_storeys"], {}, fmt, 1)[0])
                finally:
                    i18n.reset(token)
                self.assertEqual(doc.audit().errors, [])
                self.assertGreater(len(doc.modelspace()), 30)


class Written(unittest.TestCase):
    def test_the_csv_adds_up_and_carries_the_dates(self):
        import csv  # pylint: disable=import-outside-toplevel
        data, *_ = files.write({**SPECS["defaults"], "start": "2027-02-01"}, {}, "cashflow", 1)
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        self.assertEqual(round(sum(float(x["gasto_mxn"]) for x in rows), 2), RUNS["defaults"]["budget"]["total"])
        self.assertEqual([rows[0]["inicia"], rows[1]["inicia"]], ["2027-02-01", "2027-02-08"])

    def test_the_result_is_plain_json(self):
        json.dumps({k: RUNS["defaults"][k] for k in ("cashflow", "single_line", "elevations", "takeoff", "risk")})


if __name__ == "__main__":
    unittest.main()
