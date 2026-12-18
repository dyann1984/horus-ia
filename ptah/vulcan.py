"""VULCAN: mechanical engineering (thermodynamics, heat transfer, fluids, HVAC).

Fluid and material properties (density, viscosity, conductivity, specific
heat, roughness, film coefficients) are required inputs: PTAH has no property
tables. The only built-in correlations are the ASHRAE saturation-pressure
equations (Hyland & Wexler) used for moist air.
"""
from __future__ import annotations

import math

from ptah.base import Inputs, PtahError, sub
from ptah.result import CalcResult, fmt, record_inputs
from ptah.units import Quantity

R_UNIVERSAL = 8.314462618  # J/(mol K), exact by the 2019 SI definitions of N_A and k
MW_RATIO = 0.621945  # molar mass of water / dry air (ASHRAE Fundamentals)
R_DA = 287.042  # J/(kg K), dry air (ASHRAE Fundamentals)
REF_ASHRAE = "ASHRAE Handbook - Fundamentals, ch. 1 Psychrometrics (Hyland & Wexler 1983 saturation pressure)"
ITER = {"low": 30, "normal": 100, "high": 300}


def ideal_gas(raw) -> CalcResult:
    i = Inputs(raw)
    p = i.q("p", "Pa", positive=True, required=False)
    V = i.q("V", "m^3", positive=True, required=False)
    T = i.q("T", "K", positive=True, required=False)
    n = i.q("n", "mol", positive=True, required=False)
    m = i.q("m", "kg", positive=True, required=False)
    if m is not None and n is None:
        if i.has("M"):
            M = i.q("M", "kg/mol", positive=True)
            n = m / M
        elif i.has("R_specific"):
            Rs = i.q("R_specific", "J/(kg*K)", positive=True)
            n = m * Rs / Quantity(R_UNIVERSAL, "J/(mol*K)")
        else:
            raise PtahError("with m, give the molar mass M or R_specific of the gas")
    known = {"p": p, "V": V, "T": T, "n": n}
    missing = [k for k, v in known.items() if v is None]
    if len(missing) != 1:
        raise PtahError("give exactly three of p, V, T and the amount (n, or m with M or R_specific)")
    Ru = Quantity(R_UNIVERSAL, "J/(mol*K)")
    if missing == ["p"]:
        p = n * Ru * T / V
    elif missing == ["V"]:
        V = n * Ru * T / p
    elif missing == ["T"]:
        T = p * V / (n * Ru)
    else:
        n = p * V / (Ru * T)
    r = CalcResult("ideal_gas", {"p": fmt(p, "kPa"), "V": fmt(V, "m^3"), "T": fmt(T, "K"), "n": fmt(n, "mol"),
                                 "solved_for": missing[0]},
                   "p V = n R T; R = 8.314462618 J/(mol K)", ["CODATA 2018 / SI 2019 (exact R = N_A k)"],
                   record_inputs(raw, ("p", "V", "T", "n", "m", "M", "R_specific")),
                   assumptions=["ideal-gas behaviour (low pressure relative to the critical pressure, T well above "
                                "the critical temperature)"],
                   uncertainty="Real-gas deviation (compressibility factor) is not included.")
    if i.has("m") and i.has("M"):
        r.outputs["m"] = fmt(n * i.q("M", "kg/mol"), "kg")
    r.check("phys:T > 0 K", T.si > 0)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def sensible_heat(raw) -> CalcResult:
    i = Inputs(raw)
    cp = i.q("cp", "J/(kg*K)", positive=True)
    if i.has("dT"):
        dT = i.q("dT", "K", delta=True)
    else:
        dT = i.q("T2", "K", positive=True) - i.q("T1", "K", positive=True)
    if i.has("mdot"):
        md = i.q("mdot", "kg/s", positive=True)
        Q = md * cp * dT
        out = {"Q_rate": fmt(Q, "kW")}
    else:
        m = i.q("m", "kg", positive=True)
        Q = m * cp * dT
        out = {"Q": fmt(Q, "kJ")}
    r = CalcResult("sensible_heat", out, "Q = m cp dT (or Qdot = mdot cp dT)",
                   ["First law of thermodynamics; Cengel & Boles, Thermodynamics: An Engineering Approach"],
                   record_inputs(raw, ("cp", "dT", "T1", "T2", "m", "mdot")),
                   assumptions=["constant specific heat over the range; no phase change"])
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def carnot_limits(raw) -> CalcResult:
    i = Inputs(raw)
    Th = i.q("T_hot", "K", positive=True)
    Tc = i.q("T_cold", "K", positive=True)
    if not Th > Tc:
        raise PtahError("T_hot must exceed T_cold")
    eta = 1 - (Tc / Th).si
    copc = (Tc / (Th - Tc)).si
    coph = (Th / (Th - Tc)).si
    r = CalcResult("carnot_limits", {"eta_carnot": fmt(eta, "1"), "COP_cooling_carnot": fmt(copc, "1"),
                                     "COP_heating_carnot": fmt(coph, "1")},
                   "eta = 1 - Tc/Th; COP_c = Tc/(Th - Tc); COP_h = Th/(Th - Tc) (absolute temperatures)",
                   ["Carnot (1824); second law of thermodynamics"], record_inputs(raw, ("T_hot", "T_cold")),
                   uncertainty="Exact upper bounds for reversible cycles between the two reservoirs.")
    for key, lim, label in (("claimed_efficiency", eta, "efficiency"), ("claimed_COP_cooling", copc, "COP cooling"),
                            ("claimed_COP_heating", coph, "COP heating")):
        if i.has(key):
            v = i.n(key, lo=0)
            r.check(f"phys:{label} <= Carnot limit", v <= lim * (1 + 1e-9), f"{v:.4g} vs {lim:.4g}")
    r.check("phys:COP_h = COP_c + 1", abs(coph - copc - 1) < 1e-9)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def friction_factor(Re: float, rel: float, iters: int):
    """(f Colebrook, f Swamee-Jain, f Haaland, iterations) for turbulent flow."""
    fsj = 0.25 / math.log10(rel / 3.7 + 5.74 / Re ** 0.9) ** 2
    fh = (-1.8 * math.log10((rel / 3.7) ** 1.11 + 6.9 / Re)) ** -2
    x = 1 / math.sqrt(fsj)
    for k in range(1, iters + 1):
        nx = -2 * math.log10(rel / 3.7 + 2.51 * x / Re)
        if abs(nx - x) < 1e-13 * abs(nx):
            x = nx
            break
        x = nx
    return 1 / (x * x), fsj, fh, k


