"""MAAT: regression tests for the hardening of PTAH, AEGIS and ORACLE (mission 004)."""
import math
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))

from ptah import atlas, imhotep  # noqa: E402
from ptah.aegis import deliverable_integrity, review  # noqa: E402
from ptah.base import PtahError  # noqa: E402
from ptah.oracle import MAX_CACHE, Engine  # noqa: E402
from ptah.result import stated_source  # noqa: E402
from ptah.units import Quantity, UnitError  # noqa: E402

SECTIONS = [
    {"shape": "rectangle", "b": "100 mm", "h": "200 mm"},
    {"shape": "i_section", "bf": "200 mm", "tf": "15 mm", "d": "400 mm", "tw": "10 mm"},
    {"shape": "t_section", "bf": "300 mm", "tf": "20 mm", "d": "250 mm", "tw": "12 mm"},
    {"shape": "circle", "D": "300 mm"},
    {"shape": "hollow_circle", "D": "300 mm", "Di": "260 mm"},
]


class Vulnerabilities(unittest.TestCase):
    """The two faults PTAH could not detect (EXP-003-A2) now have an independent second method."""

    def test_bearing_factors_reissner_agree_without_false_alarms(self):
        for deg in [0, 0.5, 5, 10, 20, 25, 30, 35, 40, 45, 50]:
            r = imhotep.bearing_capacity({"shape": "strip", "B": "2 m", "Df": "1 m", "phi": f"{deg} deg",
                                          "c": "10 kPa", "gamma": "18 kN/m^3"})
            xs = {x["quantity"]: x["status"] for x in r.cross_checks}
            self.assertEqual(xs.get("Nq"), "PASS", deg)
            self.assertEqual(xs.get("Nc"), "PASS", deg)

    def test_other_n_gamma_forms_are_information_not_a_check(self):
        """V5.1: Vesic vs Hansen differ by model (>= 4/3 on N_gamma); a wide footing must not FAIL GATE 3."""
        r = imhotep.bearing_capacity({"shape": "strip", "B": "3 m", "Df": "0.5 m", "phi": "36 deg",
                                      "gamma": "20 kN/m^3"})
        self.assertNotIn("q_ult", {x["quantity"] for x in r.cross_checks})
        self.assertIn("hansen", r.uncertainty)
        self.assertNotEqual(review(r)["gates"]["GATE 3 physical consistency"]["status"], "FAIL")

    def test_beam_equilibrium_tolerance_still_catches_real_errors(self):
        r = atlas.beam({"L": "4 m", "EI": "8000 kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}],
                        "loads": [{"type": "point", "x": "4 m", "P": "60 kN"}]})
        self.assertEqual(r.checks["phys:sum Fy = 0"]["status"], "PASS")
        tol = float(r.checks["phys:sum Fy = 0"]["detail"].split("tol ")[1].split()[0])
        self.assertLessEqual(tol, 1e-5)  # a 0.01 % reaction error (6 N on 60 kN) would still FAIL

    def test_bearing_nq_fault_is_detected(self):
        orig = imhotep.bearing_factors
        with mock.patch("ptah.imhotep.bearing_factors", lambda phi: (lambda t: (t[0] * 1.2,) + t[1:])(orig(phi))):
            r = imhotep.bearing_capacity({"shape": "strip", "B": "2 m", "Df": "1 m", "phi": "30 deg",
                                          "gamma": "18 kN/m^3"})
        self.assertEqual(review(r)["gates"]["GATE 3 physical consistency"]["status"], "FAIL")

    def test_section_integration_agrees_for_every_shape(self):
        for s in SECTIONS:
            r = atlas.section_properties(s)
            bad = [x for x in r.cross_checks if x["status"] != "PASS"]
            self.assertEqual(bad, [], s["shape"])
            self.assertEqual(len(r.cross_checks), 4)

    def test_section_inertia_fault_is_detected(self):
        orig = atlas._props
        with mock.patch.object(atlas, "_props", lambda *a: {**orig(*a), "I": orig(*a)["I"] * 1.001}):
            r = atlas.section_properties(SECTIONS[1])
        self.assertEqual(review(r)["gates"]["GATE 3 physical consistency"]["status"], "FAIL")


