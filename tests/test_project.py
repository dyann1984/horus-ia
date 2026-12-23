"""HORUS projects: reading a request, the plan, the design, the budget, the programme, the alternatives and the files."""
import json
import random
import unittest

try:
    import docx  # noqa: F401
    import reportlab  # noqa: F401
    import xlsxwriter  # noqa: F401
except ImportError:  # the PLE entry's environment has no web dependencies
    raise unittest.SkipTest("requirements-api.txt is not installed") from None

from amonra import engine  # noqa: E402
from amonra.project import brief, costs, demo, disciplines, files, layout, prices, run, scenarios, schedule
from ptah import CALCS

EXAMPLE = "Necesito construir una vivienda de 120 m² en México. Genera el anteproyecto, cuantificación de materiales, presupuesto y cronograma"


class Brief(unittest.TestCase):
    def test_the_example_of_the_mission(self):
        a = brief.analyse(EXAMPLE)
        self.assertEqual((a["said"]["area"], a["said"]["place"], a["deliverables"]), (120, "México", ["anteproyecto", "cantidades", "presupuesto", "cronograma"]))
        self.assertIn("lot_width", [q["key"] for q in a["questions"]])
        self.assertIsNone(a["spec"]["budget"])  # nobody gave one, so there is none

    def test_what_is_written_is_read(self):
        got = brief.read("Casa de dos pisos con 4 recámaras y 3 baños en terreno de 20 x 8, Tecámac, presupuesto de 1.8 millones, losa maciza y tabique")
        self.assertEqual(got, {"levels": 2, "bedrooms": 4, "bathrooms": 3, "lot_width": 8, "lot_depth": 20, "budget": 1_800_000, "place": "Tecámac", "roof": "maciza", "wall": "tabique"})
        self.assertEqual(brief.read("casa de 90 metros cuadrados, 1,200,000 pesos de presupuesto").get("area"), 90)
        self.assertEqual(brief.read("suelo de 8 ton/m2 para una casa de 100 m2")["soil_kpa"], 78.5)

    def test_other_buildings_are_not_faked(self):
        a = brief.analyse("Diseña una bodega de 500 m2")
        self.assertFalse(a["supported"])
        self.assertIsNone(a["spec"])

    def test_wrong_data_are_refused(self):
        for bad in ({"area": 5}, {"area": float("nan")}, {"levels": 1.5}, {"wall": "oro"}, {"prices": {"cemento": -1}}, {"prices": {"x": 1}}, {"nope": 1}, {"start": "ayer"}, {"area": True}):
            with self.assertRaises(brief.BriefError, msg=bad):
                brief.normal(bad)


class Plan(unittest.TestCase):
    def test_rooms_fill_the_plan_without_overlap(self):
        rnd, built = random.Random(7), 0
        for _ in range(300):
            s = brief.normal({"area": rnd.randint(45, 400), "levels": rnd.randint(1, 2), "bedrooms": rnd.randint(1, 5), "bathrooms": rnd.randint(1, 4), "lot_width": rnd.choice([None, 5, 7, 10])})
            try:
                p = layout.build(s)
            except layout.LayoutError:
                continue
            built += 1
            for level in range(1, p["levels"] + 1):
                rooms = [r for r in p["rooms"] if r["level"] == level]
                self.assertAlmostEqual(sum(r["w"] * r["d"] for r in rooms), p["footprint"], delta=0.02)
                for i, a in enumerate(rooms):
                    self.assertTrue(-1e-3 <= a["x"] and a["x"] + a["w"] <= p["width"] + 1e-3 and a["y"] + a["d"] <= p["depth"] + 1e-3)
                    for b in rooms[i + 1:]:
                        over = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]), min(a["y"] + a["d"], b["y"] + b["d"]) - max(a["y"], b["y"])
                        self.assertFalse(over[0] > 1e-3 and over[1] > 1e-3, (a, b))
            walls = [(w["level"], w["x1"], w["y1"], w["x2"], w["y2"]) for w in p["walls"]]
            self.assertEqual(len(walls), len(set(walls)))  # a wall counted twice would be paid twice
            by = {w["id"]: w for w in p["walls"]}
            for o in p["openings"]:
                size = run.length(by[o["wall"]])
                self.assertTrue(o["at"] - o["w"] / 2 >= -1e-6 and o["at"] + o["w"] / 2 <= size + 1e-6, o)
            doors = {(o["room"], o["level"]) for o in p["openings"] if o["kind"].startswith("puerta")}
            for r in p["rooms"]:
                if r["kind"] not in ("pasillo", "escalera"):
                    self.assertIn((r["name"], r["level"]), doors)
        self.assertGreater(built, 200)

    def test_bearing_walls_are_stacked(self):
        p = layout.build(brief.normal({"area": 140, "levels": 2, "bedrooms": 4, "bathrooms": 3}))
        lines = lambda lv: {(w["x1"], w["x2"]) for w in p["walls"] if w["level"] == lv and w["bearing"] and w["x1"] == w["x2"]}
        self.assertEqual(lines(1), lines(2))

    def test_what_does_not_fit_is_said(self):
        s = brief.normal({"area": 150, "lot_width": 7, "lot_depth": 12})
        found = {t: state for state, t, _ in layout.review(layout.build(s), s)}
        self.assertEqual((found["Fondo del terreno"], found["Ventanas en colindancia"]), ("falla", "aviso"))
        with self.assertRaises(layout.LayoutError):
            layout.build(brief.normal({"area": 45, "bedrooms": 5, "bathrooms": 4}))


