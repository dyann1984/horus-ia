"""TESLA: electrical engineering (AC power, voltage drop, DC networks, load balance, cable capacity).

Conductor ampacities, derating factors and voltage-drop limits come from the
applicable code tables and the project; PTAH requires them as inputs with their
source. Built-in material data are limited to the IEC reference resistivities.
"""
from __future__ import annotations

import cmath
import math

from ptah.base import Inputs, PtahError, solve_dense, sub
from ptah.result import CalcResult, fmt, record_inputs
from ptah.units import Quantity

SQRT3 = math.sqrt(3)
# resistivity at 20 degC (ohm*m) and temperature coefficient (1/K)
MATERIALS = {
    "copper": (1 / 58e6, 0.00393, "IEC 60028 international annealed copper standard (1/58 ohm*mm^2/m, 0.00393 /K)"),
    "aluminium": (0.028264e-6, 0.00403, "IEC 60889 hard-drawn aluminium wire (0.028264 ohm*mm^2/m, 0.00403 /K)"),
}


def _pf(i: Inputs):
    pf = i.n("pf", lo=0.0, hi=1.0)
    nature = i.choice("pf_type", ("lagging", "leading"), default="lagging")
    phi = math.acos(pf)
    return pf, phi if nature == "lagging" else -phi


def ac_power(raw) -> CalcResult:
    """Power triangle for single- or three-phase balanced loads.

    Give V and I (and pf), or P and V (and pf), or P and Q.
    """
    i = Inputs(raw)
    ph = int(i.n("phases", lo=1, hi=3, integer=True))
    if ph not in (1, 3):
        raise PtahError("phases must be 1 or 3")
    k = SQRT3 if ph == 3 else 1.0
    V = i.q("V", "V", positive=True, required=False)
    if i.has("P") and i.has("Q"):
        P, Q = i.q("P", "W"), i.q("Q", "var")
        S = Quantity.of(math.hypot(P.si, Q.si), P.dims)
        pf = abs(P.si) / S.si if S.si else 1.0
        I = S / (k * V) if V is not None else None
        mode = "P and Q"
    else:
        pf, phi = _pf(i)
        if i.has("I"):
            if V is None:
                raise PtahError("V is required with I")
            I = i.q("I", "A", positive=True)
            S = k * V * I
        elif i.has("P"):
            P0 = i.q("P", "W", positive=True)
            if pf == 0:
                raise PtahError("pf = 0 with P given is undefined")
            S = P0 / pf
            I = S / (k * V) if V is not None else None
        elif i.has("S"):
            S = i.q("S", "VA", positive=True)
            I = S / (k * V) if V is not None else None
        else:
            raise PtahError("give V and I, or P, or S (with pf), or P and Q")
        P = S * pf
        Q = S * math.sin(phi)
        mode = "pf"
    r = CalcResult("ac_power", {"P": fmt(P, "kW"), "Q": fmt(Q, "kvar"), "S": fmt(S, "kVA"), "pf": fmt(pf, "1")},
                   "S = k V I (k = 1 single-phase, sqrt(3) three-phase with line voltage); P = S pf; "
                   "Q = S sin(phi); S^2 = P^2 + Q^2",
                   ["IEEE Std 1459-2010 (definitions for sinusoidal conditions)",
                    "Glover, J.D., Sarma, M.S. & Overbye, T. Power System Analysis and Design"],
                   record_inputs(raw, ("phases", "V", "I", "P", "Q", "S", "pf", "pf_type")),
                   assumptions=["sinusoidal steady state, balanced three-phase load; V is the line-to-line voltage "
                                "for three-phase and the circuit voltage for single-phase"],
                   uncertainty="Exact for sinusoidal quantities; harmonics are not represented.")
    if I is not None:
        r.outputs["I"] = fmt(I, "A")
    r.cross("S", S.si, math.hypot(P.si, Q.si), "sqrt(P^2 + Q^2)", 1e-9, 1e-9)
    r.check("phys:0 <= pf <= 1", 0 <= pf <= 1 + 1e-12)
    r.check("phys:|P| <= S", abs(P.si) <= S.si * (1 + 1e-12))
    r.outputs["mode"] = mode
    r.warnings += [f"unused input '{k_}'" for k_ in i.unused()]
    return r


