"""ANUBIS: percent inputs keep decimals, percentages and percentage points apart (regression for the live case where
`discount_pct: 0.08` meant 8 % and was read as 0.08 %, and AMUN certified the wrong present value)."""
import json
import unittest
from decimal import Decimal

from amun import selfcheck as sc
from ptah import ratios
from ptah.base import PtahError
from ptah.oracle import Engine

LCC = {"initial": 120000, "annual": 9000, "years": 20, "salvage": 15000}


def pv(rate, c0=120000, a=9000, n=20, s=15000):
    return c0 + a * (1 - (1 + rate) ** -n) / rate - s / (1 + rate) ** n


class TestParse(unittest.TestCase):
    def test_explicit_forms(self):
        cases = {8: 8, "8": 8, "8%": 8, "8 %": 8, "0.5%": Decimal("0.5"), "8 pp": 8, "50 bp": Decimal("0.5"),
                 0: 0, "0": 0}
        for raw, want in cases.items():
            self.assertEqual(ratios.percent(raw, "x"), Decimal(want), raw)
        self.assertEqual(ratios.percent({"value": 0.08, "unit": "fraction"}, "x"), 8)
        self.assertEqual(ratios.percent({"value": 0.08, "unit": "decimal"}, "x"), 8)
        self.assertEqual(ratios.percent({"value": 8, "unit": "%", "source": "brief"}, "x"), 8)
        self.assertEqual(ratios.percent({"value": 75, "unit": "basis points"}, "x"), Decimal("0.75"))

    def test_bare_fraction_is_refused_with_both_readings(self):
        with self.assertRaises(ratios.Ambiguous) as cm:
            ratios.percent(0.08, "discount_pct")
        msg = str(cm.exception)
        self.assertIn("8 %", msg)
        self.assertIn("0.08 %", msg)

    def test_bad_inputs(self):
        for raw in ("eight", -3, "8%%", {"unit": "%"}, {"value": 8, "unit": "furlong"}, True, None, "1e9"):
            with self.assertRaises(PtahError, msg=repr(raw)):
                ratios.percent(raw, "x")
        with self.assertRaises(PtahError):
            ratios.percent({"value": 8, "unit": "fraction"} | {"value": "8%"}, "x")  # text and unit disagree

    def test_points_versus_relative_change(self):
        self.assertEqual(ratios.change(Decimal(8), "+2 pp"), 10)
        self.assertEqual(ratios.change(Decimal(8), "+2%"), Decimal("8.16"))
        self.assertEqual(ratios.change(Decimal(8), "-50 bp"), Decimal("7.5"))
        self.assertEqual(ratios.change(Decimal(8), {"value": 0.25, "unit": "fraction"}), 10)
        with self.assertRaises(PtahError):
            ratios.change(Decimal(8), 2)  # points or percent? must be said


class TestLifecycle(unittest.TestCase):
    def run_lcc(self, discount):
        return Engine().run("lifecycle_cost", {**LCC, "discount_pct": discount})

    def value(self, out):
        v = out["result"]["outputs"]["present_value"]
        return float(v["value"] if isinstance(v, dict) else v)

    def test_every_explicit_form_gives_the_same_present_value(self):
        want = pv(0.08)
        for d in (8, "8%", {"value": 0.08, "unit": "fraction"}, "8 pp", {"value": 800, "unit": "bp"}):
            out = self.run_lcc(d)
            self.assertNotIn("error", out, d)
            self.assertAlmostEqual(self.value(out), want, delta=1e-6, msg=repr(d))
            self.assertNotEqual(out.get("aegis"), "FAIL", d)

    def test_the_live_case_is_refused_not_computed(self):
        with self.assertRaises(ratios.Ambiguous) as cm:
            self.run_lcc(0.08)
        self.assertIn("decimal fraction (8 %) or 0.08 %", str(cm.exception))

    def test_reading_is_stated(self):
        out = Engine().run("lifecycle_cost", {**LCC, "discount_pct": {"value": 0.08, "unit": "fraction"}})
        text = json.dumps(out)
        self.assertIn("decimal fraction 0.08 = 8 %", text)

    def test_alternatives_and_apu_take_the_same_forms(self):
        alts = {"discount_pct": "7%", "years": 10, "alternatives": [
            {"name": "A", "initial": 1000, "annual": 100, "escalation_pct": {"value": 0.02, "unit": "fraction"}},
            {"name": "B", "initial": 1500, "annual": 50, "escalation_pct": "2 pp"}]}
        out = Engine().run("compare_alternatives", alts)
        self.assertNotIn("error", out)
        apu = Engine().run("apu_matrix", {"output_unit": "m3", "productivity": {"value": 8, "per": "day"},
                                          "materials": [{"description": "c", "quantity": 1, "unit_price": 100,
                                                         "waste_pct": "5%"}],
                                          "indirect_pct": {"value": 0.1, "unit": "fraction"}, "profit_pct": 8})
        self.assertNotIn("error", apu)
        self.assertEqual(Decimal(str(apu["result"]["outputs"]["direct"]["value"]
                                     if isinstance(apu["result"]["outputs"]["direct"], dict)
                                     else apu["result"]["outputs"]["direct"])), Decimal("105"))


class TestCertification(unittest.TestCase):
    """AMUN must not certify the 0.08 % reading; with the explicit form the right value is certified."""
    ANS = {"present_value": "1"}

    def evidence(self, discount):
        try:  # as horus_tools hands a refused calculation to the model: an error text, not a result
            text = json.dumps(Engine().run("lifecycle_cost", {**LCC, "discount_pct": discount}))
        except PtahError as exc:
            text = f"error: {exc}"
        return sc.evidence([text])

    def test_wrong_reading_cannot_be_certified(self):
        wrong = pv(0.0008)  # what the old engine computed for 0.08
        ok = sc.validate(json.dumps({"present_value": wrong}), self.ANS)
        self.assertNotEqual(sc.status(ok, sc.diagnose(ok["values"], self.ANS, self.evidence(0.08), 0.005)),
                            sc.CERTIFIED)
        self.assertNotEqual(sc.status(ok, sc.diagnose(ok["values"], self.ANS, self.evidence("8%"), 0.005)),
                            sc.CERTIFIED)

    def test_right_reading_is_certified(self):
        ok = sc.validate(json.dumps({"present_value": pv(0.08)}), self.ANS)
        ev = self.evidence({"value": 0.08, "unit": "fraction"})
        self.assertEqual(sc.status(ok, sc.diagnose(ok["values"], self.ANS, ev, 0.005)), sc.CERTIFIED)


if __name__ == "__main__":
    unittest.main()
