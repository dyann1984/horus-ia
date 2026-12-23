"""The preliminary plan of a house, generated from its dimensions. Axes in metres: x along the street, y to the back.

A front band for the social area, then a corridor with rooms on one or both sides. Every wall, opening and area is derived
from the same rectangles, so the drawing, the quantities and the model cannot disagree.
"""
from __future__ import annotations

import math

CORRIDOR = 1.1
# Smallest useful area (m²) and side (m) of each room. Mexico City rule, used as a reference: the local rule prevails.
MINIMUM = {"principal": (7.0, 2.4), "recamara": (6.0, 2.2), "sala_comedor": (9.75, 2.5), "sala": (6.75, 2.5), "comedor": (4.8, 2.4), "cocina": (3.75, 1.55), "estudio": (6.0, 2.2)}
MINIMUM_SOURCE = "Norma Técnica Complementaria para el Proyecto Arquitectónico, Ciudad de México (dimensiones mínimas de vivienda, según Uno TV)"
WALL = {"block": 0.15, "tabique": 0.14, "block_aislado": 0.175}
PLASTER = 0.015


class LayoutError(ValueError):
    pass


def _room(kind, name, x, y, w, d, level):
    return {"kind": kind, "name": name, "x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "d": round(d, 4), "level": level}


def _stack(columns: list, col_w: float) -> list:
    """Shares the rooms among the columns: fixed ones keep their depth, the others share what is left by weight.
    columns: [(x, y0, depth, [(kind, name, fixed depth or None, weight)])]"""
    out = []
    for x, y0, depth, items in columns:
        fixed = sum(i[2] or 0 for i in items)
        weight = sum(i[3] for i in items if i[2] is None)
        free = depth - fixed
        if free < -1e-9 or (weight and free / weight * min(i[3] for i in items if i[2] is None) < 1.2):
            raise LayoutError("El programa no cabe en esa superficie. Aumenta los metros cuadrados, quita una recámara o un baño, o usa dos niveles.")
        y = y0
        for kind, name, fix, w in items:
            d = fix if fix is not None else free * w / weight
            if not weight and (kind, name) == (items[-1][0], items[-1][1]):
                d = y0 + depth - y
            out.append((kind, name, x, y, col_w, d))
            y += d
    return out


def build(spec: dict) -> dict:
    """The first share of the front band that meets the minimum sizes; otherwise the one that misses the fewest."""
    best, error = None, None
    for share in ((0.36, 0.32, 0.40, 0.28, 0.44) if spec["levels"] == 1 else (0.40, 0.36, 0.32, 0.28)):
        try:
            plan = _build(spec, share)
        except LayoutError as exc:
            error = error or exc
            continue
        missed = sum(state == "falla" and "dimensiones" in title for state, title, _ in review(plan, spec))
        if best is None or missed < best[0]:
            best = (missed, plan)
        if not missed:
            break
    if best is None:
        raise error
    return best[1]


def _build(spec: dict, share: float) -> dict:
    levels, foot = spec["levels"], spec["area"] / spec["levels"]
    lot = spec["lot_width"]
    natural = max(math.sqrt(foot / 1.4), 6.6 if foot >= 48 else 4.6)
    width = min(natural, lot) if lot else natural
    width = math.floor(width * 20 + 1e-6) / 20
    depth = foot / width
    double = width >= 6.4
    col_w = (width - CORRIDOR) / 2 if double else width - CORRIDOR
    if col_w < 2.6:
        raise LayoutError(f"Con {width:g} m de frente no caben un pasillo y una recámara. HORUS necesita al menos {2.6 + CORRIDOR:.1f} m de frente construido.")
    front = round(min(max(depth * share, 2.9), 5.2), 4)
    back = depth - front
    bath, wash, stair = max(1.5, 4.0 / col_w), max(1.5, 3.4 / col_w), 2.1
    x_left, x_right = 0.0, col_w + CORRIDOR
    x_hall = col_w if double else 0.0
    x_col = 0.0 if double else CORRIDOR
    rooms = []
    bedrooms = [("principal", "Recámara principal")] + [("recamara", f"Recámara {n}") for n in range(2, spec["bedrooms"] + 1)]
    baths = [("bano", f"Baño {n}" if spec["bathrooms"] > 1 else "Baño") for n in range(1, spec["bathrooms"] + 1)]
    weight = {"principal": 1.25, "recamara": 1.0, "cocina": 1.0, "comedor": 1.0, "estudio": 0.8}

    def pack(fixed: list, flexible: list, level: int, filler: tuple):
        """fixed and flexible: [(kind, name, depth or None)]"""
        items = [(k, n, d, 0) for k, n, d in fixed] + [(k, n, None, weight[k]) for k, n in flexible]
        cols = [[], []] if double else [[]]
        load = [0.0] * len(cols)
        for it in sorted(items, key=lambda i: (i[0] != "escalera", -(i[2] or 3.2 * i[3]))):
            at = load.index(min(load))
            cols[at].append(it)
            load[at] += it[2] or 3.2 * it[3]
        for n, c in enumerate(cols):
            if not any(i[2] is None for i in c):
                if back - sum(i[2] or 0 for i in c) >= 2.2:
                    c.append((filler[0], filler[1] if n == 0 or len(cols) == 1 else filler[1] + " 2", None, weight[filler[0]]))
                elif len(cols) == 2 and sum(i[2] is None for i in cols[1 - n]) > 1:
                    c.append(cols[1 - n].pop(max(k for k, i in enumerate(cols[1 - n]) if i[2] is None)))
        # wet rooms next to the front band, so that pipes stay short; the stair always first, at the same place on each level
        order = {"escalera": 0, "bano": 1, "lavado": 2, "cocina": 3}
        cols = [sorted(c, key=lambda i: order.get(i[0], 4)) for c in cols]
        placed = _stack([(x_col if not double else (x_left, x_right)[n], front, back, c) for n, c in enumerate(cols)], col_w)
        for kind, name, x, y, w, d in placed:
            rooms.append(_room(kind, name, x, y, w, d, level))
        rooms.append(_room("pasillo", "Pasillo", x_hall, front, CORRIDOR, back, level))

    partition = None
    if levels == 1:
        if width >= 5.6:
            partition = round(width * 0.64, 4)
            rooms += [_room("sala_comedor", "Sala y comedor", 0, 0, partition, front, 1), _room("cocina", "Cocina", partition, 0, width - partition, front, 1)]
            pack([(k, n, bath) for k, n in baths] + [("lavado", "Lavado", wash)], bedrooms, 1, ("estudio", "Estudio"))
        else:
            rooms.append(_room("sala_comedor", "Sala y comedor", 0, 0, width, front, 1))
            pack([(k, n, bath) for k, n in baths] + [("lavado", "Lavado", wash)], [("cocina", "Cocina"), *bedrooms], 1, ("estudio", "Estudio"))
    else:
        rooms.append(_room("sala", "Sala", 0, 0, width, front, 1))
        down = baths[:1] if len(baths) > 1 else []
        pack([("escalera", "Escalera", stair)] + [(k, n, bath) for k, n in down] + [("lavado", "Lavado", wash)], [("cocina", "Cocina"), ("comedor", "Comedor")], 1, ("estudio", "Estudio"))
        rooms.append(_room("principal", bedrooms[0][1], 0, 0, width, front, 2))
        pack([("escalera", "Escalera", stair)] + [(k, n, bath) for k, n in baths[len(down):]], bedrooms[1:], 2, ("estudio", "Estancia"))
    thick = WALL[spec["wall"]]
    half = thick / 2 + PLASTER
    for r in rooms:
        r["net_w"], r["net_d"] = round(r["w"] - 2 * half, 4), round(r["d"] - 2 * half, 4)
        r["area"] = round(max(0, r["net_w"]) * max(0, r["net_d"]), 3)
    walls = _walls(rooms, width, depth, front, x_hall, double, partition, levels)
    openings = _openings(rooms, walls, width, front, x_hall, double, levels)
    return {"width": round(width, 4), "depth": round(depth, 4), "front": round(front, 4), "levels": levels, "height": spec["height"], "thickness": thick, "corridor": CORRIDOR,
            "column_width": round(col_w, 4), "x_hall": round(x_hall, 4), "double": double, "rooms": rooms, "walls": walls, "openings": openings,
            "footprint": round(width * depth, 4), "span": round(max(col_w, front), 4), "side_walls": bool(lot and lot - width < 0.6)}


def _walls(rooms, width, depth, front, x_hall, double, partition, levels) -> list:
    """[{id, level, x1, y1, x2, y2, bearing, exterior}]. The bearing walls are at the same place on each level."""
    out = []

    def add(level, x1, y1, x2, y2, bearing, exterior):
        if abs(x2 - x1) + abs(y2 - y1) > 0.05:
            out.append({"id": f"M{level}-{sum(w['level'] == level for w in out) + 1}", "level": level, "x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4),
                        "bearing": bearing, "exterior": exterior})
    for level in range(1, levels + 1):
        for a in ((0, 0, width, 0), (width, 0, width, depth), (0, depth, width, depth), (0, 0, 0, depth)):
            add(level, *a, True, True)
        gap = (x_hall, x_hall + CORRIDOR)
        add(level, 0, front, gap[0], front, True, False)
        add(level, gap[1], front, width, front, True, False)
        stairs = [r for r in rooms if r["level"] == level and r["kind"] == "escalera"]
        for x in ((x_hall, x_hall + CORRIDOR) if double else (CORRIDOR,)):
            side = [s for s in stairs if abs(s["x"] - x) < 1e-6 or abs(s["x"] + s["w"] - x) < 1e-6]
            add(level, x, front + (side[0]["d"] if side else 0), x, depth, True, False)  # the stair is open to the corridor
        if level == 2:
            add(level, gap[0], front, gap[1], front, False, False)  # the wall with the door of the main bedroom
        if level == 1 and partition:
            add(level, partition, 0, partition, front, True, False)
        for r in rooms:
            if r["level"] == level and r["y"] > front + 0.01 and r["kind"] != "pasillo":
                add(level, r["x"], r["y"], r["x"] + r["w"], r["y"], False, False)
    return out


def _openings(rooms, walls, width, front, x_hall, double, levels) -> list:
    """Doors and windows on their wall: at is the distance from the start of the wall to the centre of the opening."""
    out = []

    def on(level, x=None, y=None, at=0.0):
        for w in walls:
            if w["level"] != level:
                continue
            if y is not None and w["y1"] == w["y2"] and abs(w["y1"] - y) < 1e-3 and w["x1"] - 1e-3 <= at <= w["x2"] + 1e-3:
                return w, at - w["x1"]
            if x is not None and w["x1"] == w["x2"] and abs(w["x1"] - x) < 1e-3 and w["y1"] - 1e-3 <= at <= w["y2"] + 1e-3:
                return w, at - w["y1"]
        return None, 0

    def put(kind, room, w, h, sill, **where):
        wall, at = on(room["level"], **where)
        if wall:
            out.append({"kind": kind, "wall": wall["id"], "room": room["name"], "level": room["level"], "at": round(at, 4), "w": round(w, 3), "h": h, "sill": sill})
    for r in rooms:
        lvl, cx, cy = r["level"], r["x"] + r["w"] / 2, r["y"] + r["d"] / 2
        need = 0.175 * r["area"]  # glazed area aimed at: 17.5 % of the floor
        if r["kind"] in ("escalera",):
            continue
        if r["kind"] == "pasillo":
            put("ventana", r, 0.6, 1.2, 0.9, y=r["y"] + r["d"], at=cx)
            continue
        if r["y"] < 1e-6:  # front band
            room = min(r["w"] - 0.7, need / 1.4)
            if r["kind"] in ("sala", "sala_comedor"):
                put("puerta principal", r, 1.0, 2.1, 0, y=0.0, at=r["x"] + 0.75)
                put("ventana", r, max(1.2, min(r["w"] - 2.0, need / 1.4)), 1.4, 0.8, y=0.0, at=r["x"] + 1.4 + (r["w"] - 1.4) / 2)
            else:
                put("ventana", r, max(1.0, room), 1.4, 0.8, y=0.0, at=cx)
            if r["kind"] == "principal":
                put("puerta", r, 0.9, 2.1, 0, y=front, at=x_hall + CORRIDOR / 2)
            if r["kind"] == "cocina":
                put("puerta", r, 0.9, 2.1, 0, x=r["x"], at=r["d"] * 0.5)
            continue
        left = r["x"] < 1e-6 and double
        outer, inner = (0.0, r["x"] + r["w"]) if left else (width, r["x"])
        small = r["kind"] in ("bano", "lavado")
        put("ventana", r, 0.6 if small else max(0.9, min(r["d"] - 0.7, need / 1.4)), 0.6 if small else 1.4, 1.5 if small else 0.8, x=outer, at=cy)
        put("puerta", r, 0.8 if small else 0.9, 2.1, 0, x=inner, at=r["y"] + 0.65)
    return out


def review(plan: dict, spec: dict) -> list:
    """[(state, title, detail)] of what the plan meets, and of what does not fit."""
    out = []
    for r in plan["rooms"]:
        rule = MINIMUM.get(r["kind"])
        if rule:
            side, ok = min(r["net_w"], r["net_d"]), r["area"] >= rule[0] - 1e-9 and min(r["net_w"], r["net_d"]) >= rule[1] - 1e-9
            out.append(("ok" if ok else "falla", f"{r['name']}, dimensiones", f"{r['area']:.2f} m² y lado menor de {side:.2f} m; mínimo de referencia {rule[0]:g} m² y {rule[1]:g} m"))
    gross = sum(r["w"] * r["d"] for r in plan["rooms"])
    out.append(("ok" if abs(gross - plan["footprint"] * plan["levels"]) < 0.01 else "falla", "Los locales cubren toda la planta", f"{gross:.3f} m² en locales y {plan['footprint'] * plan['levels']:.3f} m² construidos, a ejes"))
    if spec["lot_depth"]:
        free = spec["lot_depth"] - plan["depth"]
        out.append(("falla", "Fondo del terreno", f"la casa mide {plan['depth']:.2f} m de fondo y el terreno {spec['lot_depth']:g} m") if free < 0 else
                   ("ok", "Fondo del terreno", f"quedan {free:.2f} m libres"))
    if spec["lot_width"]:
        out.append(("aviso", "Ventanas en colindancia", f"La casa ocupa {plan['width']:.2f} m de {spec['lot_width']:g} m de frente: las ventanas laterales darían al predio vecino. Hace falta un patio o reducir el ancho.") if plan["side_walls"] else
                   ("ok", "Separación lateral", f"quedan {spec['lot_width'] - plan['width']:.2f} m en el frente"))
    return out