def _conductor(i: Inputs):
    """(R, X) per metre of one conductor and a provenance note."""
    if i.has("R_per_km"):
        R = i.q("R_per_km", "ohm/km", nonneg=True).si
        X = i.q("X_per_km", "ohm/km", nonneg=True, default=0).si
        return R, X, "R and X per length supplied by the user"
    mat = i.choice("material", tuple(MATERIALS))
    A = i.q("area", "mm^2", positive=True)
    rho20, alpha, ref = MATERIALS[mat]
    T = i.q("temperature", "degC", required=False)
    t = T.to("degC") if T is not None else 20.0
    if not -50 <= t <= 250:
        raise PtahError("conductor temperature outside -50..250 degC")
    rho = rho20 * (1 + alpha * (t - 20))
    X = i.q("X_per_km", "ohm/km", nonneg=True, default=0).si
    return rho / A.si, X, f"R from {ref} at {t:g} degC (DC resistance; skin and proximity effects ignored)"


def voltage_drop(raw) -> CalcResult:
    i = Inputs(raw)
    system = i.choice("system", ("dc", "single_phase", "three_phase"))
    Vn = i.q("V", "V", positive=True)
    Lq = i.q("length", "m", positive=True)
    R, X, rnote = _conductor(i)
    if i.has("I"):
        I = i.q("I", "A", positive=True).si
        pf, phi = _pf(i) if system != "dc" else (1.0, 0.0)
    else:
        P = i.q("P", "W", positive=True).si
        pf, phi = _pf(i) if system != "dc" else (1.0, 0.0)
        k = SQRT3 if system == "three_phase" else 1.0
        if pf == 0:
            raise PtahError("pf = 0 with P given is undefined")
        I = P / (k * Vn.si * pf)
    L = Lq.si
    if system == "dc":
        k, X = 2.0, 0.0
    else:
        k = SQRT3 if system == "three_phase" else 2.0
    dv = k * I * L * (R * math.cos(phi) + X * math.sin(phi))
    pct = 100 * dv / Vn.si
    # exact phasor drop for the same circuit (receiving-end voltage Vn as reference)
    if system == "dc":
        dv_exact = dv
    else:
        vr = Vn.si / SQRT3 if system == "three_phase" else Vn.si
        loop = 1.0 if system == "three_phase" else 2.0
        z = complex(R, X) * L * loop
        vs = vr + cmath.rect(I, -phi) * z
        dv_exact = (abs(vs) - vr) * (SQRT3 if system == "three_phase" else 1.0)
    r = CalcResult("voltage_drop", {"I": fmt(Quantity(I, "A"), "A"), "delta_V": fmt(Quantity(dv, "V"), "V"),
                                    "delta_V_pct": fmt(pct, "1"), "delta_V_exact_phasor": fmt(Quantity(dv_exact, "V"), "V"),
                                    "R_per_km": fmt(Quantity(R * 1000, "ohm"), "ohm"),
                                    "power_loss": fmt(Quantity((3 if system == "three_phase" else 2) * I * I * R * L, "W"), "kW")},
                   "dV = k I L (R cos(phi) + X sin(phi)); k = 2 (DC, single-phase), sqrt(3) (three-phase line-to-line); "
                   "L one-way length",
                   ["IEC 60364-5-52 Annex G (voltage-drop formula)", "IEEE Std 141 (Red Book), voltage drop",
                    rnote],
                   record_inputs(raw, ("system", "V", "length", "I", "P", "pf", "material", "area", "temperature",
                                       "R_per_km", "X_per_km", "limit_pct")),
                   assumptions=[rnote, "load lumped at the end of the run; balanced three-phase load"],
                   uncertainty="The approximate formula and the exact phasor drop are compared in cross_checks.")
    r.cross("delta_V", dv, dv_exact, "exact phasor difference |Vs| - |Vr|", 0.05, 1e-6 * Vn.si)
    r.normative = True
    if i.has("limit_pct"):
        lim = i.n("limit_pct", lo=0, hi=100)
        r.check("limit:delta_V_pct <= limit", pct <= lim, f"{pct:.4g} % vs {lim:g} % (limit supplied by user)")
    else:
        r.check("limit:delta_V_pct <= limit", None, "no voltage-drop limit supplied; PTAH assumes none")
    r.check("phys:drop below supply voltage", dv < Vn.si)
    r.warnings += [f"unused input '{k_}'" for k_ in i.unused()]
    return r


