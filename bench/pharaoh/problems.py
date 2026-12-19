"""PHARAOH problem set: independent engineering problems with closed-form references.

Every reference value is computed here from textbook closed-form expressions (or, for
Colebrook, a separate fixed-point solve), never by calling PTAH, so the benchmark checks
PTAH and the model against an independent implementation. Parameters come from a fixed
seed per problem family; the set is generated, not taken from any evaluation data.

Each problem carries:
  id, discipline, family, statement (text given to the model), answers {name: unit},
  expected {name: value in that unit}, ptah {calc, inputs}, map {name: PTAH output path},
  formula (method only; no code clause is cited), tol (relative, for model answers).
"""
from __future__ import annotations

import math
import random

R_GAS = 8.314462618  # J/(mol K), exact SI 2019 value (N_A * k)
VARIANTS = 5
DISCIPLINES = ("structural", "electrical", "hydraulic", "mechanical", "financial")
LIVE_TOL = 0.005


def _r(x: float, sig: int = 3) -> float:
    """Rounded 'nice' input value."""
    if x == 0:
        return 0.0
    return round(x, sig - 1 - int(math.floor(math.log10(abs(x)))))


def _fmt(x: float) -> str:
    return f"{x:g}"


FAMILIES = []


def family(discipline: str):
    def deco(fn):
        FAMILIES.append((discipline, fn.__name__, fn))
        return fn
    return deco


# ---------------------------------------------------------------- structural
@family("structural")
def ss_beam_udl(g):
    L, w, EI = _r(g.uniform(3, 12), 2), _r(g.uniform(5, 40), 2), _r(g.uniform(8e3, 6e4), 2)
    return dict(
        statement=f"A simply supported beam spans {_fmt(L)} m and carries a uniformly distributed load of {_fmt(w)} kN/m "
                  f"over the whole span. EI = {_fmt(EI)} kN*m^2. Find the maximum bending moment (kN*m), the maximum "
                  f"deflection (mm) and the support reaction (kN).",
        answers={"M_max": "kN*m", "deflection_max": "mm", "reaction": "kN"},
        expected={"M_max": w * L ** 2 / 8, "deflection_max": 5 * w * L ** 4 / (384 * EI) * 1000, "reaction": w * L / 2},
        ptah=("beam", {"L": f"{_fmt(L)} m", "EI": f"{_fmt(EI)} kN*m^2",
                       "supports": [{"x": "0 m", "type": "pin"}, {"x": f"{_fmt(L)} m", "type": "roller"}],
                       "loads": [{"type": "udl", "w": f"{_fmt(w)} kN/m"}]}),
        map={"M_max": "M_max", "deflection_max": "deflection_max", "reaction": "V_abs_max"},
        formula="M = wL^2/8, delta = 5wL^4/(384EI), R = wL/2 (elastic beam theory)")


@family("structural")
def ss_beam_point(g):
    L, P, EI = _r(g.uniform(3, 10), 2), _r(g.uniform(10, 120), 2), _r(g.uniform(8e3, 6e4), 2)
    return dict(
        statement=f"A simply supported beam of span {_fmt(L)} m carries a point load of {_fmt(P)} kN at midspan. "
                  f"EI = {_fmt(EI)} kN*m^2. Find the maximum bending moment (kN*m) and the maximum deflection (mm).",
        answers={"M_max": "kN*m", "deflection_max": "mm"},
        expected={"M_max": P * L / 4, "deflection_max": P * L ** 3 / (48 * EI) * 1000},
        ptah=("beam", {"L": f"{_fmt(L)} m", "EI": f"{_fmt(EI)} kN*m^2",
                       "supports": [{"x": "0 m", "type": "pin"}, {"x": f"{_fmt(L)} m", "type": "roller"}],
                       "loads": [{"type": "point", "x": f"{_fmt(L / 2)} m", "P": f"{_fmt(P)} kN"}]}),
        map={"M_max": "M_max", "deflection_max": "deflection_max"},
        formula="M = PL/4, delta = PL^3/(48EI)")


@family("structural")
def cantilever_point(g):
    L, P, EI = _r(g.uniform(1.5, 5), 2), _r(g.uniform(5, 60), 2), _r(g.uniform(4e3, 4e4), 2)
    return dict(
        statement=f"A cantilever of length {_fmt(L)} m, fixed at one end, carries a point load of {_fmt(P)} kN at its "
                  f"free end. EI = {_fmt(EI)} kN*m^2. Find the magnitude of the fixed-end moment (kN*m) and the tip "
                  f"deflection (mm).",
        answers={"M_fixed": "kN*m", "deflection_max": "mm"},
        expected={"M_fixed": P * L, "deflection_max": P * L ** 3 / (3 * EI) * 1000},
        ptah=("beam", {"L": f"{_fmt(L)} m", "EI": f"{_fmt(EI)} kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}],
                       "loads": [{"type": "point", "x": f"{_fmt(L)} m", "P": f"{_fmt(P)} kN"}]}),
        map={"M_fixed": "-M_min", "deflection_max": "deflection_max"},
        formula="M = PL, delta = PL^3/(3EI)")


