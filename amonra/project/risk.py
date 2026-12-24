"""Risk register of a project: what can go wrong, read from its own data, with its cost and its days calculated again by the engine.

The probability is a judgement and is labelled as one. The effect is not: each risk changes a datum of the project (a price, a yield, the
soil, the duration of an activity) and the difference comes from the same calculation that gave the budget and the programme."""
from __future__ import annotations

import copy
import datetime as dt
import math

from amonra.project import costs, prices, schedule

CHANCE = {1: 0.05, 2: 0.20, 3: 0.40, 4: 0.60, 5: 0.90}
LEVELS = ((20, "crítico"), (10, "alto"), (5, "medio"), (0, "bajo"))
IMPACT = ((0.10, 5), (0.05, 4), (0.02, 3), (0.005, 2), (0.0, 1))  # share of the budget, or of the duration, from which each step begins
NOTE = ("La probabilidad es un criterio de partida de HORUS: del 1 al 5 vale 5, 20, 40, 60 y 90 %. El efecto en costo y días sale de recalcular el proyecto con el cambio indicado. "
        "La reserva sugerida suma probabilidad por costo de los riesgos cuantificados, sin repetir el insumo principal ni el faltante de presupuesto; no está incluida en el presupuesto.")
OPEN_AIR = ("preliminares", "cimentacion", "firme", "muros1", "losa1", "muros2", "losa2", "impermeabilizacion")
MATERIALS_UP, WAGES_UP, SLOWER, SOFTER, WET = 0.10, 0.10, 0.15, 0.70, 0.15
RAIN = range(6, 11)


def _longer(acts: list, days: dict) -> int:
    changed = [{**a, "days": days.get(a["id"], a["days"])} for a in acts]
    return schedule.longest_path(changed)


def _wet_season(spec: dict, time_: dict) -> bool | None:
    """Whether the open-air work falls between June and October. None: the project has no starting date."""
    if not spec.get("start"):
        return None
    first = dt.date.fromisoformat(spec["start"])
    return any(schedule.workday(first, d).month in RAIN for a in time_["activities"] if a["id"] in OPEN_AIR for d in range(a["start"], a["end"]))


