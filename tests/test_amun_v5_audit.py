"""V5 AMUN: formula audit on all 27 calculators, explicit Hazen-Williams convention, dimensional validation."""
import copy
import math
import unittest

import ptah
from ptah import aegis, formulas, physics

SAMPLES = [  # (calc, inputs, output path an engine bug would corrupt)
    ("truss2d", {"nodes": {"A": [0, 0], "B": [4, 0], "C": [2, 3]},
                 "members": [{"i": "A", "j": "B"}, {"i": "A", "j": "C"}, {"i": "B", "j": "C"}],
                 "E": "200 GPa", "A": "1000 mm^2", "supports": {"A": "pin", "B": "roller_x"},
                 "loads": {"C": [3, -10]}, "force_unit": "kN"}, "member_forces.1.force"),
    ("equilibrium", {"forces": [{"Fy": "5 kN", "x": "0 m"}, {"Fy": "5 kN", "x": "4 m"}, {"Fy": "-10 kN", "x": "2 m"},
                                {"Fx": "2 kN", "y": "1 m"}]}, "sum_Fx"),  # unbalanced on purpose: sum Fx = 2 kN
    ("member_stress", {"section": {"shape": "rectangle", "b": "100 mm", "h": "200 mm"}, "N": "50 kN", "M": "10 kN*m",
                       "V": "20 kN"}, "sigma_bottom"),
    ("member_stress", {"section": {"shape": "circle", "D": "120 mm"}, "M": "4 kN*m", "V": "9 kN"}, "tau_max"),
    ("bearing_capacity", {"shape": "rectangle", "B": "2 m", "L": "3 m", "Df": "1.2 m", "phi": "32 deg",
                          "c": "5 kPa", "gamma": "18 kN/m^3"}, "q_ult"),
    ("bearing_capacity", {"shape": "strip", "B": "1.5 m", "Df": "0 m", "phi": "0 deg", "c": "50 kPa",
                          "gamma": "19 kN/m^3"}, "q_ult"),
    ("material_quantities", {"elements": [{"kind": "box", "length": "2 m", "width": "2 m", "height": "0.5 m",
                                           "count": 4}, {"kind": "cylinder", "diameter": "0.4 m", "height": "3 m"}],
                             "waste_pct": 5}, "net_volume"),
    ("apu_matrix", {"output_unit": "m3", "productivity": {"value": 8, "per": "day"}, "hours_per_day": 8,
                    "materials": [{"description": "cement", "unit": "bag", "quantity": 7, "unit_price": "10",
                                   "waste_pct": 5}],
                    "labor": [{"description": "crew", "quantity": 4, "rate": "60", "rate_per": "day"}],
                    "equipment": [{"description": "mixer", "quantity": 1, "rate": "5", "rate_per": "hour"}],
                    "minor_tools_pct": 5, "indirect_pct": 10, "profit_pct": 8}, "unit_price_before_tax"),
    ("compare_alternatives", {"discount_pct": 5, "years": 10, "alternatives": [
        {"name": "A", "initial": 1000, "annual": 100}, {"name": "B", "initial": 1200, "annual": 80, "salvage": 300}]},
     "ranking_by_present_value.0.present_value"),
    ("dc_network", {"resistors": [{"a": "1", "b": "2", "R": "10 ohm"}, {"a": "2", "b": "0", "R": "20 ohm"},
                                  {"a": "2", "b": "0", "R": "20 ohm"}],
                    "voltage_sources": [{"plus": "1", "minus": "0", "V": "30 V"}],
                    "current_sources": [{"from": "0", "to": "2", "I": "1 A"}]}, "node_voltages.2"),
    ("load_balance", {"V_LN": "230 V", "loads": [{"phase": "A", "P": "12 kW", "pf": 0.9},
                                                  {"phase": "B", "P": "5 kW", "pf": 1}]}, "neutral_current"),
    ("cable_capacity", {"Ib": "80 A", "I_table": "100 A", "correction_factors": [{"name": "t", "value": 0.87}]}, "Iz"),
    ("psychrometrics", {"T_db": "25 degC", "p": "101.325 kPa", "RH": 50}, "h"),
    ("air_process", {"p": "101.325 kPa", "T1": "26 degC", "T2": "13 degC", "state1_W": 0.0105, "state2_W": 0.0085,
                     "mdot_da": "2 kg/s"}, "Q_total"),
    ("hazen_williams", {"Q": "0.05 m^3/s", "D": "0.2 m", "L": "1000 m", "C": 120, "form": "si_4.87"}, "head_loss"),
]