@family("structural")
def cantilever_udl(g):
    L, w, EI = _r(g.uniform(1.5, 5), 2), _r(g.uniform(2, 30), 2), _r(g.uniform(4e3, 4e4), 2)
    return dict(
        statement=f"A cantilever of length {_fmt(L)} m carries a uniformly distributed load of {_fmt(w)} kN/m over its "
                  f"full length. EI = {_fmt(EI)} kN*m^2. Find the magnitude of the fixed-end moment (kN*m) and the "
                  f"tip deflection (mm).",
        answers={"M_fixed": "kN*m", "deflection_max": "mm"},
        expected={"M_fixed": w * L ** 2 / 2, "deflection_max": w * L ** 4 / (8 * EI) * 1000},
        ptah=("beam", {"L": f"{_fmt(L)} m", "EI": f"{_fmt(EI)} kN*m^2", "supports": [{"x": "0 m", "type": "fixed"}],
                       "loads": [{"type": "udl", "w": f"{_fmt(w)} kN/m"}]}),
        map={"M_fixed": "-M_min", "deflection_max": "deflection_max"},
        formula="M = wL^2/2, delta = wL^4/(8EI)")


@family("structural")
def rect_section(g):
    b, h = _r(g.uniform(150, 400), 2), _r(g.uniform(300, 900), 2)
    return dict(
        statement=f"A solid rectangular section is {_fmt(b)} mm wide and {_fmt(h)} mm deep. Find its area (mm^2), "
                  f"second moment of area about the strong axis (mm^4) and elastic section modulus (mm^3).",
        answers={"A": "mm^2", "I": "mm^4", "S": "mm^3"},
        expected={"A": b * h, "I": b * h ** 3 / 12, "S": b * h ** 2 / 6},
        ptah=("section_properties", {"shape": "rectangle", "b": f"{_fmt(b)} mm", "h": f"{_fmt(h)} mm"}),
        map={"A": "A", "I": "I", "S": "S_top"},
        formula="A = bh, I = bh^3/12, S = bh^2/6")


@family("structural")
def combined_stress(g):
    b, h = _r(g.uniform(150, 350), 2), _r(g.uniform(300, 700), 2)
    N, M = _r(g.uniform(50, 800), 2), _r(g.uniform(10, 200), 2)
    A, S = b * h, b * h ** 2 / 6
    return dict(
        statement=f"A rectangular section {_fmt(b)} mm wide by {_fmt(h)} mm deep carries an axial tension of "
                  f"{_fmt(N)} kN and a bending moment of {_fmt(M)} kN*m. Find the axial stress (MPa) and the maximum "
                  f"absolute normal stress (MPa).",
        answers={"sigma_axial": "MPa", "sigma_max_abs": "MPa"},
        expected={"sigma_axial": N * 1e3 / A, "sigma_max_abs": N * 1e3 / A + M * 1e6 / S},
        ptah=("member_stress", {"section": {"shape": "rectangle", "b": f"{_fmt(b)} mm", "h": f"{_fmt(h)} mm"},
                                "N": f"{_fmt(N)} kN", "M": f"{_fmt(M)} kN*m"}),
        map={"sigma_axial": "sigma_axial", "sigma_max_abs": "sigma_max_abs"},
        formula="sigma = N/A + M/S")


@family("structural")
def elastic_settlement(g):
    q, B, E = _r(g.uniform(80, 300), 2), _r(g.uniform(1, 4), 2), _r(g.uniform(8, 60), 2)
    nu, I = _r(g.uniform(0.2, 0.45), 2), _r(g.uniform(0.8, 1.5), 3)
    return dict(
        statement=f"A footing of width {_fmt(B)} m applies {_fmt(q)} kPa to an elastic soil with E = {_fmt(E)} MPa and "
                  f"Poisson's ratio {_fmt(nu)}. Using an influence factor of {_fmt(I)}, find the immediate settlement "
                  f"(mm) with s = q B (1 - nu^2) I / E.",
        answers={"settlement": "mm"},
        expected={"settlement": q * B * (1 - nu ** 2) * I / (E * 1e3) * 1000},
        ptah=("elastic_settlement", {"q": f"{_fmt(q)} kPa", "B": f"{_fmt(B)} m", "E": f"{_fmt(E)} MPa", "nu": nu,
                                     "influence_factor": I}),
        map={"settlement": "settlement"},
        formula="s = q B (1 - nu^2) I / E (elastic half-space)")


