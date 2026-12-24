"""Drawing data derived from PTAH results: beam V(x), M(x) and deflected shape, stresses over a section, truss forces.

V and M are rebuilt here from PTAH's reactions by statics and compared with PTAH's own extremes. If they disagree by
more than 0.5 %, no diagram is returned: a drawing never contradicts the calculation.
"""
from __future__ import annotations

from ptah.atlas import _rects, _props
from ptah.base import Inputs
from ptah.units import as_q

POINTS = 180


def _si(raw, unit, default=0.0):
    return default if raw is None else as_q(raw, unit, "value").si


def beam(inputs: dict, outputs: dict) -> dict | None:
    L = _si(inputs["L"], "m")
    points, moments, spreads = [], [], []  # (x, up force), (x, ccw moment), (a, b, w1, w2 down)
    for r in outputs["reactions"]:
        x = r["x"]["si"]
        if "force" in r:
            points.append((x, r["force"]["si"]))
        else:
            moments.append((x, r["moment"]["si"]))
    supported = len(points)
    for ld in inputs.get("loads") or []:
        kind = str(ld.get("type", "")).lower()
        if kind == "point":
            points.append((_si(ld["x"], "m"), -_si(ld["P"], "N")))
        elif kind == "moment":
            moments.append((_si(ld["x"], "m"), _si(ld["M"], "N*m")))
        else:
            a, b = _si(ld.get("a"), "m"), _si(ld.get("b"), "m", L)
            w1 = _si(ld.get("w", ld.get("w1")), "N/m")
            spreads.append((a, b, w1, _si(ld.get("w2"), "N/m", w1)))
    xs = {L * k / POINTS for k in range(POINTS + 1)}
    for x in [p[0] for p in points + moments] + [s[k] for s in spreads for k in (0, 1)]:
        xs |= {max(0.0, x - 1e-9 * L), min(L * (1 - 1e-9), x + 1e-9 * L)}  # both sides of each jump
    for k in ("x_M_max", "x_M_min"):
        if k in outputs:
            xs.add(outputs[k]["si"])
    V, M, xs = [], [], sorted(x for x in xs if x < L)  # at x = L the end reaction would already close V and M to 0
    for x in xs:
        v = sum(f for p, f in points if p <= x)
        m = sum(f * (x - p) for p, f in points if p <= x) - sum(c for p, c in moments if p <= x)
        for a, b, w1, w2 in spreads:
            if x > a and b > a:
                s = min(x, b) - a
                slope = (w2 - w1) / (b - a)
                load, first = w1 * s + slope * s * s / 2, w1 * s * s / 2 + slope * s ** 3 / 3
                v -= load
                m -= load * (x - a) - first
        V.append(v)
        M.append(m)
    scale = max(abs(outputs["M_max"]["si"]), abs(outputs["M_min"]["si"]), 1e-9)
    if abs(max(M) - max(0.0, outputs["M_max"]["si"])) > 0.005 * scale or \
            abs(min(M) - min(0.0, outputs["M_min"]["si"])) > 0.005 * scale:
        return None
    sag = deflected(inputs, outputs, xs, M)
    return {"kind": "beam", "L": L, "x": [round(x, 6) for x in xs], "V": [round(v / 1e3, 6) for v in V],
            "M": [round(m / 1e3, 6) for m in M], "units": {"x": "m", "V": "kN", "M": "kN*m", "D": "mm"},
            **({"D": [round(d * 1e3, 6) for d in sag]} if sag else {}),
            "supports": [{"x": _si(s.get("x"), "m"), "type": str(s.get("type", "")).lower()} for s in inputs["supports"]],
            "loads": [{"type": "point", "x": p, "value": -f / 1e3} for p, f in points[supported:]]
            + [{"type": "moment", "x": p, "value": c / 1e3} for p, c in moments[len(outputs["reactions"]) - supported:]]
            + [{"type": "spread", "a": a, "b": b, "w1": w1 / 1e3, "w2": w2 / 1e3} for a, b, w1, w2 in spreads]}


