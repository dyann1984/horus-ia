"""PTAH: HORUS deterministic engineering engine.

Registry of calculators by role. Every calculator takes a JSON object of
inputs (dimensional values carry units: "12 kN", {"value": 12, "unit": "kN"})
and returns a traceable `CalcResult`. These are automated checks: they do not
replace review by a qualified professional engineer.
"""
from __future__ import annotations

import dataclasses

from ptah import atlas, imhotep, midas, tesla, vulcan


@dataclasses.dataclass(frozen=True)
class Calc:
    fn: object
    role: str
    summary: str
    inputs: str
    budgeted: bool = False


CALCS = {
    # IMHOTEP - civil
    "bearing_capacity": Calc(imhotep.bearing_capacity, "IMHOTEP", "shallow footing ultimate and allowable bearing pressure",
                             "shape strip|rectangle|square|circle, B, L (rectangle), Df, phi, c, gamma, gamma_above?, "
                             "n_gamma vesic|meyerhof|hansen?, depth_factors?, factor_of_safety?, applied_pressure?"),
    "elastic_settlement": Calc(imhotep.elastic_settlement, "IMHOTEP", "immediate settlement on an elastic half-space",
                               "q, B, E, nu, influence_factor"),
    "consolidation_settlement": Calc(imhotep.consolidation_settlement, "IMHOTEP", "1-D primary consolidation settlement",
                                     "H, e0, sigma0, delta_sigma, Cc, Cs?, sigma_c?"),
    "manning": Calc(imhotep.manning, "IMHOTEP", "uniform open-channel flow (velocity, discharge, Froude)",
                    "section rectangular|trapezoidal|circular_full|general, b, y, z, D, A, P, T, n, S"),
    "hazen_williams": Calc(imhotep.hazen_williams, "IMHOTEP", "head loss of water in pressure pipes", "Q, D, L, C"),
    "material_quantities": Calc(imhotep.material_quantities, "IMHOTEP", "volumes, formwork and mass of elements",
                                "elements [{kind box|cylinder, length, width, height | diameter, height, count, name}], "
                                "waste_pct?, density?"),
    # ATLAS - structural
    "beam": Calc(atlas.beam, "ATLAS", "beam reactions, shear, moment, deflection (any supports)",
                 "L, EI?, supports [{x, type pin|roller|fixed}], loads [{type point: x, P | udl: w, a?, b? | "
                 "linear: w1, w2, a, b | moment: x, M (ccw +)}] (downward loads +), deflection_limit_ratio?", True),
    "truss2d": Calc(atlas.truss2d, "ATLAS", "2D pin-jointed truss forces, reactions, displacements",
                    "nodes {id: [x, y]}, length_unit?, members [{i, j, E?, A?, name?}], E?, A?, supports {id: pin|"
                    "roller_x|roller_y}, loads {id: [Fx, Fy]}, force_unit?", True),
    "equilibrium": Calc(atlas.equilibrium, "ATLAS", "check a planar free body for force and moment equilibrium, "
                        "or (mode resultant) sum a force system into its resultant and moment about the origin",
                        "mode check|resultant?, forces [{Fx, Fy, x, y}], couples [{M}]?, tolerance?"),
    "section_properties": Calc(atlas.section_properties, "ATLAS", "area, inertia, section and plastic moduli",
                               "shape rectangle|i_section|t_section|circle|hollow_circle|rectangles, dimensions"),
    "member_stress": Calc(atlas.member_stress, "ATLAS", "axial, bending and shear stresses with optional allowables",
                          "section {...}, N?, M?, V?, allowable_sigma?, allowable_tau?"),
    # TESLA - electrical
    "ac_power": Calc(tesla.ac_power, "TESLA", "active, reactive, apparent power and current",
                     "phases 1|3, V, I | P | S, pf, pf_type? (or P and Q)"),
    "voltage_drop": Calc(tesla.voltage_drop, "TESLA", "conductor voltage drop and losses",
                         "system dc|single_phase|three_phase, V, length (one-way), I | P with pf, R_per_km & X_per_km "
                         "| material copper|aluminium, area, temperature?; limit_pct?"),
    "dc_network": Calc(tesla.dc_network, "TESLA", "DC circuit node voltages and currents (MNA)",
                       "resistors [{a, b, R}], voltage_sources [{plus, minus, V}]?, current_sources [{from, to, I}]?; "
                       "node '0' is ground"),
    "load_balance": Calc(tesla.load_balance, "TESLA", "phase loading, unbalance and neutral current",
                         "V_LN, loads [{phase A|B|C|ABC, P, pf}], limit_unbalance_pct?"),
    "cable_capacity": Calc(tesla.cable_capacity, "TESLA", "design current vs derated ampacity and protection",
                           "Ib | (P, V, pf, phases), I_table, correction_factors [{name, value, source}]?, In?, I2?"),
    # VULCAN - mechanical
    "ideal_gas": Calc(vulcan.ideal_gas, "VULCAN", "solve p V = n R T for the missing variable",
                      "three of p, V, T, n | m with M or R_specific"),
    "sensible_heat": Calc(vulcan.sensible_heat, "VULCAN", "Q = m cp dT", "cp, dT | T1, T2, m | mdot"),
    "carnot_limits": Calc(vulcan.carnot_limits, "VULCAN", "Carnot efficiency and COP bounds",
                          "T_hot, T_cold, claimed_efficiency?, claimed_COP_cooling?, claimed_COP_heating?"),
    "pipe_flow": Calc(vulcan.pipe_flow, "VULCAN", "Darcy-Weisbach pressure drop with Colebrook friction",
                      "D, L, roughness, rho, mu | nu, Q | velocity, K_minor?, dz?, area? (non-circular)", True),
    "heat_conduction": Calc(vulcan.heat_conduction, "VULCAN", "multilayer plane or cylindrical wall heat flow",
                            "geometry plane|cylinder, T_in, T_out, layers [{thickness, k}], area | r_inner, length, "
                            "h_in?, h_out?"),
    "heat_exchanger": Calc(vulcan.heat_exchanger, "VULCAN", "heat exchanger rating (e-NTU) or sizing (LMTD)",
                           "flow counterflow|parallel, T_hot_in, T_cold_in, C_hot, C_cold, UA | T_hot_out"),
    "psychrometrics": Calc(vulcan.psychrometrics, "VULCAN", "moist air state (W, RH, h, v, dew point)",
                           "T_db, p, RH | W | T_dp | T_wb"),
    "air_process": Calc(vulcan.air_process, "VULCAN", "HVAC coil/air process sensible, latent and total loads",
                        "p, T1, T2, state1_RH|W|T_dp|T_wb, state2_..., mdot_da | Vdot"),
    # MIDAS - cost
    "apu_matrix": Calc(midas.apu_matrix, "MIDAS", "unit-price analysis with materials, equipment, labour and productivity",
                       "output_unit, productivity {value, per hour|day}, hours_per_day?, materials [{description, unit, "
                       "quantity, unit_price, waste_pct?}], equipment|labor [{description, quantity, rate, rate_per}], "
                       "minor_tools_pct?, indirect_pct?, financing_pct?, profit_pct?, decimals?"),
    "lifecycle_cost": Calc(midas.lifecycle_cost, "MIDAS", "present value and equivalent annual cost",
                           "initial, annual, escalation_pct?, discount_pct, years, replacements [{year, cost}]?, salvage?; "
                           "every *_pct as 8, '8%', '50 bp' or {value: 0.08, unit: fraction} (a bare 0.08 is refused: "
                           "say 8 % or 0.08 %)"),
    "compare_alternatives": Calc(midas.compare_alternatives, "MIDAS", "rank alternatives by PV and weighted score",
                                 "discount_pct, years, alternatives [{name, initial, annual, ..., scores {criterion: "
                                 "value}}], weights {cost, criterion: weight}"),
}
ROLES = ("IMHOTEP", "ATLAS", "TESLA", "VULCAN", "MIDAS")


def for_roles(roles) -> list:
    roles = set(roles)
    return [name for name, c in CALCS.items() if c.role in roles]
