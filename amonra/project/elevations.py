"""Façades and sections taken from the plan: the same walls, openings, slabs and footings, seen from the side. Lengths in metres, z = 0 at the ground floor.

A drawing is a list of shapes (kind, x0, z0, x1, z1). Nothing is added that the project does not calculate: no parapet, no roof tank, no finishes."""
from __future__ import annotations

SIDES = (("frente", "Fachada principal"), ("fondo", "Fachada posterior"), ("izquierda", "Fachada lateral izquierda"), ("derecha", "Fachada lateral derecha"))
NOTE = "Salen de la planta y de la estructura del proyecto. No dibujan la escalera, pretiles, tinaco, volados ni acabados."


def _levels(spec: dict, plan: dict, slab: float) -> list:
    """[(level, floor, ceiling)]. Each storey is its clear height plus the slab over it."""
    step = spec["height"] + slab
    return [(n, (n - 1) * step, (n - 1) * step + spec["height"]) for n in range(1, plan["levels"] + 1)]


def _faces(plan: dict, side: str):
    """(the walls of a side, its length, position of a point of the plan seen from outside)."""
    w, d = plan["width"], plan["depth"]
    flat = side in ("frente", "fondo")
    at = {"frente": 0.0, "fondo": d, "izquierda": 0.0, "derecha": w}[side]
    walls = [m for m in plan["walls"] if m["exterior"] and (m["y1"] == m["y2"] == at if flat else m["x1"] == m["x2"] == at)]
    size = w if flat else d
    turn = side in ("fondo", "izquierda")  # seen from behind, and from the left, the plan runs from right to left
    return walls, size, (lambda v: size - v) if turn else (lambda v: v)


def facade(spec: dict, plan: dict, slab: float, side: str) -> dict:
    walls, size, see = _faces(plan, side)
    half, shapes, levels = plan["thickness"] / 2, [], _levels(spec, plan, slab)
    for _, floor, top in levels:
        shapes += [("muro", -half, floor, size + half, top), ("losa", -half, top, size + half, top + slab)]
    ids = {m["id"]: m for m in walls}
    for o in plan["openings"]:
        m = ids.get(o["wall"])
        if m is None:
            continue
        start = m["x1"] if m["y1"] == m["y2"] else m["y1"]
        a, b = sorted((see(start + o["at"] - o["w"] / 2), see(start + o["at"] + o["w"] / 2)))
        floor = levels[o["level"] - 1][1]
        shapes.append(("ventana" if o["kind"] == "ventana" else "puerta", a, floor + o["sill"], b, floor + o["sill"] + o["h"]))
    return {"id": side, "title": dict(SIDES)[side], "width": size + 2 * half, "height": levels[-1][2] + slab, "shapes": [[k, *(round(v, 4) for v in p)] for k, *p in shapes],
            "openings": sum(s[0] in ("ventana", "puerta") for s in shapes)}


def _where(plan: dict, along: str) -> float:
    """The cut crosses as many walls as it can and never runs inside one."""
    size, own, other = (plan["width"], "x", "y") if along == "y" else (plan["depth"], "y", "x")
    inside = {m[own + "1"] for m in plan["walls"] if m[own + "1"] == m[own + "2"]}
    options = [size * k / 40 for k in range(4, 37) if all(abs(size * k / 40 - v) > plan["thickness"] for v in inside)]
    crossed = lambda c: sum(m[other + "1"] == m[other + "2"] and m[own + "1"] < c < m[own + "2"] for m in plan["walls"])
    return max(options, key=lambda c: (crossed(c), -abs(c - size / 2)))


def section(spec: dict, plan: dict, base: dict, slab: float, along: str) -> dict:
    """A vertical cut along the depth ('y') or along the width ('x')."""
    c, half, levels, shapes = _where(plan, along), plan["thickness"] / 2, _levels(spec, plan, slab), []
    own, other, size = ("x", "y", plan["depth"]) if along == "y" else ("y", "x", plan["width"])
    for n, floor, top in levels:
        shapes.append(("losa", -half, top, size + half, top + slab))
        for m in plan["walls"]:
            if m["level"] != n or m[other + "1"] != m[other + "2"] or not m[own + "1"] <= c <= m[own + "2"]:
                continue
            at, z = m[other + "1"], [(floor, top)]
            for o in plan["openings"]:
                if o["wall"] == m["id"] and abs(m[own + "1"] + o["at"] - c) < o["w"] / 2:  # the cut goes through the opening
                    low, high = floor + o["sill"], floor + o["sill"] + o["h"]
                    z = [(floor, low), (high, top)]
                    shapes.append(("ventana" if o["kind"] == "ventana" else "puerta", at - half, low, at + half, high))
            shapes += [("muro" if m["bearing"] else "divisorio", at - half, a, at + half, b) for a, b in z if b - a > 1e-6]
            if n == 1 and m["bearing"]:
                bottom = -base["depth"]
                sole = bottom + base["thickness"]
                beam = min(0.0, sole + base["beam"][1])
                shapes += [("zapata", at - base["width"] / 2, bottom, at + base["width"] / 2, sole), ("contratrabe", at - half, sole, at + half, beam)]
                shapes += [("enrase", at - half, beam, at + half, 0.0)] if beam < -1e-6 else []
    shapes.append(("firme", half, -0.10, size - half, 0.0))
    name = "Corte longitudinal A-A" if along == "y" else "Corte transversal B-B"
    return {"id": "A" if along == "y" else "B", "title": name, "at": round(c, 3), "width": size + 2 * half, "height": levels[-1][2] + slab, "depth": base["depth"], "shapes": [[k, *(round(v, 4) for v in p)] for k, *p in shapes]}


def build(spec: dict, plan: dict, design: dict) -> dict:
    slab, base = design["slab"]["thickness_cm"] / 100, design["foundation"]
    faces, cuts = [facade(spec, plan, slab, k) for k, _ in SIDES], [section(spec, plan, base, slab, a) for a in ("y", "x")]
    outside = {m["id"] for m in plan["walls"] if m["exterior"]}
    want, drawn = sorted(round(o["w"] * o["h"], 4) for o in plan["openings"] if o["wall"] in outside), sorted(round((s[3] - s[1]) * (s[4] - s[2]), 4) for f in faces for s in f["shapes"] if s[0] in ("ventana", "puerta"))
    same = len(want) == len(drawn) and all(abs(a - b) < 0.001 for a, b in zip(want, drawn))
    high = plan["levels"] * (spec["height"] + slab)
    fits = all(f["shapes"][0][1] - 1e-6 <= s[1] and s[3] <= f["shapes"][0][3] + 1e-6 and s[4] <= f["height"] + 1e-6 for f in faces for s in f["shapes"])
    checks = [{"title": "Cada vano exterior aparece una vez y con su medida", "state": "ok" if same else "falla", "detail": f"{len(drawn)} de {len(want)} vanos"},
              {"title": "Fachadas y cortes tienen la misma altura", "state": "ok" if all(abs(x["height"] - high) < 1e-6 for x in (*faces, *cuts)) else "falla", "detail": f"{high:.2f} m sobre el piso terminado"},
              {"title": "Los vanos caben en su muro", "state": "ok" if fits else "falla", "detail": f"{len(faces)} fachadas"}]
    return {"facades": faces, "sections": cuts, "height": round(high, 3), "checks": checks, "note": NOTE}