@family("structural")
def consolidation(g):
    H, e0 = _r(g.uniform(2, 10), 2), _r(g.uniform(0.6, 1.4), 2)
    s0, ds, Cc = _r(g.uniform(50, 200), 2), _r(g.uniform(20, 150), 2), _r(g.uniform(0.15, 0.6), 2)
    return dict(
        statement=f"A normally consolidated clay layer {_fmt(H)} m thick has e0 = {_fmt(e0)}, Cc = {_fmt(Cc)} and an "
                  f"initial effective stress of {_fmt(s0)} kPa at mid-depth. A load adds {_fmt(ds)} kPa. Find the "
                  f"primary consolidation settlement (mm).",
        answers={"settlement": "mm"},
        expected={"settlement": Cc * H / (1 + e0) * math.log10((s0 + ds) / s0) * 1000},
        ptah=("consolidation_settlement", {"H": f"{_fmt(H)} m", "e0": e0, "sigma0": f"{_fmt(s0)} kPa",
                                           "delta_sigma": f"{_fmt(ds)} kPa", "Cc": Cc}),
        map={"settlement": "settlement"},
        formula="s = Cc H/(1+e0) log10((sigma0+dsigma)/sigma0) (Terzaghi 1-D)")


# ---------------------------------------------------------------- electrical
@family("electrical")
def three_phase_power(g):
    V, I, pf = g.choice([380, 400, 415, 480]), _r(g.uniform(20, 400), 2), _r(g.uniform(0.7, 0.98), 2)
    return dict(
        statement=f"A balanced three-phase load draws {_fmt(I)} A at {V} V line-to-line with a power factor of "
                  f"{_fmt(pf)} lagging. Find the active power (kW), reactive power (kvar) and apparent power (kVA).",
        answers={"P": "kW", "Q": "kvar", "S": "kVA"},
        expected={"P": math.sqrt(3) * V * I * pf / 1e3, "Q": math.sqrt(3) * V * I * math.sin(math.acos(pf)) / 1e3,
                  "S": math.sqrt(3) * V * I / 1e3},
        ptah=("ac_power", {"phases": 3, "V": f"{V} V", "I": f"{_fmt(I)} A", "pf": pf}),
        map={"P": "P", "Q": "Q", "S": "S"},
        formula="S = sqrt(3) V I, P = S pf, Q = S sin(acos pf)")


@family("electrical")
def single_phase_power(g):
    V, I, pf = g.choice([120, 127, 220, 230, 240]), _r(g.uniform(2, 60), 2), _r(g.uniform(0.6, 0.99), 2)
    return dict(
        statement=f"A single-phase load draws {_fmt(I)} A from a {V} V supply at a power factor of {_fmt(pf)} lagging. "
                  f"Find the active power (kW) and apparent power (kVA).",
        answers={"P": "kW", "S": "kVA"},
        expected={"P": V * I * pf / 1e3, "S": V * I / 1e3},
        ptah=("ac_power", {"phases": 1, "V": f"{V} V", "I": f"{_fmt(I)} A", "pf": pf}),
        map={"P": "P", "S": "S"},
        formula="S = V I, P = S pf")


@family("electrical")
def voltage_drop_3ph(g):
    V, L, I = g.choice([400, 415, 480]), _r(g.uniform(30, 250), 2), _r(g.uniform(30, 300), 2)
    pf, R, X = _r(g.uniform(0.75, 0.95), 2), _r(g.uniform(0.1, 1.2), 2), _r(g.uniform(0.07, 0.1), 2)
    sinp = math.sin(math.acos(pf))
    dv = math.sqrt(3) * I * (L / 1000) * (R * pf + X * sinp)
    return dict(
        statement=f"A three-phase {V} V feeder is {_fmt(L)} m long (one way) and carries {_fmt(I)} A at a power factor "
                  f"of {_fmt(pf)}. The cable has R = {_fmt(R)} ohm/km and X = {_fmt(X)} ohm/km per phase. Using "
                  f"dV = sqrt(3) I L (R cos(phi) + X sin(phi)), find the voltage drop (V) and the drop as a percentage "
                  f"of the nominal voltage (%).",
        answers={"delta_V": "V", "delta_V_pct": "%"},
        expected={"delta_V": dv, "delta_V_pct": dv / V * 100},
        ptah=("voltage_drop", {"system": "three_phase", "V": f"{V} V", "length": f"{_fmt(L)} m", "I": f"{_fmt(I)} A",
                               "pf": pf, "R_per_km": f"{_fmt(R)} ohm/km", "X_per_km": f"{_fmt(X)} ohm/km"}),
        map={"delta_V": "delta_V", "delta_V_pct": "delta_V_pct"},
        formula="dV = sqrt(3) I L (R cos phi + X sin phi)")


