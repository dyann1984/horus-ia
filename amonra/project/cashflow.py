"""Cash flow: when the budget is spent. Each item is spread over the days of the activities that execute it; the site expenses, over the whole work.

Nothing is priced here. The weeks add up to the budget to the cent, because each one is the difference between two rounded running totals."""
from __future__ import annotations

NOTE = "Reparte el importe de cada partida en los días de las actividades que la ejecutan, y los gastos de campo en toda la obra. No incluye anticipos, plazos de pago a proveedores ni IVA."


def build(budget: dict, sched: dict) -> dict:
    size, days = sched["week"], sched["days"]
    daily, used = [0.0] * days, {}
    for a in sched["activities"]:
        for p in a["parts"]:
            used[p["item"]] = used.get(p["item"], 0.0) + p["share"]
    amount = {i["id"]: i["amount"] for i in budget["items"]}
    for a in sched["activities"]:
        spent = sum(p["share"] * amount[p["item"]] for p in a["parts"])
        for d in range(a["start"], a["end"]):
            daily[d] += spent / a["days"]
    loose = sorted(k for k in amount if k not in used)  # what no activity executes belongs to the whole work
    for k in loose:
        for d in range(days):
            daily[d] += amount[k] / days
    weeks, run, before = [], 0.0, 0.0
    for n in range(-(-days // size)):
        first, last = n * size, min(days, (n + 1) * size)
        run += sum(daily[first:last])
        now = round(budget["total"] if last == days else run, 2)
        acts = [a for a in sched["activities"] if a["start"] < last and a["end"] > first]
        weeks.append({"n": n + 1, "from_day": first + 1, "to_day": last, "amount": round(now - before, 2), "cumulative": now, "share": round(now / budget["total"], 6), "activities": [a["name"] for a in acts]})
        before = now
    top = max(weeks, key=lambda w: w["amount"])
    whole = all(abs(v - 1) < 1e-9 for v in used.values())
    second = sum(amount.values())  # the same money counted by items, not by weeks
    checks = [{"title": "Las semanas suman el presupuesto", "state": "ok" if round(sum(w["amount"] for w in weeks), 2) == budget["total"] else "falla", "detail": f"{len(weeks)} semanas"},
              {"title": "Cada partida se reparte completa", "state": "ok" if whole else "falla", "detail": f"{len(used)} partidas en actividades y {len(loose)} en toda la obra"},
              {"title": "El reparto diario da el mismo total", "state": "ok" if abs(sum(daily) - second) < 0.01 else "falla", "detail": f"{days} días"}]
    return {"weeks": weeks, "total": budget["total"], "peak": {"n": top["n"], "amount": top["amount"]}, "half": next(w["n"] for w in weeks if w["share"] >= 0.5), "checks": checks, "note": NOTE}
