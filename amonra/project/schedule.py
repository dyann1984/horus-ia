"""Work programme by the critical path method. Durations come from quantities, yields and crews; six working days a week."""
from __future__ import annotations

import datetime as dt
import math

from amonra.project.costs import MASONRY, pace

WEEK = 6
# id: (name, items of the budget it executes, share per level, [(previous activity, lag in days)])
def network(levels: int) -> list:
    up = levels == 2
    out = [("preliminares", "Preliminares y excavación", ["trazo", "excavacion"], 1, []),
           ("cimentacion", "Cimentación", ["plantilla", "concreto_cimentacion", "acero:0.45"], 1, [("preliminares", 0)]),
           ("firme", "Relleno y firme", ["relleno", "firme"], 1, [("cimentacion", 2)]),
           ("muros1", "Muros y castillos" + (", planta baja" if up else ""), ["muro", "castillo"], 1 / levels, [("firme", 2)]),
           ("losa1", "Losa" + (" de entrepiso" if up else " de azotea"), ["losa", "acero:0.55"], 1 / levels, [("muros1", 0)])]
    last_wall, last_slab = "muros1", "losa1"
    if up:
        out += [("escalera", "Escalera", ["escalera"], 1, [("losa1", 1)]),
                ("muros2", "Muros y castillos, planta alta", ["muro", "castillo"], 0.5, [("losa1", 3)]),
                ("losa2", "Losa de azotea", ["losa", "acero:0.55"], 0.5, [("muros2", 0)])]
        last_wall, last_slab = "muros2", "losa2"
    out += [("instalaciones", "Instalaciones ocultas", ["salida_electrica", "salida_hidraulica", "drenaje", "registros"], 1, [(last_wall, 0)]),
            ("impermeabilizacion", "Impermeabilización", ["impermeabilizacion"], 1, [(last_slab, 14)]),
            ("aplanados", "Aplanados", ["aislante", "aplanado"], 1, [("instalaciones", 0), (last_slab, 12)] + ([("escalera", 0)] if up else [])),
            ("canceleria", "Ventanas y puerta principal", ["ventanas", "puerta_principal"], 1, [("aplanados", 0)]),
            ("pisos", "Pisos", ["piso"], 1, [("aplanados", 2)]),
            ("pintura", "Pintura", ["pintura"], 1, [("aplanados", 7), ("canceleria", 0), ("impermeabilizacion", 0)]),
            ("equipamiento", "Muebles, tablero, tanques y cocina", ["tablero", "agua", "muebles_bano", "cocina"], 1, [("pisos", 1)]),
            ("puertas", "Puertas interiores", ["puertas"], 1, [("pisos", 1), ("pintura", 0)]),
            ("limpieza", "Limpieza y entrega", ["limpieza"], 1, [("puertas", 0), ("equipamiento", 0), ("pintura", 0)])]
    return out


def build(rows: list, spec: dict) -> dict:
    by = {r[0]: r for r in rows}
    acts, at = [], {}
    for aid, name, items, share, before in network(spec["levels"]):
        crew_days, parts = 0.0, []
        for it in items:
            key, _, part = it.partition(":")
            if key not in by:
                continue
            crews = spec["crews"] if key in MASONRY else 1
            f = share * float(part or 1)
            days = by[key][4] * f / (by[key][8] * (pace(spec["crews"]) if key in MASONRY else 1) * crews)
            crew_days += days
            parts.append({"item": key, "share": f, "days": round(days, 3)})
        at[aid] = len(acts)
        acts.append({"id": aid, "name": name, "days": max(1, math.ceil(crew_days - 1e-9)), "parts": parts, "before": [{"id": b, "lag": lag} for b, lag in before]})
    for a in acts:  # the list is in topological order
        a["start"] = max((acts[at[b["id"]]]["end"] + b["lag"] for b in a["before"]), default=0)
        a["end"] = a["start"] + a["days"]
    total = max(a["end"] for a in acts)
    for a in reversed(acts):
        late = min((s["late_start"] - b["lag"] for s in acts for b in s["before"] if b["id"] == a["id"]), default=total)
        a["late_end"], a["late_start"] = late, late - a["days"]
        a["slack"] = a["late_start"] - a["start"]
        a["critical"] = a["slack"] == 0
    if spec.get("start"):
        first = dt.date.fromisoformat(spec["start"])
        for a in acts:
            a["date_start"], a["date_end"] = workday(first, a["start"]).isoformat(), workday(first, a["end"] - 1).isoformat()
    return {"activities": acts, "days": total, "weeks": round(total / WEEK, 2), "months": round(total / WEEK / 4.345, 1), "week": WEEK}


def workday(first: dt.date, n: int) -> dt.date:
    """The date n working days after the first one, resting on Sundays. Holidays are not discounted."""
    while first.weekday() == 6:
        first += dt.timedelta(1)
    d = first
    for _ in range(n):
        d += dt.timedelta(2 if d.weekday() == 5 else 1)
    return d


def longest_path(acts: list) -> int:
    """The duration again, by walking every chain of activities. It does not use the dates of build()."""
    by = {a["id"]: a for a in acts}
    memo: dict = {}

    def until(i):
        if i not in memo:
            memo[i] = by[i]["days"] + max((until(b["id"]) + b["lag"] for b in by[i]["before"]), default=0)
        return memo[i]
    return max(until(i) for i in by)