@family("electrical")
def voltage_divider(g):
    Vs, R1, R2 = _r(g.uniform(5, 48), 2), _r(g.uniform(100, 5000), 2), _r(g.uniform(100, 5000), 2)
    i = Vs / (R1 + R2)
    return dict(
        statement=f"A {_fmt(Vs)} V DC source feeds resistors R1 = {_fmt(R1)} ohm and R2 = {_fmt(R2)} ohm in series "
                  f"(R2 connected to the negative terminal). Find the voltage across R2 (V) and the total power "
                  f"dissipated (W).",
        answers={"V_R2": "V", "power": "W"},
        expected={"V_R2": Vs * R2 / (R1 + R2), "power": Vs * i},
        ptah=("dc_network", {"resistors": [{"a": "1", "b": "2", "R": f"{_fmt(R1)} ohm"},
                                           {"a": "2", "b": "0", "R": f"{_fmt(R2)} ohm"}],
                             "voltage_sources": [{"plus": "1", "minus": "0", "V": f"{_fmt(Vs)} V"}]}),
        map={"V_R2": "node_voltages.2", "power": "power_dissipated"},
        formula="V2 = Vs R2/(R1+R2), P = Vs^2/(R1+R2)")


@family("electrical")
def parallel_resistors(g):
    Vs, R1, R2 = _r(g.uniform(5, 24), 2), _r(g.uniform(50, 2000), 2), _r(g.uniform(50, 2000), 2)
    Rs = _r(g.uniform(10, 500), 2)
    Rp = R1 * R2 / (R1 + R2)
    i = Vs / (Rs + Rp)
    return dict(
        statement=f"A {_fmt(Vs)} V DC source feeds a series resistor Rs = {_fmt(Rs)} ohm followed by R1 = {_fmt(R1)} "
                  f"ohm and R2 = {_fmt(R2)} ohm in parallel (returning to the negative terminal). Find the voltage "
                  f"across the parallel pair (V) and the total power delivered by the source (W).",
        answers={"V_parallel": "V", "power": "W"},
        expected={"V_parallel": i * Rp, "power": Vs * i},
        ptah=("dc_network", {"resistors": [{"a": "1", "b": "2", "R": f"{_fmt(Rs)} ohm"},
                                           {"a": "2", "b": "0", "R": f"{_fmt(R1)} ohm"},
                                           {"a": "2", "b": "0", "R": f"{_fmt(R2)} ohm"}],
                             "voltage_sources": [{"plus": "1", "minus": "0", "V": f"{_fmt(Vs)} V"}]}),
        map={"V_parallel": "node_voltages.2", "power": "power_dissipated"},
        formula="Rp = R1R2/(R1+R2), I = Vs/(Rs+Rp)")


# ---------------------------------------------------------------- hydraulic
@family("hydraulic")
def manning_rect(g):
    b, y, n, S = _r(g.uniform(1, 6), 2), _r(g.uniform(0.3, 2), 2), _r(g.uniform(0.011, 0.03), 2), \
        _r(g.uniform(2e-4, 4e-3), 2)
    A, P = b * y, b + 2 * y
    V = (1 / n) * (A / P) ** (2 / 3) * math.sqrt(S)
    return dict(
        statement=f"A rectangular open channel {_fmt(b)} m wide flows {_fmt(y)} m deep in uniform flow. Manning n = "
                  f"{_fmt(n)} and the bed slope is {_fmt(S)}. Find the mean velocity (m/s) and the discharge (m^3/s).",
        answers={"velocity": "m/s", "discharge": "m^3/s"},
        expected={"velocity": V, "discharge": V * A},
        ptah=("manning", {"section": "rectangular", "b": f"{_fmt(b)} m", "y": f"{_fmt(y)} m", "n": n, "S": S}),
        map={"velocity": "velocity", "discharge": "discharge"},
        formula="V = (1/n) R^(2/3) S^(1/2), R = by/(b+2y), Q = V b y")


