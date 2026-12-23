"""Bill of quantities: one unit-price matrix per item, calculated by MIDAS on PTAH, and the same total by a second route."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

FINANCING = 1.0
TOOLS = 3.0
CENT = Decimal("0.01")
CONCRETE = [("cemento", 7.0, 3), ("arena", 0.54, 8), ("grava", 0.64, 8), ("agua", 0.21, 20)]  # f'c 200 kg/cm2, made on site, per m3
MORTAR = [("cemento", 6.4, 5), ("arena", 1.12, 8), ("agua", 0.28, 20)]  # 1:4, per m3


def _mix(mix, volume):
    return [(k, q * volume, w) for k, q, w in mix]


def _join(*lists):
    out: dict = {}
    for k, q, w in (x for l in lists for x in l):
        a, b = out.get(k, (0.0, w))
        out[k] = (a + q, max(b, w))
    return [(k, q, w) for k, (q, w) in out.items()]


def catalogue(spec: dict, found: dict) -> list:
    """[(id, chapter, description, unit, quantity, materials [(price key, quantity per unit, waste %)], oficiales, ayudantes, yield per day)]"""
    q, two, medium = found["quantities"], spec["levels"] == 2, spec["finish"] == "medio"
    wall = spec["wall"]
    pieces = [("tabique", 39.9, 5)] if wall == "tabique" else [("block", 12.5, 5)]
    joint = 0.031 if wall == "tabique" else 0.014
    rows = [
        ("trazo", "Preliminares", "Limpieza, trazo y nivelación", "m2", q["footprint"], [("cal", 0.02, 0)], 1, 1, 90),
        ("excavacion", "Preliminares", "Excavación a mano para zapatas", "m3", q["excavation"], [], 0, 2, 5.5),
        ("plantilla", "Cimentación", "Plantilla de concreto pobre de 5 cm", "m2", q["footing_area"], _mix(CONCRETE, 0.05), 1, 2, 32),
        ("concreto_cimentacion", "Cimentación", "Concreto f'c 200 en zapata corrida y contratrabe, con cimbra", "m3", q["foundation_concrete"], _join(CONCRETE, [("cimbra", q["foundation_formwork"] / max(q["foundation_concrete"], 1e-9), 10)]), 1, 3, 2.4),
        ("acero", "Cimentación y estructura", "Acero de refuerzo grado 42, habilitado y armado", "kg", q["steel"], [("varilla", 1.0, 5), ("alambre", 0.03, 5)], 1, 1, 165),
        ("relleno", "Cimentación", "Relleno compactado con material de la excavación", "m3", q["backfill"], [("agua", 0.1, 0)], 0, 2, 9),
        ("firme", "Cimentación", "Firme de concreto de 10 cm con malla", "m2", q["footprint"], _join(_mix(CONCRETE, 0.10), [("malla", 1.0, 10)]), 1, 3, 30),
        ("muro", "Albañilería", f"Muro de {'tabique rojo de 14 cm' if wall == 'tabique' else 'block de 15 cm'}", "m2", q["wall_area"], _join(pieces, _mix(MORTAR, joint)), 1, 1, 8 if wall == "tabique" else 9.5),
        ("castillo", "Albañilería", "Castillos, dalas y cerramientos de 15×15 con armadura prefabricada", "m", q["ties"], _join(_mix(CONCRETE, 0.0225), [("armex", 1 / 6, 6), ("cimbra", 0.30, 10)]), 1, 1, 15),
    ]
    if spec["roof"] == "vigueta":
        rows.append(("losa", "Estructura", "Losa de vigueta y bovedilla, capa de compresión de 5 cm con malla", "m2", q["slab_area"],
                     _join([("vigueta", 1 / 0.70, 3), ("bovedilla", 1 / (0.70 * 1.23), 4), ("malla", 1.0, 10), ("puntal", 1.0, 0)], _mix(CONCRETE, 0.055)), 1, 2, 15))
    else:
        rows.append(("losa", "Estructura", f"Losa maciza de concreto de {found['slab']['thickness_cm']:g} cm, con cimbra (el acero va aparte)", "m2", q["slab_area"],
                     _join(_mix(CONCRETE, found["slab"]["thickness_cm"] / 100), [("cimbra", 1.0, 10), ("puntal", 1.0, 0)]), 1, 3, 11))
    if two:
        rows.append(("escalera", "Estructura", "Escalera de concreto", "m3", q["stair_concrete"], _join(CONCRETE, [("cimbra", 9.0, 10)]), 1, 2, 0.7))
    if wall == "block_aislado":
        rows.append(("aislante", "Albañilería", "Aislante exterior de poliestireno de 2.5 cm", "m2", q["facade_area"], [("aislante", 1.0, 5), ("adhesivo", 0.2, 5)], 1, 1, 24))
    rows += [
        ("aplanado", "Acabados", "Aplanado de mortero de 1.5 cm", "m2", q["plaster_area"], _mix(MORTAR, 0.017), 1, 1, 15),
        ("impermeabilizacion", "Acabados", "Impermeabilización de azotea", "m2", q["roof_area"], [("impermeabilizante", 1 / 17, 3)], 1, 1, 60),
        ("piso", "Acabados", f"Piso de loseta {'60×60' if medium else '40×40'} con adhesivo y boquilla", "m2", q["floor_area"], [("loseta_media" if medium else "loseta_basica", 1.0, 7), ("adhesivo", 0.28, 5), ("boquilla", 0.08, 5)], 1, 1, 10),
        ("pintura", "Acabados", "Pintura vinílica a dos manos en muros y plafones", "m2", q["paint_area"], [("pintura", 1 / 95, 5)], 1, 1, 48),
        ("salida_electrica", "Instalación eléctrica", "Salida de alumbrado o contacto", "salida", q["outlets"], [("cable12", 17.0, 5), ("material_electrico", 1.0, 3)], 1, 1, 6),
        ("tablero", "Instalación eléctrica", "Centro de carga y alimentador", "juego", 1, [("tablero", 1.0, 0), ("cable_alimentador", 3 * found["electric"]["length_m"], 5)], 1, 1, 0.7),
        ("salida_hidraulica", "Instalación hidrosanitaria", "Salida de agua y drenaje", "salida", q["fixtures"], [("material_hidraulico", 1.0, 5), ("pvc4", 1.6, 8)], 1, 1, 2.2),
        ("drenaje", "Instalación hidrosanitaria", "Drenaje principal de PVC de 4 pulgadas", "m", q["drain_length"], [("pvc4", 1.0, 5)], 1, 1, 18),
        ("registros", "Instalación hidrosanitaria", "Registro sanitario", "pieza", q["manholes"], [("registro", 1.0, 0)], 1, 1, 3),
        ("agua", "Instalación hidrosanitaria", "Tinaco, cisterna con bomba y calentador", "juego", 1, [("tinaco", 1.0, 0), ("cisterna", 1.0, 0), ("calentador", 1.0, 0)], 1, 1, 0.5),
        ("muebles_bano", "Equipamiento", "Muebles de baño", "juego", spec["bathrooms"], [("bano_medio" if medium else "bano_basico", 1.0, 0)], 1, 1, 1),
        ("cocina", "Equipamiento", "Tarja y cubierta de cocina", "juego", 1, [("cocina", 1.0, 0)], 1, 1, 1),
        ("ventanas", "Cancelería y puertas", "Ventanas de aluminio y vidrio", "m2", q["window_area"], [("ventana_media" if medium else "ventana_basica", 1.0, 0)], 1, 1, 9),
        ("puertas", "Cancelería y puertas", "Puertas interiores", "pieza", q["doors"], [("puerta", 1.0, 0)], 1, 1, 4),
        ("puerta_principal", "Cancelería y puertas", "Puerta principal", "pieza", 1, [("puerta_principal", 1.0, 0)], 1, 1, 2),
        ("limpieza", "Acabados", "Limpieza final", "m2", q["built"], [("agua", 0.02, 0)], 0, 1, 70),
    ]
    return [r for r in rows if r[4] > 0]


# trades done by the masonry crews: more crews share the front, and each one more loses 5 % of its pace
MASONRY = {"trazo", "excavacion", "plantilla", "concreto_cimentacion", "acero", "relleno", "firme", "muro", "castillo", "losa", "escalera", "aplanado", "aislante", "piso"}
pace = lambda crews: 1 - 0.05 * (crews - 1)


def matrix(row, spec: dict, price: dict) -> dict:
    """The apu_matrix request of one item."""
    cid, _, _, unit, _, materials, officers, helpers, speed = row
    labor = [{"description": "Oficial", "quantity": officers, "rate": round(price["jornal_oficial"]["price"] * spec["wage_factor"], 6), "rate_per": "day"}] if officers else []
    labor += [{"description": "Ayudante", "quantity": helpers, "rate": round(price["jornal_ayudante"]["price"] * spec["wage_factor"], 6), "rate_per": "day"}] if helpers else []
    return {"output_unit": unit, "productivity": {"value": round(speed * (pace(spec["crews"]) if cid in MASONRY else 1), 6), "per": "day"},
            "materials": [{"description": price[k]["name"], "unit": price[k]["unit"], "quantity": round(q, 6), "unit_price": price[k]["price"], "waste_pct": w} for k, q, w in materials],
            "labor": labor, "minor_tools_pct": TOOLS, "indirect_pct": spec["indirect_pct"], "financing_pct": FINANCING, "profit_pct": spec["profit_pct"], "decimals": 2}


money = lambda v: Decimal(str(v)).quantize(CENT, ROUND_HALF_UP)


def second_route(rows, spec: dict, price: dict, weeks: float) -> tuple[float, dict, float, float]:
    """The total from the whole list of supplies instead of the unit prices, in floating point: (total, supplies, labour, crew days)."""
    supplies: dict = {}
    labor = days = 0.0
    for cid, _, _, _, amount, materials, officers, helpers, speed in rows:
        amount = float(money(amount))
        for k, q, w in materials:
            supplies[k] = supplies.get(k, 0.0) + amount * q * (1 + w / 100)
        spent = amount / (speed * (pace(spec["crews"]) if cid in MASONRY else 1))
        days += spent
        labor += spent * (officers * price["jornal_oficial"]["price"] + helpers * price["jornal_ayudante"]["price"]) * spec["wage_factor"]
    direct = sum(q * price[k]["price"] for k, q in supplies.items()) + labor * (1 + TOOLS / 100)
    total = direct * (1 + spec["indirect_pct"] / 100) * (1 + FINANCING / 100) * (1 + spec["profit_pct"] / 100) + weeks * price["campo_semana"]["price"]
    return total, supplies, labor, days