def run(calc, inputs):
    spec = ptah.CALCS[calc]
    return spec.fn(copy.deepcopy(inputs), "normal") if spec.budgeted else spec.fn(copy.deepcopy(inputs))


def corrupt(res, path, factor=1.05):
    node, parts = res.outputs, path.split(".")
    for p in parts[:-1]:
        node = node[int(p)] if isinstance(node, list) else node[p]
    leaf = node[int(parts[-1])] if isinstance(node, list) else node[parts[-1]]
    if isinstance(leaf, dict):
        leaf["value"] *= factor
        if "si" in leaf:
            leaf["si"] *= factor
    else:
        node[parts[-1]] = str(float(leaf) * factor) if isinstance(leaf, str) else leaf * factor


class TestAuditCoverage(unittest.TestCase):
    def test_every_calculator_has_an_audit(self):
        self.assertEqual(sorted(ptah.CALCS), sorted(formulas.AUDITS))

    def test_correct_results_pass_and_corrupted_results_fail(self):
        for calc, inputs, path in SAMPLES:
            with self.subTest(calc=calc, path=path):
                res = run(calc, inputs)
                rows = formulas.audit(res)
                self.assertTrue(rows, "the audit must apply to this case")
                self.assertTrue(all(s == "PASS" for s, _ in rows), rows)
                if calc != "equilibrium":  # the equilibrium sample is not in equilibrium: FAIL is the right verdict
                    self.assertNotEqual(aegis.review(res)["overall"], "FAIL")
                corrupt(res, path)
                self.assertIn("FAIL", [s for s, _ in formulas.audit(res)])
                self.assertEqual(aegis.review(res)["overall"], "FAIL")

    def test_no_closed_form_means_no_claim(self):
        res = run("member_stress", {"section": {"shape": "i_section", "bf": "200 mm", "tf": "15 mm", "d": "400 mm",
                                                "tw": "10 mm"}, "M": "50 kN*m"})
        self.assertEqual(formulas.audit(res), [])


class TestHazenWilliamsConvention(unittest.TestCase):
    base = {"Q": "0.05 m^3/s", "D": "0.2 m", "L": "1000 m", "C": 120}

    def test_forms_and_explicit_parameters(self):
        r = run("hazen_williams", dict(self.base, form="si_4.87"))
        expect = 10.67 * 1000 * 0.05 ** 1.852 / (120 ** 1.852 * 0.2 ** 4.87)
        self.assertAlmostEqual(r.value("head_loss") / expect, 1, places=10)
        e = run("hazen_williams", dict(self.base, form="epanet"))
        # EPANET Table 3.1 evaluated directly in US units, then converted to metres
        us = 4.727 * (1000 / 0.3048) * (0.05 / 0.3048 ** 3) ** 1.852 / (120 ** 1.852 * (0.2 / 0.3048) ** 4.871)
        self.assertAlmostEqual(e.value("head_loss") / (us * 0.3048), 1, places=10)
        x = run("hazen_williams", dict(self.base, coefficient=10.67, d_exponent=4.87))
        self.assertAlmostEqual(x.value("head_loss"), r.value("head_loss"), places=10)

    def test_default_states_its_convention(self):
        r = run("hazen_williams", self.base)
        self.assertEqual(r.outputs["convention"]["d_exponent"], 4.8704)
        self.assertTrue(any("convention not stated" in w for w in r.warnings))
        self.assertLess(r.outputs["published_form_spread_pct"]["value"], 0.5)


class TestDimensions(unittest.TestCase):
    def test_dimensions_pass_for_real_results(self):
        for calc, inputs, _ in SAMPLES:
            rows = physics.dimensions(run(calc, inputs))
            self.assertTrue(all(s == "PASS" for s, _ in rows), (calc, rows))

    def test_wrong_dimension_is_caught(self):
        r = run("manning", {"section": "rectangular", "b": "2 m", "y": "1 m", "n": 0.013, "S": 0.001})
        r.outputs["discharge"]["si_unit"] = "m^2/s"
        self.assertIn("FAIL", [s for s, _ in physics.dimensions(r)])
        self.assertEqual(aegis.review(r)["overall"], "FAIL")

    def test_non_finite_output_fails(self):
        r = run("manning", {"section": "rectangular", "b": "2 m", "y": "1 m", "n": 0.013, "S": 0.001})
        r.outputs["velocity"]["si"] = math.nan
        self.assertEqual(aegis.review(r)["overall"], "FAIL")


if __name__ == "__main__":
    unittest.main()