@family("hydraulic")
def manning_trap(g):
    b, y, z = _r(g.uniform(1, 5), 2), _r(g.uniform(0.4, 2), 2), _r(g.uniform(1, 3), 2)
    n, S = _r(g.uniform(0.012, 0.03), 2), _r(g.uniform(3e-4, 3e-3), 2)
    A, P = (b + z * y) * y, b + 2 * y * math.sqrt(1 + z ** 2)
    V = (1 / n) * (A / P) ** (2 / 3) * math.sqrt(S)
    return dict(
        statement=f"A trapezoidal channel has a bottom width of {_fmt(b)} m, side slopes of {_fmt(z)} horizontal to 1 "
                  f"vertical and a flow depth of {_fmt(y)} m. Manning n = {_fmt(n)}, bed slope {_fmt(S)}. Find the "
                  f"mean velocity (m/s) and discharge (m^3/s) in uniform flow.",
        answers={"velocity": "m/s", "discharge": "m^3/s"},
        expected={"velocity": V, "discharge": V * A},
        ptah=("manning", {"section": "trapezoidal", "b": f"{_fmt(b)} m", "y": f"{_fmt(y)} m", "z": z, "n": n, "S": S}),
        map={"velocity": "velocity", "discharge": "discharge"},
        formula="A = (b+zy)y, P = b + 2y sqrt(1+z^2), Manning")


@family("hydraulic")
def hazen_williams(g):
    Q, D, L, C = _r(g.uniform(0.005, 0.2), 2), g.choice([0.1, 0.15, 0.2, 0.25, 0.3, 0.4]), \
        _r(g.uniform(200, 3000), 2), g.choice([100, 110, 120, 130, 140, 150])
    return dict(
        statement=f"Water flows at {_fmt(Q)} m^3/s through a {_fmt(D)} m diameter pipe, {_fmt(L)} m long, with a "
                  f"Hazen-Williams coefficient C = {C}. Using the SI form hf = 10.67 L Q^1.852 / (C^1.852 D^4.87), find "
                  f"the head loss (m) and the mean velocity (m/s).",
        answers={"head_loss": "m", "velocity": "m/s"},
        expected={"head_loss": 10.67 * L * Q ** 1.852 / (C ** 1.852 * D ** 4.87), "velocity": Q / (math.pi * D ** 2 / 4)},
        ptah=("hazen_williams", {"Q": f"{_fmt(Q)} m^3/s", "D": f"{_fmt(D)} m", "L": f"{_fmt(L)} m", "C": C}),
        map={"head_loss": "head_loss", "velocity": "velocity"},
        formula="hf = 10.67 L Q^1.852 / (C^1.852 D^4.87)")


def _colebrook(re: float, rr: float) -> float:
    """Independent fixed-point Colebrook-White solve (starting from 0.02)."""
    x = 1 / math.sqrt(0.02)
    for _ in range(200):
        nx = -2 * math.log10(rr / 3.7 + 2.51 * x / re)
        if abs(nx - x) < 1e-13:
            break
        x = nx
    return 1 / x ** 2


@family("hydraulic")
def pipe_turbulent(g):
    D, L = g.choice([0.05, 0.08, 0.1, 0.15, 0.2]), _r(g.uniform(20, 500), 2)
    eps_mm, Q = g.choice([0.0015, 0.045, 0.15, 0.26]), _r(g.uniform(0.003, 0.05), 2)
    rho, mu = 998.0, 1.0e-3
    v = Q / (math.pi * D ** 2 / 4)
    re = rho * v * D / mu
    f = _colebrook(re, eps_mm / 1000 / D)
    dp = f * L / D * rho * v ** 2 / 2
    return dict(
        statement=f"Water (density 998 kg/m^3, dynamic viscosity 0.001 Pa*s) flows at {_fmt(Q)} m^3/s through a "
                  f"horizontal pipe of {_fmt(D)} m diameter and {_fmt(L)} m length with absolute roughness "
                  f"{_fmt(eps_mm)} mm. Using Darcy-Weisbach with the Colebrook-White friction factor, find the "
                  f"Reynolds number, the friction factor and the frictional pressure drop (kPa).",
        answers={"Re": "1", "f": "1", "dp_friction": "kPa"},
        expected={"Re": re, "f": f, "dp_friction": dp / 1000},
        ptah=("pipe_flow", {"D": f"{_fmt(D)} m", "L": f"{_fmt(L)} m", "roughness": f"{_fmt(eps_mm)} mm",
                            "rho": "998 kg/m^3", "mu": "0.001 Pa*s", "Q": f"{_fmt(Q)} m^3/s"}),
        map={"Re": "Re", "f": "f", "dp_friction": "dp_friction"},
        formula="Darcy-Weisbach dp = f (L/D) rho v^2/2; Colebrook-White friction factor")


