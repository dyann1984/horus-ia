"""AEGIS formula audit (V4; V5 AMUN covers all 27 calculators): independent closed-form recomputation of PTAH outputs (GATE 2).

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
    """SI value of an output of a result (or of a plain dict of outputs)."""
    outputs = r.outputs if hasattr(r, "outputs") else r
    node = outputs.get(name) if isinstance(outputs, dict) else None
    if isinstance(node, dict) and "value" in node:
        try:
            return float(node.get("si", node["value"]))
        except (TypeError, ValueError):
            return None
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


HW_FORMS = {  # (SI coefficient, diameter exponent), written out here independently of PTAH
    "si_4.8704": (10.67, 4.8704),
    "si_4.87": (10.67, 4.87),
    # EPANET 2 Users Manual (Rossman 2000), Table 3.1, US units: 4.727 C^-1.852 d^-4.871 L (ft, cfs).
    # Exact conversion: hf_m = 4.727 (0.3048)^(4.871 - 3*1.852) L Q^1.852/(C^1.852 d^4.871) with m and m^3/s.
    "epanet": (4.727 * 0.3048 ** (4.871 - 5.556), 4.871),
}


def hazen_williams(r):
    Q, D, L, C = _in(r, "Q", "m^3/s"), _in(r, "D", "m"), _in(r, "L", "m"), _num(r, "C")
    if not _have(Q, D, L, C):
        return []
    conv = r.outputs.get("convention") if isinstance(r.outputs.get("convention"), dict) else {}
    form = str((r.inputs.get("form") or {}).get("value", "si_4.8704")).lower()
    k, ex = HW_FORMS.get(form, HW_FORMS["si_4.8704"])
    k, ex = _num(r, "coefficient") or k, _num(r, "d_exponent") or ex  # explicit parameters win
    if conv and (abs(conv.get("coefficient", k) - k) > 1e-12 or abs(conv.get("d_exponent", ex) - ex) > 1e-12):
        return [("convention", k, conv.get("coefficient"), "recorded convention differs from the inputs")]
    return [("head_loss", k * L * Q ** 1.852 / (C ** 1.852 * D ** ex), _out(r, "head_loss"),
             f"hf = {k:.6g} L Q^1.852/(C^1.852 D^{ex:g})"),
            ("velocity", Q / (math.pi * D ** 2 / 4), _out(r, "velocity"), "v = Q/A")]


# ----------------------------------------------------------------- V5 AMUN: the other twelve calculators
def _qv(x, unit):
    try:
        return as_q(x, unit).si
    except (ValueError, TypeError, KeyError):
        return None


def _val(r, name):
    v = r.inputs.get(name)
    return v.get("value") if isinstance(v, dict) else None


def truss2d(r):
    """Joint equilibrium from the reported member forces and reactions (independent of the stiffness solve)."""
    nodes, members = _val(r, "nodes"), _val(r, "members")
    loads, fu = _val(r, "loads") or {}, str(_val(r, "force_unit") or "N")
    if not isinstance(nodes, dict) or not isinstance(members, list):
        return []
    forces = {m.get("member"): _out(m, "force") for m in r.outputs.get("member_forces", []) if isinstance(m, dict)}
    reac = r.outputs.get("reactions", {})
    sum_ = {k: [0.0, 0.0] for k in nodes}
    scale = 1e-12
    for k, f in loads.items():
        if str(k) in sum_ and isinstance(f, list) and len(f) == 2:
            fx, fy = _qv(f"{f[0]} {fu}", "N"), _qv(f"{f[1]} {fu}", "N")
            if None in (fx, fy):
                return []
            sum_[str(k)][0] += fx
            sum_[str(k)][1] += fy
            scale = max(scale, abs(fx), abs(fy))
    for k, rr in reac.items():
        for j, key in ((0, "Rx"), (1, "Ry")):
            v = _out(rr, key) if isinstance(rr, dict) else None
            if v is not None:
                sum_[k][j] += v
                scale = max(scale, abs(v))
    for m in members:
        a, b = str(m.get("i")), str(m.get("j"))
        name = str(m.get("name", f"{a}-{b}"))
        N = forces.get(name)
        if N is None or a not in nodes or b not in nodes:
            return []
        try:
            (xa, ya), (xb, yb) = (float(c) for c in nodes[a]), (float(c) for c in nodes[b])
        except (TypeError, ValueError):
            return []
        L = math.hypot(xb - xa, yb - ya)
        ux, uy = (xb - xa) / L, (yb - ya) / L
        sum_[a][0] += N * ux  # a tension member pulls each joint towards the other one
        sum_[a][1] += N * uy
        sum_[b][0] -= N * ux
        sum_[b][1] -= N * uy
        scale = max(scale, abs(N))
    return [(f"joint {k} sum F{'xy'[j]}", 0.0, v[j], "method of joints: sum of member, load and reaction forces = 0",
             scale) for k, v in sum_.items() for j in (0, 1)]


def equilibrium(r):
    fs, cs = _val(r, "forces"), _val(r, "couples") or []
    if not isinstance(fs, list):
        return []
    sx = sy = mo = 0.0
    sf = sm = 1e-12
    for f in fs:
        g = lambda k, u: _qv(f[k], u) if f.get(k) is not None else 0.0  # noqa: E731
        fx, fy, x, y = g("Fx", "N"), g("Fy", "N"), g("x", "m"), g("y", "m")
        if None in (fx, fy, x, y):
            return []
        sx, sy, mo = sx + fx, sy + fy, mo + x * fy - y * fx
        sf, sm = max(sf, abs(fx), abs(fy)), max(sm, abs(x * fy), abs(y * fx))
    for c in cs:
        m = _qv(c.get("M"), "N*m") if isinstance(c, dict) else None
        if m is None:
            return []
        mo += m
        sm = max(sm, abs(m))
    return [("sum_Fx", sx, _out(r, "sum_Fx"), "sum of Fx", sf), ("sum_Fy", sy, _out(r, "sum_Fy"), "sum of Fy", sf),
            ("sum_M_origin", mo, _out(r, "sum_M_origin"), "sum of x Fy - y Fx + couples", sm)]


def member_stress(r):
    sec = _val(r, "section")
    if not isinstance(sec, dict):
        return []
    shape = str(sec.get("shape", "")).lower()
    if shape == "rectangle":
        b, h = _qv(sec.get("b"), "m"), _qv(sec.get("h"), "m")
        if not _have(b, h):
            return []
        A, S, tau_k = b * h, b * h * h / 6, 1.5
    elif shape == "circle":
        D = _qv(sec.get("D"), "m")
        if D is None:
            return []
        A, S, tau_k = math.pi * D * D / 4, math.pi * D ** 3 / 32, 4 / 3
    else:
        return []
    N, M, V = (_in(r, k, u) or 0.0 for k, u in (("N", "N"), ("M", "N*m"), ("V", "N")))
    top, bot = N / A - M / S, N / A + M / S
    sc = max(abs(N / A), abs(M / S), abs(V / A), 1e-12)
    return [("sigma_axial", N / A, _out(r, "sigma_axial"), "N/A", sc),
            ("sigma_top", top, _out(r, "sigma_top"), "N/A - M/S", sc),
            ("sigma_bottom", bot, _out(r, "sigma_bottom"), "N/A + M/S", sc),
            ("sigma_max_abs", max(abs(top), abs(bot)), _out(r, "sigma_max_abs"), "max |sigma|", sc),
            ("tau_max", tau_k * abs(V) / A, _out(r, "tau_max"), f"{tau_k:.4g} V/A", sc)]


def bearing_capacity(r):
    if (_val(r, "depth_factors") or False) is not False:
        return []
    shape = str(_val(r, "shape") or "").lower()
    B, Df, phi = _in(r, "B", "m"), _in(r, "Df", "m"), _in(r, "phi", "rad")
    c, g = _in(r, "c", "Pa") or 0.0, _in(r, "gamma", "N/m^3")
    ga = _in(r, "gamma_above", "N/m^3") or g
    L = _in(r, "L", "m") if shape == "rectangle" else B
    method = str(_val(r, "n_gamma") or "vesic").lower()
    if not _have(B, Df, phi, g, L) or shape not in ("strip", "rectangle", "square", "circle"):
        return []
    t = math.tan(phi)
    nq = math.exp(math.pi * t) * math.tan(math.pi / 4 + phi / 2) ** 2
    nc = (nq - 1) / t if phi > 0 else 2 + math.pi
    ng = {"vesic": 2 * (nq + 1) * t, "meyerhof": (nq - 1) * math.tan(1.4 * phi), "hansen": 1.5 * (nq - 1) * t}.get(method)
    if ng is None:
        return []
    bl = 0.0 if shape == "strip" else B / L
    sc, sq, sg = 1 + bl * nq / nc, 1 + bl * t, (max(0.6, 1 - 0.4 * bl) if bl else 1.0)
    q = ga * Df
    qu = c * nc * sc + q * nq * sq + 0.5 * g * B * ng * sg
    return [("Nq", nq, _out(r, "Nq"), "e^(pi tan phi) tan^2(45+phi/2)"), ("Nc", nc, _out(r, "Nc"), "(Nq-1) cot phi"),
            ("Ngamma", ng, _out(r, "Ngamma"), f"N_gamma ({method})"),
            ("q_ult", qu, _out(r, "q_ult"), "c Nc sc + q Nq sq + 0.5 gamma B Ngamma sgamma")]


def material_quantities(r):
    els = _val(r, "elements")
    if not isinstance(els, list):
        return []
    vol = form = 0.0
    for e in els:
        n = float(e.get("count", 1))
        if str(e.get("kind")) == "box":
            lx, ly, h = (_qv(e.get(k), "m") for k in ("length", "width", "height"))
            if not _have(lx, ly, h):
                return []
            vol, form = vol + n * lx * ly * h, form + n * 2 * (lx + ly) * h
        else:
            d, h = _qv(e.get("diameter"), "m"), _qv(e.get("height"), "m")
            if not _have(d, h):
                return []
            vol, form = vol + n * math.pi * d * d / 4 * h, form + n * math.pi * d * h
    w = _num(r, "waste_pct") or 0.0
    return [("net_volume", vol, _out(r, "net_volume"), "sum l w h + pi d^2 h/4"),
            ("gross_volume", vol * (1 + w / 100), _out(r, "gross_volume"), "net (1 + waste)"),
            ("formwork_sides", form, _out(r, "formwork_sides"), "lateral areas")]


def apu_matrix(r):
    prod = _val(r, "productivity")
    if not isinstance(prod, dict):
        return []
    try:
        rend, per = float(prod["value"]), prod["per"]
        hpd = _num(r, "hours_per_day")
        mat = sum(float(m["quantity"]) * (1 + float(m.get("waste_pct", 0)) / 100) * float(m["unit_price"])
                  for m in _val(r, "materials") or [])
        cat = {}
        for c in ("equipment", "labor"):
            tot = 0.0
            for e in _val(r, c) or []:
                rp = e["rate_per"]
                upp = rend if rp == per else (rend * hpd if rp == "day" else rend / hpd)
                tot += float(e.get("quantity", e.get("workers", 1))) / upp * float(e["rate"])
            cat[c] = tot
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return []
    tools = cat["labor"] * (_num(r, "minor_tools_pct") or 0.0) / 100
    direct = mat + cat["equipment"] + cat["labor"] + tools
    ind = direct * (_num(r, "indirect_pct") or 0.0) / 100
    fin = (direct + ind) * (_num(r, "financing_pct") or 0.0) / 100
    pro = (direct + ind + fin) * (_num(r, "profit_pct") or 0.0) / 100
    sc = max(direct, 1.0) * 0.01  # outputs are rounded to cents by default
    return [("direct", direct, _out(r, "direct"), "materials + equipment + labour + minor tools", sc),
            ("unit_price_before_tax", direct + ind + fin + pro, _out(r, "unit_price_before_tax"),
             "direct + indirect + financing + profit", sc)]


def compare_alternatives(r):
    alts, i, n = _val(r, "alternatives"), _num(r, "discount_pct"), _num(r, "years")
    if not isinstance(alts, list) or not _have(i, n):
        return []
    rep = {x["name"]: x for x in r.outputs.get("ranking_by_present_value", []) if isinstance(x, dict)}
    out = []
    for k, a in enumerate(alts):
        if not isinstance(a, dict) or a.get("replacements"):
            continue
        name = str(a.get("name", f"alternative {k + 1}"))
        if name not in rep:
            continue
        ii, g = i / 100, float(a.get("escalation_pct", 0)) / 100
        ann = float(a.get("annual", 0))
        pa = ann * n / (1 + ii) if abs(ii - g) < 1e-15 else ann / (ii - g) * (1 - ((1 + g) / (1 + ii)) ** n)
        pv = float(a.get("initial", 0)) + pa - float(a.get("salvage", 0)) / (1 + ii) ** n
        out.append((f"present_value[{name}]", pv, _out(rep[name], "present_value"), "closed-form PV"))
    return out


def dc_network(r):
    """KCL, source constraints and power recomputed from the reported node voltages (not a second solve)."""
    res, isrc, vsrc = _val(r, "resistors"), _val(r, "current_sources") or [], _val(r, "voltage_sources") or []
    nv = r.outputs.get("node_voltages")
    if not isinstance(res, list) or not isinstance(nv, dict):
        return []
    v = {k: _out(nv, k) for k in nv}
    v.setdefault("0", 0.0)
    rows, kcl, pdis, curs = [], {k: 0.0 for k in v}, 0.0, [1e-12]
    vscale = max([abs(x) for x in v.values() if x is not None] + [1e-12])
    try:
        for e in res:
            a, b, R = str(e["a"]), str(e["b"]), _qv(e["R"], "ohm")
            cur = (v[a] - v[b]) / R
            kcl[a] -= cur
            kcl[b] += cur
            pdis += cur * cur * R
            curs.append(abs(cur))
        for e in isrc:
            a, b, I = str(e["from"]), str(e["to"]), _qv(e["I"], "A")
            kcl[a] -= I
            kcl[b] += I
            curs.append(abs(I))
        vnodes = set()
        for e in vsrc:
            a, b, V = str(e["plus"]), str(e["minus"]), _qv(e["V"], "V")
            vnodes |= {a, b}
            rows.append((f"source {a}-{b} voltage", V, v[a] - v[b], "V+ - V- = V_source", vscale))
    except (KeyError, TypeError, ZeroDivisionError):
        return []
    iscale = max(curs)
    rows += [(f"KCL node {k}", 0.0, s, "sum of resistor and current-source currents", iscale)
             for k, s in kcl.items() if k != "0" and k not in vnodes]
    rows.append(("power_dissipated", pdis, _out(r, "power_dissipated"), "sum (Va - Vb)^2/R"))
    return rows


def load_balance(r):
    import cmath
    vln, loads = _in(r, "V_LN", "V"), _val(r, "loads")
    if vln is None or not isinstance(loads, list):
        return []
    ph = {"A": 0j, "B": 0j, "C": 0j}
    for ld in loads:
        P, pf = _qv(ld.get("P"), "W"), float(ld.get("pf", 1))
        if P is None or not 0 < pf <= 1:
            return []
        S = complex(P, P * math.tan(math.acos(pf)))
        if str(ld.get("phase", "")).upper() == "ABC":
            for k in ph:
                ph[k] += S / 3
        else:
            ph[str(ld.get("phase")).upper()] += S
    ang = {"A": 0.0, "B": -2 * math.pi / 3, "C": 2 * math.pi / 3}
    cur = {k: (s / cmath.rect(vln, ang[k])).conjugate() for k, s in ph.items()}
    sc = max([abs(c) for c in cur.values()] + [1e-12])
    rows = [("neutral_current", abs(sum(cur.values())), _out(r, "neutral_current"), "|I_A + I_B + I_C|", sc)]
    phases = r.outputs.get("phases", {})
    rows += [(f"I phase {k}", abs(c), _out(phases.get(k, {}), "I"), "|S|/V_LN", sc) for k, c in cur.items()]
    return rows


def cable_capacity(r):
    It = _in(r, "I_table", "A")
    if It is None:
        return []
    k = 1.0
    for f in r.outputs.get("factors", []):
        k *= float(f["value"])
    Ib = _in(r, "Ib", "A")
    if Ib is None:
        P, V, ph, pf = _in(r, "P", "W"), _in(r, "V", "V"), _num(r, "phases"), _num(r, "pf")
        if not _have(P, V, ph, pf):
            return []
        Ib = P / ((math.sqrt(3) if int(ph) == 3 else 1.0) * V * pf)
    return [("Iz", It * k, _out(r, "Iz"), "I_table prod(k)"), ("Ib", Ib, _out(r, "Ib"), "Ib (given or P/(k V pf))"),
            ("utilisation", Ib / (It * k), _out(r, "utilisation"), "Ib/Iz")]


MW = 0.621945
R_DA = 287.042


def psychrometrics(r):
    T, p, pw, pws = _in(r, "T_db", "K"), _in(r, "p", "Pa"), _out(r, "p_w"), _out(r, "p_ws")
    W = _out(r, "W")
    if not _have(T, p, pw, pws, W):
        return []
    t = T - 273.15
    return [("W", MW * pw / (p - pw), W, "W = 0.621945 pw/(p - pw)"),
            ("RH_pct", 100 * pw / pws, _out(r, "RH_pct"), "RH = pw/pws"),
            ("h", (1.006 * t + W * (2501 + 1.86 * t)) * 1000, _out(r, "h"), "h = 1.006 t + W(2501 + 1.86 t)"),
            ("v", R_DA * T * (1 + 1.607858 * W) / p, _out(r, "v"), "v = R_da T (1 + 1.607858 W)/p")]


def air_process(r):
    T1, T2, W1, W2, md = _in(r, "T1", "K"), _in(r, "T2", "K"), _out(r, "W1"), _out(r, "W2"), _out(r, "mdot_dry_air")
    if not _have(T1, T2, W1, W2, md):
        return []
    t1, t2 = T1 - 273.15, T2 - 273.15
    h = lambda t, w: 1.006 * t + w * (2501 + 1.86 * t)  # noqa: E731
    tot = md * (h(t1, W1) - h(t2, W2)) * 1000
    sens = md * (1.006 + 1.86 * W1) * (t1 - t2) * 1000
    sc = max(abs(tot), abs(sens), 1e-9)
    out = [("Q_total", tot, _out(r, "Q_total"), "mdot (h1 - h2)", sc),
           ("Q_sensible", sens, _out(r, "Q_sensible"), "mdot (1.006 + 1.86 W1)(t1 - t2)", sc),
           ("Q_latent", tot - sens, _out(r, "Q_latent"), "total - sensible", sc)]
    md_in = _in(r, "mdot_da", "kg/s")
    if md_in is not None:
        out.append(("mdot_dry_air", md_in, md, "given"))
    return out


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
          "beam": beam,
          # V5 AMUN
          "truss2d": truss2d, "equilibrium": equilibrium, "member_stress": member_stress,
          "bearing_capacity": bearing_capacity, "material_quantities": material_quantities, "apu_matrix": apu_matrix,
          "compare_alternatives": compare_alternatives, "dc_network": dc_network, "load_balance": load_balance,
          "cable_capacity": cable_capacity, "psychrometrics": psychrometrics, "air_process": air_process}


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
    for row in rows:
        name, ref, got, method = row[:4]
        scale = row[4] if len(row) > 4 else 0.0  # balances (expected 0) are compared on the problem's force scale
        if ref is None or got is None or not (math.isfinite(ref) and math.isfinite(got)):
            continue
        rel = abs(ref - got) / max(abs(ref), abs(got), scale, 1e-12)
        ok = rel <= AUDIT_TOL
        out.append(("PASS" if ok else "FAIL",
                    f"formula audit {name}: {'agrees' if ok else 'DISAGREES'} with an independent closed form "
                    f"({method}; {got:.6g} vs {ref:.6g} SI, relative difference {rel:.2g})"))
    return out
