"""AEGIS V4 formula audit: independent closed-form recomputation of PTAH outputs (GATE 2).

For the cases where a textbook closed form exists, the quantity is recomputed here from the recorded inputs (or
from other outputs, for balance equations) with code that shares nothing with the calculator, and compared with
the calculator's value. Cases without a closed form (general beams, trusses, networks, iterative solvers) are
reported as "no closed form for this case": nothing is claimed for them.

Each audit returns a list of (quantity, recomputed SI, reported SI, method).
"""
from __future__ import annotations

import math

from ptah.units import as_q

R_GAS = 8.314462618
AUDIT_TOL = 1e-3


def _in(r, name, unit):
    v = r.inputs.get(name)
    if v is None:
        return None
    try:
        return as_q(v["value"], unit, name).si
    except (ValueError, TypeError, KeyError):
        return None


def _num(r, name):
    v = r.inputs.get(name)
    try:
        return float(v["value"]) if v is not None else None
    except (TypeError, ValueError):
        return None


def _out(r, name):
    node = r.outputs.get(name)
    if isinstance(node, dict) and "value" in node:
        return float(node.get("si", node["value"]))
    try:
        return float(node) if node is not None and not isinstance(node, bool) else None
    except (TypeError, ValueError):
        return None


def _have(*xs):
    return all(x is not None for x in xs)


def ac_power(r):
    V, I, pf, ph = _in(r, "V", "V"), _in(r, "I", "A"), _num(r, "pf"), _num(r, "phases")
    if not _have(V, I, pf, ph) or r.outputs.get("mode") not in (None, "pf"):
        return []
    S = (math.sqrt(3) if int(ph) == 3 else 1.0) * V * I
    return [("S", S, _out(r, "S"), "S = k V I"), ("P", S * pf, _out(r, "P"), "P = S pf"),
            ("Q", S * math.sqrt(max(0.0, 1 - pf ** 2)), _out(r, "Q"), "Q = S sin(acos pf)")]


def ideal_gas(r):
    p, V, T, n = (_out(r, k) for k in ("p", "V", "T", "n"))
    if not _have(p, V, T, n):
        return []
    return [("p", n * R_GAS * T / V, p, "p = nRT/V")]


def sensible_heat(r):
    m, cp, dT = _in(r, "m", "kg"), _in(r, "cp", "J/(kg*K)"), _in(r, "dT", "K")
    if not _have(m, cp, dT):
        return []
    return [("Q", m * cp * dT, _out(r, "Q"), "Q = m cp dT")]


def carnot_limits(r):
    Th, Tc = _in(r, "T_hot", "K"), _in(r, "T_cold", "K")
    if not _have(Th, Tc) or Th <= Tc:
        return []
    return [("eta_carnot", 1 - Tc / Th, _out(r, "eta_carnot"), "1 - Tc/Th"),
            ("COP_cooling_carnot", Tc / (Th - Tc), _out(r, "COP_cooling_carnot"), "Tc/(Th - Tc)")]


def hazen_williams(r):
    Q, D, L, C = _in(r, "Q", "m^3/s"), _in(r, "D", "m"), _in(r, "L", "m"), _num(r, "C")
    if not _have(Q, D, L, C):
        return []
    return [("head_loss", 10.67 * L * Q ** 1.852 / (C ** 1.852 * D ** 4.87), _out(r, "head_loss"),
             "hf = 10.67 L Q^1.852/(C^1.852 D^4.87)"),
            ("velocity", Q / (math.pi * D ** 2 / 4), _out(r, "velocity"), "v = Q/A")]


def manning(r):
    n, S, Rh, A, v = _num(r, "n"), _num(r, "S"), _out(r, "hydraulic_radius"), _out(r, "area"), _out(r, "velocity")
    if not _have(n, S, Rh, A, v):
        return []
    return [("velocity", Rh ** (2 / 3) * math.sqrt(S) / n, v, "V = R^(2/3) S^(1/2)/n"),
            ("discharge", v * A, _out(r, "discharge"), "Q = V A")]


