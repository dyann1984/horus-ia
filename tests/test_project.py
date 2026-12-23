"""HORUS projects: reading a request, the plan, the design, the budget, the programme, the alternatives and the files."""
import hashlib
import io
import json
import random
import unittest
import zipfile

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
        for bad in ({"area": 5}, {"area": float("nan")}, {"levels": 1.5}, {"wall": "oro"}, {"prices": {"cemento": -1}}, {"prices": {"x": 1}}, {"nope": 1}, {"start": "ayer"}, {"start": "2026-02-31"}, {"start": "2027-02-29"}, {"area": True}):
            with self.assertRaises(brief.BriefError, msg=bad):
                brief.normal(bad)


    def test_the_plot_is_not_the_house(self):
        for text, area in (("Quiero una casa en un terreno de 200 m2 con 120 m2 de construcción", 120), ("Terreno de 300 m2, casa de 150 m2", 150), ("En mi terreno quiero una casa de 95 m2", 95),
                           ("Vivienda de 110 m2 en un lote de 160 metros cuadrados", 110), ("120 m2 de construcción en 200 m2 de terreno", 120), ("Casa en un terreno de 200 m2", None)):
            self.assertEqual(brief.read(text).get("area"), area, text)

    def test_what_is_not_wanted_is_not_read(self):
        self.assertNotIn("roof", brief.read("casa de 100 m2, no quiero losa maciza"))
        self.assertEqual(brief.read("casa de 100 m2 sin tabique, de block")["wall"], "block")
        self.assertEqual(brief.read("casa de 100 m2, no quiero tabique sino block")["wall"], "block")
        self.assertEqual(brief.read("casa de 100 m2 con losa maciza")["roof"], "maciza")

    def test_the_budget_is_found_after_another_limit(self):
        self.assertEqual(brief.read("Casa de hasta 2 niveles, 140 m2, presupuesto de 900 mil pesos")["budget"], 900_000)
        self.assertNotIn("budget", brief.read("Casa de hasta 2 niveles, tengo 3 hijos"))

    def test_half_a_bathroom_is_asked_and_not_dropped(self):
        a = brief.analyse("Casa de 100 m2 con 1 baño y medio")
        self.assertNotIn("bathrooms", a["said"])
        self.assertIn("1.5", " ".join(a["notes"]))

    def test_work_on_an_existing_building_is_not_faked(self):
        for text in ("Ampliación de casa: agregar 40 m2", "Remodelar mi casa de 120 m2"):
            self.assertFalse(brief.analyse(text)["supported"], text)
        self.assertTrue(brief.analyse("Casa de 90 m2 que se pueda ampliar en el futuro")["supported"])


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
        # uncracked and fully cracked strips bound the immediate deflection; the total adds twice that of the dead load and 0.15 kPa
        whole = 5 * x["service"] * 1e3 * L ** 4 / (384 * 4700 * run.FC ** 0.5 * 1e6 * h ** 3 / 12) * 1000
        self.assertTrue(whole < x["sag_now_mm"] < 7 * whole)
        self.assertAlmostEqual(x["sag_mm"] / x["sag_now_mm"], 1 + 2 * (x["dead"] + 0.15) / x["service"], delta=0.03)
        a, d = x["As"] * run.FY / (0.85 * run.FC * 1000), h * 1000 - 25
        self.assertGreaterEqual(0.9 * x["As"] * run.FY * (d - a / 2) / 1e6, x["Mu"] - 0.01)

    def test_deflection_against_a_worked_example(self):
        # L 4.67 m, h 170, d 145, As 426.5 mm2, 6.08 kPa, 5.23 kPa kept: Ig 409.4e6, Icr 63.2e6, Mcr 13.22 and Ms 16.57 kN.m, Ie 239e6 mm4
        now, total = run.deflection(4.67, 0.17, 0.145, 426.5, 6.08, 5.23)
        self.assertAlmostEqual(now, 7.57, delta=0.08)
        self.assertAlmostEqual(total, 7.57 * (1 + 2 * 5.23 / 6.08), delta=0.2)
        self.assertAlmostEqual(run.deflection(3, 0.2, 0.175, 400, 2, 2)[0], 5 * 2 * 3000 ** 4 / (384 * 4700 * 19.6 ** 0.5 * 1000 * 200 ** 3 / 12), places=6)  # it does not crack

    def test_the_breaker_is_sold_and_protects_the_cable(self):
        for area in range(60, 401, 20):
            e = run.execute({"area": area, "bedrooms": 2, "bathrooms": 1})["design"]["electric"]
            self.assertIn(e["breaker"], run.BREAKERS)
            self.assertTrue(e["amps"] * 1.25 <= e["breaker"] <= e["ampacity"], (area, e))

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

    def test_the_package_holds_every_format_and_its_hashes(self):
        data, seal, name = files.write({"area": 100}, {}, "zip", 2)
        self.assertTrue(name.endswith("v2.zip") and seal["passed"] == seal["of"] == 4)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            listed = json.loads(z.read("MANIFEST.json"))
            self.assertEqual(len(listed["files"]), len(files.FORMATS) - 1)
            for f in listed["files"]:
                self.assertEqual(hashlib.sha256(z.read(f["path"])).hexdigest(), f["sha256"])
            doc = json.loads(z.read(next(n for n in z.namelist() if n.endswith("v2.json"))))
        self.assertEqual(doc["budget"]["total"], listed["meta"]["total_mxn"])
        self.assertLess(len(data), 4_000_000)  # what a serverless host can answer

    def test_control_characters_do_not_reach_the_files(self):
        for fmt in files.FORMATS:
            data, _, name = files.write({"area": 90, "name": "Casa\x0b\x00\u200b\ufffeuno", "place": "Pue\x1bbla"}, {}, fmt, 1)
            self.assertTrue(data and name.startswith("horus-casa-"), fmt)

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
