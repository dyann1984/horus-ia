"""ATLAS: structural engineering (equilibrium, beams, trusses, sections, stresses).

Beams: Euler-Bernoulli finite elements with consistent loads (nodal
displacements are exact for polynomial loads), any support layout (determinate
or not); shear and moment from free-body equilibrium with the computed
reactions. Trusses: 2D direct stiffness method. Allowable stresses or code
resistances are never assumed: the user supplies them with their source.
"""
from __future__ import annotations

import math

from ptah.base import Inputs, PtahError, solve_banded, solve_dense, sub
from ptah.result import CalcResult, fmt, record_inputs
from ptah.units import Quantity

REF_BEAM = ["Timoshenko, S.P. & Gere, J.M. Mechanics of Materials",
            "Przemieniecki, J.S. (1968) Theory of Matrix Structural Analysis, McGraw-Hill",
            "Hibbeler, R.C. Structural Analysis (equilibrium sign conventions)"]
GAUSS3 = ((-math.sqrt(0.6), 5 / 9), (0.0, 8 / 9), (math.sqrt(0.6), 5 / 9))
BUDGET_ELEMENTS = {"low": 40, "normal": 160, "high": 480}


def _loads(i: Inputs, L: float):
    """Parses loads into SI lists. Downward forces and distributed loads are positive."""
    points, dists, moments = [], [], []
    for k, ld in enumerate(i.items("loads", required=False)):
        li = sub(ld, f"loads[{k}]")
        kind = li.choice("type", ("point", "udl", "linear", "moment"))
        if kind == "point":
            x = li.q("x", "m", lo=0).si
            points.append((x, li.q("P", "N").si))
        elif kind == "moment":
            x = li.q("x", "m", lo=0).si
            moments.append((x, li.q("M", "N*m").si))  # counterclockwise positive
        else:
            a = li.q("a", "m", default=0).si if li.has("a") else 0.0
            b = li.q("b", "m").si if li.has("b") else L
            if kind == "udl":
                w1 = w2 = li.q("w", "N/m").si
            else:
                w1, w2 = li.q("w1", "N/m").si, li.q("w2", "N/m").si
            if not 0 <= a < b <= L * (1 + 1e-12):
                raise PtahError(f"loads[{k}]: need 0 <= a < b <= L")
            dists.append((a, min(b, L), w1, w2))
        for x, _ in (points[-1:] if kind == "point" else moments[-1:] if kind == "moment" else []):
            if x > L * (1 + 1e-12):
                raise PtahError(f"loads[{k}]: x is beyond the beam length")
    return points, dists, moments


def _w(d, x):
    a, b, w1, w2 = d
    return w1 + (w2 - w1) * (x - a) / (b - a)


def _dist_left(d, x):
    """(force, its moment about x) of the part of the distributed load d left of x, exact for linear w.

    V9: the moment is integrated, not taken as force x arm. A load that changes sign (w1 = -w2) has no resultant
    but does have a moment; the arm form lost it and gave a wrong bending moment.
    """
    a, b, w1, w2 = d
    if x <= a:
        return 0.0, 0.0
    e = min(x, b)
    s, we = e - a, _w(d, e)
    # integral of w(t) (x - t) dt over [a, e]: trapezoid about its right end, plus the shift to x
    f = (w1 + we) / 2 * s
    return f, s * s * (2 * w1 + we) / 6 + f * (x - e)