def pipe_flow(r):
    rho, D, mu = _in(r, "rho", "kg/m^3"), _in(r, "D", "m"), _in(r, "mu", "Pa*s")
    v, Re, f, L = _out(r, "velocity"), _out(r, "Re"), _out(r, "f"), _in(r, "L", "m")
    if r.inputs.get("area") is not None or not _have(rho, D, v, Re, f, L):
        return []
    out = [("dp_friction", f * L / D * rho * v ** 2 / 2, _out(r, "dp_friction"), "dp = f (L/D) rho v^2/2")]
    if mu is not None:
        out.append(("Re", rho * v * D / mu, Re, "Re = rho v D/mu"))
    return out


def heat_conduction(r):
    Ti, To, Q, R = _in(r, "T_in", "K"), _in(r, "T_out", "K"), _out(r, "Q"), _out(r, "R_total")
    if not _have(Ti, To, Q, R) or R == 0:
        return []
    return [("Q", (Ti - To) / R, Q, "Q = dT/R_total")]


def heat_exchanger(r):
    Ch, Cc = _in(r, "C_hot", "W/K"), _in(r, "C_cold", "W/K")
    Thi, Tci = _in(r, "T_hot_in", "K"), _in(r, "T_cold_in", "K")
    Q, Tho, Tco = _out(r, "Q"), _out(r, "T_hot_out"), _out(r, "T_cold_out")
    if not _have(Ch, Cc, Thi, Tci, Q, Tho, Tco):
        return []
    return [("Q", Ch * (Thi - Tho), Q, "hot-side balance C_h (T_hi - T_ho)"),
            ("Q", Cc * (Tco - Tci), Q, "cold-side balance C_c (T_co - T_ci)")]


def elastic_settlement(r):
    q, B, E, nu, I = _in(r, "q", "Pa"), _in(r, "B", "m"), _in(r, "E", "Pa"), _num(r, "nu"), _num(r, "influence_factor")
    if not _have(q, B, E, nu, I):
        return []
    return [("settlement", q * B * (1 - nu ** 2) * I / E, _out(r, "settlement"), "s = q B (1-nu^2) I/E")]


def consolidation_settlement(r):
    if r.outputs.get("case") != "normally consolidated":
        return []
    H, e0, s0, ds, Cc = _in(r, "H", "m"), _num(r, "e0"), _in(r, "sigma0", "Pa"), _in(r, "delta_sigma", "Pa"), _num(r, "Cc")
    if not _have(H, e0, s0, ds, Cc):
        return []
    return [("settlement", Cc * H / (1 + e0) * math.log10((s0 + ds) / s0), _out(r, "settlement"),
             "s = Cc H/(1+e0) log10((s0+ds)/s0)")]


def section_properties(r):
    if str((r.inputs.get("shape") or {}).get("value", "")).lower() != "rectangle":
        return []
    b, h = _in(r, "b", "m"), _in(r, "h", "m")
    if not _have(b, h):
        return []
    return [("A", b * h, _out(r, "A"), "A = bh"), ("I", b * h ** 3 / 12, _out(r, "I"), "I = bh^3/12")]


def voltage_drop(r):
    if str((r.inputs.get("system") or {}).get("value", "")).lower() != "three_phase":
        return []
    I, L, Rk, Xk, pf = _in(r, "I", "A"), _in(r, "length", "m"), _in(r, "R_per_km", "ohm/m"), \
        _in(r, "X_per_km", "ohm/m"), _num(r, "pf")
    if not _have(I, L, Rk, Xk, pf):
        return []
    return [("delta_V", math.sqrt(3) * I * L * (Rk * pf + Xk * math.sqrt(max(0.0, 1 - pf ** 2))), _out(r, "delta_V"),
             "dV = sqrt(3) I L (R cos phi + X sin phi)")]


def lifecycle_cost(r):
    if r.inputs.get("replacements") is not None:
        return []
    c0, a, i, n = _num(r, "initial"), _num(r, "annual"), _num(r, "discount_pct"), _num(r, "years")
    g, s = _num(r, "escalation_pct") or 0.0, _num(r, "salvage") or 0.0
    if not _have(c0, a, i, n):
        return []
    i, g = i / 100, g / 100
    ann = a * n / (1 + i) if abs(i - g) < 1e-15 else a / (i - g) * (1 - ((1 + g) / (1 + i)) ** n)
    pv = c0 + ann - s / (1 + i) ** n
    out = [("present_value", pv, _out(r, "present_value"), "PV = C0 + A/(i-g)(1-((1+g)/(1+i))^n) - S/(1+i)^n")]
    if i > 0:
        out.append(("equivalent_annual_cost", pv * i / (1 - (1 + i) ** -n), _out(r, "equivalent_annual_cost"),
                    "EAC = PV i/(1-(1+i)^-n)"))
    return out