@family("hydraulic")
def pipe_laminar(g):
    D, L = g.choice([0.01, 0.02, 0.025]), _r(g.uniform(5, 50), 2)
    mu, rho = _r(g.uniform(0.05, 0.4), 2), 880.0
    v = _r(g.uniform(0.2, 1.0), 2)
    re = rho * v * D / mu
    dp = 64 / re * L / D * rho * v ** 2 / 2
    return dict(
        statement=f"An oil (density 880 kg/m^3, dynamic viscosity {_fmt(mu)} Pa*s) flows at a mean velocity of "
                  f"{_fmt(v)} m/s in a smooth horizontal tube of {_fmt(D)} m diameter and {_fmt(L)} m length. Find "
                  f"the Reynolds number and the frictional pressure drop (kPa).",
        answers={"Re": "1", "dp_friction": "kPa"},
        expected={"Re": re, "dp_friction": dp / 1000},
        ptah=("pipe_flow", {"D": f"{_fmt(D)} m", "L": f"{_fmt(L)} m", "roughness": "0 mm", "rho": "880 kg/m^3",
                            "mu": f"{_fmt(mu)} Pa*s", "velocity": f"{_fmt(v)} m/s"}),
        map={"Re": "Re", "dp_friction": "dp_friction"},
        formula="laminar f = 64/Re (Hagen-Poiseuille), Darcy-Weisbach")


# ---------------------------------------------------------------- mechanical
@family("mechanical")
def ideal_gas(g):
    V, T, n = _r(g.uniform(0.05, 2), 2), _r(g.uniform(250, 600), 3), _r(g.uniform(1, 80), 2)
    return dict(
        statement=f"{_fmt(n)} mol of an ideal gas occupy {_fmt(V)} m^3 at {_fmt(T)} K. Find the absolute pressure (kPa).",
        answers={"p": "kPa"},
        expected={"p": n * R_GAS * T / V / 1000},
        ptah=("ideal_gas", {"V": f"{_fmt(V)} m^3", "T": f"{_fmt(T)} K", "n": f"{_fmt(n)} mol"}),
        map={"p": "p"},
        formula="p = nRT/V")


@family("mechanical")
def sensible_heat(g):
    m, cp, dT = _r(g.uniform(10, 2000), 2), g.choice([0.9, 1.005, 2.0, 4.18, 0.46]), _r(g.uniform(5, 80), 2)
    return dict(
        statement=f"{_fmt(m)} kg of a material with specific heat {_fmt(cp)} kJ/(kg*K) is heated by {_fmt(dT)} K. Find "
                  f"the heat required (kJ).",
        answers={"Q": "kJ"},
        expected={"Q": m * cp * dT},
        ptah=("sensible_heat", {"cp": f"{_fmt(cp)} kJ/(kg*K)", "dT": f"{_fmt(dT)} K", "m": f"{_fmt(m)} kg"}),
        map={"Q": "Q"},
        formula="Q = m cp dT")


@family("mechanical")
def carnot(g):
    Th, Tc = _r(g.uniform(450, 1200), 3), _r(g.uniform(260, 330), 3)
    return dict(
        statement=f"A heat engine operates between reservoirs at {_fmt(Th)} K and {_fmt(Tc)} K. Find the Carnot "
                  f"efficiency (dimensionless fraction) and the Carnot coefficient of performance of a refrigerator "
                  f"between the same reservoirs.",
        answers={"eta_carnot": "1", "COP_cooling_carnot": "1"},
        expected={"eta_carnot": 1 - Tc / Th, "COP_cooling_carnot": Tc / (Th - Tc)},
        ptah=("carnot_limits", {"T_hot": f"{_fmt(Th)} K", "T_cold": f"{_fmt(Tc)} K"}),
        map={"eta_carnot": "eta_carnot", "COP_cooling_carnot": "COP_cooling_carnot"},
        formula="eta = 1 - Tc/Th, COP_R = Tc/(Th - Tc)")


