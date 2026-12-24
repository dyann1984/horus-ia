"""V9 mathematical audit: every figure against a closed form or a route that shares no code with the engine."""
import math
import random
import unittest
from decimal import ROUND_HALF_UP, Decimal

from amonra import diagrams, i18n, section
from ptah import CALCS, atlas
from ptah.base import PtahError
from ptah.units import UnitError, as_q

EI = "1e4 kN*m^2"


def pin(x):
    return {"x": f"{x} m", "type": "pin"}


def fix(x):
    return {"x": f"{x} m", "type": "fixed"}


def beam(L, supports, loads, **more):
    return atlas.beam({"L": f"{L} m", "EI": EI, "supports": supports, "loads": loads, **more})


def val(r, k):
    return r.outputs[k]["value"]


def sound(case, r):
    case.assertNotIn("FAIL", [v["status"] for k, v in r.checks.items() if not k.startswith("limit:")])
    case.assertNotIn("FAIL", [c["status"] for c in r.cross_checks])


class Beams(unittest.TestCase):
    def closed(self, r, **want):
        for k, v in want.items():
            self.assertAlmostEqual(val(r, k), v, delta=1e-5 * max(1, abs(v)), msg=k)
        sound(self, r)

    def test_simply_supported_uniform_load(self):
        r = beam(6, [pin(0), pin(6)], [{"type": "udl", "w": "12 kN/m"}])
        self.closed(r, M_max=54, x_M_max=3, M_min=0, V_abs_max=36, deflection_max=5 * 12 * 6 ** 4 / (384 * 1e4) * 1e3)
        self.assertEqual(r.outputs["elements"], 160)
        self.assertEqual([round(x["force"]["value"], 5) for x in r.outputs["reactions"]], [36, 36])

    def test_simply_supported_point_load_off_centre(self):
        P, L, a = 20, 8, 3
        b = L - a
        sag = P * b * (L * L - b * b) ** 1.5 / (9 * math.sqrt(3) * L * 1e4) * 1e3 if a >= b else P * a * (L * L - a * a) ** 1.5 / (9 * math.sqrt(3) * L * 1e4) * 1e3
        r = beam(L, [pin(0), pin(L)], [{"type": "point", "x": f"{a} m", "P": f"{P} kN"}])
        self.assertAlmostEqual(val(r, "M_max"), P * a * b / L, places=5)
        self.assertAlmostEqual(val(r, "deflection_max"), sag, delta=1e-3 * sag)

    def test_cantilever_has_a_negative_moment_from_either_side(self):
        for wall, tip in ((0, 5), (5, 0)):
            r = beam(5, [fix(wall)], [{"type": "point", "x": f"{tip} m", "P": "10 kN"}])
            self.closed(r, M_min=-50, x_M_min=wall, M_max=0, V_abs_max=10, deflection_max=10 * 125 / 3e4 * 1e3)
            force, moment = [x for x in r.outputs["reactions"] if "force" in x], [x for x in r.outputs["reactions"] if "moment" in x]
            self.assertAlmostEqual(force[0]["force"]["value"], 10, places=5)
            self.assertAlmostEqual(moment[0]["moment"]["value"], 50 if wall == 0 else -50, places=5)  # counterclockwise +

    def test_indeterminate_beams(self):
        w = [{"type": "udl", "w": "12 kN/m"}]
        self.closed(beam(6, [fix(0), fix(6)], w), M_max=18, M_min=-36, V_abs_max=36, deflection_max=12 * 6 ** 4 / (384 * 1e4) * 1e3)
        self.closed(beam(6, [fix(0), pin(6)], w), M_max=9 * 12 * 36 / 128, M_min=-54, V_abs_max=45)
        self.closed(beam(10, [pin(0), pin(5), pin(10)], w), M_max=9 * 12 * 25 / 128, M_min=-37.5, V_abs_max=37.5)

    def test_a_load_that_changes_sign_keeps_its_moment(self):
        """w from +12 to -12 kN/m has no resultant; V8 lost its moment and gave 72 instead of w L^2 / (36 sqrt 3)."""
        r = beam(6, [pin(0), pin(6)], [{"type": "linear", "w1": "12 kN/m", "w2": "-12 kN/m"}])
        peak = 12 * 36 / (36 * math.sqrt(3))
        self.closed(r, M_max=peak, M_min=-peak, V_abs_max=12)

    def test_random_beams_against_plain_integration(self):
        rng = random.Random(9)
        for _ in range(12):
            L = rng.uniform(3, 12)
            x1, x2 = sorted(rng.uniform(0, L) for _ in range(2))
            if x2 - x1 < 0.3 * L:
                x1, x2 = 0.0, L
            a, b = sorted(rng.uniform(0, L) for _ in range(2))
            w1, w2, P, xp, C, xc = (rng.uniform(-20, 20), rng.uniform(-20, 20), rng.uniform(-30, 30), rng.uniform(0, L), rng.uniform(-15, 15), rng.uniform(0, L))
            r = beam(L, [pin(x1), pin(x2)], [{"type": "linear", "a": f"{a} m", "b": f"{b} m", "w1": f"{w1} kN/m", "w2": f"{w2} kN/m"},
                                             {"type": "point", "x": f"{xp} m", "P": f"{P} kN"}, {"type": "moment", "x": f"{xc} m", "M": f"{C} kN*m"}])
            sound(self, r)
            n = 4000  # midpoint slices of the load
            h = (b - a) / n
            slices = [(a + (k + 0.5) * h, (w1 + (w2 - w1) * (k + 0.5) / n) * h) for k in range(n)] + [(xp, P)]
            total, about = sum(f for _, f in slices), sum(f * (x - x1) for x, f in slices) - C
            r2 = about / (x2 - x1)
            got = [x["force"]["value"] for x in r.outputs["reactions"]]
            self.assertAlmostEqual(got[1], r2, delta=2e-4 * (1 + abs(r2)))
            self.assertAlmostEqual(got[0], total - r2, delta=2e-4 * (1 + abs(total) + abs(r2)))
            moment = lambda x: sum(f * max(0, x - s) for s, f in ((x1, total - r2), (x2, r2))) - sum(f * max(0, x - s) for s, f in slices) - (C if x > xc else 0)
            some = [moment(L * k / 60 + 1e-9) for k in range(60)]
            size = max(1, max(map(abs, some)))
            self.assertLessEqual(max(some), val(r, "M_max") + 1e-3 * size)
            self.assertGreaterEqual(min(some), val(r, "M_min") - 1e-3 * size)

    def test_deflection_limit_is_checked_span_by_span(self):
        """Two spans of 5 m: 18.6 mm passed against 10 m / 360; the limit is 5 m / 360 = 13.9 mm."""
        two = {"L": "10 m", "EI": "400 kN*m^2", "supports": [pin(0), pin(5), pin(10)], "loads": [{"type": "udl", "w": "2.2 kN/m"}], "deflection_limit_ratio": 360}
        c = atlas.beam(two).checks["limit:deflection <= span/ratio"]
        self.assertEqual(c["status"], "FAIL")
        self.assertIn("13.89 mm", c["detail"])
        one = {"L": "6 m", "EI": EI, "supports": [pin(0), pin(6)], "loads": [{"type": "udl", "w": "12 kN/m"}]}
        self.assertEqual(atlas.beam({**one, "deflection_limit_ratio": 290}).checks["limit:deflection <= span/ratio"]["status"], "PASS")
        self.assertEqual(atlas.beam({**one, "deflection_limit_ratio": 300}).checks["limit:deflection <= span/ratio"]["status"], "FAIL")

    def test_the_drawing_agrees_with_the_engine(self):
        for sup, loads in (([pin(0), pin(6)], [{"type": "udl", "w": "12 kN/m"}]), ([fix(0)], [{"type": "point", "x": "6 m", "P": "10 kN"}]), ([fix(6)], [{"type": "udl", "w": "3 kN/m"}]),
                           ([fix(0), pin(6)], [{"type": "moment", "x": "2 m", "M": "9 kN*m"}]), ([pin(0), pin(3), pin(6)], [{"type": "udl", "w": "12 kN/m"}]), ([pin(1), pin(5)], [{"type": "point", "x": "0 m", "P": "5 kN"}])):
            raw = {"L": "6 m", "EI": EI, "supports": sup, "loads": loads}
            out = atlas.beam(raw).outputs
            d = diagrams.build("beam", raw, out)
            self.assertIn("D", d, sup)
            self.assertAlmostEqual(max(map(abs, d["D"])), abs(out["deflection_max"]["value"]), delta=0.005 * abs(out["deflection_max"]["value"]))
            for s in sup:
                k = min(range(len(d["x"])), key=lambda i: abs(d["x"][i] - float(s["x"].split()[0])))
                self.assertAlmostEqual(d["D"][k], 0, delta=0.01 * abs(out["deflection_max"]["value"]))
        self.assertNotIn("D", diagrams.build("beam", {**raw, "EI": None}, atlas.beam({k: v for k, v in raw.items() if k != "EI"}).outputs))

    def test_unstable_beams_are_refused(self):
        for sup in ([pin(0)], [pin(2), pin(2)], []):
            with self.assertRaises(PtahError):
                beam(6, sup, [{"type": "udl", "w": "1 kN/m"}])


