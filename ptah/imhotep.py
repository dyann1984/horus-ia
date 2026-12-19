"""IMHOTEP: civil engineering (geotechnics, foundations, hydraulics, quantities).

Methods are classical textbook formulations. Inputs that a code, a site
investigation or a project specification must provide (soil parameters, factor
of safety, roughness coefficients, influence factors) are required inputs:
PTAH never assumes them.
"""
from __future__ import annotations

import math

from ptah.base import Inputs, PtahError, sub
from ptah.result import CalcResult, fmt, record_inputs
from ptah.units import Quantity

HW_FORMS = {"si_4.8704": (10.67, 4.8704), "si_4.87": (10.67, 4.87),
            "epanet": (4.727 * 0.3048 ** (4.871 - 3 * 1.852), 4.871)}  # Rossman (2000) Table 3.1, exact ft->m

REF_BEARING = ["Terzaghi, K. (1943) Theoretical Soil Mechanics, Wiley",
               "Meyerhof, G.G. (1963) Can. Geotech. J. 1(1):16-26 (general bearing capacity equation)",
               "Vesic, A.S. (1973) J. Soil Mech. Found. Div. ASCE 99(SM1):45-73",
               "Hansen, J.B. (1970) Danish Geotechnical Institute Bulletin 28"]


def bearing_factors(phi_rad: float):
    """Nq (Reissner/Prandtl), Nc and the three common N_gamma forms."""
    if phi_rad == 0:
        return 1.0, 2 + math.pi, {"vesic": 0.0, "meyerhof": 0.0, "hansen": 0.0}
    t = math.tan(phi_rad)
    nq = math.exp(math.pi * t) * math.tan(math.pi / 4 + phi_rad / 2) ** 2
    nc = (nq - 1) / t
    ng = {"vesic": 2 * (nq + 1) * t, "meyerhof": (nq - 1) * math.tan(1.4 * phi_rad), "hansen": 1.5 * (nq - 1) * t}
    return nq, nc, ng


def bearing_factors_reissner(phi_rad: float):
    """Independent form: tan^2(45 + phi/2) = (1 + sin phi)/(1 - sin phi); Nc limit by series near 0."""
    s = math.sin(phi_rad)
    nq = (1 + s) / (1 - s) * math.exp(math.pi * math.tan(phi_rad))
    if abs(phi_rad) < 1e-9:
        return nq, math.pi + 2
    return nq, (nq - 1) * math.cos(phi_rad) / s