@family("mechanical")
def plane_wall(g):
    t1, t2, k1, k2 = _r(g.uniform(0.05, 0.3), 2), _r(g.uniform(0.02, 0.15), 2), _r(g.uniform(0.4, 2), 2), \
        _r(g.uniform(0.03, 0.08), 2)
    A, Ti, To = _r(g.uniform(5, 60), 2), _r(g.uniform(18, 25), 2), _r(g.uniform(-15, 5), 2)
    R = t1 / (k1 * A) + t2 / (k2 * A)
    return dict(
        statement=f"A plane wall of area {_fmt(A)} m^2 has two layers: {_fmt(t1)} m with k = {_fmt(k1)} W/(m*K) and "
                  f"{_fmt(t2)} m with k = {_fmt(k2)} W/(m*K). The surface temperatures are {_fmt(Ti)} degC and "
                  f"{_fmt(To)} degC (ignore surface films). Find the heat flow (W) and the total thermal resistance "
                  f"(K/W).",
        answers={"Q": "W", "R_total": "K/W"},
        expected={"Q": (Ti - To) / R, "R_total": R},
        ptah=("heat_conduction", {"geometry": "plane", "T_in": f"{_fmt(Ti)} degC", "T_out": f"{_fmt(To)} degC",
                                  "layers": [{"thickness": f"{_fmt(t1)} m", "k": f"{_fmt(k1)} W/(m*K)"},
                                             {"thickness": f"{_fmt(t2)} m", "k": f"{_fmt(k2)} W/(m*K)"}],
                                  "area": f"{_fmt(A)} m^2"}),
        map={"Q": "Q", "R_total": "R_total"},
        formula="R = sum t/(kA), Q = dT/R")


def _hx(flow, Ch, Cc, UA, Th, Tc):
    cmin, cmax = min(Ch, Cc), max(Ch, Cc)
    cr, ntu = cmin / cmax, UA / cmin
    if flow == "counterflow":
        eff = ntu / (1 + ntu) if abs(cr - 1) < 1e-12 else \
            (1 - math.exp(-ntu * (1 - cr))) / (1 - cr * math.exp(-ntu * (1 - cr)))
    else:
        eff = (1 - math.exp(-ntu * (1 + cr))) / (1 + cr)
    q = eff * cmin * (Th - Tc)
    return q, Th - q / Ch, Tc + q / Cc


@family("mechanical")
def hx_counterflow(g):
    Ch, Cc, UA = _r(g.uniform(800, 5000), 2), _r(g.uniform(800, 5000), 2), _r(g.uniform(500, 8000), 2)
    Th, Tc = _r(g.uniform(70, 150), 2), _r(g.uniform(5, 40), 2)
    q, tho, tco = _hx("counterflow", Ch, Cc, UA, Th, Tc)
    return dict(
        statement=f"A counterflow heat exchanger has UA = {_fmt(UA)} W/K. The hot stream enters at {_fmt(Th)} degC with "
                  f"a capacity rate of {_fmt(Ch)} W/K; the cold stream enters at {_fmt(Tc)} degC with {_fmt(Cc)} W/K. "
                  f"Using the effectiveness-NTU method, find the heat duty (kW) and the hot outlet temperature (degC).",
        answers={"Q": "kW", "T_hot_out": "degC"},
        expected={"Q": q / 1000, "T_hot_out": tho},
        ptah=("heat_exchanger", {"flow": "counterflow", "T_hot_in": f"{_fmt(Th)} degC", "T_cold_in": f"{_fmt(Tc)} degC",
                                 "C_hot": f"{_fmt(Ch)} W/K", "C_cold": f"{_fmt(Cc)} W/K", "UA": f"{_fmt(UA)} W/K"}),
        map={"Q": "Q", "T_hot_out": "T_hot_out"},
        formula="e-NTU counterflow: e = (1-exp(-NTU(1-Cr)))/(1-Cr exp(-NTU(1-Cr)))")


@family("mechanical")
def hx_parallel(g):
    Ch, Cc, UA = _r(g.uniform(800, 5000), 2), _r(g.uniform(800, 5000), 2), _r(g.uniform(500, 8000), 2)
    Th, Tc = _r(g.uniform(70, 150), 2), _r(g.uniform(5, 40), 2)
    q, tho, tco = _hx("parallel", Ch, Cc, UA, Th, Tc)
    return dict(
        statement=f"A parallel-flow heat exchanger has UA = {_fmt(UA)} W/K. The hot stream enters at {_fmt(Th)} degC "
                  f"with a capacity rate of {_fmt(Ch)} W/K; the cold stream enters at {_fmt(Tc)} degC with {_fmt(Cc)} "
                  f"W/K. Using the effectiveness-NTU method, find the heat duty (kW) and the cold outlet temperature "
                  f"(degC).",
        answers={"Q": "kW", "T_cold_out": "degC"},
        expected={"Q": q / 1000, "T_cold_out": tco},
        ptah=("heat_exchanger", {"flow": "parallel", "T_hot_in": f"{_fmt(Th)} degC", "T_cold_in": f"{_fmt(Tc)} degC",
                                 "C_hot": f"{_fmt(Ch)} W/K", "C_cold": f"{_fmt(Cc)} W/K", "UA": f"{_fmt(UA)} W/K"}),
        map={"Q": "Q", "T_cold_out": "T_cold_out"},
        formula="e-NTU parallel flow: e = (1-exp(-NTU(1+Cr)))/(1+Cr)")


