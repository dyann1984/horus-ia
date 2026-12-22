"""PTAH calculators: analytic solutions, metamorphic relations, limits and extreme inputs."""
import math
import unittest

from ptah import atlas, imhotep, midas, tesla, vulcan
from ptah.base import PtahError
from ptah.units import UnitError


def ss_udl(L=6.0, w=10.0, EI=2e4, **extra):
    return {"L": f"{L} m", "EI": f"{EI} kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": f"{L} m", "type": "roller"}],
            "loads": [{"type": "udl", "w": f"{w} kN/m"}], **extra}


class TestAtlas(unittest.TestCase):
    def test_simply_supported_udl(self):
        r = atlas.beam(ss_udl())
        self.assertAlmostEqual(r.value("M_max") / 1e3, 10 * 36 / 8, places=5)
        self.assertAlmostEqual(r.value("deflection_max") * 1e3, 5 * 10e3 * 6 ** 4 / (384 * 2e7) * 1e3, places=5)
        self.assertAlmostEqual(r.value("V_abs_max") / 1e3, 30, places=5)
        self.assertTrue(all(c["status"] == "PASS" for c in r.checks.values()))
        self.assertTrue(all(x["status"] == "PASS" for x in r.cross_checks))

    def test_cantilever_point_load(self):
        r = atlas.beam({"L": "3 m", "EI": "1e4 kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}],
                        "loads": [{"type": "point", "x": "3 m", "P": "5 kN"}]})
        self.assertAlmostEqual(r.value("M_min") / 1e3, -15, places=4)
        self.assertAlmostEqual(r.value("deflection_max"), 5e3 * 27 / (3 * 1e7), places=8)

    def test_fixed_fixed_udl_indeterminate(self):
        r = atlas.beam({"L": "8 m", "EI": "5e4 kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}, {"x": "8 m", "type": "fixed"}],
                        "loads": [{"type": "udl", "w": "12 kN/m"}]})
        self.assertAlmostEqual(r.value("M_min") / 1e3, -12 * 64 / 12, places=4)
        self.assertAlmostEqual(r.value("M_max") / 1e3, 12 * 64 / 24, places=4)
        self.assertAlmostEqual(r.value("deflection_max"), 12e3 * 8 ** 4 / (384 * 5e7), places=9)

    def test_propped_cantilever_reaction(self):
        r = atlas.beam({"L": "5 m", "supports": [{"x": "0 m", "type": "fixed"}, {"x": "5 m", "type": "roller"}],
                        "loads": [{"type": "udl", "w": "8 kN/m"}]})
        roller = [x for x in r.outputs["reactions"] if x["x"]["value"] == 5.0 and "force" in x][0]
        self.assertAlmostEqual(roller["force"]["value"], 3 * 8 * 5 / 8, places=5)

    def test_overhang_and_triangular_load(self):
        # triangular load 0 -> w over a simply supported span: R_b = wL/3, Mmax = wL^2/(9 sqrt 3)
        r = atlas.beam({"L": "6 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
                        "loads": [{"type": "linear", "w1": "0 kN/m", "w2": "9 kN/m", "a": "0 m", "b": "6 m"}]})
        self.assertAlmostEqual(r.value("M_max") / 1e3, 9 * 36 / (9 * math.sqrt(3)), places=4)
        self.assertAlmostEqual(r.value("x_M_max"), 6 / math.sqrt(3), places=4)

    def test_moment_extremes_on_both_sides_of_a_jump(self):
        # cantilever fixed at the right end: M = -wL^2/2 at the support (V7 fix: only the right side was evaluated)
        r = atlas.beam({"L": "4 m", "supports": [{"x": "4 m", "type": "fixed"}], "loads": [{"type": "udl", "w": "5 kN/m"}]})
        self.assertAlmostEqual(r.value("M_min") / 1e3, -40, places=4)
        self.assertAlmostEqual(r.value("x_M_min"), 4, places=9)
        # moment Mo at x = a of a simple span: +Mo a/L just left of it, -Mo (L-a)/L just right of it
        r = atlas.beam({"L": "6 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
                        "loads": [{"type": "moment", "x": "2 m", "M": "12 kN*m"}]})
        self.assertAlmostEqual(r.value("M_max") / 1e3, 4, places=4)
        self.assertAlmostEqual(r.value("M_min") / 1e3, -8, places=4)
        # the mirrored cantilever gives the same extreme
        r = atlas.beam({"L": "4 m", "supports": [{"x": "0 m", "type": "fixed"}], "loads": [{"type": "udl", "w": "5 kN/m"}]})
        self.assertAlmostEqual(r.value("M_min") / 1e3, -40, places=4)

    def test_metamorphic_linear_scaling(self):
        a, b = atlas.beam(ss_udl(w=10)), atlas.beam(ss_udl(w=30))
        for key in ("M_max", "V_abs_max", "deflection_max"):
            self.assertAlmostEqual(b.value(key) / a.value(key), 3, places=9)

    def test_metamorphic_mirror(self):
        left = atlas.beam({"L": "10 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "10 m", "type": "roller"}],
                           "loads": [{"type": "point", "x": "3 m", "P": "20 kN"}]})
        right = atlas.beam({"L": "10 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "10 m", "type": "roller"}],
                            "loads": [{"type": "point", "x": "7 m", "P": "20 kN"}]})
        ra = [x["force"]["value"] for x in left.outputs["reactions"]]
        rb = [x["force"]["value"] for x in right.outputs["reactions"]]
        self.assertAlmostEqual(ra[0], rb[1], places=6)
        self.assertAlmostEqual(left.value("M_max"), right.value("M_max"), places=3)

    def test_metamorphic_unit_system_invariance(self):
        si = atlas.beam(ss_udl())
        us = atlas.beam({"L": f"{6 / 0.3048} ft", "EI": f"{2e7 / (4.4482216152605 * 0.3048 ** 2)} lbf*ft^2",
                         "supports": [{"x": "0 ft", "type": "pin"}, {"x": f"{6 / 0.3048} ft", "type": "roller"}],
                         "loads": [{"type": "udl", "w": f"{10e3 / 4.4482216152605 * 0.3048} lbf/ft"}]})
        self.assertAlmostEqual(si.value("M_max") / us.value("M_max"), 1, places=9)
        self.assertAlmostEqual(si.value("deflection_max") / us.value("deflection_max"), 1, places=9)

    def test_unstable_and_invalid_beams(self):
        with self.assertRaises(PtahError):  # a single pin is a mechanism
            atlas.beam({"L": "4 m", "supports": [{"x": "0 m", "type": "pin"}], "loads": [{"type": "point", "x": "2 m", "P": "1 kN"}]})
        with self.assertRaises(PtahError):
            atlas.beam(ss_udl(extra_load=None) | {"loads": [{"type": "point", "x": "9 m", "P": "1 kN"}]})
        with self.assertRaises(UnitError):
            atlas.beam(ss_udl() | {"loads": [{"type": "udl", "w": "10 kN"}]})

    def test_truss_triangle(self):
        r = atlas.truss2d({"nodes": {"A": [0, 0], "B": [4, 0], "C": [2, 3]},
                           "members": [{"i": "A", "j": "B"}, {"i": "A", "j": "C"}, {"i": "B", "j": "C"}],
                           "E": "200 GPa", "A": "1000 mm^2", "supports": {"A": "pin", "B": "roller_x"},
                           "loads": {"C": [0, -10000]}})
        f = {m["member"]: m["force"]["value"] for m in r.outputs["member_forces"]}
        diag = -5 / (3 / math.hypot(2, 3))  # compression in each inclined member
        self.assertAlmostEqual(f["A-C"], diag, places=6)
        self.assertAlmostEqual(f["A-B"], -diag * 2 / math.hypot(2, 3), places=6)
        self.assertEqual(r.outputs["classification"], "statically determinate")

    def test_truss_mechanism_refused(self):
        with self.assertRaises(PtahError):
            atlas.truss2d({"nodes": {"A": [0, 0], "B": [4, 0]}, "members": [{"i": "A", "j": "B", "E": "200 GPa", "A": "1 cm^2"}],
                           "supports": {"A": "roller_x"}, "loads": {"B": [1, 0]}})

    def test_sections(self):
        r = atlas.section_properties({"shape": "rectangle", "b": "100 mm", "h": "200 mm"})
        self.assertAlmostEqual(r.value("I"), 0.1 * 0.2 ** 3 / 12, places=15)
        self.assertAlmostEqual(r.value("Z_plastic"), 0.1 * 0.2 ** 2 / 4, places=15)
        c = atlas.section_properties({"shape": "circle", "D": "100 mm"})
        self.assertAlmostEqual(c.value("I"), math.pi * 0.1 ** 4 / 64, places=15)
        t = atlas.section_properties({"shape": "t_section", "bf": "200 mm", "tf": "20 mm", "d": "220 mm", "tw": "20 mm"})
        # flange 200x20 at y=210, web 20x200 at y=100 -> yc = (4000*210 + 4000*100)/8000 = 155 mm
        self.assertAlmostEqual(t.value("y_centroid_from_bottom"), 0.155, places=12)

    def test_member_stress_rectangle(self):
        r = atlas.member_stress({"section": {"shape": "rectangle", "b": "100 mm", "h": "200 mm"}, "M": "10 kN*m",
                                 "V": "20 kN", "allowable_sigma": "10 MPa"})
        self.assertAlmostEqual(r.value("sigma_bottom") / 1e6, 15, places=9)
        self.assertAlmostEqual(r.value("tau_max") / 1e6, 1.5, places=9)
        self.assertEqual(r.checks["limit:sigma <= allowable"]["status"], "FAIL")
        self.assertEqual(r.checks["limit:tau <= allowable"]["status"], "UNKNOWN")

    def test_equilibrium(self):
        ok = atlas.equilibrium({"forces": [{"Fy": "5 kN", "x": "0 m"}, {"Fy": "5 kN", "x": "4 m"},
                                           {"Fy": "-10 kN", "x": "2 m"}]})
        self.assertTrue(all(c["status"] == "PASS" for c in ok.checks.values()))
        bad = atlas.equilibrium({"forces": [{"Fy": "6 kN", "x": "0 m"}, {"Fy": "5 kN", "x": "4 m"},
                                            {"Fy": "-10 kN", "x": "2 m"}]})
        self.assertEqual(bad.checks["phys:sum Fy = 0"]["status"], "FAIL")

    def test_resultant_mode_sums_without_asserting_equilibrium(self):
        forces = [{"Fy": "6 kN", "x": "0 m"}, {"Fy": "5 kN", "x": "4 m"}, {"Fy": "-10 kN", "x": "2 m"}]
        r = atlas.equilibrium({"mode": "resultant", "forces": forces})
        self.assertEqual(r.checks, {})
        self.assertAlmostEqual(r.outputs["sum_Fy"]["value"], 1.0)
        self.assertAlmostEqual(r.outputs["sum_M_origin"]["value"], 0.0)  # 5*4 - 10*2
        self.assertEqual(r.outputs, atlas.equilibrium({"forces": forces}).outputs)  # same numbers in both modes
        with self.assertRaises(Exception):
            atlas.equilibrium({"mode": "sum", "forces": forces})


