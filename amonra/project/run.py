"""Runs a project: its tasks in order, each with its agent, what it depends on, the tool that did it and what it hands over.

A task is reported when it happens. Every engineering figure goes through a PTAH calculator reviewed by AEGIS.
"""
from __future__ import annotations

import math
import time

from amonra.project import cashflow, costs, elevations, layout, prices, risk, schedule, singleline, takeoff
from amonra.project.brief import CHOICES, FIELDS, normal
from ptah.oracle import Engine

# id: (agent, title, depends on, tools)
TASKS = {
    "requisitos": ("THEMIS", "Registra los requisitos y su origen", [], ["Lector de encargos"]),
    "plan": ("HORUS CORE", "Ordena el trabajo y sus dependencias", ["requisitos"], ["Plan de tareas"]),
    "plano": ("DAEDALUS", "Genera el anteproyecto", ["plan"], ["Generador de planta"]),
    "losa": ("ATLAS", "Dimensiona la losa", ["plano"], ["beam", "section_properties"]),
    "cimentacion": ("IMHOTEP", "Dimensiona la cimentación", ["plano", "losa"], ["member_stress"]),
    "electrica": ("TESLA", "Calcula la carga eléctrica y el alimentador", ["plano"], ["ac_power", "voltage_drop", "cable_capacity"]),
    "hidraulica": ("IMHOTEP", "Revisa agua y drenaje", ["plano"], ["hazen_williams", "manning"]),
    "envolvente": ("VULCAN", "Mide el aislamiento de los muros", ["plano"], ["heat_conduction"]),
    "cantidades": ("IMHOTEP", "Cuantifica la obra", ["plano", "losa", "cimentacion", "electrica", "hidraulica"], ["material_quantities"]),
    "programa": ("HORUS CORE", "Programa la obra por ruta crítica", ["cantidades"], ["Ruta crítica (CPM)"]),
    "presupuesto": ("MIDAS", "Calcula precios unitarios y presupuesto", ["cantidades", "programa"], ["apu_matrix"]),
    "validacion": ("AEGIS", "Comprueba todo por una segunda ruta", ["plano", "losa", "cimentacion", "cantidades", "programa", "presupuesto"], ["Seis puertas de AEGIS", "Segunda ruta de cálculo"]),
    # V9. They only read what is already calculated: no figure above depends on them
    "flujo": ("MIDAS", "Reparte el gasto por semana", ["programa", "presupuesto"], ["Flujo de efectivo"]),
    "unifilar": ("TESLA", "Propone los circuitos y su diagrama", ["electrica"], ["ac_power", "cable_capacity"]),
    "fachadas": ("DAEDALUS", "Dibuja fachadas y cortes", ["plano", "losa", "cimentacion"], ["Generador de alzados"]),
    "generadores": ("IMHOTEP", "Mide la obra renglón por renglón", ["plano", "cantidades", "presupuesto"], ["Generadores de obra"]),
    "riesgos": ("THEMIS", "Evalúa los riesgos y su efecto", ["cimentacion", "programa", "presupuesto", "validacion"], ["Recálculo por riesgo"]),
}
OPTIONAL = ("generadores", "riesgos")  # what a comparison of many alternatives does not need
# loads (kPa) and factors of the preliminary design
LIVE = {"entrepiso": 1.9, "azotea": 1.0}
FINISH_LOAD = {"entrepiso": 1.2, "azotea": 1.0}
DEAD_F, LIVE_F = 1.3, 1.5
FC, FY, ES = 19.6, 412.0, 200_000.0  # MPa: f'c 200 kg/cm2 and grade 42 steel
LIVE_MEAN = {"entrepiso": 0.8, "azotea": 0.15}  # kPa of the live load that stays for years
GAMMA_C = 24.0
ASSUMPTIONS = [
    "Cargas vivas de 1.9 kPa en entrepiso y 1.0 kPa en azotea, y factores 1.3 y 1.5: valores usuales de las NTC de la Ciudad de México. El reglamento local manda.",
    "Losas analizadas como franjas de 1 m simplemente apoyadas en el claro corto: resulta conservador.",
    "Concreto f'c 200 kg/cm² y acero fy 4,200 kg/cm².",
    "Flecha de la losa maciza: inmediata con inercia efectiva (Branson) más la diferida a cinco años, dos veces la de la carga permanente, sin acero de compresión.",
    "Peso de muros: 2.4 kPa por m² de block aplanado y 2.7 kPa de tabique aplanado.",
    "No se hizo análisis sísmico ni de viento. La densidad de muros y los refuerzos los define un ingeniero estructurista.",
    "Terreno plano, sin nivel freático y sin rellenos. Desplante a 0.80 m.",
    "Carga eléctrica: 33 VA/m², dos circuitos de cocina y uno de lavado de 1,500 VA, bomba de 750 W; demanda de 100 % hasta 3,000 VA y 35 % del resto.",
    "Dotación de agua de 200 L por persona al día, con dos personas por recámara y una más.",
    "Rendimientos de cuadrilla y desperdicios de partida de HORUS: ajústalos con tu experiencia de obra.",
    "El presupuesto no incluye IVA, terreno, licencias, proyecto ejecutivo, bardas ni conexiones a la red pública.",
]
DISCLAIMER = ("Anteproyecto generado y revisado por software. No es un proyecto ejecutivo, no sirve para construir ni para tramitar licencias y no sustituye la revisión, "
              "el cálculo y la firma de un Director Responsable de Obra y de ingenieros con cédula profesional.")


