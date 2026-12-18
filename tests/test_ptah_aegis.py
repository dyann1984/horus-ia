"""AEGIS gates and ORACLE engine behaviour."""
import unittest

from ptah import atlas
from ptah.aegis import combine, deliverable_integrity, review
from ptah.oracle import Engine, budget_for
from ptah.base import PtahError

BEAM = {"L": {"value": 6, "unit": "m", "source": "drawing S-101"},
        "EI": {"value": 2e4, "unit": "kN*m^2", "source": "section table"},
        "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
        "loads": [{"type": "udl", "w": "10 kN/m"}]}


class TestGates(unittest.TestCase):
    def setUp(self):
        self.r = atlas.beam(BEAM)

    def test_combine(self):
        self.assertEqual(combine(["PASS", "UNKNOWN"]), "UNKNOWN")
        self.assertEqual(combine(["PASS", "FAIL", "UNKNOWN"]), "FAIL")
        self.assertEqual(combine([]), "NOT APPLICABLE")

    def test_gate1_sources(self):
        g = review(self.r)["gates"]["GATE 1 documentary evidence"]
        self.assertEqual(g["status"], "UNKNOWN")  # supports and loads cite no source
        self.assertIn("loads", g["findings"][0])

    def test_gate2_claims(self):
        ok = review(self.r, claims={"M_max": "45 kN*m", "deflection_max": "8.4375 mm"})
        self.assertEqual(ok["gates"]["GATE 2 formulas and units"]["status"], "PASS")
        wrong = review(self.r, claims={"M_max": "90 kN*m"})  # wL^2/4 instead of wL^2/8
        self.assertEqual(wrong["gates"]["GATE 2 formulas and units"]["status"], "FAIL")
        self.assertEqual(wrong["overall"], "FAIL")
        units = review(self.r, claims={"M_max": "45 kN"})
        self.assertEqual(units["gates"]["GATE 2 formulas and units"]["status"], "FAIL")
        nothing = review(self.r, claims={"torsion": "1 kN*m"})
        self.assertEqual(nothing["gates"]["GATE 2 formulas and units"]["status"], "UNKNOWN")

    def test_gate3_physics_pass(self):
        self.assertEqual(review(self.r)["gates"]["GATE 3 physical consistency"]["status"], "PASS")

    def test_gate4_limits_need_sources(self):
        g = review(self.r, limits=[{"quantity": "deflection_max", "op": "<=", "value": "24 mm"}])
        self.assertEqual(g["gates"]["GATE 4 normative constraints"]["status"], "UNKNOWN")
        cited = review(self.r, limits=[{"quantity": "deflection_max", "op": "<=", "value": "24 mm",
                                        "source": "project spec 3.2 (L/250)"}])
        self.assertEqual(cited["gates"]["GATE 4 normative constraints"]["status"], "PASS")
        fail = review(self.r, limits=[{"quantity": "deflection_max", "op": "<=", "value": "5 mm"}])
        self.assertEqual(fail["gates"]["GATE 4 normative constraints"]["status"], "FAIL")
        self.assertEqual(review(self.r)["gates"]["GATE 4 normative constraints"]["status"], "NOT APPLICABLE")

    def test_gate4_normative_calc_without_limits_is_unknown(self):
        r = atlas.member_stress({"section": {"shape": "rectangle", "b": "100 mm", "h": "200 mm"}, "M": "1 kN*m"})
        self.assertEqual(review(r)["gates"]["GATE 4 normative constraints"]["status"], "UNKNOWN")

    def test_gate5_rules(self):
        g = review(self.r, rules=[{"type": "sum_equals", "parts": ["2 m", "4000 mm"], "total": "6 m"},
                                  {"type": "ratio_max", "numerator": "6 m", "denominator": "300 mm", "limit": 25}])
        self.assertEqual(g["gates"]["GATE 5 geometric consistency"]["status"], "PASS")
        bad = review(self.r, rules=[{"type": "min", "value": "250 mm", "min": "300 mm", "label": "depth"}])
        self.assertEqual(bad["gates"]["GATE 5 geometric consistency"]["status"], "FAIL")
        odd = review(self.r, rules=[{"type": "sum_equals", "parts": ["2 m"], "total": "2 kN"}])
        self.assertEqual(odd["gates"]["GATE 5 geometric consistency"]["status"], "UNKNOWN")

    def test_disclaimer_always_present(self):
        self.assertIn("does not replace", review(self.r)["disclaimer"])
        self.assertIn("does not replace", self.r.to_dict()["disclaimer"])


class TestGate6(unittest.TestCase):
    def test_files(self):
        self.assertEqual(deliverable_integrity("a.json", None, None)["status"], "FAIL")
        self.assertEqual(deliverable_integrity("a.json", 0, "")["status"], "FAIL")
        self.assertEqual(deliverable_integrity("a.json", 9, '{"a": 1}')["status"], "PASS")
        self.assertEqual(deliverable_integrity("a.json", 9, '{"a": NaN}')["status"], "FAIL")
        self.assertEqual(deliverable_integrity("a.json", 9, '{"a": 1')["status"], "FAIL")
        self.assertEqual(deliverable_integrity("t.csv", 9, "a,b\n1,2\n3\n")["status"], "FAIL")
        self.assertEqual(deliverable_integrity("t.csv", 9, "a,b\n1,nan\n")["status"], "FAIL")
        self.assertEqual(deliverable_integrity("r.md", 9, "# Report\nTBD\n")["status"], "UNKNOWN")
        self.assertEqual(deliverable_integrity("m.dwg", 900, None)["status"], "PASS")


class TestOracle(unittest.TestCase):
    def test_cache_avoids_repeated_work(self):
        e = Engine()
        a = e.run("beam", BEAM)
        b = e.run("beam", BEAM, claims={"M_max": "45 kN*m"})
        self.assertFalse(a["oracle"]["cache_hit"])
        self.assertTrue(b["oracle"]["cache_hit"])
        self.assertEqual(e.stats["cache_hits"], 1)
        self.assertEqual(a["result"]["outputs"], b["result"]["outputs"])

    def test_only_active_roles(self):
        e = Engine(["HORUS CORE", "ATLAS", "AEGIS"])
        self.assertIn("beam", e.allowed)
        self.assertNotIn("voltage_drop", e.allowed)
        with self.assertRaises(PtahError):
            e.run("voltage_drop", {})
        self.assertNotIn("voltage_drop", e.catalog())
        self.assertEqual(Engine(["HORUS CORE", "AEGIS", "OSIRIS"]).allowed, [])

    def test_budget(self):
        self.assertEqual(budget_for(100), "low")
        self.assertEqual(budget_for(3000, "COMPLEX"), "high")
        self.assertEqual(budget_for(None), "normal")
        e = Engine(time_left=lambda: 60)
        out = e.run("beam", BEAM)
        self.assertEqual(out["oracle"]["budget"], "low")
        self.assertLess(out["result"]["outputs"]["elements"], 100)

    def test_errors_counted_and_raised(self):
        e = Engine()
        with self.assertRaises(ValueError):
            e.run("beam", {"L": "6 kN"})
        with self.assertRaises(PtahError):
            e.run("nope", {})
        self.assertEqual(e.stats["errors"], 1)
        with self.assertRaises(PtahError):
            e.run("beam", BEAM, claims=["M_max"])

    def test_digest(self):
        e = Engine()
        self.assertEqual(e.digest(), "")
        e.run("beam", BEAM)
        self.assertIn("beam x1", e.digest())


if __name__ == "__main__":
    unittest.main()