class TestImhotep(unittest.TestCase):
    def test_bearing_factors_reference_values(self):
        nq, nc, ng = imhotep.bearing_factors(math.radians(30))
        self.assertAlmostEqual(nq, 18.401, places=3)
        self.assertAlmostEqual(nc, 30.140, places=3)
        self.assertAlmostEqual(ng["vesic"], 22.402, places=3)
        nq0, nc0, _ = imhotep.bearing_factors(0)
        self.assertEqual(nq0, 1.0)
        self.assertAlmostEqual(nc0, 5.1416, places=4)

    def test_bearing_no_factor_of_safety_assumed(self):
        r = imhotep.bearing_capacity({"shape": "square", "B": "2 m", "Df": "1 m", "phi": "28 deg", "gamma": "18 kN/m^3",
                                      "applied_pressure": "200 kPa"})
        self.assertNotIn("q_allow", r.outputs)
        self.assertEqual(r.checks["limit:applied <= q_allow"]["status"], "UNKNOWN")

    def test_bearing_clay_undrained(self):
        r = imhotep.bearing_capacity({"shape": "strip", "B": "1.5 m", "Df": "0 m", "phi": "0 deg", "c": "50 kPa",
                                      "gamma": "19 kN/m^3"})
        self.assertAlmostEqual(r.value("q_ult") / 1e3, 50 * (2 + math.pi), places=6)

    def test_bearing_limits(self):
        with self.assertRaises(PtahError):
            imhotep.bearing_capacity({"shape": "strip", "B": "1 m", "Df": "0 m", "phi": "55 deg", "gamma": "18 kN/m^3"})

    def test_manning_and_metamorphic_slope(self):
        a = imhotep.manning({"section": "rectangular", "b": "2 m", "y": "1 m", "n": 0.013, "S": 0.001})
        self.assertAlmostEqual(a.value("velocity"), 0.5 ** (2 / 3) * math.sqrt(0.001) / 0.013, places=10)
        b = imhotep.manning({"section": "rectangular", "b": "2 m", "y": "1 m", "n": 0.013, "S": 0.004})
        self.assertAlmostEqual(b.value("discharge") / a.value("discharge"), 2, places=10)

    def test_consolidation_cases(self):
        nc = imhotep.consolidation_settlement({"H": "4 m", "e0": 0.9, "sigma0": "80 kPa", "delta_sigma": "60 kPa", "Cc": 0.3})
        self.assertAlmostEqual(nc.value("settlement"), 0.3 * 4 / 1.9 * math.log10(140 / 80), places=12)
        oc = imhotep.consolidation_settlement({"H": "4 m", "e0": 0.9, "sigma0": "80 kPa", "delta_sigma": "60 kPa",
                                               "Cc": 0.3, "Cs": 0.05, "sigma_c": "100 kPa"})
        self.assertAlmostEqual(oc.value("settlement"), 4 / 1.9 * (0.05 * math.log10(100 / 80) + 0.3 * math.log10(1.4)), 12)
        with self.assertRaises(PtahError):
            imhotep.consolidation_settlement({"H": "4 m", "e0": 0.9, "sigma0": "80 kPa", "delta_sigma": "60 kPa",
                                              "Cc": 0.3, "sigma_c": "100 kPa"})

    def test_quantities(self):
        r = imhotep.material_quantities({"elements": [{"kind": "box", "length": "2 m", "width": "2 m", "height": "0.5 m", "count": 4},
                                                      {"kind": "cylinder", "diameter": "0.4 m", "height": "3 m"}],
                                         "waste_pct": 5, "density": "2400 kg/m^3"})
        net = 4 * 2 + math.pi * 0.04 * 3
        self.assertAlmostEqual(r.value("net_volume"), net, places=10)
        self.assertAlmostEqual(r.value("gross_volume"), net * 1.05, places=10)