class Run:
    def __init__(self, spec: dict, emit=None, origins=None):
        self.spec, self.emit, self.origins, self.t0 = spec, emit or (lambda *_: None), origins or {}, time.perf_counter()
        self.tasks, self.calcs, self.handoffs, self.alerts, self.engine = [], [], [], [], Engine()

    def now(self) -> float:
        return round((time.perf_counter() - self.t0) * 1000, 2)

    def calc(self, name: str, why: str, inputs: dict, limits=None) -> dict:
        """One PTAH calculation with its AEGIS review, kept for the report."""
        out = self.engine.run(name, inputs, None, limits, None, None)
        gates = {k: v["status"] for k, v in out["aegis"]["gates"].items()}
        failed = [f"{k}: {'; '.join(v['findings'])[:160]}" for k, v in out["aegis"]["gates"].items() if v["status"] == "FAIL"]
        self.calcs.append({"id": len(self.calcs) + 1, "task": self.task["id"], "calc": name, "purpose": why, "inputs": inputs, "outputs": out["result"]["outputs"], "formula": out["result"]["formula"],
                           "references": out["result"]["references"], "gates": gates, "failed": failed, "second_method": [c["method"] for c in out["result"]["cross_checks"]]})
        self.task["calcs"] += 1
        return out["result"]["outputs"]

    def begin(self, tid: str) -> None:
        agent, title, after, tools = TASKS[tid]
        self.task = {"id": tid, "agent": agent, "title": title, "after": after, "tools": tools, "state": "running", "at": self.now(), "ms": None, "result": "", "calcs": 0}
        self.tasks.append(self.task)
        self.emit("task", dict(self.task))

    def end(self, result: str, state: str = "done") -> None:
        self.task.update(state=state, ms=round(self.now() - self.task["at"], 2), result=result)
        self.emit("task", dict(self.task))

    def hand(self, to: str, what: str) -> None:
        h = {"from": self.task["id"], "to": to, "what": what}
        self.handoffs.append(h)
        self.emit("handoff", h)

    def alert(self, level: str, title: str, detail: str) -> None:
        self.alerts.append({"level": level, "task": self.task["id"], "title": title, "detail": detail})


val = lambda o: o["value"] if isinstance(o, dict) else o


def deflection(span: float, h: float, d: float, steel: float, service: float, sustained: float) -> tuple[float, float]:
    """(immediate, total) deflection in mm of a simply supported strip 1 m wide: Branson's effective inertia, and the long-term
    part as twice the immediate one of the load that stays. Lengths in m, steel in mm2, loads in kPa."""
    ec, gross = 4700 * math.sqrt(FC), 1000 * (h * 1000) ** 3 / 12  # MPa, mm4
    n, depth = ES / ec, d * 1000
    r = n * steel / (1000 * depth)
    c = depth * (math.sqrt(2 * r + r * r) - r)
    cracked = 1000 * c ** 3 / 3 + n * steel * (depth - c) ** 2
    moment = service * span ** 2 / 8 * 1e6
    share = min(1.0, 0.62 * math.sqrt(FC) * gross / (h * 500) / moment) ** 3
    inertia = min(gross, share * gross + (1 - share) * cracked)
    now = 5 * service * (span * 1000) ** 4 / (384 * ec * inertia)
    return now, now * (1 + 2 * sustained / service)