class Sections(unittest.TestCase):
    def tau(self, sec, V=60):
        return val(atlas.member_stress({"section": sec, "V": f"{V} kN"}), "tau_max")

    def test_orientation_changes_the_stress_by_the_ratio_of_the_sides(self):
        up, flat = ({"section": {"shape": "rectangle", "b": f"{b} m", "h": f"{h} m"}, "M": "54 kN*m", "allowable_sigma": "12 MPa"} for b, h in ((0.2, 0.4), (0.4, 0.2)))
        up, flat = atlas.member_stress(up), atlas.member_stress(flat)
        self.assertAlmostEqual(val(up, "sigma_max_abs"), 10.125, places=9)
        self.assertAlmostEqual(val(flat, "sigma_max_abs"), 20.25, places=9)
        self.assertEqual([r.checks["limit:sigma <= allowable"]["status"] for r in (up, flat)], ["PASS", "FAIL"])

    def test_the_order_the_person_wrote_is_kept(self):
        import json
        swapped = json.dumps({"inputs": {"section": {"shape": "rectangle", "b": "0.4 m", "h": "0.2 m"}, "M": "54 kN*m"}})
        raw, said = section.upright(swapped, "Sección de 0.2 m de base y 0.4 m de altura con 54 kN·m")
        self.assertEqual(said, {"b": "0.2 m", "h": "0.4 m"})
        self.assertEqual(json.loads(raw)["inputs"]["section"]["h"], "0.4 m")

    def test_sagging_moment_compresses_the_top(self):
        r = atlas.member_stress({"section": {"shape": "rectangle", "b": "0.2 m", "h": "0.4 m"}, "M": "54 kN*m", "N": "80 kN"})
        self.assertAlmostEqual(val(r, "sigma_top"), 1 - 10.125, places=9)
        self.assertAlmostEqual(val(r, "sigma_bottom"), 1 + 10.125, places=9)

    def test_shear_does_not_depend_on_how_the_section_is_cut(self):
        """A joint exactly at the neutral axis counted its width twice and halved the stress."""
        whole = self.tau({"shape": "rectangle", "b": "200 mm", "h": "400 mm"})
        halves = self.tau({"shape": "rectangles", "rects": [{"b": "200 mm", "h": "200 mm", "yc": y} for y in ("100 mm", "300 mm")]})
        self.assertAlmostEqual(whole, 1.125, places=9)
        self.assertAlmostEqual(halves, 1.125, places=9)

    def test_shear_of_a_t_section_with_its_axis_in_the_flange(self):
        """The largest stress is at the top of the web: V Q/(I b) with Q of the web alone, by hand."""
        I = 600 * 100 ** 3 / 12 + 60000 * 37.5 ** 2 + 100 * 200 ** 3 / 12 + 20000 * 112.5 ** 2
        self.assertAlmostEqual(self.tau({"shape": "t_section", "bf": "600 mm", "tf": "100 mm", "d": "300 mm", "tw": "100 mm"}), 60e3 * 20000 * 112.5 / (I * 100), places=9)

    def test_shear_of_round_bars_and_tubes(self):
        for D, d in ((100, 0), (100, 50), (100, 98)):
            I, Q = math.pi * (D ** 4 - d ** 4) / 64, (D ** 3 - d ** 3) / 12
            self.assertAlmostEqual(self.tau({"shape": "hollow_circle", "D": f"{D} mm", "Di": f"{d} mm"}), 60e3 * Q / (I * (D - d)), places=6)

    def test_stress_drawing(self):
        for sec in ({"shape": "rectangle", "b": "0.2 m", "h": "0.4 m"}, {"shape": "i_section", "bf": "200 mm", "tf": "15 mm", "d": "400 mm", "tw": "9 mm"}, {"shape": "hollow_circle", "D": "200 mm", "Di": "150 mm"},
                    {"shape": "t_section", "bf": "600 mm", "tf": "100 mm", "d": "300 mm", "tw": "100 mm"}):
            raw = {"section": sec, "M": "54 kN*m", "V": "60 kN", "N": "-20 kN"}
            out = atlas.member_stress(raw).outputs
            d = diagrams.build("member_stress", raw, out)
            self.assertIsNotNone(d, sec)
            self.assertAlmostEqual(max(d["tau"]), out["tau_max"]["value"], delta=0.01 * out["tau_max"]["value"])
            self.assertAlmostEqual(d["sigma"][-1], out["sigma_top"]["value"], places=5)