def beam(raw, budget: str = "normal") -> CalcResult:
    i = Inputs(raw)
    L = i.q("L", "m", positive=True).si
    EI = i.q("EI", "N*m^2", positive=True, required=False)
    sup = []
    for k, s in enumerate(i.items("supports")):
        si_ = sub(s, f"supports[{k}]")
        x = si_.q("x", "m", lo=0).si
        if x > L * (1 + 1e-12):
            raise PtahError(f"supports[{k}] is beyond the beam length")
        sup.append((min(x, L), si_.choice("type", ("pin", "roller", "fixed"))))
    if not sup:
        raise PtahError("at least one support is needed")
    points, dists, moments = _loads(i, L)

    # mesh: breakpoints at supports, loads, ends and span midpoints, then uniform subdivision
    brk = {0.0, L} | {x for x, _ in sup} | {x for x, _ in points} | {x for x, _ in moments}
    for a, b, _, _ in dists:
        brk |= {a, b}
    xs_s = sorted({x for x, _ in sup})
    brk |= {(xs_s[j] + xs_s[j + 1]) / 2 for j in range(len(xs_s) - 1)}
    brk = sorted(brk)
    target = BUDGET_ELEMENTS.get(budget, 160)
    nodes = [brk[0]]
    for a, b in zip(brk, brk[1:]):
        if b - a <= 1e-12 * L:
            continue
        m = max(1, round(target * (b - a) / L))
        nodes += [a + (b - a) * j / m for j in range(1, m +1)]
    n = len(nodes)
    ndof = 2 * n
    EIv = EI.si if EI is not None else 1.0
    K = [[0.0] * ndof for _ in range(ndof)]
    F = [0.0] * ndof

    def node_of(x):
        return min(range(n), key=lambda j: abs(nodes[j] - x))

    for e in range(n - 1):
        x1, x2 = nodes[e], nodes[e + 1]
        le = x2 - x1
        c = EIv / le ** 3
        ke = [[12, 6 * le, -12, 6 * le], [6 * le, 4 * le * le, -6 * le, 2 * le * le],
              [-12, -6 * le, 12, -6 * le], [6 * le, 2 * le * le, -6 * le, 4 * le * le]]
        dofs = (2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3)
        for r_ in range(4):
            for s_ in range(4):
                K[dofs[r_]][dofs[s_]] += c * ke[r_][s_]
        mid = (x1 + x2) / 2
        for d in dists:
            if d[1] <= x1 + 1e-15 or d[0] >= x2 - 1e-15:
                continue
            for gp, gw in GAUSS3:
                x = mid + gp * le / 2
                q = -_w(d, x)  # downward load -> negative (v is upward)
                xi = (x - x1) / le
                shp = (1 - 3 * xi * xi + 2 * xi ** 3, le * (xi - 2 * xi * xi + xi ** 3), 3 * xi * xi - 2 * xi ** 3,
                       le * (-xi * xi + xi ** 3))
                for r_ in range(4):
                    F[dofs[r_]] += shp[r_] * q * gw * le / 2
    for x, P in points:
        F[2 * node_of(x)] -= P
    for x, M in moments:
        F[2 * node_of(x) + 1] += M
    fixed = set()
    for x, kind in sup:
        j = node_of(x)
        fixed.add(2 * j)
        if kind == "fixed":
            fixed.add(2 * j + 1)
    free = [d for d in range(ndof) if d not in fixed]
    Kff = [[K[a][b] for b in free] for a in free]
    d_free = solve_banded(Kff, [F[a] for a in free], 3)
    disp = [0.0] * ndof
    for a, v in zip(free, d_free):
        disp[a] = v
    reactions = {}
    for dof in sorted(fixed):
        val = sum(K[dof][b] * disp[b] for b in range(max(0, dof - 3), min(ndof, dof + 4))) - F[dof]
        reactions[dof] = val
    R_forces = [(nodes[d // 2], v) for d, v in reactions.items() if d % 2 == 0]
    R_moms = [(nodes[d // 2], v) for d, v in reactions.items() if d % 2 == 1]

    def shear(x, side=+1):
        """Sum of upward forces left of the section at x (side=-1: just left of x)."""
        eps = 1e-12 * L * side
        xe = x + eps
        v = sum(f for xr, f in R_forces if xr <= xe)
        v -= sum(P for xp, P in points if xp <= xe)
        v -= sum(_dist_left(d, x)[0] for d in dists)
        return v

    def moment(x, side=+1):
        """Bending moment at x; a concentrated moment acting exactly at x counts only on its right side (side=+1)."""
        xe = x + 1e-12 * L * side
        m = sum(f * (x - xr) for xr, f in R_forces if xr <= x)
        m -= sum(P * (x - xp) for xp, P in points if xp <= x)
        for d in dists:
            m -= _dist_left(d, x)[1]
        m -= sum(c for xm, c in moments if xm <= xe)
        m -= sum(c for xm, c in R_moms if xm <= xe)
        return m

    cands = set(nodes)
    for e in range(n - 1):  # zero-shear points inside elements (moment extremes)
        a, b = nodes[e], nodes[e + 1]
        va, vb = shear(a, +1), shear(b, -1)
        if va * vb < 0:
            lo, hi = a, b
            for _ in range(60):
                mid = (lo + hi) / 2
                if shear(lo, +1) * shear(mid, -1) <= 0:
                    hi = mid
                else:
                    lo = mid
            cands.add((lo + hi) / 2)
    cands = sorted(cands)
    # both sides of every section: M jumps at a concentrated moment and at a fixed support
    mvals = [(x, moment(x, s)) for x in cands for s in (-1, +1) if (x > 0 or s > 0) and (x < L or s < 0)]
    vvals = [(x, s * 1.0, shear(x, s)) for x in nodes for s in (-1, +1)]
    mmax = max(mvals, key=lambda t: t[1])
    mmin = min(mvals, key=lambda t: t[1])
    vabs = max(vvals, key=lambda t: abs(t[2]))

    total_down = sum(P for _, P in points) + sum((d[2] + d[3]) / 2 * (d[1] - d[0]) for d in dists)
    sum_fy = sum(f for _, f in R_forces) - total_down
    mom_o = sum(f * x for x, f in R_forces) - sum(P * x for x, P in points)
    for d in dists:
        f, about_end = _dist_left(d, L)
        mom_o -= f * L - about_end
    mom_o += sum(c for _, c in moments) + sum(c for _, c in R_moms)
    # MAAT: noise scales from the absolute load magnitudes (opposing loads or pure moments give total_down ~ 0)
    abs_down = sum(abs(P) for _, P in points) + sum((abs(d[2]) + abs(d[3])) / 2 * (d[1] - d[0]) for d in dists)
    fscale = max(abs_down, sum(abs(c) for _, c in moments) / max(L, 1e-9), 1.0)
    scale = fscale * max(L, 1e-9) + sum(abs(c) for _, c in moments)

    r = CalcResult("beam", {}, "Euler-Bernoulli beam FE (Hermite cubic, consistent loads, Gauss-3); reactions = "
                   "K*d - F; V(x), M(x) from free-body equilibrium; sign: loads down +, M sagging +, reactions up +",
                   REF_BEAM, record_inputs(raw, ("L", "EI", "supports", "loads")),
                   assumptions=["prismatic beam, uniform EI, small deflections, shear deformation neglected",
                                "pin and roller restrain vertical displacement only; axial effects ignored"],
                   validity=["slender members (span/depth > about 10) for the Euler-Bernoulli model"],
                   uncertainty=f"Numerical: {n - 1} elements; nodal displacements exact for these load types; "
                               "extremes searched at nodes and zero-shear points.")
    r.outputs = {
        "reactions": [{"x": fmt(Quantity(nodes[d // 2], "m"), "m"),
                       ("force" if d % 2 == 0 else "moment"): fmt(Quantity(v, "N" if d % 2 == 0 else "N*m"),
                                                                     "kN" if d % 2 == 0 else "kN*m")}
                      for d, v in sorted(reactions.items())],
        "M_max": fmt(Quantity(mmax[1], "N*m"), "kN*m"), "x_M_max": fmt(Quantity(mmax[0], "m"), "m"),
        "M_min": fmt(Quantity(mmin[1], "N*m"), "kN*m"), "x_M_min": fmt(Quantity(mmin[0], "m"), "m"),
        "V_abs_max": fmt(Quantity(abs(vabs[2]), "N"), "kN"), "x_V_abs_max": fmt(Quantity(vabs[0], "m"), "m"),
        "elements": n - 1,
    }
    if EI is not None:
        vmax = max(range(n), key=lambda j: abs(disp[2 * j]))
        r.outputs["deflection_max"] = fmt(Quantity(-disp[2 * vmax], "m"), "mm")
        r.outputs["x_deflection_max"] = fmt(Quantity(nodes[vmax], "m"), "m")
        r.outputs["deflection_note"] = "positive = downward"
        if i.has("deflection_limit_ratio"):
            ratio = i.n("deflection_limit_ratio", lo=1)
            # V9: each span (and each overhang) against its own length; the distance between the first and the last
            # support would accept twice the deflection in a beam of two spans
            ends = [0.0] + [x for x in xs_s if 1e-9 * L < x < L * (1 - 1e-9)] + [L]
            parts = [(b - a, max(abs(disp[2 * j]) for j in range(n) if a - 1e-9 * L <= nodes[j] <= b + 1e-9 * L))
                     for a, b in zip(ends, ends[1:])]
            span, sag = max(parts, key=lambda t: t[1] / t[0])
            limit = span / ratio
            r.check("limit:deflection <= span/ratio", sag <= limit * (1 + 1e-9),
                    f"{sag * 1e3:.4g} mm vs {limit * 1e3:.4g} mm (ratio supplied by user)")
            r.normative = True
    else:
        r.warnings.append("EI not given: deflections not computed (reactions of indeterminate beams assume uniform EI)")
    # V5.1: reactions = K*d - F lose digits to cancellation; the round-off grows with the condition number of the
    # beam stiffness (about ne^4 for ne elements), so the equilibrium tolerance follows it (1e-7 floor, 1e-5 cap;
    # any real modelling error is orders of magnitude larger and is also caught by the statics cross-check).
    eq_tol = min(1e-5, max(1e-7, 10 * 2.2e-16 * (n - 1) ** 4))
    r.check("phys:sum Fy = 0", abs(sum_fy) <= eq_tol * fscale, f"residual {sum_fy:.3g} N (tol {eq_tol:.1g} rel)")
    r.check("phys:sum M = 0", abs(mom_o) <= eq_tol * max(scale, 1.0), f"residual {mom_o:.3g} N*m (tol {eq_tol:.1g} rel)")
    r.check("geom:supports and loads within the beam", True, "validated on input")
    # independent method for determinate layouts: reactions from statics alone
    m_loads = lambda xo: (sum(P * (x - xo) for x, P in points)  # noqa: E731
                          + sum(f * (L - xo) - about_end for f, about_end in (_dist_left(d, L) for d in dists))
                          - sum(c for _, c in moments))
    fe = {round(x, 12): f for x, f in R_forces}
    kinds = sorted(sup)
    if len(kinds) == 2 and all(k != "fixed" for _, k in kinds) and kinds[1][0] - kinds[0][0] > 1e-9 * L:
        (x1, _), (x2, _) = kinds
        r2 = m_loads(x1) / (x2 - x1)
        r1 = total_down - r2
        r.cross("reaction at first support", fe.get(round(nodes[node_of(x1)], 12), 0.0), r1, "statics", 1e-6, fscale)
        r.cross("reaction at second support", fe.get(round(nodes[node_of(x2)], 12), 0.0), r2, "statics", 1e-6, fscale)
    elif len(kinds) == 1 and kinds[0][1] == "fixed":
        xf = kinds[0][0]
        r.cross("fixed-support force", fe.get(round(nodes[node_of(xf)], 12), 0.0), total_down, "statics", 1e-6, fscale)
        r.cross("fixed-support moment", R_moms[0][1] if R_moms else 0.0, m_loads(xf), "statics", 1e-6, scale)
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def _coord(c, where: str) -> float:
    """A plain number (its unit is length_unit / force_unit); MAAT: anything else is an input error."""
    if isinstance(c, bool) or not isinstance(c, (int, float, str)):
        raise PtahError(f"{where}: expected a number, got {type(c).__name__}")
    try:
        return float(c)
    except ValueError:
        raise PtahError(f"{where}: {c!r} is not a number") from None


def truss2d(raw, budget: str = "normal") -> CalcResult:
    i = Inputs(raw)
    max_nodes = {"low": 40, "normal": 120, "high": 200}.get(budget, 120)
    raw_nodes = i.get("nodes")
    if not isinstance(raw_nodes, dict) or not raw_nodes:
        raise PtahError("nodes must be an object {id: [x, y]} (coordinates in m unless 'unit' is given)")
    if len(raw_nodes) > max_nodes:
        raise PtahError(f"{len(raw_nodes)} nodes exceed this budget ({max_nodes})")
    unit_len = str(i.get("length_unit", "m"))
    ids = list(raw_nodes)
    xy = {}
    for k in ids:
        p = raw_nodes[k]
        if not (isinstance(p, list) and len(p) == 2):
            raise PtahError(f"node {k}: coordinates must be [x, y]")
        xy[k] = tuple(Quantity(_coord(c, f"node {k}"), unit_len).si for c in p)
    E0 = i.q("E", "Pa", positive=True, required=False)
    A0 = i.q("A", "m^2", positive=True, required=False)
    members = []
    for k, m in enumerate(i.items("members")):
        mi = sub(m, f"members[{k}]")
        a, b = str(mi.get("i")), str(mi.get("j"))
        if a not in xy or b not in xy or a == b:
            raise PtahError(f"members[{k}]: unknown or repeated node")
        E = mi.q("E", "Pa", positive=True, default=E0) if (mi.has("E") or E0 is not None) else None
        A = mi.q("A", "m^2", positive=True, default=A0) if (mi.has("A") or A0 is not None) else None
        if E is None or A is None:
            raise PtahError(f"members[{k}]: E and A are required (per member or as defaults)")
        dx, dy = xy[b][0] - xy[a][0], xy[b][1] - xy[a][1]
        le = math.hypot(dx, dy)
        if le <= 0:
            raise PtahError(f"members[{k}] has zero length")
        members.append((a, b, E.si * A.si, le, dx / le, dy / le, str(mi.get("name", f"{a}-{b}"))))
    index = {k: n for n, k in enumerate(ids)}
    nd = 2 * len(ids)
    K = [[0.0] * nd for _ in range(nd)]
    for a, b, ea, le, c, s, _ in members:
        kk = ea / le
        blk = [[c * c, c * s], [c * s, s * s]]
        for (p, sp) in ((index[a], 1), (index[b], -1)):
            for (q, sq) in ((index[a], 1), (index[b], -1)):
                for u in range(2):
                    for v in range(2):
                        K[2 * p + u][2 * q + v] += sp * sq * kk * blk[u][v]
    F = [0.0] * nd
    loads = i.get("loads") or {}
    if not isinstance(loads, dict):
        raise PtahError("loads must be an object {node: [Fx, Fy]} in N unless 'force_unit' is given")
    fu = str(i.get("force_unit", "N"))
    for k, f in loads.items():
        if str(k) not in index or not (isinstance(f, list) and len(f) == 2):
            raise PtahError(f"load at {k}: unknown node or not [Fx, Fy]")
        F[2 * index[str(k)]] += Quantity(_coord(f[0], f"load at {k}"), fu).si
        F[2 * index[str(k)] + 1] += Quantity(_coord(f[1], f"load at {k}"), fu).si
    supports = i.get("supports") or {}
    fixed = set()
    for k, kind in (supports.items() if isinstance(supports, dict) else []):
        if str(k) not in index:
            raise PtahError(f"support at unknown node {k}")
        j = index[str(k)]
        if kind in ("pin", "fixed"):
            fixed |= {2 * j, 2 * j + 1}
        elif kind == "roller_x":  # rolls along x: restrains y
            fixed.add(2 * j + 1)
        elif kind == "roller_y":
            fixed.add(2 * j)
        else:
            raise PtahError(f"support {k}: type must be pin, roller_x (restrains y) or roller_y (restrains x)")
    free = [d for d in range(nd) if d not in fixed]
    d_free = solve_dense([[K[a][b] for b in free] for a in free], [F[a] for a in free])
    disp = [0.0] * nd
    for a, v in zip(free, d_free):
        disp[a] = v
    forces = []
    for a, b, ea, le, c, s, name in members:
        ia, ib = index[a], index[b]
        elong = (disp[2 * ib] - disp[2 * ia]) * c + (disp[2 * ib + 1] - disp[2 * ia + 1]) * s
        forces.append((name, ea / le * elong))
    reac = {}
    for dof in sorted(fixed):
        reac.setdefault(ids[dof // 2], [0.0, 0.0])[dof % 2] = sum(K[dof][b] * disp[b] for b in range(nd)) - F[dof]
    sfx = sum(v[0] for v in reac.values()) + sum(F[0::2])
    sfy = sum(v[1] for v in reac.values()) + sum(F[1::2])
    fscale = max([abs(x) for x in F] + [1.0])
    m = len(members)
    r_count = len(fixed)
    det = "statically determinate" if m + r_count == nd else (
        "statically indeterminate" if m + r_count > nd else "mechanism by count")
    r = CalcResult("truss2d", {
        "member_forces": [{"member": nm, "force": fmt(Quantity(f, "N"), "kN"),
                           "state": "tension" if f > 1e-9 * fscale else "compression" if f < -1e-9 * fscale else "zero"}
                          for nm, f in forces],
        "reactions": {k: {"Rx": fmt(Quantity(v[0], "N"), "kN"), "Ry": fmt(Quantity(v[1], "N"), "kN")}
                      for k, v in reac.items()},
        "max_displacement": fmt(Quantity(max(math.hypot(disp[2 * j], disp[2 * j + 1]) for j in range(len(ids))), "m"), "mm"),
        "classification": det},
        "2D truss direct stiffness: k = EA/L [c^2 cs; cs s^2] blocks; N = EA/L * (u_j - u_i).e",
        ["Przemieniecki, J.S. (1968) Theory of Matrix Structural Analysis", "Hibbeler, R.C. Structural Analysis"],
        record_inputs(raw, ("nodes", "members", "supports", "loads", "E", "A", "length_unit", "force_unit")),
        assumptions=["pin-jointed members, loads at joints only, linear elastic, small displacements",
                     "member buckling not checked (compression members need a separate stability check)"],
        uncertainty="Exact for the idealised pin-jointed model.")
    r.check("phys:sum Fx = 0", abs(sfx) <= 1e-7 * fscale, f"residual {sfx:.3g} N")
    r.check("phys:sum Fy = 0", abs(sfy) <= 1e-7 * fscale, f"residual {sfy:.3g} N")
    r.check("geom:no zero-length members", True, "validated on input")
    r.warnings += [f"unused input '{k}'" for k in i.unused() if k not in ("length_unit", "force_unit")]
    return r


def equilibrium(raw) -> CalcResult:
    """Checks a planar free body: forces (with points of application) and couples sum to zero.

    mode "resultant" only sums the system (resultant force and moment about the origin): a non-zero sum is then
    the answer, not a physical inconsistency, so the equilibrium checks are reported as notes and not asserted.
    """
    i = Inputs(raw)
    mode = i.choice("mode", ("check", "resultant"), default="check")
    fs = i.items("forces")
    couples = i.items("couples", required=False)
    tol = i.n("tolerance", default=1e-6, lo=0, hi=0.5)
    sfx = sfy = mo = 0.0
    scale_f = scale_m = 0.0
    for k, f in enumerate(fs):
        fi = sub(f, f"forces[{k}]")
        fx, fy = fi.q("Fx", "N", default=0).si, fi.q("Fy", "N", default=0).si
        x, y = fi.q("x", "m", default=0).si, fi.q("y", "m", default=0).si
        sfx, sfy, mo = sfx + fx, sfy + fy, mo + x * fy - y * fx
        scale_f = max(scale_f, abs(fx), abs(fy))
        scale_m = max(scale_m, abs(x * fy), abs(y * fx))
    for k, c in enumerate(couples):
        m = sub(c, f"couples[{k}]").q("M", "N*m").si
        mo += m
        scale_m = max(scale_m, abs(m))
    r = CalcResult("equilibrium", {"sum_Fx": fmt(Quantity(sfx, "N"), "kN"), "sum_Fy": fmt(Quantity(sfy, "N"), "kN"),
                                   "sum_M_origin": fmt(Quantity(mo, "N*m"), "kN*m")},
                   "sum Fx = 0, sum Fy = 0, sum M_O = sum(x*Fy - y*Fx) + sum(C) = 0 (counterclockwise +)",
                   ["Newton's laws; Hibbeler, R.C. Engineering Mechanics: Statics"],
                   record_inputs(raw, ("mode", "forces", "couples", "tolerance")),
                   uncertainty=f"Relative tolerance {tol:g} of the largest force or moment term.")
    if mode == "resultant":
        r.formula = "R_x = sum Fx, R_y = sum Fy, M_O = sum(x*Fy - y*Fx) + sum(C) (counterclockwise +)"
        balanced = (abs(sfx) <= tol * max(scale_f, 1e-12) and abs(sfy) <= tol * max(scale_f, 1e-12)
                    and abs(mo) <= tol * max(scale_m, 1e-12))
        r.assumptions.append("resultant of the given system; equilibrium is not assumed"
                             + (" (the system happens to be balanced)" if balanced else ""))
    else:
        r.check("phys:sum Fx = 0", abs(sfx) <= tol * max(scale_f, 1e-12), f"{sfx:.6g} N")
        r.check("phys:sum Fy = 0", abs(sfy) <= tol * max(scale_f, 1e-12), f"{sfy:.6g} N")
        r.check("phys:sum M = 0", abs(mo) <= tol * max(scale_m, 1e-12), f"{mo:.6g} N*m")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def _rects(i: Inputs):
    """Section as a list of rectangles (b, h, yc) with y measured from the bottom, or a circle."""
    shape = i.choice("shape", ("rectangle", "i_section", "t_section", "circle", "hollow_circle", "rectangles"))
    if shape == "rectangle":
        b, h = i.q("b", "m", positive=True).si, i.q("h", "m", positive=True).si
        return shape, [(b, h, h / 2)], h, None
    if shape in ("i_section", "t_section"):
        bf, tf = i.q("bf", "m", positive=True).si, i.q("tf", "m", positive=True).si
        d, tw = i.q("d", "m", positive=True).si, i.q("tw", "m", positive=True).si
        nfl = 2 if shape == "i_section" else 1
        hw = d - nfl * tf
        if hw <= 0 or tw > bf:
            raise PtahError("inconsistent section: web height must be positive and tw <= bf")
        rects = [(bf, tf, d - tf / 2), (tw, hw, (nfl - 1) * tf + hw / 2)]
        if nfl == 2:
            rects.append((bf, tf, tf / 2))
        return shape, rects, d, None
    if shape in ("circle", "hollow_circle"):
        D = i.q("D", "m", positive=True).si
        di = i.q("Di", "m", nonneg=True).si if shape == "hollow_circle" else 0.0
        if di >= D:
            raise PtahError("Di must be smaller than D")
        return shape, None, D, (D, di)
    rects = []
    for k, rc in enumerate(i.items("rects")):
        ri = sub(rc, f"rects[{k}]")
        rects.append((ri.q("b", "m", positive=True).si, ri.q("h", "m", positive=True).si, ri.q("yc", "m").si))
    top = max(yc + h / 2 for _, h, yc in rects)
    bot = min(yc - h / 2 for _, h, yc in rects)
    rects = [(b, h, yc - bot) for b, h, yc in rects]
    return shape, rects, top - bot, None


def _props(shape, rects, depth, circ):
    if circ:
        D, di = circ
        A = math.pi * (D * D - di * di) / 4
        I = math.pi * (D ** 4 - di ** 4) / 64
        c = D / 2
        Z = (D ** 3 - di ** 3) / 6
        tau_factor = 4 / 3 * (D * D + D * di + di * di) / (D * D + di * di)  # 4/3 solid ... 2 thin tube, V Q/(I b)
        return {"A": A, "I": I, "yc": c, "S_top": I / c, "S_bot": I / c, "Z": Z, "depth": depth,
                "tau_factor": tau_factor, "q_over_b": None}
    A = sum(b * h for b, h, _ in rects)
    yc = sum(b * h * y for b, h, y in rects) / A
    I = sum(b * h ** 3 / 12 + b * h * (y - yc) ** 2 for b, h, y in rects)
    # largest Q/b (for tau = V Q/(I b)). V9: at a change of width the stress jumps, and it may be larger there than at
    # the neutral axis (a T section with its axis in the flange), so both sides of every edge count
    edges = sorted({e for _, h, y in rects for e in (y - h / 2, y + h / 2)} | {yc})
    q_over_b = 0.0
    for lo_, hi_ in zip(edges, edges[1:]):
        width = sum(b for b, h, y in rects if y - h / 2 <= (lo_ + hi_) / 2 <= y + h / 2)
        if width <= 0:
            continue  # a gap between parts carries no shear in this model
        for cut in (lo_, hi_):
            first = sum(b * (top - max(y - h / 2, cut)) * ((top + max(y - h / 2, cut)) / 2 - yc)
                        for b, h, y in rects if (top := y + h / 2) > cut)
            q_over_b = max(q_over_b, abs(first) / width)
    # plastic modulus: find the equal-area axis by bisection
    lo_y, hi_y = 0.0, depth
    for _ in range(80):
        mid = (lo_y + hi_y) / 2
        above = sum(b * max(0.0, min(y + h / 2, depth) - max(y - h / 2, mid)) for b, h, y in rects)
        lo_y, hi_y = (mid, hi_y) if above > A / 2 else (lo_y, mid)
    ypna = (lo_y + hi_y) / 2
    Z = 0.0
    for b, h, y in rects:
        lo, hi = y - h / 2, y + h / 2
        if hi > ypna:
            p = max(lo, ypna)
            Z += b * (hi - p) * ((hi + p) / 2 - ypna)
        if lo < ypna:
            p = min(hi, ypna)
            Z += b * (p - lo) * (ypna - (p + lo) / 2)
    return {"A": A, "I": I, "yc": yc, "S_top": I / (depth - yc), "S_bot": I / yc, "Z": Z, "depth": depth,
            "tau_factor": None, "q_over_b": q_over_b}


def props_by_integration(rects, depth, circ, panels: int = 160):
    """Independent method (MAAT): A, yc and I by integrating the width profile b(y) over the depth.

    Rectangles: b(y) is piecewise constant between edges, so 2-point Gauss per interval is exact.
    Circles: substitution y = R sin t and composite Simpson in t; 160 panels give a relative error of about
    2e-8 (measured against the closed forms), 5x inside the 1e-7 cross-check tolerance.
    """
    if circ:
        D, di = circ

        def disk(R):
            n = panels
            h = math.pi / n
            m0 = m2 = z = 0.0
            for k in range(n + 1):
                t = -math.pi / 2 + k * h
                w = 1 if k in (0, n) else (4 if k % 2 else 2)
                c = math.cos(t)
                m0 += w * 2 * R * R * c * c
                m2 += w * 2 * R ** 4 * math.sin(t) ** 2 * c * c
                z += w * 2 * R ** 3 * abs(math.sin(t)) * c * c
            return m0 * h / 3, m2 * h / 3, z * h / 3
        a1, i1, z1 = disk(D / 2)
        a2, i2, z2 = disk(di / 2) if di else (0.0, 0.0, 0.0)
        return {"A": a1 - a2, "yc": D / 2, "I": i1 - i2, "Z": z1 - z2}
    edges = sorted({e for b, h, y in rects for e in (y - h / 2, y + h / 2)})
    g = 1 / math.sqrt(3)
    m0 = m1 = m2 = 0.0
    for lo, hi in zip(edges, edges[1:]):
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        width = sum(b for b, h, y in rects if y - h / 2 <= mid <= y + h / 2)
        for s in (-g, g):
            yy = mid + s * half
            m0 += width * half
            m1 += width * half * yy
            m2 += width * half * yy * yy
    yc = m1 / m0
    # plastic modulus: equal-area axis from the cumulative area, then the first moment of |y - yp| (linear per piece)
    target, acc, yp = m0 / 2, 0.0, edges[0]
    pieces = []
    for lo, hi in zip(edges, edges[1:]):
        width = sum(b for b, h, y in rects if y - h / 2 <= (lo + hi) / 2 <= y + h / 2)
        pieces.append((lo, hi, width))
        if acc < target <= acc + width * (hi - lo) and width > 0:
            yp = lo + (target - acc) / width
        acc += width * (hi - lo)
    z = 0.0
    for lo, hi, width in pieces:
        for a, b in ((lo, min(hi, yp)), (max(lo, yp), hi)):
            if b > a:
                z += width * (b - a) * abs((a + b) / 2 - yp)
    return {"A": m0, "yc": yc, "I": m2 - m0 * yc * yc, "Z": z}


def _cross_section(r, p, rects, depth, circ):
    alt = props_by_integration(rects, depth, circ)
    for key, label in (("A", "area"), ("yc", "centroid"), ("I", "second moment of area"), ("Z", "plastic modulus")):
        r.cross(label, p[key], alt[key], "integration of the width profile b(y)", 1e-7, 1e-18)


def section_properties(raw) -> CalcResult:
    i = Inputs(raw)
    shape, rects, depth, circ = _rects(i)
    p = _props(shape, rects, depth, circ)
    r = CalcResult("section_properties", {
        "A": fmt(Quantity(p["A"], "m^2"), "mm^2"), "I": fmt(Quantity(p["I"], "m^4"), "mm^4"),
        "y_centroid_from_bottom": fmt(Quantity(p["yc"], "m"), "mm"),
        "S_top": fmt(Quantity(p["S_top"], "m^3"), "mm^3"), "S_bottom": fmt(Quantity(p["S_bot"], "m^3"), "mm^3"),
        "Z_plastic": fmt(Quantity(p["Z"], "m^3"), "mm^3"),
        "r_gyration": fmt(Quantity(math.sqrt(p["I"] / p["A"]), "m"), "mm")},
        "A = sum(b h); yc = sum(A y)/A; I = sum(b h^3/12 + A (y-yc)^2); S = I/c; Z about the equal-area axis",
        ["Gere, J.M. & Goodno, B.J. Mechanics of Materials (parallel-axis theorem)"],
        record_inputs(raw, ("shape", "b", "h", "bf", "tf", "d", "tw", "D", "Di", "rects")),
        assumptions=["bending about the horizontal axis; fillets and root radii ignored"],
        uncertainty="Exact for the idealised geometry.")
    _cross_section(r, p, rects, depth, circ)
    r.check("phys:I > 0 and A > 0", p["I"] > 0 and p["A"] > 0)
    r.check("geom:centroid inside depth", 0 < p["yc"] < depth)
    r.check("phys:Z >= S_min (shape factor >= 1)", p["Z"] >= min(p["S_top"], p["S_bot"]) * (1 - 1e-9))
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


def member_stress(raw) -> CalcResult:
    """Elastic stresses: sigma = N/A +/- M/S; tau = largest V Q/(I b) over the depth."""
    i = Inputs(raw)
    sec = i.get("section")
    if not isinstance(sec, dict):
        raise PtahError("section must be an object (same keys as section_properties)")
    si_ = sub(sec, "section")
    p = _props(*_rects(si_))
    N = i.q("N", "N", default=0).si
    M = i.q("M", "N*m", default=0).si
    V = i.q("V", "N", default=0).si
    s_ax = N / p["A"]
    s_top = s_ax - M / p["S_top"]  # sagging M compresses the top
    s_bot = s_ax + M / p["S_bot"]
    sig = max(abs(s_top), abs(s_bot))
    tau = abs(V) * p["q_over_b"] / p["I"] if p["q_over_b"] is not None else p["tau_factor"] * abs(V) / p["A"]
    r = CalcResult("member_stress", {
        "sigma_axial": fmt(Quantity(s_ax, "Pa"), "MPa"), "sigma_top": fmt(Quantity(s_top, "Pa"), "MPa"),
        "sigma_bottom": fmt(Quantity(s_bot, "Pa"), "MPa"), "sigma_max_abs": fmt(Quantity(sig, "Pa"), "MPa"),
        "tau_max": fmt(Quantity(tau, "Pa"), "MPa"),
        "von_mises_max_combined_bound": fmt(Quantity(math.sqrt(sig ** 2 + 3 * tau ** 2), "Pa"), "MPa")},
        "sigma = N/A + M y/I (sagging +, tension +); tau = largest V Q/(I b) over the depth (solid "
        "circle 4V/3A); sqrt(sigma^2 + 3 tau^2) as a conservative bound",
        ["Gere, J.M. & Goodno, B.J. Mechanics of Materials (flexure and shear formulas)",
         "von Mises, R. (1913) yield criterion"],
        record_inputs(raw, ("section", "N", "M", "V", "allowable_sigma", "allowable_tau")),
        assumptions=["linear-elastic, plane sections; no local buckling, lateral-torsional buckling or stress "
                     "concentrations", "the combined bound adds the extreme normal and shear stresses although they "
                     "occur at different fibres (conservative)"],
        uncertainty="Exact under elementary beam theory; resistance checks need code-specific factors.")
    r.normative = True
    for key, val, label in (("allowable_sigma", sig, "sigma"), ("allowable_tau", tau, "tau")):
        if i.has(key):
            lim = i.q(key, "Pa", positive=True).si
            r.outputs[f"utilisation_{label}"] = fmt(val / lim, "1")
            r.check(f"limit:{label} <= allowable", val <= lim, f"{val / 1e6:.4g} MPa vs {lim / 1e6:.4g} MPa (user limit)")
        else:
            r.check(f"limit:{label} <= allowable", None, "no allowable stress supplied; PTAH assumes none")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r