def _slab(run: Run, plan: dict) -> dict:
    s, span = run.spec, plan["span"]
    solid = s["roof"] == "maciza"
    h = max(0.10, math.ceil(span / 28 * 100) / 100) if solid else 0.20
    own = GAMMA_C * h if solid else 2.4
    out = {"span": span, "thickness_cm": round(h * 100, 1), "own_kpa": round(own, 2), "levels": []}
    kinds = ["azotea"] + (["entrepiso"] if s["levels"] == 2 else [])
    for kind in kinds:
        dead, live = own + FINISH_LOAD[kind], LIVE[kind]
        wu = DEAD_F * dead + LIVE_F * live
        b = run.calc("beam", f"Losa de {kind}: franja de 1 m, claro de {span:.2f} m, carga última", {"L": f"{span:.4f} m", "supports": [{"x": "0 m", "type": "pin"}, {"x": f"{span:.4f} m", "type": "roller"}],
                     "loads": [{"type": "udl", "w": f"{wu:.4f} kN/m", "a": "0 m", "b": f"{span:.4f} m"}]})
        row = {"kind": kind, "dead": round(dead, 2), "live": live, "wu": round(wu, 3), "service": round(dead + live, 3), "Mu": round(val(b["M_max"]), 3), "Vu": round(val(b["V_abs_max"]), 3)}
        if solid:
            d = h * 1000 - 25
            need = lambda a: 0.9 * a * FY * (d - a * FY / (2 * 0.85 * FC * 1000)) / 1e6 - row["Mu"]
            lo, hi = 0.0, 0.03 * 1000 * d
            if need(hi) < 0:
                run.alert("alta", f"La losa de {kind} no resiste con {h * 100:g} cm", "Reduce el claro o usa vigueta y bovedilla.")
            for _ in range(60):
                mid = (lo + hi) / 2
                lo, hi = (lo, mid) if need(mid) > 0 else (mid, hi)
            minimum = 0.0018 * 1000 * h * 1000
            row["As"], row["As_min"] = round(max(hi, minimum), 1), round(minimum, 1)
            row["shear_ok"] = row["Vu"] <= 0.75 * 0.17 * math.sqrt(FC) * d
            if not row["shear_ok"]:
                run.alert("alta", f"Cortante en la losa de {kind}", f"{row['Vu']:.1f} kN/m supera la resistencia del concreto con {h * 100:g} cm.")
            run.calc("section_properties", f"Losa de {kind}: sección de 1 m", {"shape": "rectangle", "b": "1 m", "h": f"{h:.2f} m"})
            now, total = deflection(span, h, d / 1000, row["As"], dead + live, dead + LIVE_MEAN[kind])
            row["sag_now_mm"], row["sag_mm"], row["sag_limit_mm"] = round(now, 1), round(total, 1), round(span * 1000 / 240 + 5, 1)
            if row["sag_mm"] > row["sag_limit_mm"]:
                run.alert("media", f"Flecha de la losa de {kind}", f"{row['sag_mm']} mm a cinco años contra {row['sag_limit_mm']} mm de referencia (L/240 + 5 mm). Conviene una trabe, más espesor o un claro menor.")
        out["levels"].append(row)
    if not solid and span > 5.0:
        run.alert("media", "Claro largo para vigueta y bovedilla", f"El claro es de {span:.2f} m. Confirma con el proveedor el peralte de la vigueta para {out['levels'][0]['Mu']:.1f} kN·m por metro.")
    if solid and span > 4.5:
        run.alert("media", "Claro largo para losa maciza", f"Con {span:.2f} m la losa necesita {h * 100:g} cm de espesor. Vigueta y bovedilla suele ser más conveniente.")
    out["steel_kg_m2"] = round(sum((r["As"] * 1.25 + r["As_min"]) * 1e-6 * 7850 for r in out["levels"]) / len(out["levels"]), 3) if solid else 0.0
    return out


def _foundation(run: Run, plan: dict, slab: dict) -> dict:
    s = run.spec
    tributary = (plan["span"] + plan["corridor"]) / 2  # an inner bearing wall takes half of the slab at each side
    wall = (2.7 if s["wall"] == "tabique" else 2.4) * s["height"] * s["levels"]
    slabs = sum(r["service"] for r in slab["levels"]) * tributary
    line = wall + slabs
    total = line * 1.12  # footing, tie beam and soil on it
    width = max(0.60, math.ceil(total / s["soil_kpa"] * 20 - 1e-9) / 20)
    o = run.calc("member_stress", "Presión en el terreno bajo un metro de zapata", {"section": {"shape": "rectangle", "b": "1 m", "h": f"{width:.2f} m"}, "N": f"{total:.4f} kN",
                 "allowable_sigma": f"{s['soil_kpa']:g} kPa"})
    pressure = total / width
    thick = 0.20 if width <= 0.9 else 0.25
    if width > 1.5:
        run.alert("alta", "Zapatas muy anchas", f"El suelo de {s['soil_kpa']:g} kPa pide zapatas de {width:.2f} m. Evalúa una losa de cimentación.")
    if run.origins.get("soil_kpa", "supuesto") == "supuesto":
        run.alert("media", "Suelo supuesto", f"La capacidad de {s['soil_kpa']:g} kPa es un supuesto. Encarga un estudio de mecánica de suelos antes de definir la cimentación.")
    return {"line_kn_m": round(line, 2), "total_kn_m": round(total, 2), "width": width, "thickness": thick, "pressure_kpa": round(pressure, 2), "allowable_kpa": s["soil_kpa"], "use": round(pressure / s["soil_kpa"], 4),
            "depth": 0.8, "beam": [0.15, 0.40], "checked": bool(o)}


BREAKERS = (30, 40, 50, 60, 70, 100, 125)  # sizes that are sold
WIRES = ((10, 5.26, 30), (8, 8.37, 40), (6, 13.3, 55), (4, 21.2, 70), (2, 33.6, 95), ("1/0", 53.5, 125))


def _electric(run: Run, plan: dict) -> dict:
    s = run.spec
    general = 33 * s["area"] + 3 * 1500
    demand = min(general, 3000) + max(0, general - 3000) * 0.35 + 750 / 0.85
    volts, phases = (127, 1) if demand <= 5000 else (220, 1)
    p = run.calc("ac_power", "Corriente de la carga demandada", {"phases": phases, "V": f"{volts} V", "S": f"{demand / 1000:.5f} kVA", "pf": 0.9})
    amps, length = val(p["I"]), round(plan["depth"] * 0.5 + 12, 1)
    breaker = next((b for b in BREAKERS if b >= amps * 1.25), BREAKERS[-1])
    for awg, area, table in WIRES:
        if table < breaker:  # the breaker protects the conductor, so it cannot be larger than what the conductor carries
            continue
        drop = run.calc("voltage_drop", f"Alimentador de cobre calibre {awg}, {length:g} m", {"system": "single_phase", "V": f"{volts} V", "length": f"{length:g} m", "I": f"{amps:.4f} A", "pf": 0.9,
                        "material": "copper", "area": f"{area} mm^2", "temperature": "60 degC", "limit_pct": 3})
        if val(drop["delta_V_pct"]) <= 3:
            break
    else:
        run.alert("alta", "Alimentador", "Ningún calibre de la lista cumple. Hace falta un proyecto eléctrico.")
    run.calc("cable_capacity", "Capacidad del conductor y su protección", {"Ib": f"{amps:.4f} A", "I_table": f"{table} A", "In": f"{breaker} A"})
    return {"installed_va": round(general), "demand_va": round(demand), "volts": volts, "amps": round(amps, 2), "awg": awg, "ampacity": table, "breaker": breaker, "drop_pct": round(val(drop["delta_V_pct"]), 3), "length_m": length}


