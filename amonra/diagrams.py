"""Drawing data derived from PTAH results: beam V(x) and M(x), truss geometry with member forces.

V and M are rebuilt here from PTAH's reactions by statics and compared with PTAH's own extremes. If they disagree by
more than 0.5 %, no diagram is returned: a drawing never contradicts the calculation.
"""
from __future__ import annotations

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
    return {"kind": "beam", "L": L, "x": [round(x, 6) for x in xs], "V": [round(v / 1e3, 6) for v in V],
            "M": [round(m / 1e3, 6) for m in M], "units": {"x": "m", "V": "kN", "M": "kN*m"},
            "supports": [{"x": _si(s.get("x"), "m"), "type": str(s.get("type", "")).lower()} for s in inputs["supports"]],
            "loads": [{"type": "point", "x": p, "value": -f / 1e3} for p, f in points[supported:]]
            + [{"type": "moment", "x": p, "value": c / 1e3} for p, c in moments[len(outputs["reactions"]) - supported:]]
            + [{"type": "spread", "a": a, "b": b, "w1": w1 / 1e3, "w2": w2 / 1e3} for a, b, w1, w2 in spreads]}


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
        return beam(inputs, outputs) if calc == "beam" else truss(inputs, outputs) if calc == "truss2d" else None
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return None