def pipe_flow(raw, budget: str = "normal") -> CalcResult:
    i = Inputs(raw)
    D = i.q("D", "m", positive=True)
    area = i.q("area", "m^2", positive=True, required=False) or Quantity(math.pi * D.si ** 2 / 4, "m^2")
    L = i.q("L", "m", nonneg=True)
    eps = i.q("roughness", "m", nonneg=True)
    rho = i.q("rho", "kg/m^3", positive=True)
    if i.has("mu"):
        mu = i.q("mu", "Pa*s", positive=True)
    else:
        mu = i.q("nu", "m^2/s", positive=True) * rho
    if i.has("Q"):
        Q = i.q("Q", "m^3/s", positive=True)
        v = Q / area
    else:
        v = i.q("velocity", "m/s", positive=True)
        Q = v * area
    K = i.n("K_minor", default=0.0, lo=0, hi=1e4)
    dz = i.q("dz", "m", default=0)
    g = 9.80665
    Re = (rho * v * D / mu).si
    rel = (eps / D).si
    dyn = 0.5 * rho.si * v.si ** 2
    r = CalcResult("pipe_flow", {}, "Darcy-Weisbach dp = f (L/D) rho v^2/2; laminar f = 64/Re; turbulent f from "
                   "Colebrook-White (iterated), compared with Swamee-Jain and Haaland",
                   ["Colebrook, C.F. (1939) J. Inst. Civil Eng. 11:133-156", "Swamee, P.K. & Jain, A.K. (1976) "
                    "J. Hydraul. Div. ASCE 102(5):657-664", "Haaland, S.E. (1983) J. Fluids Eng. 105(1):89-90",
                    "White, F.M. Fluid Mechanics, McGraw-Hill"],
                   record_inputs(raw, ("D", "area", "L", "roughness", "rho", "mu", "nu", "Q", "velocity", "K_minor", "dz")),
                   assumptions=["steady, incompressible, fully developed flow; constant properties",
                                "for non-circular ducts D is the hydraulic diameter 4A/P (approximate for laminar flow)"])
    if Re < 2300:
        f = 64 / Re
        regime = "laminar"
        if i.raw.get("area") is None:
            hp = 128 * mu.si * L.si * Q.si / (math.pi * D.si ** 4)
            r.cross("friction pressure drop", f * (L.si / D.si) * dyn, hp, "Hagen-Poiseuille", 1e-9, 1e-12)
    else:
        f, fsj, fh, its = friction_factor(Re, rel, ITER.get(budget, 100))
        regime = "turbulent" if Re >= 4000 else "transitional"
        r.cross("friction factor", f, fsj, "Swamee-Jain", 0.03)
        r.cross("friction factor", f, fh, "Haaland", 0.03)
        r.outputs["colebrook_iterations"] = its
        if not (5e3 <= Re <= 1e8 and 1e-6 <= rel <= 1e-2):
            r.warnings.append("Re or relative roughness outside the Swamee-Jain fitting range")
    dp_f = f * (L.si / D.si) * dyn
    dp_m = K * dyn
    dp_z = rho.si * g * dz.si
    total = dp_f + dp_m + dp_z
    r.outputs.update({"Re": fmt(Re, "1"), "regime": regime, "f": fmt(f, "1"), "velocity": fmt(v, "m/s"),
                      "Q": fmt(Q, "m^3/s"), "dp_friction": fmt(Quantity(dp_f, "Pa"), "kPa"),
                      "dp_minor": fmt(Quantity(dp_m, "Pa"), "kPa"), "dp_elevation": fmt(Quantity(dp_z, "Pa"), "kPa"),
                      "dp_total": fmt(Quantity(total, "Pa"), "kPa"),
                      "head_loss_friction_minor": fmt(Quantity((dp_f + dp_m) / (rho.si * g), "m"), "m"),
                      "relative_roughness": fmt(rel, "1")})
    r.check("phys:regime defined", None if regime == "transitional" else True,
            "2300 <= Re < 4000: transitional flow, friction factor uncertain" if regime == "transitional" else "")
    r.check("phys:f > 0", f > 0)
    if regime == "transitional":
        r.uncertainty = "Transitional flow: the friction factor may vary by a factor of about 2."
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def heat_conduction(raw) -> CalcResult:
    """Steady 1-D conduction through plane or cylindrical layers with optional surface films."""
    i = Inputs(raw)
    geo = i.choice("geometry", ("plane", "cylinder"))
    Ti = i.q("T_in", "K", positive=True)
    To = i.q("T_out", "K", positive=True)
    h_in = i.q("h_in", "W/(m^2*K)", positive=True, required=False)
    h_out = i.q("h_out", "W/(m^2*K)", positive=True, required=False)
    layers = i.items("layers")
    if not layers:
        raise PtahError("at least one layer is needed")
    res = []  # (name, R in K/W)
    if geo == "plane":
        A = i.q("area", "m^2", positive=True).si
        if h_in is not None:
            res.append(("film_in", 1 / (h_in.si * A)))
        for k, ly in enumerate(layers):
            li = sub(ly, f"layers[{k}]")
            res.append((str(li.get("name", f"layer {k + 1}")),
                        li.q("thickness", "m", positive=True).si / (li.q("k", "W/(m*K)", positive=True).si * A)))
        if h_out is not None:
            res.append(("film_out", 1 / (h_out.si * A)))
        ref_area = A
    else:
        r0 = i.q("r_inner", "m", positive=True).si
        Lc = i.q("length", "m", positive=True).si
        rr = r0
        if h_in is not None:
            res.append(("film_in", 1 / (h_in.si * 2 * math.pi * r0 * Lc)))
        for k, ly in enumerate(layers):
            li = sub(ly, f"layers[{k}]")
            t = li.q("thickness", "m", positive=True).si
            res.append((str(li.get("name", f"layer {k + 1}")),
                        math.log((rr + t) / rr) / (2 * math.pi * li.q("k", "W/(m*K)", positive=True).si * Lc)))
            rr += t
        if h_out is not None:
            res.append(("film_out", 1 / (h_out.si * 2 * math.pi * rr * Lc)))
        ref_area = 2 * math.pi * rr * Lc
    Rt = sum(v for _, v in res)
    Q = (Ti.si - To.si) / Rt
    temps, T = [], Ti.si
    for name, v in res:
        T -= Q * v
        temps.append({"after": name, "T": fmt(Quantity(T, "K"), "degC")})
    r = CalcResult("heat_conduction", {"Q": fmt(Quantity(Q, "W"), "W"), "R_total": fmt(Quantity(Rt, "K/W"), "K/W"),
                                       "U_ref_area": fmt(Quantity(1 / (Rt * ref_area), "W/(m^2*K)"), "W/(m^2*K)"),
                                       "ref_area": "plane area" if geo == "plane" else "outer surface",
                                       "temperatures": temps,
                                       "resistances": [{"element": n, "R": fmt(Quantity(v, "K/W"), "K/W")} for n, v in res]},
                   "Q = (T_in - T_out) / sum(R); plane R = L/(k A); cylinder R = ln(r2/r1)/(2 pi k L); film R = 1/(h A)",
                   ["Incropera, F.P. et al. Fundamentals of Heat and Mass Transfer, Wiley (thermal resistance network)"],
                   record_inputs(raw, ("geometry", "T_in", "T_out", "h_in", "h_out", "layers", "area", "r_inner", "length")),
                   assumptions=["steady state, one-dimensional, constant conductivities, perfect contact between layers",
                                "T_in/T_out are fluid temperatures when films are given, otherwise surface temperatures"])
    r.check("phys:temperature profile monotonic",
            all((a["T"]["si"] - b["T"]["si"]) * (Ti.si - To.si) >= -1e-9 for a, b in zip(temps, temps[1:])))
    r.check("phys:closure at T_out", abs(temps[-1]["T"]["si"] - To.si) <= 1e-6 * max(1.0, abs(Ti.si - To.si)))
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def _eps_ntu(ntu, cr, flow):
    if flow == "counterflow":
        if abs(1 - cr) < 1e-12:
            return ntu / (1 + ntu)
        e = math.exp(-ntu * (1 - cr))
        return (1 - e) / (1 - cr * e)
    return (1 - math.exp(-ntu * (1 + cr))) / (1 + cr)