def dc_network(raw) -> CalcResult:
    """Modified nodal analysis of a linear DC network. Node '0' is the reference."""
    i = Inputs(raw)
    res = i.items("resistors")
    isrc = i.items("current_sources", required=False)
    vsrc = i.items("voltage_sources", required=False)
    names = set()
    parsed_r, parsed_i, parsed_v = [], [], []
    for k, e in enumerate(res):
        ei = sub(e, f"resistors[{k}]")
        a, b = str(ei.get("a")), str(ei.get("b"))
        parsed_r.append((str(ei.get("name", f"R{k + 1}")), a, b, ei.q("R", "ohm", positive=True).si))
        names |= {a, b}
    for k, e in enumerate(isrc):
        ei = sub(e, f"current_sources[{k}]")
        a, b = str(ei.get("from")), str(ei.get("to"))  # current flows from 'from' to 'to' through the source
        parsed_i.append((str(ei.get("name", f"I{k + 1}")), a, b, ei.q("I", "A").si))
        names |= {a, b}
    for k, e in enumerate(vsrc):
        ei = sub(e, f"voltage_sources[{k}]")
        a, b = str(ei.get("plus")), str(ei.get("minus"))
        parsed_v.append((str(ei.get("name", f"V{k + 1}")), a, b, ei.q("V", "V").si))
        names |= {a, b}
    if "0" not in names:
        raise PtahError("the network needs a reference node named '0'")
    nodes = sorted(n for n in names if n != "0")
    if len(nodes) + len(parsed_v) > 300:
        raise PtahError("network too large (300 unknowns maximum)")
    idx = {n: j for j, n in enumerate(nodes)}
    size = len(nodes) + len(parsed_v)
    A = [[0.0] * size for _ in range(size)]
    z = [0.0] * size
    for _, a, b, R in parsed_r:
        g = 1 / R
        for p, q_, s in ((a, a, 1), (b, b, 1), (a, b, -1), (b, a, -1)):
            if p != "0" and q_ != "0":
                A[idx[p]][idx[q_]] += s * g
    for _, a, b, I in parsed_i:
        if a != "0":
            z[idx[a]] -= I
        if b != "0":
            z[idx[b]] += I
    for m, (_, a, b, V) in enumerate(parsed_v):
        row = len(nodes) + m
        if a != "0":
            A[row][idx[a]] += 1
            A[idx[a]][row] += 1
        if b != "0":
            A[row][idx[b]] -= 1
            A[idx[b]][row] -= 1
        z[row] = V
    x = solve_dense(A, z)
    volt = {n: x[idx[n]] for n in nodes}
    volt["0"] = 0.0
    branch, p_res = [], 0.0
    for nm, a, b, R in parsed_r:
        cur = (volt[a] - volt[b]) / R
        p_res += cur * cur * R
        branch.append({"name": nm, "current_a_to_b": fmt(Quantity(cur, "A"), "A"),
                       "power": fmt(Quantity(cur * cur * R, "W"), "W")})
    p_src = 0.0
    sources = []
    for m, (nm, a, b, V) in enumerate(parsed_v):
        cur = -x[len(nodes) + m]  # current leaving the + terminal into the circuit
        p_src += V * cur
        sources.append({"name": nm, "current_out_of_plus": fmt(Quantity(cur, "A"), "A"), "power": fmt(Quantity(V * cur, "W"), "W")})
    for nm, a, b, I in parsed_i:
        p = (volt[b] - volt[a]) * I
        p_src += p
        sources.append({"name": nm, "power": fmt(Quantity(p, "W"), "W")})
    kcl = {n: 0.0 for n in nodes}
    for _, a, b, R in parsed_r:
        cur = (volt[a] - volt[b]) / R
        if a != "0":
            kcl[a] -= cur
        if b != "0":
            kcl[b] += cur
    for _, a, b, I in parsed_i:
        if a != "0":
            kcl[a] -= I
        if b != "0":
            kcl[b] += I
    for m, (_, a, b, _) in enumerate(parsed_v):
        cur = -x[len(nodes) + m]
        if a != "0":
            kcl[a] += cur
        if b != "0":
            kcl[b] -= cur
    iscale = max([abs(c) for _, _, _, c in parsed_i] + [abs(x[k]) for k in range(len(nodes), size)] + [1e-12])
    r = CalcResult("dc_network", {"node_voltages": {n: fmt(Quantity(v, "V"), "V") for n, v in sorted(volt.items())},
                                  "resistors": branch, "sources": sources,
                                  "power_dissipated": fmt(Quantity(p_res, "W"), "W"),
                                  "power_supplied": fmt(Quantity(p_src, "W"), "W")},
                   "Modified nodal analysis: G v + B i_V = I_s; B^T v = V_s",
                   ["Ho, C.W., Ruehli, A.E. & Brennan, P.A. (1975) IEEE Trans. Circuits Syst. 22(6):504-509"],
                   record_inputs(raw, ("resistors", "current_sources", "voltage_sources")),
                   assumptions=["ideal sources, linear resistors, steady DC"],
                   uncertainty="Exact to floating-point precision.")
    worst = max([abs(v) for v in kcl.values()] + [0.0])
    r.check("phys:KCL at every node", worst <= 1e-9 * iscale + 1e-12, f"max residual {worst:.3g} A")
    r.cross("power", p_src, p_res, "Tellegen: supplied = dissipated", 1e-9, 1e-12 + 1e-9 * abs(p_res))
    r.warnings += [f"unused input '{k_}'" for k_ in i.unused()]
    return r