class Units(unittest.TestCase):
    def test_conversions_of_the_site(self):
        for text, unit, want in (("200 kgf/cm2", "MPa", 19.6133), ("1 tf", "kN", 9.80665), ("1 kip*ft", "kN*m", 1.3558179483314), ("1 ksi", "MPa", 6.894757293168), ("1 ft", "m", 0.3048), ("1 gpm", "L/s", 0.0630901964),
                                 ("1 hp", "W", 745.69987158227), ("1 m³", "L", 1000), ("100 psf", "kPa", 4.788025898034), ("1 kN/m", "N/mm", 1)):
            self.assertAlmostEqual(as_q(text, unit).to(unit), want, delta=1e-9 * max(1, want), msg=text)

    def test_a_mass_is_not_taken_as_a_force(self):
        with self.assertRaises(UnitError) as e:
            as_q("200 kg/cm2", "Pa", "f")
        self.assertIn("kgf", str(e.exception))
        self.assertIn("masas", i18n.tr(str(e.exception), "es"))

    def test_zero_power_factor_is_explained(self):
        for name, raw in (("voltage_drop", {"system": "single_phase", "V": "127 V", "length": "10 m", "P": "1 kW", "pf": 0, "material": "copper", "area": "5 mm^2"}),
                          ("cable_capacity", {"P": "1 kW", "V": "127 V", "phases": 1, "pf": 0, "I_table": "30 A"}), ("load_balance", {"V_LN": "127 V", "loads": [{"phase": "A", "P": "1 kW", "pf": 0}]})):
            with self.assertRaises(PtahError):
                CALCS[name].fn(raw)