def _lmtd(dt1, dt2):
    if dt1 <= 0 or dt2 <= 0:
        raise PtahError("temperature cross: a terminal temperature difference is not positive")
    return dt1 if abs(dt1 - dt2) < 1e-12 * max(dt1, dt2) else (dt1 - dt2) / math.log(dt1 / dt2)


def heat_exchanger(raw) -> CalcResult:
    """Rating (given UA and inlets) by e-NTU, checked against LMTD; or sizing (given all four temperatures)."""
    i = Inputs(raw)
    flow = i.choice("flow", ("counterflow", "parallel"))
    Thi = i.q("T_hot_in", "K", positive=True).si
    Tci = i.q("T_cold_in", "K", positive=True).si
    if Thi <= Tci:
        raise PtahError("T_hot_in must exceed T_cold_in")
    Ch = i.q("C_hot", "W/K", positive=True).si
    Cc = i.q("C_cold", "W/K", positive=True).si
    cmin, cmax = min(Ch, Cc), max(Ch, Cc)
    cr = cmin / cmax
    if i.has("UA"):
        UA = i.q("UA", "W/K", positive=True).si
        ntu = UA / cmin
        eps = _eps_ntu(ntu, cr, flow)
        Q = eps * cmin * (Thi - Tci)
        Tho, Tco = Thi - Q / Ch, Tci + Q / Cc
        mode = "rating"
    else:
        Tho = i.q("T_hot_out", "K", positive=True).si
        Q = Ch * (Thi - Tho)
        Tco = Tci + Q / Cc
        mode = "sizing"
    if flow == "counterflow":
        dt1, dt2 = Thi - Tco, Tho - Tci
    else:
        dt1, dt2 = Thi - Tci, Tho - Tco
    lm = _lmtd(dt1, dt2)
    UA_lm = Q / lm
    r = CalcResult("heat_exchanger", {"mode": mode, "Q": fmt(Quantity(Q, "W"), "kW"),
                                      "T_hot_out": fmt(Quantity(Tho, "K"), "degC"),
                                      "T_cold_out": fmt(Quantity(Tco, "K"), "degC"),
                                      "LMTD": fmt(Quantity(lm, "K"), "K"), "UA_required": fmt(Quantity(UA_lm, "W/K"), "W/K"),
                                      "C_ratio": fmt(cr, "1")},
                   "Q = eps Cmin (Th,in - Tc,in) (e-NTU); Q = UA LMTD; counterflow eps = (1 - e^(-NTU(1-Cr)))/"
                   "(1 - Cr e^(-NTU(1-Cr))); parallel eps = (1 - e^(-NTU(1+Cr)))/(1+Cr)",
                   ["Kays, W.M. & London, A.L. Compact Heat Exchangers", "Incropera et al. Fundamentals of Heat and "
                    "Mass Transfer, ch. 11"],
                   record_inputs(raw, ("flow", "T_hot_in", "T_cold_in", "T_hot_out", "C_hot", "C_cold", "UA")),
                   assumptions=["steady state, no heat loss to surroundings, constant U and specific heats, no phase change"])
    if mode == "rating":
        r.outputs["NTU"] = fmt(ntu, "1")
        r.outputs["effectiveness"] = fmt(eps, "1")
        r.cross("UA", UA, UA_lm, "LMTD method on the e-NTU outlet temperatures", 1e-9)
    else:
        qmax = cmin * (Thi - Tci)
        eps = Q / qmax
        r.outputs["effectiveness"] = fmt(eps, "1")
        ntu_needed = UA_lm / cmin
        r.cross("effectiveness", eps, _eps_ntu(ntu_needed, cr, flow), "e-NTU at the LMTD-derived NTU", 1e-9)
    r.check("phys:energy balance hot = cold", abs(Ch * (Thi - Tho) - Cc * (Tco - Tci)) <= 1e-9 * max(Q, 1e-12))
    r.check("phys:0 <= effectiveness <= 1", 0 <= eps <= 1 + 1e-12)
    r.check("phys:second law (no temperature cross)", dt1 > 0 and dt2 > 0)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def p_ws(T: float) -> float:
    """Saturation pressure of water vapour (Pa), T in K: over ice below 273.15 K, over water above (ASHRAE)."""
    if not 173.15 <= T <= 473.15:
        raise PtahError("saturation-pressure correlation valid from -100 to 200 degC")
    if T < 273.15:
        c = (-5.6745359e3, 6.3925247, -9.677843e-3, 6.2215701e-7, 2.0747825e-9, -9.484024e-13, 4.1635019)
        return math.exp(c[0] / T + c[1] + c[2] * T + c[3] * T ** 2 + c[4] * T ** 3 + c[5] * T ** 4 + c[6] * math.log(T))
    c = (-5.8002206e3, 1.3914993, -4.8640239e-2, 4.1764768e-5, -1.4452093e-8, 6.5459673)
    return math.exp(c[0] / T + c[1] + c[2] * T + c[3] * T ** 2 + c[4] * T ** 3 + c[5] * math.log(T))