def load_balance(raw) -> CalcResult:
    """Distribution of single-phase loads on a 3-phase 4-wire system; neutral current by phasors."""
    i = Inputs(raw)
    vln = i.q("V_LN", "V", positive=True).si
    phases = {"A": [0.0, 0.0], "B": [0.0, 0.0], "C": [0.0, 0.0]}
    for k, ld in enumerate(i.items("loads")):
        li = sub(ld, f"loads[{k}]")
        ph = str(li.get("phase", "")).upper()
        P = li.q("P", "W", nonneg=True).si
        pf, phi = _pf(li)
        if pf == 0 and P > 0:
            raise PtahError("pf = 0 with P given is undefined")
        Q = P * math.tan(phi) if pf > 0 else 0.0
        if ph == "ABC":
            for p in phases:
                phases[p][0] += P / 3
                phases[p][1] += Q / 3
        elif ph in phases:
            phases[ph][0] += P
            phases[ph][1] += Q
        else:
            raise PtahError(f"loads[{k}].phase must be A, B, C or ABC")
    angle = {"A": 0.0, "B": -2 * math.pi / 3, "C": 2 * math.pi / 3}
    out, currents, In = {}, {}, 0j
    for p, (P, Q) in phases.items():
        S = complex(P, Q)
        cur = (S / cmath.rect(vln, angle[p])).conjugate()
        currents[p] = abs(cur)
        In += cur
        out[p] = {"P": fmt(Quantity(P, "W"), "kW"), "Q": fmt(Quantity(Q, "var"), "kvar"),
                  "S": fmt(Quantity(abs(S), "VA"), "kVA"), "I": fmt(Quantity(abs(cur), "A"), "A")}
    avg = sum(currents.values()) / 3
    unb = 100 * max(abs(c - avg) for c in currents.values()) / avg if avg else 0.0
    totP = sum(v[0] for v in phases.values())
    r = CalcResult("load_balance", {"phases": out, "neutral_current": fmt(Quantity(abs(In), "A"), "A"),
                                    "current_unbalance_pct": fmt(unb, "1"),
                                    "total_P": fmt(Quantity(totP, "W"), "kW")},
                   "I_p = conj(S_p / V_p); I_N = |I_A + I_B + I_C|; unbalance = max|I_p - I_avg| / I_avg * 100",
                   ["Glover, Sarma & Overbye, Power System Analysis and Design (phasors)",
                    "NEMA MG 1 definition of unbalance (max deviation from average), applied here to currents"],
                   record_inputs(raw, ("V_LN", "loads")),
                   assumptions=["balanced, sinusoidal supply voltages at nominal V_LN; constant-power loads; "
                                "three-phase loads (phase ABC) split equally"],
                   uncertainty="Exact under the stated assumptions; voltage unbalance is not modelled.")
    if unb <= 1e-9:
        r.check("phys:balanced load gives zero neutral current", abs(In) <= 1e-9 * max(avg, 1e-12))
    if i.has("limit_unbalance_pct"):
        lim = i.n("limit_unbalance_pct", lo=0, hi=100)
        r.check("limit:unbalance <= limit", unb <= lim, f"{unb:.3g} % vs {lim:g} % (user limit)")
        r.normative = True
    r.warnings += [f"unused input '{k_}'" for k_ in i.unused()]
    return r