class Execution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = []
        cls.r = run.execute(brief.analyse(EXAMPLE)["spec"], {"area": "texto"}, lambda e, d: cls.events.append((e, dict(d))))

    def test_every_task_ran_after_what_it_needs(self):
        order = [t["id"] for t in self.r["tasks"]]
        self.assertEqual(order, list(run.TASKS))
        for t in self.r["tasks"]:
            self.assertIn(t["state"], ("done", "warn"))
            self.assertTrue(all(order.index(a) < order.index(t["id"]) for a in t["after"]))
        for h in self.r["handoffs"]:  # nothing is said to be handed over unless the receiver depends on the sender
            self.assertIn(h["from"], run.TASKS[h["to"]][2])
        self.assertEqual(sum(e == "task" and d["state"] == "running" for e, d in self.events), len(run.TASKS))

    def test_the_total_by_two_routes(self):
        r = self.r
        rows, table = costs.catalogue(r["spec"], r["design"]), r["prices"]
        other = costs.second_route(rows, r["spec"], table, r["budget"]["items"][-1]["quantity"])[0]
        self.assertAlmostEqual(other / r["budget"]["total"], 1, delta=1e-4)
        self.assertAlmostEqual(sum(i["amount"] for i in r["budget"]["items"]), r["budget"]["total"], places=2)
        self.assertAlmostEqual(sum(c["amount"] for c in r["budget"]["chapters"]), r["budget"]["total"], places=2)

    def test_hand_calculations(self):
        d, p = self.r["design"], self.r["plan"]
        az = d["slab"]["levels"][0]
        self.assertAlmostEqual(az["Mu"], (1.3 * 3.4 + 1.5 * 1.0) * p["span"] ** 2 / 8, places=2)
        self.assertAlmostEqual(d["quantities"]["footprint"], 120, places=2)
        self.assertAlmostEqual(d["foundation"]["pressure_kpa"], d["foundation"]["total_kn_m"] / d["foundation"]["width"], places=1)
        self.assertEqual(d["electric"]["installed_va"], 33 * 120 + 4500)

    def test_solid_slab_deflection_and_steel(self):
        r = run.execute({"area": 120, "roof": "maciza"})
        x, h, L = r["design"]["slab"]["levels"][0], r["design"]["slab"]["thickness_cm"] / 100, r["plan"]["span"]
        by_hand = 5 * x["service"] * 1e3 * L ** 4 / (384 * 4700 * run.FC ** 0.5 * 1e6 * 0.35 * h ** 3 / 12) * 1000
        self.assertAlmostEqual(x["sag_mm"], by_hand, delta=0.1)
        self.assertGreater(x["sag_mm"], 1)
        a, d = x["As"] * run.FY / (0.85 * run.FC * 1000), h * 1000 - 25
        self.assertGreaterEqual(0.9 * x["As"] * run.FY * (d - a / 2) / 1e6, x["Mu"] - 0.01)

    def test_critical_path(self):
        s = self.r["schedule"]
        self.assertEqual(schedule.longest_path(s["activities"]), s["days"])
        self.assertTrue(all(a["slack"] >= 0 for a in s["activities"]))
        by = {a["id"]: a for a in s["activities"]}
        for a in s["activities"]:
            for b in a["before"]:
                self.assertGreaterEqual(a["start"], by[b["id"]]["end"] + b["lag"])

    def test_dates_rest_on_sunday(self):
        r = run.execute({"area": 80, "start": "2027-01-10"})  # a Sunday
        self.assertEqual(r["schedule"]["activities"][0]["date_start"], "2027-01-11")

    def test_every_price_says_where_it_comes_from(self):
        for k, p in prices.table({"cemento": 300}).items():
            self.assertEqual(p["basis"], "tuyo" if k == "cemento" else "publicado" if p["url"] else "supuesto")
            if p["basis"] == "publicado":
                self.assertTrue(p["low"] <= p["price"] <= p["high"] and p["source"] and p["url"].startswith("https://"), k)

    def test_an_illegal_wage_and_a_short_budget_are_rejected(self):
        r = run.execute({"area": 120, "budget": 300_000, "prices": {"jornal_oficial": 200}})
        bad = {c["title"] for c in r["checks"] if c["state"] == "falla"}
        self.assertEqual(bad, {"Salarios contra el mínimo legal", "Presupuesto disponible"})

    def test_a_poor_soil_widens_the_footing(self):
        weak = run.execute({"area": 120, "levels": 2, "soil_kpa": 40})["design"]["foundation"]
        self.assertGreater(weak["width"], self.r["design"]["foundation"]["width"])
        self.assertLessEqual(weak["pressure_kpa"], 40)