def deflected(inputs: dict, outputs: dict, xs: list, M: list) -> list | None:
    """The deflected shape (m, downward +) by integrating M/EI twice, a route that shares nothing with the finite elements.
    None without EI, or if its extreme differs from the engine's by more than 0.5 %."""
    if inputs.get("EI") is None or "deflection_max" not in outputs:
        return None
    EI = _si(inputs["EI"], "N*m^2")
    turn, up = [0.0], [0.0]
    for k in range(1, len(xs)):
        h = xs[k] - xs[k - 1]
        turn.append(turn[-1] + (M[k - 1] + M[k]) / 2 * h / EI)
        up.append(up[-1] + turn[k - 1] * h + (2 * M[k - 1] + M[k]) * h * h / 6 / EI)
    at = lambda x: min(range(len(xs)), key=lambda k: abs(xs[k] - x))
    held = sorted((_si(s.get("x"), "m"), str(s.get("type", "")).lower()) for s in inputs["supports"])
    first = at(held[0][0])
    clamp = next((x for x, kind in held if kind == "fixed"), None)
    if clamp is not None:
        slope = -turn[at(clamp)]
        base = -up[at(clamp)] - slope * xs[at(clamp)]
    else:
        last = at(held[-1][0])
        slope = -(up[last] - up[first]) / (xs[last] - xs[first])
        base = -up[first] - slope * xs[first]
    down = [-(u + slope * x + base) for u, x in zip(up, xs)]
    peak, engine = max(down, key=abs), outputs["deflection_max"]["si"]
    return down if abs(abs(peak) - abs(engine)) <= 0.005 * max(abs(engine), 1e-12) else None


def section(inputs: dict, outputs: dict) -> dict | None:
    """The section to scale with its normal and shear stress over the depth. The ends must be the engine's own figures."""
    shape, rects, depth, circ = _rects(Inputs(inputs["section"]))
    p = _props(shape, rects, depth, circ)
    N, M, V = _si(inputs.get("N"), "N"), _si(inputs.get("M"), "N*m"), abs(_si(inputs.get("V"), "N"))
    width = (lambda y: 2 * (max(0.0, (circ[0] / 2) ** 2 - (y - depth / 2) ** 2) ** 0.5 - max(0.0, (circ[1] / 2) ** 2 - (y - depth / 2) ** 2) ** 0.5)) if circ \
        else lambda y: sum(b for b, h, yc in rects if yc - h / 2 <= y <= yc + h / 2)
    cuts = {depth * k / 60 for k in range(61)} | {p["yc"]}
    for b, h, y in rects or []:
        for e in (y - h / 2, y + h / 2):
            cuts |= {c for c in (e - 1e-7 * depth, e + 1e-7 * depth) if 0 <= c <= depth}
    ys = sorted(cuts)
    if circ:
        area = lambda R, y: (2 / 3) * max(0.0, R * R - y * y) ** 1.5  # first moment of the segment above y
        first = [area(circ[0] / 2, y - depth / 2) - area(circ[1] / 2, y - depth / 2) for y in ys]
    else:
        first = [sum(b * (yc + h / 2 - max(yc - h / 2, y)) * ((yc + h / 2 + max(yc - h / 2, y)) / 2 - p["yc"]) for b, h, yc in rects if yc + h / 2 > y) for y in ys]
    sigma = [N / p["A"] - M * (y - p["yc"]) / p["I"] for y in ys]  # a sagging moment compresses the top
    tau = [V * abs(q) / (p["I"] * width(y)) if width(y) > 1e-9 * depth else 0.0 for q, y in zip(first, ys)]
    scale = max(abs(outputs["sigma_top"]["si"]), abs(outputs["sigma_bottom"]["si"]), 1.0)
    if abs(sigma[-1] - outputs["sigma_top"]["si"]) > 0.005 * scale or abs(sigma[0] - outputs["sigma_bottom"]["si"]) > 0.005 * scale \
            or abs(max(tau) - outputs["tau_max"]["si"]) > 0.01 * max(outputs["tau_max"]["si"], 1.0):
        return None
    return {"kind": "section", "depth": depth, "axis": p["yc"], "rects": [[b, h, yc] for b, h, yc in rects or []], "circle": list(circ) if circ else None,
            "y": [round(y, 9) for y in ys], "sigma": [round(s / 1e6, 6) for s in sigma], "tau": [round(t / 1e6, 6) for t in tau], "units": {"y": "m", "stress": "MPa"}}


def truss(inputs: dict, outputs: dict) -> dict | None:
    force = {m["member"]: m["force"]["si"] / 1e3 for m in outputs["member_forces"]}
    members = []
    for m in inputs["members"]:
        name = str(m.get("name", f"{m['i']}-{m['j']}"))
        if name not in force:
            return None
        members.append({"name": name, "i": str(m["i"]), "j": str(m["j"]), "force": force[name]})
    return {"kind": "truss", "nodes": {str(k): [float(v[0]), float(v[1])] for k, v in inputs["nodes"].items()},
            "members": members, "supports": {str(k): v for k, v in (inputs.get("supports") or {}).items()},
            "units": {"force": "kN", "length": inputs.get("length_unit", "m")}}


def build(calc: str, inputs: dict, outputs: dict) -> dict | None:
    """The drawing of a result, or None. A drawing problem never fails a calculation."""
    try:
        draw = {"beam": beam, "truss2d": truss, "member_stress": section}.get(calc)
        return draw(inputs, outputs) if draw else None
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, ZeroDivisionError):
        return None