class TestTesla(unittest.TestCase):
    def test_power_triangle(self):
        r = tesla.ac_power({"phases": 3, "V": "400 V", "I": "100 A", "pf": 0.8})
        s = math.sqrt(3) * 400 * 100
        self.assertAlmostEqual(r.value("S"), s, places=6)
        self.assertAlmostEqual(r.value("P"), 0.8 * s, places=6)
        self.assertAlmostEqual(r.value("Q"), 0.6 * s, places=6)
        back = tesla.ac_power({"phases": 3, "V": "400 V", "P": f"{0.8 * s} W", "pf": 0.8})
        self.assertAlmostEqual(back.value("I"), 100, places=9)

    def test_voltage_drop_single_phase_resistive(self):
        r = tesla.voltage_drop({"system": "single_phase", "V": "230 V", "length": "50 m", "I": "20 A", "pf": 1,
                                "R_per_km": "1.83 ohm/km"})
        self.assertAlmostEqual(r.value("delta_V"), 2 * 20 * 50 * 1.83e-3, places=12)
        self.assertEqual(r.checks["limit:delta_V_pct <= limit"]["status"], "UNKNOWN")

    def test_copper_resistivity_and_temperature(self):
        r = tesla.voltage_drop({"system": "dc", "V": "24 V", "length": "10 m", "I": "5 A", "material": "copper",
                                "area": "2.5 mm^2", "limit_pct": 3})
        self.assertAlmostEqual(r.value("R_per_km"), 1000 / 58 / 2.5, places=9)
        hot = tesla.voltage_drop({"system": "dc", "V": "24 V", "length": "10 m", "I": "5 A", "material": "copper",
                                  "area": "2.5 mm^2", "temperature": "70 degC"})
        self.assertAlmostEqual(hot.value("delta_V") / r.value("delta_V"), 1 + 0.00393 * 50, places=10)

    def test_dc_network_divider_and_tellegen(self):
        r = tesla.dc_network({"resistors": [{"a": "1", "b": "2", "R": "10 ohm"}, {"a": "2", "b": "0", "R": "20 ohm"},
                                            {"a": "2", "b": "0", "R": "20 ohm"}],
                              "voltage_sources": [{"plus": "1", "minus": "0", "V": "30 V"}],
                              "current_sources": [{"from": "0", "to": "2", "I": "1 A"}]})
        # node 2: (30 - v)/10 + 1 = v/10 -> v = 20
        self.assertAlmostEqual(r.outputs["node_voltages"]["2"]["value"], 20, places=9)
        self.assertEqual(r.cross_checks[0]["status"], "PASS")
        with self.assertRaises(PtahError):
            tesla.dc_network({"resistors": [{"a": "1", "b": "2", "R": "10 ohm"}]})

    def test_neutral_current(self):
        bal = tesla.load_balance({"V_LN": "230 V", "loads": [{"phase": p, "P": "5 kW", "pf": 1} for p in "ABC"]})
        self.assertLess(bal.value("neutral_current"), 1e-9)
        one = tesla.load_balance({"V_LN": "230 V", "loads": [{"phase": "A", "P": "23 kW", "pf": 1}]})
        self.assertAlmostEqual(one.value("neutral_current"), 100, places=9)

    def test_cable_capacity(self):
        r = tesla.cable_capacity({"Ib": "80 A", "I_table": "100 A", "correction_factors": [{"name": "t", "value": 0.7}],
                                  "In": "90 A"})
        self.assertEqual(r.checks["limit:Ib <= Iz"]["status"], "FAIL")
        self.assertTrue(any("without a stated source" in w for w in r.warnings))