class FalseAlarms(unittest.TestCase):
    """EXP-004-F1: FE reaction noise was judged against the net vertical load, which is ~0 for pure moments."""

    def gate3(self, inputs):
        return review(atlas.beam(inputs, "normal"))["gates"]["GATE 3 physical consistency"]["status"]

    def test_pure_moment_and_opposing_loads(self):
        cases = [
            {"L": "2.5 m", "EI": "5000 kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}],
             "loads": [{"type": "moment", "x": "2.5 m", "M": "8 kN*m"}]},
            {"L": "6 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
             "loads": [{"type": "moment", "x": "0 m", "M": "15 kN*m"}, {"type": "moment", "x": "6 m", "M": "-15 kN*m"}]},
            {"L": "5 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}],
             "loads": [{"type": "point", "x": "2 m", "P": "10 kN"}, {"type": "point", "x": "5 m", "P": "-10 kN"}]},
            {"L": "8 m", "EI": "1e6 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "8 m", "type": "roller"}],
             "loads": [{"type": "moment", "x": "3 m", "M": "500 kN*m"}]},
        ]
        for c in cases:
            self.assertEqual(self.gate3(c), "PASS", c["loads"])

    def test_plastic_modulus_fault_is_detected(self):
        orig = atlas._props
        with mock.patch.object(atlas, "_props", lambda *a: {**orig(*a), "Z": orig(*a)["Z"] * 1.01}):
            for s in SECTIONS:
                r = atlas.section_properties(s)
                self.assertEqual(review(r)["gates"]["GATE 3 physical consistency"]["status"], "FAIL", s["shape"])


class AdversarialInputs(unittest.TestCase):
    def test_unit_division_by_zero_and_zero_factor(self):
        for u in ("m/0", "m*0", "kN/(0)"):
            with self.assertRaises(UnitError):
                Quantity(1, u)

    def test_magnitudes_outside_range(self):
        for v in (1e-320, 1e-200, 1e200):
            with self.assertRaises(UnitError):
                Quantity(v, "m")
        self.assertEqual(Quantity(0, "m").si, 0)

    def test_truss_rejects_non_numeric_coordinates(self):
        base = {"nodes": {"A": [0, 0], "B": [4, 0], "C": [2, 3]},
                "members": [{"i": "A", "j": "B"}, {"i": "A", "j": "C"}, {"i": "B", "j": "C"}],
                "E": "200 GPa", "A": "1000 mm^2", "supports": {"A": "pin", "B": "roller_x"}, "loads": {"C": [0, -1e4]}}
        for bad in ([], None, {"unit": "m"}, True):
            with self.assertRaises(PtahError):
                atlas.truss2d({**base, "nodes": {**base["nodes"], "B": [4, bad]}})
            with self.assertRaises(PtahError):
                atlas.truss2d({**base, "loads": {"C": [bad, 0]}})

    def test_non_finite_raw_inputs_are_echoed_as_text(self):
        eng = Engine()
        out = eng.run("apu_matrix", {"output_unit": "m3", "productivity": {"value": 8, "per": "day"},
                                     "materials": [{"description": "c", "unit": "m3", "quantity": 1, "unit_price": 10}],
                                     "note": float("nan")})
        import json
        json.dumps(out, allow_nan=False, default=str)

    def test_fuzzer_finds_no_defects(self):
        import ptah_fuzz
        rep = ptah_fuzz.run(seed=7, rounds=1)
        self.assertEqual(rep["defects"], [])
        self.assertEqual(rep["uncovered"], [])