def _state(t_c: float, p: float, i: Inputs, prefix: str = ""):
    """Humidity ratio from RH, W, dew point or wet bulb (one of them)."""
    T = t_c + 273.15
    pws = p_ws(T)
    if i.has(prefix + "RH"):
        rh = i.n(prefix + "RH", lo=0, hi=100) / 100
        pw = rh * pws
        W = MW_RATIO * pw / (p - pw)
        how = "RH"
    elif i.has(prefix + "W"):
        W = i.n(prefix + "W", lo=0, hi=1)
        how = "W"
    elif i.has(prefix + "T_dp"):
        tdp = i.q(prefix + "T_dp", "K", positive=True).si
        if tdp > T + 1e-9:
            raise PtahError("dew point above dry-bulb temperature")
        pw = p_ws(tdp)
        W = MW_RATIO * pw / (p - pw)
        how = "dew point"
    elif i.has(prefix + "T_wb"):
        twb = i.q(prefix + "T_wb", "K", positive=True).si - 273.15
        if twb > t_c + 1e-9:
            raise PtahError("wet bulb above dry-bulb temperature")
        if twb < 0:
            raise PtahError("wet-bulb form implemented above freezing only")
        pwss = p_ws(twb + 273.15)
        ws = MW_RATIO * pwss / (p - pwss)
        W = ((2501 - 2.326 * twb) * ws - 1.006 * (t_c - twb)) / (2501 + 1.86 * t_c - 4.186 * twb)
        how = "wet bulb"
    else:
        raise PtahError(f"give one of {prefix}RH (%), {prefix}W, {prefix}T_dp or {prefix}T_wb")
    if W < 0:
        raise PtahError("inputs give a negative humidity ratio")
    pw = p * W / (MW_RATIO + W)
    if pw > pws * (1 + 1e-9):
        raise PtahError("supersaturated state: vapour pressure exceeds saturation")
    h = 1.006 * t_c + W * (2501 + 1.86 * t_c)  # kJ/kg dry air
    v = R_DA * T * (1 + 1.607858 * W) / p
    lo, hi = 173.15, T
    if pw <= 0:
        tdp = None
    else:
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if p_ws(mid) < pw else (lo, mid)
        tdp = (lo + hi) / 2
    return {"W": W, "RH": pw / pws, "h": h, "v": v, "pw": pw, "pws": pws, "T_dp": tdp, "from": how}


