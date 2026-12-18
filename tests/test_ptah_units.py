"""PTAH units: dimensional analysis, conversions, incompatible units."""
import math
import unittest

from ptah.base import Inputs, PtahError
from ptah.units import Quantity, UnitError, as_q


class TestUnits(unittest.TestCase):
    def test_exact_definitional_conversions(self):
        self.assertAlmostEqual(Quantity(1, "in").to("mm"), 25.4, places=12)
        self.assertAlmostEqual(Quantity(1, "lbf").to("N"), 4.4482216152605, places=12)
        self.assertAlmostEqual(Quantity(1, "psi").to("kPa"), 6.894757293168361, places=12)
        self.assertAlmostEqual(Quantity(1, "kip").to("kN"), 4.4482216152605, places=12)
        self.assertAlmostEqual(Quantity(1, "hp").to("W"), 745.6998715822702, places=9)
        self.assertAlmostEqual(Quantity(1, "ton_r").to("kW"), 3.516852842066666, places=12)

    def test_compound_units(self):
        self.assertAlmostEqual(Quantity(1, "kN*m").to("N*m"), 1000)
        self.assertAlmostEqual(Quantity(1, "kN/m^2").to("kPa"), 1)
        self.assertAlmostEqual(Quantity(1, "W/(m^2*K)").si, 1)
        self.assertAlmostEqual(Quantity(1, "m3").to("L"), 1000)
        self.assertAlmostEqual(Quantity(2, "kN·m").to("N*m"), 2000)
        self.assertAlmostEqual(Quantity(1, "mm²").to("m^2"), 1e-6)
        self.assertEqual(Quantity(1, "J").dims, Quantity(1, "W*s").dims)

    def test_temperatures(self):
        self.assertAlmostEqual(Quantity(20, "degC").si, 293.15)
        self.assertAlmostEqual(Quantity(68, "degF").to("degC"), 20)
        self.assertAlmostEqual(Quantity(10, "delta_degC").to("K"), 10)

    def test_incompatible_dimensions_are_refused(self):
        with self.assertRaises(UnitError):
            Quantity(1, "kN") + Quantity(1, "m")
        with self.assertRaises(UnitError):
            Quantity(1, "kN").to("kPa")
        with self.assertRaises(UnitError):
            as_q("12 kN", "m", "L")
        with self.assertRaises(UnitError):
            Quantity(1, "kN") < Quantity(1, "kN*m")

    def test_bare_numbers_need_units_unless_dimensionless(self):
        with self.assertRaises(UnitError):
            as_q(12, "m", "L")
        with self.assertRaises(UnitError):
            as_q({"value": 12}, "m", "L")
        self.assertAlmostEqual(as_q(30, "deg", "phi").si, math.pi / 6)
        self.assertAlmostEqual(as_q("5", "percent", "x").si, 0.05)

    def test_malformed_and_unknown_units(self):
        for bad in ("12 furlongs", "12 kN/", "12 (m", "abc", "1 m^x"):
            with self.subTest(bad=bad), self.assertRaises(UnitError):
                as_q(bad, "m", "x")
        for bad in (float("nan"), float("inf"), True, None, [1]):
            with self.subTest(bad=bad), self.assertRaises(UnitError):
                as_q(bad, "1", "x")

    def test_powers_and_roots(self):
        a = Quantity(4, "m^2") ** 0.5
        self.assertAlmostEqual(a.to("m"), 2)
        with self.assertRaises(UnitError):
            Quantity(2, "m") ** 0.5

    def test_delta_temperature_refuses_absolute_scale(self):
        i = Inputs({"dT": "10 degC"})
        with self.assertRaises(UnitError):
            i.q("dT", "K", delta=True)
        self.assertAlmostEqual(Inputs({"dT": "10 K"}).q("dT", "K", delta=True).si, 10)

    def test_ranges_and_missing_inputs(self):
        with self.assertRaises(PtahError):
            Inputs({}).q("L", "m")
        with self.assertRaises(PtahError):
            Inputs({"L": "-1 m"}).q("L", "m", positive=True)
        with self.assertRaises(PtahError):
            Inputs({"phi": "60 deg"}).q("phi", "deg", hi=50)
        self.assertEqual(Inputs({"x": 1, "typo": 2}).unused(), ["typo", "x"])


if __name__ == "__main__":
    unittest.main()
