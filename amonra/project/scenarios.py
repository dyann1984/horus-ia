"""HORUS SCENARIO LAB: the same project with other decisions. Each alternative is a complete run, never an estimate."""
from __future__ import annotations

from amonra.project import brief, layout
from amonra.project.run import execute

MAX_VARIANTS = 5
CHANGES = ("area", "levels", "bedrooms", "bathrooms", "height", "wall", "roof", "finish", "crews", "lot_width", "soil_kpa")


def _alternative(name: str, spec: dict, change: dict) -> dict:
    out = {"name": name[:60], "change": change, "summary": None, "error": None, "problems": [], "chapters": []}
    try:
        r = execute({**spec, **change}, light=True)
    except (layout.LayoutError, brief.BriefError) as exc:
        return {**out, "error": str(exc)}
    out.update(summary=r["summary"], chapters=r["budget"]["chapters"], problems=[{k: a[k] for k in ("level", "title", "detail")} for a in r["alerts"] if a["level"] in ("alta", "media")],
               activities=[{k: a[k] for k in ("id", "name", "start", "days", "critical")} for a in r["schedule"]["activities"]])
    return out


def compare(spec: dict, variants: list) -> list:
    """[base, *alternatives]. variants: [{name, change}]."""
    for v in variants:
        bad = set(v["change"]) - set(CHANGES)
        if bad:
            raise brief.BriefError(f"No se puede cambiar en un escenario: {sorted(bad)[0][:40]}")
    return [_alternative("Proyecto actual", spec, {}), *[_alternative(v["name"], spec, v["change"]) for v in variants]]


def describe(change: dict) -> str:
    said = []
    for k, v in change.items():
        if k in brief.CHOICES:
            said.append(brief.CHOICES[k][1][v].lower())
        elif k == "levels":
            said.append("un nivel" if v == 1 else "dos niveles")
        elif k == "crews":
            said.append("una cuadrilla" if v == 1 else f"{v} cuadrillas")
        else:
            said.append(f"{brief.FIELDS[k][0].lower()} {v:g}")
    text = ", ".join(said)
    return text[:1].upper() + text[1:]


def search(spec: dict) -> dict:
    """Every combination of wall, slab, crews and storeys, run one by one. The area, the rooms and the prices stay."""
    base = brief.normal(spec)
    options, tried = [], 0
    for wall in brief.CHOICES["wall"][1]:
        for roof in brief.CHOICES["roof"][1]:
            for levels in (1, 2):
                for crews in (1, 2, 3):
                    tried += 1
                    change = {k: v for k, v in (("levels", levels), ("wall", wall), ("roof", roof), ("crews", crews)) if base[k] != v}
                    r = _alternative(describe(change) if change else "Proyecto actual", base, change)
                    if r["error"]:
                        continue
                    s = r["summary"]
                    options.append({"name": r["name"], "change": change, "total": s["total"], "days": s["days"], "U": s["U"], "per_m2": s["per_m2"],
                                    "feasible": not any(p["level"] == "alta" and p["title"] != "El costo supera tu presupuesto" for p in r["problems"])})
    good = [o for o in options if o["feasible"]]
    for o in options:
        o["front"] = o["feasible"] and not any(p["total"] <= o["total"] and p["days"] <= o["days"] and (p["total"], p["days"]) != (o["total"], o["days"]) for p in good)
    best = {}
    if good:
        lo, hi = min(o["total"] for o in good), max(o["total"] for o in good)
        fast, slow = min(o["days"] for o in good), max(o["days"] for o in good)
        far = lambda o: ((o["total"] - lo) / max(hi - lo, 1e-9)) ** 2 + ((o["days"] - fast) / max(slow - fast, 1e-9)) ** 2
        best = {"cost": min(good, key=lambda o: (o["total"], o["days"])), "time": min(good, key=lambda o: (o["days"], o["total"])), "balance": min(good, key=far)}
    return {"tried": tried, "options": options, "discarded": tried - len(options), "best": best}