def bearing_capacity(raw) -> CalcResult:
    """General bearing capacity of a shallow footing under vertical, centred load."""
    i = Inputs(raw)
    shape = i.choice("shape", ("strip", "rectangle", "square", "circle"))
    B = i.q("B", "m", positive=True)
    L = i.q("L", "m", positive=True) if shape == "rectangle" else B
    if shape == "rectangle" and L < B:
        raise PtahError("L must be at least B (B is the smaller plan dimension)")
    Df = i.q("Df", "m", nonneg=True)
    phi = i.q("phi", "deg", lo=0, hi=50).si
    c = i.q("c", "kPa", nonneg=True, default=0)
    gamma = i.q("gamma", "kN/m^3", positive=True)
    gamma_above = i.q("gamma_above", "kN/m^3", positive=True, default=gamma)
    method = i.choice("n_gamma", ("vesic", "meyerhof", "hansen"), default="vesic")
    use_depth = bool(i.get("depth_factors", False))
    fs = i.n("factor_of_safety", required=False, lo=1.0, hi=10.0)

    nq, nc, ngs = bearing_factors(phi)
    ng = ngs[method]
    q = gamma_above * Df
    b_l = 0.0 if shape == "strip" else (B / L).si
    sc = 1 + b_l * nq / nc
    sq = 1 + b_l * math.tan(phi)
    sg = max(0.6, 1 - 0.4 * b_l) if b_l else 1.0
    dc = dq = dg = 1.0
    k = (Df / B).si
    if use_depth:
        kk = k if k <= 1 else math.atan(k)
        dq = 1 + 2 * math.tan(phi) * (1 - math.sin(phi)) ** 2 * kk
        dc = 1 + 0.4 * kk if phi == 0 else dq - (1 - dq) / (nc * math.tan(phi))
    qu = c * nc * sc * dc + q * nq * sq * dq + 0.5 * gamma * B * ng * sg * dg
    r = CalcResult(
        "bearing_capacity", {}, "q_ult = c*Nc*sc*dc + q*Nq*sq*dq + 0.5*gamma*B*Ngamma*sgamma*dgamma; "
        "Nq = e^(pi*tan(phi))*tan^2(45+phi/2); Nc = (Nq-1)*cot(phi) (2+pi at phi=0); "
        "Ngamma per chosen form; shape factors De Beer/Vesic; depth factors Hansen (optional)",
        REF_BEARING, record_inputs(raw, ("shape", "B", "L", "Df", "phi", "c", "gamma", "gamma_above", "factor_of_safety",
                                         "n_gamma", "depth_factors")),
        assumptions=["vertical, centred load; level ground and base; no load inclination or eccentricity",
                     "general shear failure; homogeneous soil to a depth of about 2B below the base",
                     "gamma and gamma_above are the effective unit weights the user supplied (groundwater already "
                     "reflected in them)"],
        validity=["phi between 0 and 50 degrees", "Df/B within the range of the depth-factor expressions if used"],
        uncertainty="Bearing capacity factors differ by method (N_gamma most); the spread is given at the end of this note. "
                    "Soil-parameter uncertainty usually dominates.")
    r.outputs = {"q_ult": fmt(qu, "kPa"), "Nc": fmt(nc, "1"), "Nq": fmt(nq, "1"), "Ngamma": fmt(ng, "1"),
                 "overburden_q": fmt(q, "kPa"), "shape_factors": {"sc": sc, "sq": sq, "sgamma": sg},
                 "depth_factors": {"dc": dc, "dq": dq, "dgamma": dg}}
    if fs is not None:
        r.outputs["q_allow"] = fmt(qu / fs, "kPa")
        if i.has("applied_pressure"):
            p = i.q("applied_pressure", "kPa", nonneg=True)
            r.outputs["utilisation"] = fmt(p / (qu / fs), "1")
            r.check("limit:applied <= q_allow", p <= qu / fs, f"{p.to('kPa'):.4g} kPa vs {(qu / fs).to('kPa'):.4g} kPa")
    else:
        r.warnings.append("no factor_of_safety given: allowable pressure not computed (PTAH does not assume one)")
        if i.has("applied_pressure"):
            i.get("applied_pressure")
            r.check("limit:applied <= q_allow", None, "factor of safety not supplied")
    r.normative = True
    # V5.1: the other N_gamma forms are different models, not independent methods for the same quantity (Vesic is
    # always >= 4/3 of Hansen), so their spread is reported as text and never judged PASS/FAIL. Not an output:
    # an answer that used another convention must not find support in it.
    spread = ", ".join(f"{m} {(c * nc * sc * dc + q * nq * sq * dq + 0.5 * gamma * B * ngs[m] * sg * dg).to('kPa'):.4g}"
                       for m in ngs if m != method)
    r.uncertainty += f" q_ult with the other N_gamma forms (kPa): {spread}."
    # MAAT: independent recomputation of Nq and Nc (Reissner form, separate code path)
    nq_alt, nc_alt = bearing_factors_reissner(phi)
    r.cross("Nq", nq, nq_alt, "Reissner (1+sin phi)/(1-sin phi) e^(pi tan phi)", 1e-9)
    r.cross("Nc", nc, nc_alt, "Prandtl Nc from the Reissner Nq (limit 2+pi at phi = 0)", 1e-9)
    r.check("phys:q_ult >= overburden", qu >= q, "ultimate capacity is not below the overburden pressure")
    r.check("geom:B <= L", shape != "rectangle" or B <= L)
    if k > 1 and use_depth:
        r.warnings.append("Df/B > 1: depth factors use the arctan form")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def elastic_settlement(raw) -> CalcResult:
    i = Inputs(raw)
    qn = i.q("q", "kPa", positive=True)
    B = i.q("B", "m", positive=True)
    E = i.q("E", "MPa", positive=True)
    nu = i.n("nu", lo=0, hi=0.5)
    Is = i.n("influence_factor", lo=0, hi=5)
    s = qn * B * (1 - nu ** 2) * Is / E
    r = CalcResult("elastic_settlement", {"settlement": fmt(s, "mm")}, "s = q*B*(1-nu^2)*I_s/E_s",
                   ["Timoshenko, S.P. & Goodier, J.N. Theory of Elasticity (elastic half-space)",
                    "Bowles, J.E. Foundation Analysis and Design, McGraw-Hill (influence factors)"],
                   record_inputs(raw, ("q", "B", "E", "nu", "influence_factor")),
                   assumptions=["linear-elastic, homogeneous, isotropic half-space",
                                "influence factor supplied by the user for the shape, rigidity and point considered"],
                   uncertainty="Elastic modulus of soil is often uncertain by a factor of 2 or more.")
    r.check("phys:settlement >= 0", s.si >= 0)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def consolidation_settlement(raw) -> CalcResult:
    i = Inputs(raw)
    H = i.q("H", "m", positive=True)
    e0 = i.n("e0", lo=0.05, hi=10)
    s0 = i.q("sigma0", "kPa", positive=True)
    ds = i.q("delta_sigma", "kPa", nonneg=True)
    cc = i.n("Cc", lo=0, hi=10)
    cs = i.n("Cs", required=False, lo=0, hi=10)
    pc = i.q("sigma_c", "kPa", positive=True, required=False)
    s1 = s0 + ds
    if pc is None or pc <= s0:
        if pc is not None and pc < s0 * 0.999:
            raise PtahError("sigma_c below sigma0 is not physical for a consolidated layer")
        sc = cc * H / (1 + e0) * math.log10((s1 / s0).si)
        case = "normally consolidated"
    else:
        if cs is None:
            raise PtahError("Cs is required for an overconsolidated layer (sigma_c > sigma0)")
        if s1 <= pc:
            sc = cs * H / (1 + e0) * math.log10((s1 / s0).si)
            case = "overconsolidated, final stress below sigma_c"
        else:
            sc = H / (1 + e0) * (cs * math.log10((pc / s0).si) + cc * math.log10((s1 / pc).si))
            case = "overconsolidated, final stress above sigma_c"
    r = CalcResult("consolidation_settlement", {"settlement": fmt(sc, "mm"), "case": case},
                   "Sc = H/(1+e0) * [Cs*log10(sigma_c/sigma0) + Cc*log10(sigma_f/sigma_c)] (terms by case)",
                   ["Terzaghi one-dimensional consolidation theory", "Das, B.M. Principles of Geotechnical Engineering"],
                   record_inputs(raw, ("H", "e0", "sigma0", "delta_sigma", "Cc", "Cs", "sigma_c")),
                   assumptions=["one-dimensional primary consolidation of a single layer, stresses at mid-layer",
                                "secondary compression not included"])
    r.check("phys:settlement >= 0", sc.si >= 0)
    r.check("phys:settlement < layer thickness", sc < H)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def _section(i: Inputs):
    shape = i.choice("section", ("rectangular", "trapezoidal", "circular_full", "general"))
    if shape == "rectangular":
        b, y = i.q("b", "m", positive=True), i.q("y", "m", positive=True)
        return shape, b * y, b + 2 * y, b
    if shape == "trapezoidal":
        b, y, z = i.q("b", "m", nonneg=True), i.q("y", "m", positive=True), i.n("z", lo=0, hi=20)
        return shape, (b + z * y) * y, b + 2 * y * math.sqrt(1 + z * z), b + 2 * z * y
    if shape == "circular_full":
        d = i.q("D", "m", positive=True)
        return shape, math.pi * d * d / 4, math.pi * d, None
    a, p = i.q("A", "m^2", positive=True), i.q("P", "m", positive=True)
    t = i.q("T", "m", positive=True, required=False)
    return shape, a, p, t


