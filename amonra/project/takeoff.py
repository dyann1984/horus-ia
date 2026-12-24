"""Works take-off ("generadores de obra"): where every quantity of the budget comes from, line by line.

Each item is measured again on the plan: wall by wall, opening by opening and room by room, with its length, width, height and number
of pieces. The budget got its quantities from totals, so when both agree neither has lost or repeated an element."""
from __future__ import annotations

NOTE = "Cada renglón se mide sobre el anteproyecto: piezas por largo, ancho, alto y factor. Las deducciones van en negativo. Las medidas son a ejes, salvo los pisos, que son a paños interiores."
FLOOR = {1: "Planta baja", 2: "Planta alta"}
BAR3, BAR2 = 0.557, 0.249  # kg/m of a 3/8" bar and of a 1/4" stirrup
OUTLETS = {"pasillo": 2, "bano": 2, "lavado": 3, "cocina": 6, "escalera": 1, "sala_comedor": 8, "sala": 6, "comedor": 4}


low = lambda e: e[:1].lower() + e[1:]  # the name of a wall keeps its capital


def _lines(spec: dict, plan: dict, design: dict, weeks: float) -> dict:
    """{item: [(place, element, pieces, length, width, height, factor)]}; None is a dimension the line does not have."""
    q, base, high = design["quantities"], design["foundation"], spec["height"]
    span = lambda w: abs(w["x2"] - w["x1"]) + abs(w["y2"] - w["y1"])
    walls = [(FLOOR[w["level"]], f"Muro {w['id']}", span(w), w) for w in plan["walls"]]
    ground = [x for x in walls if x[3]["level"] == 1]
    bearing, light = [x for x in ground if x[3]["bearing"]], [x for x in ground if not x[3]["bearing"]]
    ties = {w["id"]: -(-span(w) // 3.0) + (1 if w["exterior"] else 0) for *_, w in walls}
    holes = [(FLOOR[o["level"]], f"{o['kind'].capitalize()} en muro {o['wall']}", o) for o in plan["openings"]]
    outside = {w["id"] for *_, w in walls if w["exterior"]}
    floors = [FLOOR[n] for n in range(1, plan["levels"] + 1)]
    rooms = [(FLOOR[r["level"]], r["name"], r) for r in plan["rooms"]]
    wide, thick, deep = base["width"], base["thickness"], base["depth"]
    b, h = base["beam"]
    slab = design["slab"]
    dig = [(p, e, 1, n, wide + 0.2, deep, None) for p, e, n, _ in bearing] + [(p, e, 1, n, 0.45, 0.5, None) for p, e, n, _ in light]
    footing = [(p, f"Zapata, {low(e)}", 1, n, wide, thick, None) for p, e, n, _ in bearing] + [(p, f"Contratrabe, {low(e)}", 1, n, b, h, None) for p, e, n, _ in ground]
    minus = lambda lines: [(p, e, -n, *rest) for p, e, n, *rest in lines]
    faces = [(p, e, 2, n, None, high, None) for p, e, n, _ in walls] + [(p, e, -2, o["w"], None, o["h"], None) for p, e, o in holes]
    tiles = [(p, e, 1, r["net_w"], r["net_d"], None, None) for p, e, r in rooms if r["kind"] != "escalera"]
    steel = []
    for p, e, n, _ in bearing:
        steel += [(p, f"Zapata, transversal del #3 a cada 20 cm, {low(e)}", n / 0.20, wide, None, None, BAR3), (p, f"Zapata, 3 longitudinales del #3, {low(e)}", 3, n, None, None, BAR3)]
    for p, e, n, _ in ground:
        steel += [(p, f"Contratrabe, 4 longitudinales del #3, {low(e)}", 4, n, None, None, BAR3), (p, f"Contratrabe, estribos del #2 a cada 20 cm, {low(e)}", n / 0.20, 0.9, None, None, BAR2)]
    if slab["steel_kg_m2"]:
        steel += [(p, "Losa, acero por m²", 1, plan["width"], plan["depth"], None, slab["steel_kg_m2"]) for p in floors]
    rise = high + 0.25
    if plan["levels"] == 2:
        steel.append((floors[0], "Escalera, acero por m³", 1, None, None, rise, 0.62 * 90))
    one = lambda text, n=1.0: [("Toda la obra", text, n, None, None, None, None)]
    whole = [(floors[0], "Desplante de la casa", 1, plan["width"], plan["depth"], None, None)]
    return {
        "trazo": whole, "excavacion": dig, "plantilla": [(p, e, 1, n, wide, None, None) for p, e, n, _ in bearing], "concreto_cimentacion": footing, "acero": steel,
        "relleno": dig + minus(footing) + [(p, f"Plantilla, {low(e)}", -1, n, wide, 0.05, None) for p, e, n, _ in bearing], "firme": whole,
        "muro": [(p, e, 1, n, None, high, None) for p, e, n, _ in walls] + [(p, e, -1, o["w"], None, o["h"], None) for p, e, o in holes] + [(p, f"Castillos en {low(e)}", -ties[w["id"]], 0.15, None, high, 0.6) for p, e, _, w in walls],
        "castillo": [(p, f"Castillos en {low(e)}", ties[w["id"]], None, None, high, None) for p, e, _, w in walls] + [(p, f"Dala en {low(e)}", 1, n, None, None, None) for p, e, n, _ in walls],
        "losa": [(p, "Losa que cubre la planta", 1, plan["width"], plan["depth"], None, None) for p in floors] + ([(floors[0], "Hueco de la escalera", -1, plan["column_width"], 2.1, None, None)] if plan["levels"] == 2 else []),
        "escalera": [(floors[0], "Escalera, 0.62 m³ por metro de desnivel", 1, None, None, rise, 0.62)] if plan["levels"] == 2 else [],
        "aislante": [(p, e, 1, n, None, high, None) for p, e, n, w in walls if w["id"] in outside] + [(p, e, -1, o["w"], None, o["h"], None) for p, e, o in holes if o["kind"] == "ventana"],
        "aplanado": faces, "impermeabilizacion": [(floors[-1], "Azotea", 1, plan["width"], plan["depth"], None, None)], "piso": tiles, "pintura": faces + [(p, f"Plafón de {e}", *rest) for p, e, *rest in tiles],
        "salida_electrica": [(p, e, OUTLETS.get(r["kind"], 5), None, None, None, None) for p, e, r in rooms],
        "tablero": one("Centro de carga y alimentador"), "salida_hidraulica": [(p, e, 3, None, None, None, None) for p, e, r in rooms if r["kind"] == "bano"] + one("Cocina, lavado y tanques", 4),
        "drenaje": [(floors[0], "Colector a lo largo de la casa", 1, plan["depth"], None, None, None), (floors[0], "Conexión a la salida", 1, 4.0, None, None, None)] + ([(floors[1], "Bajada", 1, None, None, 2.5, None)] if plan["levels"] == 2 else []),
        "registros": one("Registros en el colector", 2 + int(plan["depth"] > 10)), "agua": one("Tinaco, cisterna con bomba y calentador"), "muebles_bano": [(p, e, 1, None, None, None, None) for p, e, r in rooms if r["kind"] == "bano"],
        "cocina": one("Tarja y cubierta"), "ventanas": [(p, e, 1, o["w"], None, o["h"], None) for p, e, o in holes if o["kind"] == "ventana"], "puertas": [(p, e, 1, None, None, None, None) for p, e, o in holes if o["kind"] == "puerta"],
        "puerta_principal": [(p, e, 1, None, None, None, None) for p, e, o in holes if o["kind"] == "puerta principal"], "limpieza": [(p, "Superficie construida", 1, plan["width"], plan["depth"], None, None) for p in floors],
        "campo": one("Semanas del programa de obra", weeks)}


def partial(line) -> float:
    out = float(line[2])
    for v in line[3:7]:
        out *= 1.0 if v is None else v
    return out


def build(spec: dict, plan: dict, design: dict, budget: dict, weeks: float) -> dict:
    lines, items = _lines(spec, plan, design, weeks), []
    for i in budget["items"]:
        rows = [(*x[:2], *(None if v is None else round(v, 4) for v in x[2:]), round(partial(x), 4)) for x in lines.get(i["id"], [])]
        total = sum(partial(x) for x in lines.get(i["id"], []))
        # the sum is one more route to the quantity: a cent of a unit is the rounding of the budget, and the coordinates are rounded to 0.1 mm
        gap = abs(total - i["quantity"])
        items.append({"id": i["id"], "chapter": i["chapter"], "text": i["text"], "unit": i["unit"], "quantity": i["quantity"], "total": round(total, 4), "ok": bool(rows) and gap <= 0.006 + 2e-4 * i["quantity"], "rows": rows})
    bad = [i["text"] for i in items if not i["ok"]]
    n = sum(len(i["rows"]) for i in items)
    checks = [{"title": "Los generadores dan las cantidades del presupuesto", "state": "falla" if bad else "ok", "detail": f"no coinciden: {'; '.join(bad)[:200]}" if bad else f"{len(items)} conceptos en {n} renglones"}]
    return {"items": items, "lines": n, "checks": checks, "note": NOTE}