class TestVulcan(unittest.TestCase):
    def test_saturation_pressure_reference_points(self):
        for t, p in ((0.01, 611.657), (20, 2338.8), (100, 101418.0), (-10, 259.90)):
            self.assertAlmostEqual(vulcan.p_ws(t + 273.15) / p, 1, delta=2e-4)

    def test_pipe_laminar_matches_hagen_poiseuille(self):
        r = vulcan.pipe_flow({"D": "10 mm", "L": "2 m", "roughness": "0 m", "rho": "900 kg/m^3", "mu": "0.1 Pa*s",
                              "velocity": "0.5 m/s"})
        self.assertEqual(r.outputs["regime"], "laminar")
        self.assertEqual(r.cross_checks[0]["status"], "PASS")

    def test_pipe_turbulent_colebrook_residual(self):
        r = vulcan.pipe_flow({"D": "0.1 m", "L": "100 m", "roughness": "0.045 mm", "rho": "998 kg/m^3",
                              "mu": "1.002e-3 Pa*s", "Q": "0.01 m^3/s"})
        f, re = r.value("f"), r.value("Re")
        resid = 1 / math.sqrt(f) + 2 * math.log10(0.00045 / 3.7 + 2.51 / (re * math.sqrt(f)))
        self.assertLess(abs(resid), 1e-10)
        self.assertTrue(all(x["status"] == "PASS" for x in r.cross_checks))

    def test_pipe_transitional_is_unknown(self):
        r = vulcan.pipe_flow({"D": "0.02 m", "L": "1 m", "roughness": "0 m", "rho": "1000 kg/m^3", "mu": "1e-3 Pa*s",
                              "velocity": "0.15 m/s"})
        self.assertEqual(r.outputs["regime"], "transitional")
        self.assertEqual(r.checks["phys:regime defined"]["status"], "UNKNOWN")

    def test_exchanger_lmtd_vs_ntu(self):
        r = vulcan.heat_exchanger({"flow": "counterflow", "T_hot_in": "150 degC", "T_cold_in": "20 degC",
                                   "C_hot": "2000 W/K", "C_cold": "3000 W/K", "UA": "4000 W/K"})
        self.assertEqual(r.cross_checks[0]["status"], "PASS")
        balanced = vulcan.heat_exchanger({"flow": "counterflow", "T_hot_in": "100 degC", "T_cold_in": "20 degC",
                                          "C_hot": "1000 W/K", "C_cold": "1000 W/K", "UA": "1000 W/K"})
        self.assertAlmostEqual(balanced.value("effectiveness"), 0.5, places=12)

    def test_conduction_wall(self):
        r = vulcan.heat_conduction({"geometry": "plane", "T_in": "20 degC", "T_out": "0 degC", "area": "10 m^2",
                                    "layers": [{"thickness": "0.2 m", "k": "0.8 W/(m*K)"}]})
        self.assertAlmostEqual(r.value("Q"), 20 * 0.8 * 10 / 0.2, places=9)
        cyl = vulcan.heat_conduction({"geometry": "cylinder", "T_in": "100 degC", "T_out": "20 degC", "r_inner": "0.05 m",
                                      "length": "1 m", "layers": [{"thickness": "0.05 m", "k": "0.05 W/(m*K)"}]})
        self.assertAlmostEqual(cyl.value("Q"), 80 * 2 * math.pi * 0.05 / math.log(2), places=9)

    def test_ideal_gas_molar_volume(self):
        r = vulcan.ideal_gas({"p": "101.325 kPa", "T": "273.15 K", "n": "1 mol"})
        self.assertAlmostEqual(r.value("V") * 1000, 22.41396954, places=6)
        with self.assertRaises(PtahError):
            vulcan.ideal_gas({"p": "1 bar", "T": "300 K"})

    def test_carnot_and_claims(self):
        r = vulcan.carnot_limits({"T_hot": "35 degC", "T_cold": "5 degC", "claimed_COP_cooling": 12})
        self.assertEqual(r.checks["phys:COP cooling <= Carnot limit"]["status"], "FAIL")

    def test_psychrometric_round_trip(self):
        a = vulcan.psychrometrics({"T_db": "25 degC", "p": "101.325 kPa", "RH": 50})
        b = vulcan.psychrometrics({"T_db": "25 degC", "p": "101.325 kPa", "W": a.value("W")})
        c = vulcan.psychrometrics({"T_db": "25 degC", "p": "101.325 kPa", "T_dp": f"{a.outputs['T_dp']['value']} degC"})
        self.assertAlmostEqual(b.value("RH_pct"), 50, places=9)
        self.assertAlmostEqual(c.value("RH_pct"), 50, places=6)
        with self.assertRaises(PtahError):
            vulcan.psychrometrics({"T_db": "25 degC", "p": "101.325 kPa", "T_dp": "30 degC"})

    def test_sensible_heat_refuses_absolute_delta(self):
        with self.assertRaises(UnitError):
            vulcan.sensible_heat({"cp": "4186 J/(kg*K)", "dT": "10 degC", "m": "1 kg"})
        r = vulcan.sensible_heat({"cp": "4186 J/(kg*K)", "T1": "10 degC", "T2": "20 degC", "m": "1 kg"})
        self.assertAlmostEqual(r.value("Q"), 41860, places=6)