def cable_capacity(raw) -> CalcResult:
    """Design current vs derated ampacity and protective device (user-supplied table values)."""
    i = Inputs(raw)
    if i.has("Ib"):
        Ib = i.q("Ib", "A", positive=True).si
    else:
        ph = int(i.n("phases", lo=1, hi=3, integer=True))
        P = i.q("P", "W", positive=True).si
        V = i.q("V", "V", positive=True).si
        pf, _ = _pf(i)
        if pf == 0:
            raise PtahError("pf = 0 with P given is undefined")
        Ib = P / ((SQRT3 if ph == 3 else 1.0) * V * pf)
    It = i.q("I_table", "A", positive=True).si
    factors = []
    kprod = 1.0
    for k, f in enumerate(i.items("correction_factors", required=False)):
        fi = sub(f, f"correction_factors[{k}]")
        val = fi.n("value", lo=0.05, hi=2.0)
        kprod *= val
        factors.append({"name": str(fi.get("name", f"k{k + 1}")), "value": val,
                        "source": str(fi.get("source") or "not stated")})
    Iz = It * kprod
    r = CalcResult("cable_capacity", {"Ib": fmt(Quantity(Ib, "A"), "A"), "Iz": fmt(Quantity(Iz, "A"), "A"),
                                      "correction_product": fmt(kprod, "1"), "factors": factors,
                                      "utilisation": fmt(Ib / Iz, "1")},
                   "Iz = I_table * prod(k_i); conditions Ib <= Iz (and, with a device, Ib <= In <= Iz, I2 <= 1.45 Iz)",
                   ["IEC 60364-4-43 clause 433.1 (coordination between conductors and overload protection)",
                    "IEC 60364-5-52 (current-carrying capacity tables and correction factors, supplied by user)"],
                   record_inputs(raw, ("Ib", "P", "V", "pf", "phases", "I_table", "In", "I2", "correction_factors")),
                   assumptions=["I_table and every correction factor come from the applicable table for the actual "
                                "installation method, insulation and ambient (user-supplied)"],
                   uncertainty="As reliable as the table values and factors supplied.")
    r.normative = True
    r.check("limit:Ib <= Iz", Ib <= Iz, f"{Ib:.4g} A vs {Iz:.4g} A")
    if i.has("In"):
        In = i.q("In", "A", positive=True).si
        r.check("limit:Ib <= In <= Iz", Ib <= In <= Iz, f"Ib {Ib:.4g}, In {In:.4g}, Iz {Iz:.4g} A")
        if i.has("I2"):
            I2 = i.q("I2", "A", positive=True).si
            r.check("limit:I2 <= 1.45 Iz", I2 <= 1.45 * Iz, f"{I2:.4g} A vs {1.45 * Iz:.4g} A")
    if not factors:
        r.warnings.append("no correction factors given: Iz equals the table value (check installation conditions)")
    unstated = [f["name"] for f in factors if f["source"] == "not stated"]
    if unstated:
        r.warnings.append(f"correction factors without a stated source: {', '.join(unstated)}")
    r.warnings += [f"unused input '{k_}'" for k_ in i.unused()]
    return r