def build(spec: dict, origins: dict, got: dict, alerts: list, again) -> dict:
    """again(spec) runs the project with another specification, without this module."""
    budget, time_, rows, table, base = got["budget"], got["schedule"], got["rows"], got["prices"], got["design"]["foundation"]
    total, days, weeks = budget["total"], time_["days"], time_["weeks"]
    week = table["campo_semana"]["price"]
    route = lambda price, r=rows, w=weeks: costs.second_route(r, spec, price, w)[0]
    now, items = route(table), []
    site = lambda more: more / schedule.WEEK * week  # a longer work pays more weeks of site expenses

    def add(rid, title, cause, chance, cost, late, basis, measure, owner, given=None):
        weight = given or max(next(s for f, s in IMPACT if max(cost or 0.0, 0.0) / total >= f), next(s for f, s in IMPACT if max(late or 0, 0) / days >= f))
        score = chance * weight
        items.append({"id": rid, "title": title, "cause": cause, "chance": chance, "impact": weight, "score": score, "level": next(name for least, name in LEVELS if score >= least), "cost": None if cost is None else round(cost, 2), "days": late, "basis": basis, "measure": measure, "owner": owner})

    add("estructura", "Revisión estructural pendiente", "HORUS no calculó sismo ni viento, y la densidad de muros, los refuerzos y el detallado no están definidos.", 5, None, None, "Sin cuantificar: falta el estudio",
        "Contrata el proyecto estructural firmado antes de licitar o excavar.", "Ingeniero estructurista", 5)
    if spec["soil_kpa"] > 40:
        soft = max(40.0, round(spec["soil_kpa"] * SOFTER, 1))
        other = again({**spec, "soil_kpa": soft})
        assumed = origins.get("soil_kpa", "supuesto") == "supuesto"
        add("suelo", "El terreno resiste menos de lo previsto", f"El cálculo usa {spec['soil_kpa']:g} kPa" + (", que es un supuesto sin estudio de suelo." if assumed else ", dato que tú diste."), 3 if assumed else 1, other["budget"]["total"] - total, other["schedule"]["days"] - days,
            f"Proyecto recalculado con {soft:g} kPa: la zapata pasa de {base['width']:.2f} a {other['design']['foundation']['width']:.2f} m", "Encarga un estudio de mecánica de suelos y recalcula con su resultado.", "Ingeniero geotecnista")
    supplies = [(k, p) for k, p in table.items() if not k.startswith("jornal") and k != "campo_semana"]
    dearer = {**table, **{k: {**p, "price": p["price"] * (1 + MATERIALS_UP)} for k, p in supplies}}
    soft_share = sum(i["amount"] for i in got["supplies"] if i["basis"] == prices.ASSUMED) / (sum(i["amount"] for i in got["supplies"]) or 1)
    materials = route(dearer) - now
    add("materiales", "Suben los precios de los materiales", f"El {soft_share * 100:.0f} % del costo de materiales no tiene fuente publicada y la obra dura {weeks:.0f} semanas.", 4 if soft_share > 0.25 else 3, materials, 0, "Presupuesto recalculado con todos los materiales 10 % más caros",
        "Cotiza los insumos principales y fija su precio con anticipo antes de iniciar.", "Compras")
    top = max(got["supplies"], key=lambda i: i["amount"])
    add("insumo", f"Encarece el insumo de mayor peso: {top['name']}", f"Es el {top['amount'] / sum(i['amount'] for i in got['supplies']) * 100:.0f} % del costo de materiales.", 2, route({**table, top["key"]: {**table[top["key"]], "price": top["price"] * 1.2}}) - now, 0,
        "Presupuesto recalculado con ese insumo 20 % más caro", "Pide tres cotizaciones y compara un material equivalente.", "Compras")
    wages = {**table, **{k: {**table[k], "price": table[k]["price"] * (1 + WAGES_UP)} for k in ("jornal_oficial", "jornal_ayudante")}}
    add("salarios", "Sube la mano de obra", "Los salarios del presupuesto " + ("son un supuesto de HORUS." if table["jornal_oficial"]["basis"] == prices.ASSUMED else "son los que tú escribiste."), 3 if table["jornal_oficial"]["basis"] == prices.ASSUMED else 2, route(wages) - now, 0,
        "Presupuesto recalculado con salarios 10 % más altos", "Acuerda destajos por escrito y revisa el factor de salario real.", "Residente de obra")
    slow = [(*r[:8], r[8] * (1 - SLOWER)) if r[0] in costs.MASONRY else r for r in rows]
    late = schedule.build(slow, spec)
    add("rendimiento", "La cuadrilla rinde menos", "Los rendimientos son valores de partida de HORUS, no medidos en tu obra.", 3, route(table, slow, late["weeks"]) - now, late["days"] - days, "Programa y presupuesto recalculados con 15 % menos de rendimiento en albañilería",
        "Mide el rendimiento real en las dos primeras semanas y ajusta cuadrillas.", "Residente de obra")
    wet = _wet_season(spec, time_)
    more = _longer(time_["activities"], {a["id"]: a["days"] + math.ceil(a["days"] * WET) for a in time_["activities"] if a["id"] in OPEN_AIR}) - days
    add("lluvia", "La lluvia detiene los trabajos a la intemperie", {True: "La obra exterior cae entre junio y octubre.", False: "La obra exterior queda fuera de junio a octubre.", None: "El proyecto no tiene fecha de inicio."}[wet], {True: 4, False: 2, None: 3}[wet], site(more), more,
        "Ruta crítica recalculada con 15 % más de días en las actividades a la intemperie; el costo es solo el de campo", "Programa excavación y losas fuera de la temporada de lluvias o prevé cubiertas y bombeo.", "Residente de obra")
    if spec["budget"]:
        left = spec["budget"] - total
        if left < 0.10 * total:
            add("dinero", "El presupuesto no alcanza" if left < 0 else "El presupuesto queda muy justo", f"Tienes {spec['budget']:,.0f} MXN y el costo es de {total:,.0f} MXN, sin IVA.", 5 if left < 0 else 3, max(-left, 0.0), 0, "Diferencia directa entre tu presupuesto y el costo",
                "Busca una alternativa en Scenario Lab o divide la obra en etapas.", "Propietario", 5 if left < 0 else 3)
    serious = [a for a in alerts if a["level"] == "alta" and a["title"] != "El costo supera tu presupuesto"]
    if serious:
        add("tecnico", "Hay fallas técnicas sin resolver", "; ".join(a["title"] for a in serious)[:240], 5, None, None, "Alertas altas de la validación", "Corrige el proyecto y vuelve a calcularlo antes de usar sus cifras.", "Proyectista", 5)
    items.sort(key=lambda i: (-i["score"], -(i["cost"] or 0), i["id"]))
    reserve = sum(CHANCE[i["chance"]] * i["cost"] for i in items if i["cost"] and i["cost"] > 0 and i["id"] not in ("dinero", "insumo"))  # the dearest supply is already among the materials
    # the money of a dearer material, again, from the matrices of the budget instead of the list of supplies
    close = (1 + spec["indirect_pct"] / 100) * (1 + costs.FINANCING / 100) * (1 + spec["profit_pct"] / 100)
    twice = sum(i["materials"] * i["quantity"] for i in budget["items"]) * MATERIALS_UP * close
    same = _longer(copy.deepcopy(time_["activities"]), {})
    checks = [{"title": "Efecto de los materiales por dos rutas", "state": "ok" if abs(twice - materials) <= max(1.0, 2e-3 * materials) else "falla", "detail": f"{materials:,.2f} por insumos y {twice:,.2f} por matrices"},
              {"title": "Los riesgos parten del mismo proyecto", "state": "ok" if same == days and abs(now - total) / total < 1e-3 else "falla", "detail": f"{same} días y {now:,.2f} MXN antes de cada cambio"}]
    return {"items": items, "reserve": round(reserve, 2), "reserve_share": round(reserve / total, 6), "chance": {str(k): v for k, v in CHANCE.items()}, "checks": checks, "note": NOTE}
