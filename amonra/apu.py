"""A unit price as a study: the terms of the job, the cost distribution and the price sensitivity.

PTAH calculates every figure, the sensitivity included: each variation is a new run of the calculator, not an estimate.
The visitor's data are never replaced. What they did not give (wage factor, VAT, amount of work) is said to be missing.
"""
from __future__ import annotations

import re

from amonra import worksheet
from ptah.midas import apu_matrix

STEPS = (-0.20, -0.10, 0.10, 0.20)
GROUPS = (("materials", "Materiales"), ("labor", "Mano de obra"), ("equipment", "Equipo"), ("minor_tools", "Herramienta menor"))
CLOSING = (("indirect", "Indirectos"), ("financing", "Financiamiento"), ("profit", "Utilidad"))
PERIODS = {"hour": "h", "day": "jornada", "lump": "global"}
NUMBER = r"(\d+(?:[.,]\d+)?)"
SAYS = r"\s*(?:\([A-Za-z.]{3,6}\))?\s*(?:de|del|es|al|igual\s+a|[:=(,])?\s*"  # only these may stand between the term and its figure
WAGE = re.compile(r"(?:factor\s+(?:de\s+)?salario\s+real|\bF\.?S\.?R\b\.?|\bFASAR\b)" + SAYS + NUMBER, re.I)
VAT = re.compile(r"\bI\.?V\.?A\b\.?" + SAYS + NUMBER + r"\s*%|" + NUMBER + r"\s*%\s*de\s+I\.?V\.?A\b", re.I)
APPLIED = re.compile(r"(?:incluye[n]?|incluid[oa]s?|integrad[oa]s?)[^;\n]{0,40}(?:salario\s+real|F\.?S\.?R\b|FASAR)|(?:salario\s+real|F\.?S\.?R\b|FASAR)(?:[^.;\n]|\.\d){0,30}(?:\bya\b|inclui|aplicad)", re.I)


def num(v, default=0.0) -> float:
    if v is None or v == "":
        return default
    if isinstance(v, dict):
        v = v.get("value")
    return float(v) if isinstance(v, (int, float)) else float(re.search(r"-?\d+(?:\.\d+)?", str(v).replace(",", "")).group(0))


def terms(text: str) -> dict:
    """What the visitor wrote about the job besides the price itself: currency, wage factor and VAT. Absent terms are None."""
    read = lambda m: float(next(g for g in m.groups() if g).replace(",", ".")) if m else None
    codes = set(worksheet.MONEY.findall(text))
    wage, vat = read(WAGE.search(text)), read(VAT.search(text))
    return {"currency": codes.pop() if len(codes) == 1 else None, "wage_factor": wage if wage and 1 <= wage <= 3 and not APPLIED.search(text) else None,
            "vat_pct": vat if vat is not None and vat <= 100 else None}


def with_wage_factor(inputs: dict, factor: float, given: list[float]) -> tuple[dict, bool]:
    """Real wages from the base wages the visitor wrote. If any wage is not one of theirs, the model
    already changed it: nothing is applied, and that wage is reported as not given."""
    rows = inputs.get("labor") or []
    if not rows or not all(isinstance(r, dict) and any(abs(num(r.get("rate")) - g) < 1e-9 for g in given) for r in rows):
        return inputs, False
    return {**inputs, "labor": [{**r, "rate": round(num(r["rate"]) * factor, 10)} for r in rows]}, True


def amount(job, unit: str) -> float | None:
    """The amount of work as a number of the unit of the price: "120 m²" for "m2" is 120. None when they do not match."""
    if job is None:
        return None
    if isinstance(job, (int, float)) or re.fullmatch(r"[\d.,\s]+", str(job)):
        return num(job) or None
    try:
        plain = lambda t: t.replace("²", "^2").replace("³", "^3")
        return round(worksheet.read(plain(str(job))).to(plain(unit)), 9) or None
    except ValueError:
        m = re.match(r"\s*([\d.,]+)\s*(.+?)\s*$", str(job))
        return num(m.group(1)) if m and m.group(2).lower() == unit.lower() else None


def base_wages(inputs: dict, factor: float) -> dict:
    """The wages as the visitor wrote them, before the factor."""
    return {**inputs, "labor": [{**r, "rate": round(num(r.get("rate")) / factor, 8)} if isinstance(r, dict) else r for r in inputs.get("labor") or []]}


