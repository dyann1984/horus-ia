import unittest
from horus_core import route_roles, calculate_apu, amount
from decimal import Decimal

class TestCore(unittest.TestCase):
    def test_structural(self):
        self.assertIn("ATLAS",route_roles("Check the beam and column."))
    def test_electric(self):
        self.assertIn("TESLA",route_roles("Determine voltage drop."))
    def test_civil(self):
        self.assertIn("IMHOTEP",route_roles("Foundation settlement."))
    def test_mechanical(self):
        self.assertIn("VULCAN",route_roles("Cooling and HVAC."))
    def test_cost(self):
        self.assertIn("MIDAS",route_roles("Estimate cost and quantity."))
    def test_bim(self):
        self.assertIn("DAEDALUS",route_roles("Validate IFC geometry."))
    def test_default(self):
        self.assertEqual(route_roles("hello"),("HORUS CORE","AEGIS","OSIRIS"))
    def test_apu(self):
        r=calculate_apu([{"description":"example","unit":"kg","quantity":"2.5","unit_price":"40"}],10,10)
        self.assertEqual(Decimal(r["unit_price_before_tax"]),Decimal("121"))
    def test_funding(self):
        r=calculate_apu([{"description":"example","unit":"kg","quantity":"1","unit_price":"100"}],10,10,5)
        self.assertEqual(Decimal(r["unit_price_before_tax"]),Decimal("127.05"))
    def test_precise(self):
        self.assertEqual(amount("0.1")+amount("0.2"),Decimal("0.3"))
    def test_invalid(self):
        for v in ("NaN","Infinity","-1",True,"unknown"):
            with self.subTest(v=v),self.assertRaises(ValueError):
                amount(v)
    def test_missing_units(self):
        with self.assertRaises(ValueError):
            calculate_apu([{"description":"foo","quantity":1,"unit_price":2}])
    def test_empty(self):
        with self.assertRaises(ValueError):
            calculate_apu([])
if __name__=="__main__":
    unittest.main()