def psychrometrics(raw) -> CalcResult:
    i = Inputs(raw)
    t = i.q("T_db", "K", positive=True).si - 273.15
    p = i.q("p", "Pa", positive=True, lo=50e3, hi=120e3).si
    s = _state(t, p, i)
    r = CalcResult("psychrometrics", {"W": fmt(s["W"], "1"), "RH_pct": fmt(100 * s["RH"], "1"),
                                      "h": fmt(Quantity(s["h"], "kJ/kg"), "kJ/kg"),
                                      "v": fmt(Quantity(s["v"], "m^3/kg"), "m^3/kg"),
                                      "p_w": fmt(Quantity(s["pw"], "Pa"), "kPa"), "p_ws": fmt(Quantity(s["pws"], "Pa"), "kPa"),
                                      "T_dp": fmt(Quantity(s["T_dp"], "K"), "degC") if s["T_dp"] else None,
                                      "derived_from": s["from"]},
                   "W = 0.621945 pw/(p - pw); h = 1.006 t + W (2501 + 1.86 t) kJ/kg; v = R_da T (1 + 1.607858 W)/p; "
                   "p_ws Hyland-Wexler",
                   [REF_ASHRAE], record_inputs(raw, ("T_db", "p", "RH", "W", "T_dp", "T_wb")),
                   assumptions=["ideal-gas moist air (enhancement factor neglected, error < 0.5 %)"],
                   validity=["-100 to 200 degC; wet-bulb input above 0 degC"])
    r.check("phys:0 <= RH <= 100 %", 0 <= s["RH"] <= 1 + 1e-9)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def air_process(raw) -> CalcResult:
    """Sensible, latent and total heat between two moist-air states at a given airflow."""
    i = Inputs(raw)
    p = i.q("p", "Pa", positive=True, lo=50e3, hi=120e3).si
    t1 = i.q("T1", "K", positive=True).si - 273.15
    t2 = i.q("T2", "K", positive=True).si - 273.15
    s1 = _state(t1, p, i, "state1_")
    s2 = _state(t2, p, i, "state2_")
    if i.has("mdot_da"):
        md = i.q("mdot_da", "kg/s", positive=True).si
    else:
        vdot = i.q("Vdot", "m^3/s", positive=True).si
        md = vdot / s1["v"]
    total = md * (s1["h"] - s2["h"]) * 1000
    cpm = 1.006 + 1.86 * s1["W"]
    sens = md * cpm * (t1 - t2) * 1000
    lat = total - sens
    r = CalcResult("air_process", {"mdot_dry_air": fmt(Quantity(md, "kg/s"), "kg/s"),
                                   "Q_total": fmt(Quantity(total, "W"), "kW"), "Q_sensible": fmt(Quantity(sens, "W"), "kW"),
                                   "Q_latent": fmt(Quantity(lat, "W"), "kW"),
                                   "SHR": fmt(sens / total if total else 1.0, "1"),
                                   "condensate": fmt(Quantity(max(0.0, md * (s1["W"] - s2["W"])), "kg/s"), "kg/h"),
                                   "W1": fmt(s1["W"], "1"), "W2": fmt(s2["W"], "1")},
                   "Q_total = mdot_da (h1 - h2); Q_sensible = mdot_da (1.006 + 1.86 W1)(t1 - t2); latent = total - sensible "
                   "(positive = heat removed from the air)",
                   [REF_ASHRAE], record_inputs(raw, ("p", "T1", "T2", "mdot_da", "Vdot")),
                   assumptions=["Vdot measured at state 1", "condensate enthalpy neglected in the total"])
    lat_alt = md * (s1["W"] - s2["W"]) * (2501 + 1.86 * t2) * 1000
    r.cross("Q_latent", lat, lat_alt, "mdot (W1 - W2)(2501 + 1.86 t2)", 0.02, 1.0 + 0.001 * abs(total))
    r.check("phys:states physically possible", True, "RH <= 100 % verified on input")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r