def model(out: dict, raw: dict, job: dict | None = None) -> dict:
    """The figures of the matrix as numbers, with percentages as fractions taken from what PTAH really applied."""
    o, job = out["result"]["outputs"], job or {}
    cost = {k: float(o[k]) for k in ("direct", "indirect", "financing", "profit", "unit_price_before_tax")}
    share = lambda part, base: round(part / base, 12) if base else 0.0
    factor = num(job.get("wage_factor"), 1.0) or 1.0
    items = {k: [i for i in o["items"] if i.get("category") == k] for k, _ in GROUPS}
    materials = [{"name": i["description"], "unit": i["unit"], "quantity": num(m.get("quantity")), "waste": share(float(i["quantity"]), num(m.get("quantity"))) - 1
                  if num(m.get("quantity")) else 0.0, "price": float(i["unit_price"])} for i, m in zip(items["materials"], raw.get("materials") or [])]
    crew = {k: [{"name": i["description"], "unit": PERIODS.get(i["unit"], i["unit"]), "per": i["unit"], "quantity": num(r.get("quantity", r.get("workers", 1))),
                 "price": round(float(i["unit_price"]) / (factor if k == "labor" else 1), 10)} for i, r in zip(items[k], raw.get(k) or [])] for k in ("labor", "equipment")}
    labor = sum(float(i["cost"]) for i in items["labor"])
    for m in materials:
        m["waste"] = round(m["waste"], 10)
    vat = job.get("vat_pct")
    return {"unit": o["output_unit"], "currency": job.get("currency") or "", "yield": num(raw["productivity"]["value"]), "per": raw["productivity"]["per"],
            "hours": num(raw.get("hours_per_day"), 8.0), "hours_given": raw.get("hours_per_day") is not None, "materials": materials, **crew,
            "tools": share(sum(float(i["cost"]) for i in items["minor_tools"]), labor), "indirect_pct": share(cost["indirect"], cost["direct"]),
            "financing_pct": share(cost["financing"], cost["direct"] + cost["indirect"]),
            "profit_pct": share(cost["profit"], cost["direct"] + cost["indirect"] + cost["financing"]),
            "wage_factor": factor, "wage_given": bool(job.get("wage_factor")), "quantity": job.get("quantity"),
            "vat": (vat or 0.0) / 100, "vat_given": vat is not None,
            "cost": cost, "groups": {k: sum(float(i["cost"]) for i in items[k]) for k, _ in GROUPS}, "items": items}


def price(inputs: dict) -> float:
    return float(apu_matrix(inputs).outputs["unit_price_before_tax"])


def _scaled(inputs: dict, group: str, key: str, by: float, only: int | None = None) -> dict:
    return {**inputs, group: [{**r, key: num(r.get(key)) * by} if only in (None, n) else r for n, r in enumerate(inputs.get(group) or [])]}


def variations(inputs: dict) -> list[tuple[str, str, callable]]:
    """(kind, name, inputs for a relative change) of everything whose price or pace may move."""
    out = [("material", str(m.get("description") or f"Material {n + 1}"), lambda d, n=n: _scaled(inputs, "materials", "unit_price", 1 + d, n))
           for n, m in enumerate(inputs.get("materials") or [])]
    if inputs.get("labor"):
        out.append(("labor", "Salarios", lambda d: _scaled(inputs, "labor", "rate", 1 + d)))
    if inputs.get("equipment"):
        out.append(("equipment", "Equipo", lambda d: _scaled(inputs, "equipment", "rate", 1 + d)))
    if inputs.get("labor") or inputs.get("equipment"):
        out.append(("yield", "Rendimiento", lambda d: {**inputs, "productivity": {**inputs["productivity"], "value": num(inputs["productivity"]["value"]) * (1 + d)}}))
    return out


def study(out: dict, inputs: dict) -> dict:
    """Cost distribution and sensitivity of an apu_matrix result, for the page and for the reports."""
    o = out["result"]["outputs"]
    total = float(o["unit_price_before_tax"])
    parts = [(title, float((o.get("by_category") or {}).get(k) or 0)) for k, title in GROUPS] + [(title, float(o[k])) for k, title in CLOSING]
    return {"steps": list(STEPS), "price": total,
            "distribution": [{"name": n, "cost": round(v, 10), "share": round(v / total, 8) if total else 0} for n, v in parts if v],
            "sensitivity": [{"kind": kind, "name": name, "prices": [round(price(change(d)), 10) for d in STEPS]} for kind, name, change in variations(inputs)[:16]]}