class AegisHardening(unittest.TestCase):
    def setUp(self):
        self.r = atlas.section_properties({"shape": "rectangle", "b": {"value": 100, "unit": "mm", "source": "  "},
                                           "h": {"value": 200, "unit": "mm", "source": "drawing S-201 rev B"}})

    def test_placeholder_sources_do_not_count(self):
        for s in ("", " ", "n/a", "N/A.", "TBD", "unknown", "-", "??", "12", None, 5, "assumed"):
            self.assertFalse(stated_source(s), repr(s))
        self.assertTrue(stated_source("ASCE 7-22 Table 26.6-1"))
        self.assertEqual(review(self.r)["gates"]["GATE 1 documentary evidence"]["status"], "UNKNOWN")

    def test_limit_with_placeholder_source_cannot_pass(self):
        lim = [{"quantity": "I", "op": ">=", "value": "1 mm^4", "source": "TBD"}]
        self.assertEqual(review(self.r, limits=lim)["gates"]["GATE 4 normative constraints"]["status"], "UNKNOWN")
        lim[0]["source"] = "project design basis section 3.2"
        self.assertEqual(review(self.r, limits=lim)["gates"]["GATE 4 normative constraints"]["status"], "PASS")

    def test_non_finite_claims_fail(self):
        for c in (float("nan"), float("inf")):
            g = review(self.r, claims={"A": {"value": c, "unit": "mm^2"}})["gates"]["GATE 2 formulas and units"]
            self.assertEqual(g["status"], "FAIL")

    def test_non_finite_output_fails_gate2(self):
        self.r.outputs["A"]["si"] = float("nan")
        self.assertEqual(review(self.r)["gates"]["GATE 2 formulas and units"]["status"], "FAIL")

    def test_loose_claim_tolerance_is_refused(self):
        eng = Engine()
        args = ("section_properties", {"shape": "rectangle", "b": "100 mm", "h": "200 mm"})
        with self.assertRaises(PtahError):
            eng.run(*args, claims={"A": "26000 mm^2"}, claim_tol=0.4)
        with self.assertRaises(PtahError):
            eng.run(*args, claim_tol="loose")
        out = eng.run(*args, claims={"A": "20400 mm^2"}, claim_tol=0.05)
        self.assertEqual(out["aegis"]["gates"]["GATE 2 formulas and units"]["status"], "PASS")

    def test_gate6_csv_overflowing_numbers(self):
        rep = deliverable_integrity("t.csv", 20, "a,b\n1,1e999\n")
        self.assertEqual(rep["status"], "FAIL")
        self.assertEqual(deliverable_integrity("t.csv", 20, "a,b\n1,2\n")["status"], "PASS")


class OracleOptimisation(unittest.TestCase):
    def test_cache_shares_equal_quantities_but_echoes_each_call(self):
        eng = Engine()
        a = eng.run("section_properties", {"shape": "rectangle", "b": "100 mm", "h": "200 mm"})
        b = eng.run("section_properties", {"shape": "rectangle", "b": "0.1 m", "h": "20 cm"})
        self.assertFalse(a["oracle"]["cache_hit"])
        self.assertTrue(b["oracle"]["cache_hit"])
        self.assertEqual(b["result"]["inputs"]["b"]["value"], "0.1 m")
        self.assertEqual(a["result"]["inputs"]["b"]["value"], "100 mm")
        self.assertEqual(a["result"]["outputs"], b["result"]["outputs"])

    def test_different_sources_are_not_merged(self):
        eng = Engine()
        eng.run("section_properties", {"shape": "rectangle", "b": "100 mm", "h": "200 mm"})
        c = eng.run("section_properties", {"shape": "rectangle", "b": {"value": 100, "unit": "mm", "source": "drawing A-1"},
                                           "h": "200 mm"})
        self.assertFalse(c["oracle"]["cache_hit"])

    def test_non_quantity_strings_stay_distinct(self):
        eng = Engine()
        r1 = eng.run("dc_network", {"resistors": [{"a": "1", "b": "0", "R": "10 ohm"}],
                                    "voltage_sources": [{"plus": "1", "minus": "0", "V": "10 V"}]})
        r2 = eng.run("dc_network", {"resistors": [{"a": "1", "b": "0", "R": "10000 mohm"}],
                                    "voltage_sources": [{"plus": "1", "minus": "0", "V": "10 V"}]})
        self.assertFalse(r1["oracle"]["cache_hit"])
        self.assertTrue(r2["oracle"]["cache_hit"])

    def test_lru_keeps_recent_entries(self):
        eng = Engine()
        first = {"shape": "rectangle", "b": "1 mm", "h": "1 mm"}
        eng.run("section_properties", first)
        for k in range(2, MAX_CACHE + 2):
            eng.run("section_properties", {"shape": "rectangle", "b": f"{k} mm", "h": "1 mm"})
            if k % 50 == 0:
                eng.run("section_properties", first)  # stays recent
        self.assertLessEqual(len(eng.cache), MAX_CACHE)
        self.assertTrue(eng.run("section_properties", first)["oracle"]["cache_hit"])
        self.assertGreater(eng.stats.get("evictions", 0), 0)


if __name__ == "__main__":
    unittest.main()