def _water(run: Run, plan: dict) -> dict:
    s = run.spec
    people = 2 * s["bedrooms"] + 1
    daily = people * 200
    flow = 0.45  # L/s of the pump that fills the roof tank
    rise = s["levels"] * (s["height"] + 0.25) + 1.5
    pipe = round(plan["depth"] + rise, 1)
    h = run.calc("hazen_williams", "Pérdida en la tubería de la cisterna al tinaco", {"Q": f"{flow} L/s", "D": "19 mm", "L": f"{pipe:g} m", "C": 150})
    drain = run.calc("manning", "Capacidad del drenaje de 4 pulgadas al 2 %", {"section": "circular_full", "D": "100 mm", "n": 0.009, "S": 0.02})
    capacity, peak = val(drain["discharge"]) * (1000 if drain["discharge"]["unit"] == "m^3/s" else 1), round(1.5 * min(s["bathrooms"], 2) + 0.5, 2)
    if peak > capacity:
        run.alert("alta", "Drenaje insuficiente", f"{peak} L/s contra {capacity:.1f} L/s.")
    if daily * 2 > 1100 + 2800:
        run.alert("media", "Reserva de agua", f"Dos días de consumo son {daily * 2:,} L y el sistema guarda 3,900 L. Considera una cisterna mayor.")
    return {"people": people, "daily_l": daily, "stored_l": 3900, "pump_head_m": round(rise + val(h["head_loss"]) * 1.15, 2), "drain_capacity_ls": round(capacity, 2), "drain_peak_ls": peak}


WALLS = {"block": [("Aplanado interior", 0.015, 0.72), ("Block de concreto hueco", 0.15, 0.90), ("Aplanado exterior", 0.015, 0.72)],
         "tabique": [("Aplanado interior", 0.015, 0.72), ("Tabique rojo", 0.14, 0.81), ("Aplanado exterior", 0.015, 0.72)],
         "block_aislado": [("Aplanado interior", 0.015, 0.72), ("Block de concreto hueco", 0.15, 0.90), ("Poliestireno", 0.025, 0.04), ("Aplanado exterior", 0.015, 0.72)]}


def _envelope(run: Run) -> dict:
    o = run.calc("heat_conduction", "Flujo de calor por m² de muro con 10 °C de diferencia", {"geometry": "plane", "T_in": "24 degC", "T_out": "34 degC", "area": "1 m^2",
                 "layers": [{"name": n, "thickness": f"{t} m", "k": f"{k} W/(m*K)"} for n, t, k in WALLS[run.spec["wall"]]], "h_in": "8.1 W/(m^2*K)", "h_out": "13 W/(m^2*K)"})
    return {"U": round(val(o["U_ref_area"]), 3), "flux_w_m2": round(abs(val(o["Q"])), 2)}


length = lambda w: abs(w["x2"] - w["x1"]) + abs(w["y2"] - w["y1"])