class TestMidas(unittest.TestCase):
    def test_apu_with_productivity(self):
        r = midas.apu_matrix({"output_unit": "m3", "productivity": {"value": 8, "per": "day"}, "hours_per_day": 8,
                              "materials": [{"description": "cement", "unit": "bag", "quantity": 7, "unit_price": "10",
                                             "waste_pct": 5}],
                              "labor": [{"description": "crew", "quantity": 4, "rate": "60", "rate_per": "day"}],
                              "equipment": [{"description": "mixer", "quantity": 1, "rate": "5", "rate_per": "hour"}],
                              "minor_tools_pct": 5, "indirect_pct": 10, "profit_pct": 8})
        # materials 73.5; labour 4*60/8 = 30; equipment 1*5/(8/8 per hour) = 5; tools 1.5 -> 110; +10 % -> 121; +8 % -> 130.68
        self.assertEqual(r.outputs["direct"], "110.00")
        self.assertEqual(r.outputs["unit_price_before_tax"], "130.68")

    def test_apu_needs_hours_when_periods_differ(self):
        with self.assertRaises(PtahError):
            midas.apu_matrix({"output_unit": "m3", "productivity": {"value": 8, "per": "day"},
                              "equipment": [{"description": "m", "quantity": 1, "rate": "5", "rate_per": "hour"}]})

    def test_lifecycle_annuity(self):
        r = midas.lifecycle_cost({"initial": "0", "annual": "100", "discount_pct": "5", "years": 10})
        self.assertAlmostEqual(float(r.outputs["present_value"]), 100 * (1 - 1.05 ** -10) / 0.05, places=8)
        self.assertAlmostEqual(float(r.outputs["equivalent_annual_cost"]), 100, places=8)

    def test_lifecycle_zero_rate_and_escalation(self):
        r = midas.lifecycle_cost({"initial": "50", "annual": "10", "discount_pct": "0", "years": 4,
                                  "replacements": [{"year": 2, "cost": "20"}], "salvage": "5"})
        self.assertEqual(float(r.outputs["present_value"]), 50 + 40 + 20 - 5)
        g = midas.lifecycle_cost({"initial": "0", "annual": "100", "discount_pct": "4", "escalation_pct": "4", "years": 5})
        self.assertAlmostEqual(float(g.outputs["present_value"]), 100 * 5 / 1.04, places=8)

    def test_compare_alternatives_dominance(self):
        r = midas.compare_alternatives({"discount_pct": 5, "years": 10, "alternatives": [
            {"name": "A", "initial": 1000, "annual": 100, "scores": {"q": 8}},
            {"name": "B", "initial": 1200, "annual": 120, "scores": {"q": 7}}], "weights": {"cost": 0.5, "q": 0.5}})
        self.assertEqual(r.outputs["ranking_by_present_value"][0]["name"], "A")
        self.assertEqual(r.outputs["dominated"], [{"alternative": "B", "dominated_by": "A"}])


if __name__ == "__main__":
    unittest.main()
