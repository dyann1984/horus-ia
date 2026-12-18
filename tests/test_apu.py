"""MIDAS / calculate_apu: input forms, validation, units, precision. Synthetic values only."""
import json
import unittest
from decimal import Decimal, localcontext

from horus_core import ApuError, amount, calculate_apu, parse_items

ITEM = {"description": "concrete", "unit": "m3", "quantity": "2.5", "unit_price": "40"}


class TestInputForms(unittest.TestCase):
    def test_list_and_string_give_same_result(self):
        a = calculate_apu([ITEM], "10", "10")
        b = calculate_apu(json.dumps([ITEM]), "10", "10")
        self.assertEqual(a, b)
        self.assertEqual(Decimal(a["unit_price_before_tax"]), Decimal("121"))

    def test_wrapped_items_and_bytes(self):
        self.assertEqual(len(parse_items({"items": [ITEM]})), 1)
        self.assertEqual(len(parse_items(json.dumps([ITEM]).encode())), 1)

    def test_rejects_non_array(self):
        for bad in ('{"a": 1}', "42", "null", 7, None, "not json", "[NaN]"):
            with self.subTest(bad=bad), self.assertRaises(ApuError):
                calculate_apu(bad)

    def test_item_count_limits(self):
        with self.assertRaises(ApuError):
            calculate_apu([])
        with self.assertRaises(ApuError):
            calculate_apu([ITEM] * 1001)
        self.assertEqual(len(calculate_apu([dict(ITEM, description=f"i{n}") for n in range(1000)])["items"]), 1000)


class TestValidation(unittest.TestCase):
    def test_amount_rejections(self):
        for v in ("NaN", "Infinity", "-1", True, None, "unknown", "1,5", "1.234,5", "", [1], "1e16", "0x10"):
            with self.subTest(v=v), self.assertRaises(ValueError):
                amount(v)

    def test_amount_accepts(self):
        self.assertEqual(amount(" 3 "), Decimal("3"))
        self.assertEqual(amount(0.1), Decimal("0.1"))
        self.assertEqual(amount("1e3"), Decimal("1000"))
        self.assertEqual(amount("12.5%", pct=True), Decimal("12.5"))
        with self.assertRaises(ApuError):
            amount("12.5%")  # % only for percentages
        with self.assertRaises(ApuError):
            amount("1001", pct=True)

    def test_missing_fields(self):
        for drop in ("description", "unit", "quantity", "unit_price"):
            row = {k: v for k, v in ITEM.items() if k != drop}
            with self.subTest(drop=drop), self.assertRaises(ApuError):
                calculate_apu([row])

    def test_unit_mismatch_rejected(self):
        with self.assertRaises(ApuError):
            calculate_apu([dict(ITEM, price_unit="m2")])
        self.assertTrue(calculate_apu([dict(ITEM, price_unit="M3")]))  # case-insensitive match

    def test_bad_percentages(self):
        for pct in ("-5", "abc", True, "5,5"):
            with self.subTest(pct=pct), self.assertRaises(ApuError):
                calculate_apu([ITEM], pct)

    def test_missing_percentages_default_to_zero(self):
        r = calculate_apu([ITEM], None, "", None)
        self.assertEqual(Decimal(r["unit_price_before_tax"]), Decimal("100"))

    def test_warnings(self):
        r = calculate_apu([ITEM, dict(ITEM), dict(ITEM, description="x", quantity="0"), dict(ITEM, extra=1)])
        joined = " ".join(r["warnings"])
        self.assertIn("duplicates", joined)
        self.assertIn("quantity is zero", joined)
        self.assertIn("ignored fields", joined)


class TestPrecision(unittest.TestCase):
    def test_exact_decimal(self):
        r = calculate_apu([dict(ITEM, quantity="0.1", unit_price="0.2")])
        self.assertEqual(Decimal(r["direct"]), Decimal("0.02"))

    def test_large_values_stay_exact(self):
        q, p = "999999999999999.999", "999999999999999.999"
        r = calculate_apu([dict(ITEM, quantity=q, unit_price=p)], "33.333", "7.5", "2.25")
        # Python's default 28-digit context would round this product; the APU must not.
        self.assertEqual(r["direct"], "999999999999999998000000000000.000001")
        with localcontext() as ctx:
            ctx.prec = 80
            direct = Decimal(q) * Decimal(p)
            ind = direct * Decimal("33.333") / 100
            fin = (direct + ind) * Decimal("2.25") / 100
            prof = (direct + ind + fin) * Decimal("7.5") / 100
            self.assertEqual(Decimal(r["unit_price_before_tax"]), direct + ind + fin + prof)

    def test_funding_order(self):
        r = calculate_apu([dict(ITEM, quantity="1", unit_price="100")], 10, 10, 5)
        self.assertEqual(Decimal(r["unit_price_before_tax"]), Decimal("127.05"))

    def test_rounding_copy(self):
        r = calculate_apu([dict(ITEM, quantity="1", unit_price="10.005")], decimals=2)
        self.assertEqual(r["rounded"]["unit_price_before_tax"], "10.01")  # ROUND_HALF_UP
        self.assertEqual(r["unit_price_before_tax"], "10.005")  # exact value untouched
        for bad in (-1, 11, "x", True, 2.5):
            with self.subTest(bad=bad), self.assertRaises(ApuError):
                calculate_apu([ITEM], decimals=bad)


if __name__ == "__main__":
    unittest.main()