def _quantities(run: Run, plan: dict, slab: dict, base: dict) -> dict:
    s, foot, n = run.spec, plan["footprint"], plan["levels"]
    bearing = sum(length(w) for w in plan["walls"] if w["bearing"] and w["level"] == 1)
    light = sum(length(w) for w in plan["walls"] if not w["bearing"] and w["level"] == 1)
    total = sum(length(w) for w in plan["walls"])
    openings = lambda kinds: sum(o["w"] * o["h"] for o in plan["openings"] if o["kind"] in kinds)
    windows, doors = openings(("ventana",)), openings(("puerta", "puerta principal"))
    outside = sum(length(w) for w in plan["walls"] if w["exterior"]) * s["height"]
    count = sum(math.ceil(length(w) / 3.0) + (1 if w["exterior"] else 0) for w in plan["walls"])
    beam_b, beam_h = base["beam"]
    stair = 0.0 if n == 1 else (s["height"] + 0.25) * 0.62
    elements = [{"name": "Zapata corrida", "kind": "box", "length": f"{bearing:.4f} m", "width": f"{base['width']:.2f} m", "height": f"{base['thickness']:.2f} m"},
                {"name": "Contratrabe", "kind": "box", "length": f"{bearing + light:.4f} m", "width": f"{beam_b} m", "height": f"{beam_h} m"},
                {"name": "Firme", "kind": "box", "length": f"{plan['width']:.4f} m", "width": f"{plan['depth']:.4f} m", "height": "0.10 m"},
                {"name": "Castillos", "kind": "box", "length": "0.15 m", "width": "0.15 m", "height": f"{s['height']} m", "count": count},
                {"name": "Dalas y cerramientos", "kind": "box", "length": f"{total:.4f} m", "width": "0.15 m", "height": "0.15 m"},
                {"name": "Losas" if s["roof"] == "maciza" else "Capa de compresión", "kind": "box", "length": f"{plan['width']:.4f} m", "width": f"{plan['depth']:.4f} m",
                 "height": f"{slab['thickness_cm'] / 100 if s['roof'] == 'maciza' else 0.055:.3f} m", "count": n}]
    o = run.calc("material_quantities", "Volúmenes de concreto y cimbra", {"elements": elements, "density": "2400 kg/m^3"})
    vol = {e["name"]: val(e["volume"]) for e in o["elements"]}
    form = {e["name"]: val(e["formwork_sides"]) for e in o["elements"]}
    ties = count * s["height"] + total
    foundation = vol["Zapata corrida"] + vol["Contratrabe"]
    excavation = bearing * (base["width"] + 0.2) * base["depth"] + light * 0.45 * 0.5
    # footing: #3 every 20 cm across and three along; tie beam: four #3 and stirrups; stair by its volume
    steel = bearing * (base["width"] / 0.20 + 3) * 0.557 + (bearing + light) * (4 * 0.557 + 0.9 / 0.20 * 0.249) + slab["steel_kg_m2"] * foot * n + stair * 90
    wall_area = total * s["height"] - windows - doors - count * 0.15 * s["height"] * 0.6
    floor = sum(r["area"] for r in plan["rooms"] if r["kind"] != "escalera")
    outlets = sum({"pasillo": 2, "bano": 2, "lavado": 3, "cocina": 6, "escalera": 1, "sala_comedor": 8, "sala": 6, "comedor": 4}.get(r["kind"], 5) for r in plan["rooms"])
    plaster = 2 * (total * s["height"] - windows - doors)
    q = {"built": s["area"], "footprint": foot, "excavation": excavation, "footing_area": bearing * base["width"], "foundation_concrete": foundation, "foundation_formwork": form["Contratrabe"] + form["Zapata corrida"],
         "steel": steel, "backfill": max(0.0, excavation - foundation - bearing * base["width"] * 0.05), "wall_area": wall_area, "ties": ties, "columns": count, "slab_area": foot * n - (0 if n == 1 else plan["column_width"] * 2.1),
         "stair_concrete": stair, "facade_area": outside - windows, "plaster_area": plaster, "roof_area": foot, "floor_area": floor, "paint_area": plaster + floor, "outlets": outlets, "fixtures": 3 * s["bathrooms"] + 4,
         "drain_length": plan["depth"] + 4 + 2.5 * (n - 1), "manholes": 2 + int(plan["depth"] > 10), "window_area": windows, "doors": sum(o["kind"] == "puerta" for o in plan["openings"]), "wall_length": total, "bearing_length": bearing,
         "concrete_total": sum(vol.values()) + stair}
    return {k: round(v, 4) for k, v in q.items()}


def _budget(run: Run, rows: list, weeks: float, table: dict) -> dict:
    items = []
    for row in rows:
        cid, chapter, text, unit, amount, *_ = row
        o = run.calc("apu_matrix", f"Precio unitario: {text}", costs.matrix(row, run.spec, table))
        price, qty = costs.money(o["rounded"]["unit_price_before_tax"] if isinstance(o.get("rounded"), dict) else o["unit_price_before_tax"]), costs.money(amount)
        cat = {k: float(v) for k, v in o["by_category"].items()}
        items.append({"id": cid, "chapter": chapter, "text": text, "unit": unit, "quantity": float(qty), "price": float(price), "amount": float(costs.money(price * qty)), "direct": float(o["direct"]),
                      "labor": cat["labor"], "materials": cat["materials"], "matrix": [{"name": i["description"], "unit": {"day": "jornada", "lump": "global"}.get(i["unit"], i["unit"]), "quantity": float(i["quantity"]), "price": float(i["unit_price"]), "cost": float(i["cost"]),
                      "group": i["category"]} for i in o["items"]], "calc": len(run.calcs)})
    price, qty = costs.money(table["campo_semana"]["price"]), costs.money(weeks)
    items.append({"id": "campo", "chapter": "Gastos de campo", "text": "Residencia, almacén y gastos de campo", "unit": "semana", "quantity": float(qty), "price": float(price), "amount": float(costs.money(price * qty)), "direct": float(price),
                  "labor": 0.0, "materials": 0.0, "matrix": [], "calc": None})
    chapters: dict = {}
    for i in items:
        chapters[i["chapter"]] = chapters.get(i["chapter"], costs.Decimal(0)) + costs.money(i["amount"])
    total = sum(chapters.values(), costs.Decimal(0))
    return {"items": items, "chapters": [{"name": k, "amount": float(v), "share": round(float(v / total), 6)} for k, v in sorted(chapters.items(), key=lambda x: -x[1])], "total": float(total), "per_m2": round(float(total) / run.spec["area"], 2),
            "currency": "MXN"}