def manning(raw) -> CalcResult:
    i = Inputs(raw)
    shape, A, P, T = _section(i)
    n = i.n("n", lo=0.005, hi=0.3)
    S = i.n("S", lo=1e-7, hi=1.0)
    g = 9.80665
    R = A / P
    v = (R.to("m") ** (2 / 3)) * math.sqrt(S) / n
    V = Quantity(v, "m/s")
    Q = V * A
    r = CalcResult("manning", {"velocity": fmt(V, "m/s"), "discharge": fmt(Q, "m^3/s"), "area": fmt(A, "m^2"),
                               "wetted_perimeter": fmt(P, "m"), "hydraulic_radius": fmt(R, "m")},
                   "V = (1/n) R^(2/3) S^(1/2) (SI); Q = V A; Fr = V / sqrt(g A/T)",
                   ["Manning, R. (1891) Trans. Inst. Civil Engineers of Ireland 20:161-207",
                    "Chow, V.T. (1959) Open-Channel Hydraulics, McGraw-Hill"],
                   record_inputs(raw, ("section", "b", "y", "z", "D", "A", "P", "T", "n", "S")),
                   assumptions=["steady uniform flow, S is the energy (bed) slope", "SI form of the equation (k = 1)"],
                   validity=["fully rough turbulent flow; n supplied for the actual lining and condition"],
                   uncertainty="The roughness coefficient n is the dominant uncertainty (often +/-20 %).")
    if T is not None:
        fr = v / math.sqrt(g * A.to("m^2") / T.to("m"))
        r.outputs["froude"] = fmt(fr, "1")
        r.outputs["regime"] = "subcritical" if fr < 1 else "supercritical" if fr > 1 else "critical"
        if 0.9 < fr < 1.1:
            r.warnings.append("Froude number near 1: near-critical flow is unstable; uniform-flow results uncertain")
    r.check("geom:hydraulic radius <= area/top width", T is None or R <= A / T,
            "R = A/P cannot exceed the hydraulic depth A/T")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def hazen_williams(raw) -> CalcResult:
    i = Inputs(raw)
    Q = i.q("Q", "m^3/s", positive=True)
    D = i.q("D", "m", positive=True)
    L = i.q("L", "m", positive=True)
    C = i.n("C", lo=40, hi=160)
    # V5 AMUN: the published SI forms differ in the last digits of the constants; the convention is explicit.
    form = i.choice("form", tuple(HW_FORMS), default="si_4.8704")
    k0, ex0 = HW_FORMS[form]
    k = i.n("coefficient", default=k0, lo=10.0, hi=11.0)
    ex = i.n("d_exponent", default=ex0, lo=4.8, hi=4.9)
    hf = k * L.to("m") * Q.to("m^3/s") ** 1.852 / (C ** 1.852 * D.to("m") ** ex)
    v = Q.to("m^3/s") / (math.pi * D.to("m") ** 2 / 4)
    spread = [kk * L.to("m") * Q.to("m^3/s") ** 1.852 / (C ** 1.852 * D.to("m") ** ee) for kk, ee in HW_FORMS.values()]
    r = CalcResult("hazen_williams", {"head_loss": fmt(Quantity(hf, "m"), "m"), "velocity": fmt(Quantity(v, "m/s"), "m/s"),
                                      "gradient": fmt(hf / L.to("m"), "1"),
                                      "convention": {"form": form, "coefficient": k, "d_exponent": ex, "q_exponent": 1.852},
                                      "published_form_spread_pct": fmt(100 * (max(spread) - min(spread)) / hf, "1")},
                   f"hf = {k:.6g} L Q^1.852 / (C^1.852 D^{ex:g}) (SI)",
                   ["Williams, G.S. & Hazen, A. (1905) Hydraulic Tables",
                    "Rossman, L.A. (2000) EPANET 2 Users Manual, EPA/600/R-00/057, Table 3.1 (form 'epanet': "
                    "4.727 C^-1.852 d^-4.871 L in US units, converted exactly to SI)"],
                   record_inputs(raw, ("Q", "D", "L", "C", "form", "coefficient", "d_exponent")),
                   assumptions=["water at ordinary temperatures, full-pipe turbulent flow"],
                   validity=["empirical: water only; roughly 0.3-3 m/s and D >= 50 mm"],
                   uncertainty="Empirical formula; for other fluids or laminar flow use Darcy-Weisbach (pipe_flow).")
    if not 0.3 <= v <= 3.0:
        r.warnings.append(f"velocity {v:.3g} m/s is outside the usual Hazen-Williams range")
    if not (i.has("form") or i.has("d_exponent") or i.has("coefficient")):
        r.warnings.append("Hazen-Williams convention not stated: default form si_4.8704 used; published forms differ by "
                          "the spread reported (give form, coefficient or d_exponent to match a stated formula)")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def material_quantities(raw) -> CalcResult:
    """Volumes, formwork areas and masses of prismatic and cylindrical elements."""
    i = Inputs(raw)
    elements = i.items("elements")
    waste = i.n("waste_pct", default=0.0, lo=0, hi=100)
    density = i.q("density", "kg/m^3", positive=True, required=False)
    rows, vol, form = [], Quantity(0, "m^3"), Quantity(0, "m^2")
    for k, e in enumerate(elements):
        ei = sub(e, f"elements[{k}]")
        kind = ei.choice("kind", ("box", "cylinder"))
        count = ei.n("count", default=1, lo=0, integer=True)
        if kind == "box":
            lx, ly, h = ei.q("length", "m", positive=True), ei.q("width", "m", positive=True), ei.q("height", "m", positive=True)
            v, sides = lx * ly * h, 2 * (lx + ly) * h
        else:
            d, h = ei.q("diameter", "m", positive=True), ei.q("height", "m", positive=True)
            v, sides = math.pi * d * d / 4 * h, math.pi * d * h
        name = str(ei.get("name", f"element {k + 1}"))
        rows.append({"name": name, "count": count, "volume": fmt(v * count, "m^3"),
                     "formwork_sides": fmt(sides * count, "m^2")})
        vol, form = vol + v * count, form + sides * count
    gross = vol * (1 + waste / 100)
    r = CalcResult("material_quantities", {"elements": rows, "net_volume": fmt(vol, "m^3"),
                                           "gross_volume": fmt(gross, "m^3"), "formwork_sides": fmt(form, "m^2")},
                   "V_box = l*w*h; V_cyl = pi*d^2/4*h; formwork = lateral area; gross = net*(1+waste)",
                   ["Elementary geometry"], record_inputs(raw, ("elements", "waste_pct", "density")),
                   assumptions=["prismatic and cylindrical elements without openings or overlaps",
                                "formwork counted on lateral faces only (soffits and tops excluded)"],
                   uncertainty="Exact for the stated geometry; the waste factor is a user input.")
    if density is not None:
        r.outputs["mass"] = fmt(gross * density, "t")
    r.check("phys:volumes >= 0", vol.si >= 0)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r
