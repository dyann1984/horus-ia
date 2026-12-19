"""AEGIS V4 physical-constraint rules (GATE 3): bounds every engineer checks, applied to the outputs.

Generic rules work on output names and SI dimensions (absolute temperatures above 0 K, efficiencies and
effectivenesses within [0, 1], positive COP and friction factor, power factor within [0, 1]); calculation rules
check balances (apparent power, circuit power, heat-exchanger second law, flow regime against Reynolds number).
A rule only runs when its quantities exist; nothing is reported for the others.
"""
from __future__ import annotations

import math
import re

EFF = re.compile(r"(^|_)(eta|efficiency|effectiveness)($|_)", re.I)


def _si(node):
    if isinstance(node, dict) and "value" in node:
        try:
            return float(node.get("si", node["value"])), node.get("si_unit", node.get("unit", "1"))
        except (TypeError, ValueError):
            return None
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        return float(node), "1"
    return None


def _walk(node, path=""):
    if isinstance(node, dict) and "value" in node:
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}.{i}" if path else str(i))
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        yield path, node


def _rule(out, ok, text):
    out.append(("PASS" if ok else "FAIL", f"physics: {text}: {'holds' if ok else 'VIOLATED'}"))


def scan(result) -> list:
    out = []
    o = result.outputs
    for path, node in _walk(o):
        got = _si(node)
        if got is None or not math.isfinite(got[0]):
            continue
        v, unit = got
        leaf = path.rsplit(".", 1)[-1]
        if unit == "K" and (leaf == "T" or leaf.startswith("T_")) and isinstance(node, dict):
            _rule(out, v > 0, f"{path} is an absolute temperature above 0 K ({v:.6g} K)")
        elif EFF.search(leaf):
            _rule(out, -1e-12 <= v <= 1 + 1e-12, f"{path} within [0, 1] ({v:.6g})")
        elif leaf.upper().startswith("COP"):
            _rule(out, v > 0, f"{path} positive ({v:.6g})")
        elif leaf == "pf":
            _rule(out, 0 <= v <= 1 + 1e-12, f"power factor within [0, 1] ({v:.6g})")
        elif leaf == "f" and result.calc == "pipe_flow":
            _rule(out, v > 0, f"friction factor positive ({v:.6g})")

    def val(name):
        g = _si(o.get(name))
        return g[0] if g else None

    if result.calc == "ac_power" and None not in (val("P"), val("Q"), val("S")):
        P, Q, S = val("P"), val("Q"), val("S")
        _rule(out, abs(math.hypot(P, Q) - S) <= 1e-6 * max(S, 1e-12), "S^2 = P^2 + Q^2")
    if result.calc == "dc_network" and None not in (val("power_supplied"), val("power_dissipated")):
        a, b = val("power_supplied"), val("power_dissipated")
        _rule(out, abs(a - b) <= 1e-6 * max(abs(a), abs(b), 1e-12), "power supplied equals power dissipated")
    if result.calc == "heat_exchanger" and result.inputs:
        tho, tco = val("T_hot_out"), val("T_cold_out")
        thi = _in_si(result, "T_hot_in")
        tci = _in_si(result, "T_cold_in")
        if None not in (tho, tco, thi, tci):
            _rule(out, tho >= tci - 1e-9 and tco <= thi + 1e-9,
                  "second law: hot outlet not below cold inlet, cold outlet not above hot inlet")
    if result.calc == "pipe_flow" and val("Re") is not None and isinstance(o.get("regime"), str):
        re_, regime = val("Re"), o["regime"]
        consistent = not ((regime == "laminar" and re_ > 4000) or (regime == "turbulent" and re_ < 2000))
        _rule(out, consistent, f"flow regime '{regime}' consistent with Re = {re_:.6g}")
    return out


DIMS = {  # V5 AMUN: expected dimensions of the main outputs, written from physics, not read from PTAH
    "beam": {"M_max": "N*m", "M_min": "N*m", "deflection_max": "m", "V_abs_max": "N"},
    "section_properties": {"A": "m^2", "I": "m^4", "S_top": "m^3", "S_bottom": "m^3", "Z_plastic": "m^3",
                           "r_gyration": "m"},
    "member_stress": {k: "Pa" for k in ("sigma_axial", "sigma_top", "sigma_bottom", "sigma_max_abs", "tau_max")},
    "equilibrium": {"sum_Fx": "N", "sum_Fy": "N", "sum_M_origin": "N*m"},
    "truss2d": {"max_displacement": "m"},
    "bearing_capacity": {"q_ult": "Pa", "overburden_q": "Pa", "q_allow": "Pa"},
    "elastic_settlement": {"settlement": "m"}, "consolidation_settlement": {"settlement": "m"},
    "manning": {"velocity": "m/s", "discharge": "m^3/s", "area": "m^2", "wetted_perimeter": "m",
                "hydraulic_radius": "m"},
    "hazen_williams": {"head_loss": "m", "velocity": "m/s"},
    "pipe_flow": {"velocity": "m/s", "dp_friction": "Pa"},
    "material_quantities": {"net_volume": "m^3", "gross_volume": "m^3", "formwork_sides": "m^2", "mass": "kg"},
    "ac_power": {"P": "W", "Q": "W", "S": "W", "I": "A", "V": "V"},
    "voltage_drop": {"delta_V": "V"}, "dc_network": {"power_dissipated": "W", "power_supplied": "W"},
    "load_balance": {"neutral_current": "A", "total_P": "W"}, "cable_capacity": {"Ib": "A", "Iz": "A"},
    "ideal_gas": {"p": "Pa", "V": "m^3", "T": "K", "n": "mol"}, "sensible_heat": {"Q": "J"},
    "carnot_limits": {}, "heat_conduction": {"Q": "W", "R_total": "K/W"},
    "heat_exchanger": {"Q": "W", "T_hot_out": "K", "T_cold_out": "K"},
    "psychrometrics": {"h": "J/kg", "v": "m^3/kg", "p_w": "Pa", "p_ws": "Pa", "T_dp": "K"},
    "air_process": {"mdot_dry_air": "kg/s", "Q_total": "W", "Q_sensible": "W", "Q_latent": "W", "condensate": "kg/s"},
}


def dimensions(result) -> list:
    """GATE 3 (V5): each listed output carries the SI dimensions physics requires."""
    from ptah.units import Quantity, UnitError
    out = []
    for name, unit in DIMS.get(result.calc, {}).items():
        node = result.outputs.get(name)
        if not (isinstance(node, dict) and node.get("si_unit")):
            continue
        try:
            ok = Quantity(1.0, node["si_unit"]).dims == Quantity(1.0, unit).dims
        except (UnitError, ValueError):
            ok = False
        _rule(out, ok, f"{name} has the dimensions of {unit} (reported {node['si_unit']})")
    return out


def _in_si(result, name):
    from ptah.units import as_q
    v = result.inputs.get(name)
    if v is None:
        return None
    try:
        return as_q(v["value"], "K", name).si
    except (ValueError, TypeError, KeyError):
        return None