def _validate(run: Run, plan, found, budget, plan_time, rows, table) -> tuple[list, list]:
    s, checks = run.spec, []
    add = lambda state, title, detail, by="AEGIS": checks.append({"state": state, "title": title, "detail": detail, "by": by})
    for state, title, detail in layout.review(plan, s):
        add(state, title, detail, "Reglas de planta")
        if state != "ok":
            run.alert("alta" if state == "falla" else "media", title, detail)
    failed = [c for c in run.calcs if c["failed"]]
    add("falla" if failed else "ok", "Seis puertas de AEGIS", f"{len(run.calcs)} cálculos revisados" + (f"; fallan {', '.join(c['purpose'] for c in failed)[:160]}" if failed else ", ninguno rechazado"))
    for c in failed:
        run.alert("alta", c["purpose"], c["failed"][0])
    total, supplies, labor, _ = costs.second_route(rows, s, table, float(costs.money(plan_time["weeks"])))
    gap = abs(total - budget["total"]) / budget["total"]
    add("ok" if gap < 1e-3 else "falla", "Presupuesto por explosión de insumos", f"{total:,.2f} por insumos y {budget['total']:,.2f} por precios unitarios; diferencia de {gap * 100:.4f} % por redondeo a centavos", "Segunda ruta")
    again = schedule.longest_path(plan_time["activities"])
    add("ok" if again == plan_time["days"] else "falla", "Duración por la cadena más larga", f"{again} días contra {plan_time['days']} de la ruta crítica", "Segunda ruta")
    polygon = abs(sum(r["w"] * r["d"] for r in plan["rooms"] if r["level"] == 1) - plan["footprint"])
    slab_dry = found["quantities"]["footprint"] * 0.10
    firm = next(val(e["volume"]) for c in run.calcs if c["calc"] == "material_quantities" for e in c["outputs"]["elements"] if e["name"] == "Firme")
    add("ok" if abs(firm - slab_dry) < 0.01 and polygon < 0.01 else "falla", "Volumen del firme", f"{firm:.3f} m³ por elementos y {slab_dry:.3f} m³ por superficie", "Segunda ruta")
    f = found["foundation"]
    add("ok" if f["pressure_kpa"] <= f["allowable_kpa"] else "falla", "Presión sobre el terreno", f"{f['pressure_kpa']:.1f} kPa de {f['allowable_kpa']:g} kPa admisibles")
    legal, source, _ = prices.LEGAL["oficial_2027"]
    general, source2, _ = prices.LEGAL["general_2027"]
    low = table["jornal_oficial"]["price"] < legal or table["jornal_ayudante"]["price"] < general
    add("falla" if low else "ok", "Salarios contra el mínimo legal", f"oficial {table['jornal_oficial']['price']:,.2f} y ayudante {table['jornal_ayudante']['price']:,.2f} por jornada; mínimos {legal:,.2f} y {general:,.2f}. {source}")
    if low:
        run.alert("alta", "Salario por debajo del mínimo", f"El mínimo es de {legal:,.2f} para un oficial y {general:,.2f} general por jornada.")
    ref, text, _ = prices.LEGAL["imss_medio" if s["finish"] == "medio" else "imss_social"]
    mine = labor / s["area"]
    add("ok" if mine >= ref else "aviso", "Mano de obra contra la referencia del IMSS", f"{mine:,.2f} por m² en este presupuesto y {ref:,.2f} de referencia. {text}")
    (lo, hi), text, _ = prices.LEGAL["m2_economica"]
    inside = lo <= budget["per_m2"] <= hi
    add("ok" if inside or s["finish"] == "medio" else "aviso", "Costo por m² contra el mercado", f"{budget['per_m2']:,.2f} por m²; referencia {lo:,.0f} a {hi:,.0f}. {text}" + (" La referencia es para acabados económicos." if s["finish"] == "medio" else ""))
    if s["budget"]:
        left = s["budget"] - budget["total"]
        add("ok" if left >= 0 else "falla", "Presupuesto disponible", f"{'sobran' if left >= 0 else 'faltan'} {abs(left):,.2f} MXN")
        if left < 0:
            run.alert("alta", "El costo supera tu presupuesto", f"Faltan {-left:,.2f} MXN. En Scenario Lab puedes buscar una alternativa más barata.")
    soft = sum(i["quantity"] * i["price"] for i in _supplies(supplies, table) if i["basis"] == prices.ASSUMED)
    all_ = sum(i["quantity"] * i["price"] for i in _supplies(supplies, table)) or 1
    share = soft / all_
    add("aviso" if share > 0.25 else "ok", "Precios sin fuente publicada", f"{share * 100:.0f} % del costo de materiales usa precios supuestos por HORUS. Cotízalos y escríbelos en el proyecto.", "THEMIS")
    return checks, _supplies(supplies, table)


def _supplies(supplies: dict, table: dict) -> list:
    return sorted(({"key": k, "name": table[k]["name"], "unit": table[k]["unit"], "quantity": round(q, 3), "price": table[k]["price"], "amount": round(q * table[k]["price"], 2), "basis": table[k]["basis"], "source": table[k]["source"],
                    "url": table[k]["url"], "date": table[k]["date"]} for k, q in supplies.items()), key=lambda i: -i["amount"])