# ---------------------------------------------------------------- financial
def _pv_annuity(a, i, n, g=0.0):
    if abs(i - g) < 1e-15:
        return a * n / (1 + i)
    return a / (i - g) * (1 - ((1 + g) / (1 + i)) ** n)


@family("financial")
def lcc_level(g):
    C0, A, i, n = _r(g.uniform(5e3, 5e5), 2), _r(g.uniform(500, 40000), 2), g.choice([4, 5, 6, 7, 8, 10, 12]), \
        g.choice([10, 15, 20, 25, 30, 40])
    pv = C0 + _pv_annuity(A, i / 100, n)
    return dict(
        statement=f"An asset costs {_fmt(C0)} now and {_fmt(A)} per year at the end of each year for {n} years. With a "
                  f"discount rate of {i}% per year, find the present value of the life-cycle cost and the equivalent "
                  f"annual cost (same currency).",
        answers={"present_value": "currency", "equivalent_annual_cost": "currency"},
        expected={"present_value": pv, "equivalent_annual_cost": pv * (i / 100) / (1 - (1 + i / 100) ** -n)},
        ptah=("lifecycle_cost", {"initial": C0, "annual": A, "discount_pct": i, "years": n}),
        map={"present_value": "present_value", "equivalent_annual_cost": "equivalent_annual_cost"},
        formula="PV = C0 + A (1-(1+i)^-n)/i; EAC = PV i/(1-(1+i)^-n)")


@family("financial")
def lcc_escalating(g):
    C0, A = _r(g.uniform(5e3, 3e5), 2), _r(g.uniform(500, 30000), 2)
    i, e, n = g.choice([6, 7, 8, 9, 10]), g.choice([1, 2, 3, 4]), g.choice([10, 15, 20, 25])
    return dict(
        statement=f"An asset costs {_fmt(C0)} now. Its operating cost is {_fmt(A)} at the end of year 1 and grows by "
                  f"{e}% per year, for {n} years. With a discount rate of {i}% per year, find the present value of the "
                  f"life-cycle cost.",
        answers={"present_value": "currency"},
        expected={"present_value": C0 + _pv_annuity(A, i / 100, n, e / 100)},
        ptah=("lifecycle_cost", {"initial": C0, "annual": A, "escalation_pct": e, "discount_pct": i, "years": n}),
        map={"present_value": "present_value"},
        formula="geometric gradient PV = A/(i-g) (1 - ((1+g)/(1+i))^n)")


@family("financial")
def lcc_salvage(g):
    C0, A, S = _r(g.uniform(2e4, 3e5), 2), _r(g.uniform(1000, 20000), 2), _r(g.uniform(1000, 30000), 2)
    i, n = g.choice([5, 6, 8, 10]), g.choice([8, 10, 12, 15, 20])
    return dict(
        statement=f"An asset costs {_fmt(C0)} now, {_fmt(A)} per year at each year end for {n} years, and has a "
                  f"salvage value of {_fmt(S)} at the end of year {n}. At a discount rate of {i}% per year, find the "
                  f"present value of the life-cycle cost (salvage reduces cost).",
        answers={"present_value": "currency"},
        expected={"present_value": C0 + _pv_annuity(A, i / 100, n) - S / (1 + i / 100) ** n},
        ptah=("lifecycle_cost", {"initial": C0, "annual": A, "discount_pct": i, "years": n, "salvage": S}),
        map={"present_value": "present_value"},
        formula="PV = C0 + A (1-(1+i)^-n)/i - S/(1+i)^n")


def problems(variants: int = VARIANTS) -> list:
    out = []
    for discipline, name, fn in FAMILIES:
        g = random.Random(f"pharaoh:{name}")
        for k in range(variants):
            p = fn(g)
            calc, inputs = p.pop("ptah")
            out.append({"id": f"{discipline[:4]}-{name}-{k + 1}", "discipline": discipline, "family": name,
                        "ptah": {"calc": calc, "inputs": inputs}, "tol": LIVE_TOL, **p})
    return out


if __name__ == "__main__":
    import collections
    ps = problems()
    print(len(ps), dict(collections.Counter(p["discipline"] for p in ps)))