class Scenarios(unittest.TestCase):
    def test_alternatives_are_complete_runs(self):
        base, solid, tiny = scenarios.compare({"area": 120}, [{"name": "Losa maciza", "change": {"roof": "maciza"}}, {"name": "Imposible", "change": {"area": 45, "bedrooms": 5}}])
        self.assertEqual(solid["summary"]["total"], run.execute({"area": 120, "roof": "maciza"})["budget"]["total"])
        self.assertNotEqual(base["summary"]["total"], solid["summary"]["total"])
        self.assertTrue(tiny["error"])
        with self.assertRaises(brief.BriefError):
            scenarios.compare({"area": 120}, [{"name": "x", "change": {"prices": 1}}])

    def test_the_best_is_the_best_of_all(self):
        r = scenarios.search({"area": 120})
        good = [o for o in r["options"] if o["feasible"]]
        self.assertEqual(r["tried"], 36)
        self.assertEqual(r["best"]["cost"]["total"], min(o["total"] for o in good))
        self.assertEqual(r["best"]["time"]["days"], min(o["days"] for o in good))
        self.assertEqual(run.execute({"area": 120, **r["best"]["cost"]["change"]})["budget"]["total"], r["best"]["cost"]["total"])


class Files(unittest.TestCase):
    def test_every_format_passes_its_checks(self):
        for fmt in files.FORMATS:
            with self.subTest(fmt):
                data, seal, name = files.write({"area": 140, "levels": 2, "bedrooms": 4, "bathrooms": 3, "name": 'Casa "Ñandú" <b>&', "start": "2027-02-01"}, {}, fmt, 3)
                self.assertEqual(seal["passed"], seal["of"])
                self.assertRegex(name, r"^horus-casa-nandu-b[\w-]*v3\.\w+$")
                self.assertGreater(len(data), 1000)

    def test_spreadsheet_formulas_cannot_be_injected(self):
        data, *_ = files.write({"area": 90, "name": "=HYPERLINK(1)"}, {}, "xlsx", 1)
        from anubis import ooxml
        title = ooxml.read_xlsx(data)["sheets"][0]["rows"][0]["cells"]
        self.assertIn("=HYPERLINK(1)", [v for v in title.values() if isinstance(v, str)])

    def test_json_can_be_opened_again(self):
        doc = json.loads(files.write({"area": 100}, {"area": "texto"}, "json", 1)[0])
        self.assertEqual(run.execute(doc["spec"])["budget"]["total"], doc["budget"]["total"])


class Demo(unittest.TestCase):
    def test_the_welcome_page_shows_a_real_run(self):
        with open(demo.PATH, encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(json.dumps(demo.build())))


class Areas(unittest.TestCase):
    def test_twelve_areas_name_what_exists(self):
        got = disciplines.catalog(False, engine.TITLES)
        self.assertEqual(len(got), 12)
        for a in got:
            self.assertIn(a["agent"], engine.AGENTS)
            self.assertTrue(all(c["id"] in CALCS for c in a["calculators"]))
            self.assertTrue(any(c["state"] == "pending" for c in a["capabilities"]))  # what is missing is said


if __name__ == "__main__":
    unittest.main()