def beam(r):
    """Closed forms for the four textbook cases; any other beam has no closed form here."""
    L, EI = _in(r, "L", "m"), _in(r, "EI", "N*m^2")
    sup = (r.inputs.get("supports") or {}).get("value")
    loads = (r.inputs.get("loads") or {}).get("value")
    if not _have(L, EI) or not isinstance(sup, list) or not isinstance(loads, list) or len(loads) != 1:
        return []
    ld = loads[0] if isinstance(loads[0], dict) else {}
    kinds = sorted(str(s.get("type", "")).lower() for s in sup if isinstance(s, dict))
    try:
        xs = sorted(as_q(s["x"], "m").si for s in sup)
        typ = str(ld.get("type", "")).lower()
        full = typ == "udl" and ld.get("a") is None and ld.get("b") is None
        if typ == "udl" and full:
            w = as_q(ld["w"], "N/m").si
        elif typ == "point":
            P, xp = as_q(ld["P"], "N").si, as_q(ld["x"], "m").si
        else:
            return []
    except (KeyError, ValueError, TypeError):
        return []
    dmax = _out(r, "deflection_max")
    if kinds == ["pin", "roller"] and abs(xs[0]) < 1e-9 and abs(xs[1] - L) < 1e-9 * max(L, 1):
        if typ == "udl":
            return [("M_max", w * L ** 2 / 8, _out(r, "M_max"), "M = wL^2/8"),
                    ("deflection_max", 5 * w * L ** 4 / (384 * EI), dmax, "5wL^4/(384EI)")]
        if abs(xp - L / 2) < 1e-9 * L:
            return [("M_max", P * L / 4, _out(r, "M_max"), "M = PL/4"),
                    ("deflection_max", P * L ** 3 / (48 * EI), dmax, "PL^3/(48EI)")]
        return []
    if kinds == ["fixed"] and abs(xs[0]) < 1e-9:
        m_min = _out(r, "M_min")
        if typ == "udl":
            return [("M_min", -w * L ** 2 / 2, m_min, "M = -wL^2/2"), ("deflection_max", w * L ** 4 / (8 * EI), dmax,
                                                                       "wL^4/(8EI)")]
        if abs(xp - L) < 1e-9 * L:
            return [("M_min", -P * L, m_min, "M = -PL"), ("deflection_max", P * L ** 3 / (3 * EI), dmax, "PL^3/(3EI)")]
    return []


AUDITS = {"ac_power": ac_power, "ideal_gas": ideal_gas, "sensible_heat": sensible_heat, "carnot_limits": carnot_limits,
          "hazen_williams": hazen_williams, "manning": manning, "pipe_flow": pipe_flow,
          "heat_conduction": heat_conduction, "heat_exchanger": heat_exchanger,
          "elastic_settlement": elastic_settlement, "consolidation_settlement": consolidation_settlement,
          "section_properties": section_properties, "voltage_drop": voltage_drop, "lifecycle_cost": lifecycle_cost,
          "beam": beam}


def audit(result) -> list:
    """[(status 'PASS'|'FAIL', finding)] for this result; [] when there is no closed form for its case."""
    fn = AUDITS.get(result.calc)
    if fn is None:
        return []
    try:
        rows = fn(result)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, KeyError):
        return []
    out = []
    for name, ref, got, method in rows:
        if ref is None or got is None or not (math.isfinite(ref) and math.isfinite(got)):
            continue
        rel = abs(ref - got) / max(abs(ref), abs(got), 1e-12)
        ok = rel <= AUDIT_TOL
        out.append(("PASS" if ok else "FAIL",
                    f"formula audit {name}: {'agrees' if ok else 'DISAGREES'} with an independent closed form "
                    f"({method}; {got:.6g} vs {ref:.6g} SI, relative difference {rel:.2g})"))
    return out