# ---------------------------------------------------------------- the modules: what each task does with what the others left in `got`
def _task_requirements(run: Run, got: dict):
    spec, origins = run.spec, run.origins
    needs = [{"key": k, "label": v[0], "value": spec[k], "unit": v[1], "origin": origins.get(k, "supuesto") if spec[k] is not None else "falta"} for k, v in FIELDS.items()]
    needs += [{"key": k, "label": label, "value": options[spec[k]], "unit": "", "origin": origins.get(k, "supuesto")} for k, (label, options, _) in CHOICES.items()]
    needs.append({"key": "place", "label": "Ubicación", "value": spec["place"] or None, "unit": "", "origin": origins.get("place", "supuesto") if spec["place"] else "falta"})
    got["requirements"] = needs
    open_, known = [n for n in needs if n["origin"] == "falta"], sum(n["origin"] in ("texto", "tuyo") for n in needs)
    run.hand("plan", f"{len(needs)} requisitos, {known} dados por ti")
    if open_:
        run.alert("baja", "Datos sin definir", ", ".join(n["label"].lower() for n in open_) + ".")
    return f"{len(needs)} requisitos: {known} tuyos, {len(needs) - known - len(open_)} supuestos, {len(open_)} sin definir"


def _task_order(run: Run, _got: dict):
    spec = run.spec
    run.hand("plano", f"Vivienda de {spec['area']:g} m² en {spec['levels']} {'nivel' if spec['levels'] == 1 else 'niveles'}")
    return f"{len(TASKS)} tareas para {len({t[0] for t in TASKS.values()})} especialistas"


def _task_plan(run: Run, got: dict):
    spec = run.spec
    plan = got["plan"] = layout.build(spec)
    run.hand("losa", f"Claro crítico de {plan['span']:.2f} m")
    run.hand("cimentacion", "Ejes de muros de carga")
    run.hand("electrica", f"{len(plan['rooms'])} locales")
    run.hand("hidraulica", f"{spec['bathrooms']} {'baño' if spec['bathrooms'] == 1 else 'baños'}")
    run.hand("envolvente", CHOICES["wall"][1][spec["wall"]])
    return f"Planta de {plan['width']:.2f} × {plan['depth']:.2f} m con {len(plan['rooms'])} locales, {len(plan['walls'])} muros y {len(plan['openings'])} vanos"


def _task_slab(run: Run, got: dict):
    slab = got["design"]["slab"] = _slab(run, got["plan"])
    run.hand("cimentacion", f"{sum(r['service'] for r in slab['levels']):.2f} kPa de carga de servicio")
    run.hand("cantidades", f"Losa de {slab['thickness_cm']:g} cm")
    return f"{CHOICES['roof'][1][run.spec['roof']]} de {slab['thickness_cm']:g} cm; momento último de {max(r['Mu'] for r in slab['levels']):.2f} kN·m por metro"


def _task_foundation(run: Run, got: dict):
    base = got["design"]["foundation"] = _foundation(run, got["plan"], got["design"]["slab"])
    run.hand("cantidades", f"Zapata de {base['width']:.2f} m")
    return f"Zapata corrida de {base['width']:.2f} × {base['thickness']:.2f} m, al {base['use'] * 100:.0f} % de la capacidad del suelo"


def _task_electric(run: Run, got: dict):
    e = got["design"]["electric"] = _electric(run, got["plan"])
    run.hand("cantidades", f"Alimentador calibre {e['awg']}, {e['length_m']:g} m")
    return f"{e['demand_va']:,} VA demandados, {e['amps']:.1f} A, cobre calibre {e['awg']} con {e['drop_pct']:.2f} % de caída"


def _task_water(run: Run, got: dict):
    w = got["design"]["water"] = _water(run, got["plan"])
    run.hand("cantidades", f"Consumo de {w['daily_l']:,} L al día")
    return f"{w['daily_l']:,} L al día para {w['people']} personas; bomba para {w['pump_head_m']:.1f} m de carga"


def _task_envelope(run: Run, got: dict):
    got["design"]["envelope"] = _envelope(run)
    return f"Transmitancia de {got['design']['envelope']['U']:.2f} W/m²K"


def _task_quantities(run: Run, got: dict):
    q = got["design"]["quantities"] = _quantities(run, got["plan"], got["design"]["slab"], got["design"]["foundation"])
    rows = got["rows"] = costs.catalogue(run.spec, got["design"])
    run.hand("programa", f"{len(rows)} conceptos con cantidad y rendimiento")
    run.hand("presupuesto", f"{q['concrete_total']:.1f} m³ de concreto y {q['steel']:,.0f} kg de acero")
    return f"{q['concrete_total']:.1f} m³ de concreto, {q['steel']:,.0f} kg de acero y {q['wall_area']:.0f} m² de muro"


def _task_schedule(run: Run, got: dict):
    time_ = got["schedule"] = schedule.build(got["rows"], run.spec)
    run.hand("presupuesto", f"{time_['weeks']:.1f} semanas de gastos de campo")
    return f"{time_['days']} días hábiles, {time_['weeks']:.1f} semanas, con {sum(a['critical'] for a in time_['activities'])} actividades críticas"


def _task_budget(run: Run, got: dict):
    budget = got["budget"] = _budget(run, got["rows"], got["schedule"]["weeks"], got["prices"])
    run.hand("validacion", f"Total de {budget['total']:,.2f} MXN")
    return f"{len(budget['items'])} conceptos, {budget['total']:,.2f} MXN sin IVA"