class Budgets(unittest.TestCase):
    def test_a_unit_price_by_hand(self):
        r = CALCS["apu_matrix"].fn({"output_unit": "m2", "productivity": {"value": 8, "per": "day"}, "materials": [{"description": "Block", "unit": "pza", "quantity": 12.5, "unit_price": 18.40, "waste_pct": 5}],
                                    "labor": [{"description": "Oficial", "quantity": 1, "rate": 700, "rate_per": "day"}, {"description": "Ayudante", "quantity": 2, "rate": 450, "rate_per": "day"}],
                                    "minor_tools_pct": 3, "indirect_pct": 15, "financing_pct": 1, "profit_pct": 10}).outputs
        D = Decimal
        material, labor = D("12.5") * D("1.05") * D("18.4"), D(1600) / 8
        direct = material + labor + labor * D("0.03")
        price = direct * D("1.15") * D("1.01") * D("1.10")
        self.assertEqual(D(r["direct"]), direct)
        self.assertEqual(D(r["unit_price_before_tax"]), price)

    def test_every_total_of_a_project_is_the_sum_of_its_lines(self):
        from amonra.project import run
        cent = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)
        for spec in ({"area": 90, "levels": 1, "bedrooms": 2, "bathrooms": 1}, {"area": 160, "levels": 2, "bedrooms": 3, "bathrooms": 2}):
            b = run.execute(spec)["budget"]
            for i in b["items"]:
                self.assertEqual(cent(i["amount"]), cent(Decimal(str(i["quantity"])) * Decimal(str(i["price"]))), i["id"])
            self.assertEqual(sum(cent(i["amount"]) for i in b["items"]), cent(b["total"]))
            self.assertEqual(sum(cent(c["amount"]) for c in b["chapters"]), cent(b["total"]))


if __name__ == "__main__":
    unittest.main()