def _task_validation(run: Run, got: dict):
    checks, got["supplies"] = _validate(run, got["plan"], got["design"], got["budget"], got["schedule"], got["rows"], got["prices"])
    got["checks"] = checks
    bad, warn = sum(c["state"] == "falla" for c in checks), sum(c["state"] == "aviso" for c in checks)
    return f"{len(checks) - bad - warn} de {len(checks)} comprobaciones correctas" + (f", {warn} avisos" if warn else "") + (f", {bad} fallas" if bad else ""), "warn" if bad or warn else "done"


def _said(run: Run, made: dict, text: str):
    """A module of V9 checks what it made by a second route; a check that fails is an alert of the project."""
    for c in made["checks"]:
        if c["state"] != "ok":
            run.alert("alta", c["title"], c["detail"])
    return text, "done" if all(c["state"] == "ok" for c in made["checks"]) else "warn"


def _task_cash(run: Run, got: dict):
    flow = got["cashflow"] = cashflow.build(got["budget"], got["schedule"])
    return _said(run, flow, f"{len(flow['weeks'])} semanas; la de mayor gasto es la {flow['peak']['n']}, con {flow['peak']['amount']:,.2f} MXN")


def _task_single_line(run: Run, got: dict):
    line = got["single_line"] = singleline.build(run, run.spec, got["design"]["electric"])
    return _said(run, line, f"{len(line['circuits'])} circuitos con interruptor principal de {line['main']['breaker']} A")


def _task_elevations(run: Run, got: dict):
    drawn = got["elevations"] = elevations.build(run.spec, got["plan"], got["design"])
    return _said(run, drawn, f"{len(drawn['facades'])} fachadas y {len(drawn['sections'])} cortes de {drawn['height']:.2f} m de altura")


def _task_takeoff(run: Run, got: dict):
    made = got["takeoff"] = takeoff.build(run.spec, got["plan"], got["design"], got["budget"], got["schedule"]["weeks"])
    return _said(run, made, f"{made['lines']} renglones para {len(made['items'])} conceptos")


def _task_risk(run: Run, got: dict):
    made = got["risk"] = risk.build(run.spec, run.origins, got, run.alerts, lambda spec: execute(spec, run.origins, light=True))
    top = sum(i["level"] in ("crítico", "alto") for i in made["items"])
    return _said(run, made, f"{len(made['items'])} riesgos, {top} altos o críticos; reserva sugerida de {made['reserve']:,.2f} MXN")


WORK = {"requisitos": _task_requirements, "plan": _task_order, "plano": _task_plan, "losa": _task_slab, "cimentacion": _task_foundation, "electrica": _task_electric, "hidraulica": _task_water,
        "envolvente": _task_envelope, "cantidades": _task_quantities, "programa": _task_schedule, "presupuesto": _task_budget, "validacion": _task_validation,
        "flujo": _task_cash, "unifilar": _task_single_line, "fachadas": _task_elevations, "generadores": _task_takeoff, "riesgos": _task_risk}


def order(tasks: dict) -> list:
    """The tasks so that each one comes after what it needs; among the ones that are ready, the first declared goes first."""
    out, left = [], dict(tasks)
    while left:
        ready = next((t for t, (_, _, after, _) in left.items() if all(a in out for a in after)), None)
        if ready is None:
            raise ValueError(sorted(left))  # they wait for each other, or for a task that does not exist
        out.append(ready)
        del left[ready]
    return out


def execute(spec: dict, origins: dict | None = None, emit=None, light: bool = False) -> dict:
    """The whole project. origins: {field: "texto" | "tuyo" | "supuesto"}. light: without the modules that a comparison does not need."""
    spec = normal(spec)
    run = Run(spec, emit, origins)
    got = {"design": {}, "prices": prices.table(spec["prices"])}
    for tid in order(TASKS):
        if light and tid in OPTIONAL:
            continue
        run.begin(tid)
        try:
            said = WORK[tid](run, got)
        except layout.LayoutError as exc:
            run.end(str(exc), "failed")
            raise
        run.end(*(said if isinstance(said, tuple) else (said,)))
    return {"spec": spec, "requirements": got["requirements"], "plan": got["plan"], "design": got["design"], "schedule": got["schedule"], "budget": got["budget"], "supplies": got["supplies"], "checks": got["checks"],
            **{k: got[k] for k in ("cashflow", "single_line", "elevations", "takeoff", "risk") if k in got},
            "alerts": sorted(run.alerts, key=lambda a: ("alta", "media", "baja").index(a["level"])),
            "tasks": run.tasks, "handoffs": run.handoffs, "calcs": run.calcs, "assumptions": ASSUMPTIONS, "disclaimer": DISCLAIMER, "ms": run.now(),
            "prices": got["prices"], "summary": summary(spec, got["plan"], got["design"], got["budget"], got["schedule"], got["checks"])}


def summary(spec, plan, found, budget, time_, checks) -> dict:
    q = found["quantities"]
    return {"total": budget["total"], "per_m2": budget["per_m2"], "days": time_["days"], "weeks": time_["weeks"], "area": spec["area"], "levels": spec["levels"], "concrete_m3": round(q["concrete_total"], 2), "steel_kg": round(q["steel"], 1),
            "wall_m2": round(q["wall_area"], 1), "U": found["envelope"]["U"], "span": plan["span"], "footing": found["foundation"]["width"], "failed": sum(c["state"] == "falla" for c in checks), "warnings": sum(c["state"] == "aviso" for c in checks),
            "passed": sum(c["state"] == "ok" for c in checks), "checks": len(checks)}
