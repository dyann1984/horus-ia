"""MIDAS: cost engineering (APU with productivity, life-cycle cost, alternatives).

Exact decimal arithmetic (60 significant digits). Prices, wages, productivity
rates, discount and escalation rates are always task inputs.
"""
from __future__ import annotations

import math
from decimal import Decimal, localcontext

from horus_core import ApuError, amount, calculate_apu
from ptah import ratios
from ptah.base import Inputs, PtahError, sub
from ptah.result import CalcResult, record_inputs

PREC = 60


def _d(value, name, pct=False) -> Decimal:
    if pct:
        return ratios.percent(value, name)
    try:
        return amount(value, name)
    except ApuError as exc:
        raise PtahError(str(exc)) from exc


TOP_PCT = ("discount_pct", "escalation_pct", "minor_tools_pct", "indirect_pct", "financing_pct", "profit_pct")
NESTED_PCT = {"materials": ("waste_pct",), "alternatives": ("escalation_pct",)}


def normalized(raw):
    """A copy of `raw` with every percent field as a plain percent string, the readings, and the sources.

    The calculation, the recorded inputs and the AEGIS audit then all use the same reading (ptah/ratios.py).
    """
    if not isinstance(raw, dict):
        return raw, [], {}
    out, notes, sources = dict(raw), [], {}

    def one(value, where):
        if isinstance(value, dict) and value.get("source") is not None:
            sources[where] = value["source"]
        pct, how = ratios.parse(value, where)
        if how != "bare number >= 1 read as percent":
            notes.append(f"{where}: {how}")
        return _s(pct)

    for k in TOP_PCT:
        if out.get(k) is not None:
            out[k] = one(out[k], k)
    for group, fields in NESTED_PCT.items():
        if isinstance(out.get(group), list):
            rows = []
            for n, row in enumerate(out[group]):
                if isinstance(row, dict):
                    row = dict(row)
                    for f in fields:
                        if row.get(f) is not None:
                            row[f] = one(row[f], f"{group}[{n}].{f}")
                rows.append(row)
            out[group] = rows
    return out, notes, sources


def with_readings(fn):
    """Runs a MIDAS calculator on normalized percent inputs and states how each was read."""
    def run(raw):
        norm, notes, sources = normalized(raw)
        r = fn(norm)
        r.assumptions += [f"percent input read as {n}" for n in notes]
        for k, src in sources.items():
            if k in r.inputs and ratios_source_ok(src):
                r.inputs[k]["source"] = src
        return r
    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


def ratios_source_ok(src) -> bool:
    from ptah.result import stated_source
    return stated_source(src)


def _s(d: Decimal) -> str:
    return format(d.normalize(), "f") if d == d.to_integral_value() else format(d, "f")


def _m(d: Decimal) -> str:
    """Money output of discounted sums: 10 decimal places (exact sums are non-terminating)."""
    return format(d.quantize(Decimal("1e-10")), "f")


@with_readings
def apu_matrix(raw) -> CalcResult:
    """Unit-price analysis from materials, equipment and labour with a crew productivity."""
    i = Inputs(raw)
    out_unit = str(i.get("output_unit") or "").strip()
    if not out_unit:
        raise PtahError("output_unit is required (the unit the price is for, e.g. m3)")
    prod = i.get("productivity")
    if not isinstance(prod, dict) or "value" not in prod or prod.get("per") not in ("hour", "day"):
        raise PtahError("productivity must be {\"value\": output units per period, \"per\": \"hour\" or \"day\"}")
    hpd_raw = i.get("hours_per_day")
    with localcontext() as ctx:
        ctx.prec = PREC
        rend = _d(prod["value"], "productivity")
        if rend == 0:
            raise PtahError("productivity must be greater than zero")
        hpd = _d(hpd_raw, "hours_per_day") if hpd_raw is not None else None
        if hpd is not None and not 0 < hpd <= 24:
            raise PtahError("hours_per_day must be in (0, 24]")

        def per_period(rate_per: str) -> Decimal:
            """Output units produced per rate period."""
            if rate_per == prod["per"]:
                return rend
            if hpd is None:
                raise PtahError("hours_per_day is required when rates and productivity use different periods")
            return rend * hpd if (rate_per == "day" and prod["per"] == "hour") else rend / hpd

        items, cats = [], {"materials": Decimal(0), "equipment": Decimal(0), "labor": Decimal(0), "minor_tools": Decimal(0)}
        for k, m in enumerate(i.items("materials", required=False)):
            mi = sub(m, f"materials[{k}]")
            q = _d(mi.get("quantity"), f"materials[{k}].quantity")
            p = _d(mi.get("unit_price"), f"materials[{k}].unit_price")
            w = _d(mi.get("waste_pct", 0), f"materials[{k}].waste_pct", pct=True)
            qq = q * (1 + w / 100)
            items.append({"description": str(mi.get("description", f"material {k + 1}")), "unit": str(mi.get("unit", "u")),
                          "quantity": _s(qq), "unit_price": _s(p), "category": "materials"})
            cats["materials"] += qq * p
        for cat in ("equipment", "labor"):
            for k, e in enumerate(i.items(cat, required=False)):
                ei = sub(e, f"{cat}[{k}]")
                n = _d(ei.get("quantity", ei.get("workers", 1)), f"{cat}[{k}].quantity")
                rate = _d(ei.get("rate"), f"{cat}[{k}].rate")
                per = ei.get("rate_per")
                if per not in ("hour", "day"):
                    raise PtahError(f"{cat}[{k}].rate_per must be 'hour' or 'day'")
                t = n / per_period(per)  # rate periods per output unit
                items.append({"description": str(ei.get("description", f"{cat} {k + 1}")), "unit": per,
                              "quantity": _s(t), "unit_price": _s(rate), "category": cat})
                cats[cat] += t * rate
        if not items:
            raise PtahError("give at least one of materials, equipment, labor")
        tools_pct = _d(i.get("minor_tools_pct", 0), "minor_tools_pct", pct=True)
        if tools_pct:
            tools = cats["labor"] * tools_pct / 100
            items.append({"description": f"minor tools ({_s(tools_pct)} % of labor)", "unit": "lump",
                          "quantity": "1", "unit_price": _s(tools), "category": "minor_tools"})
            cats["minor_tools"] = tools
        res = calculate_apu(items, i.get("indirect_pct"), i.get("profit_pct"), i.get("financing_pct"),
                            i.get("decimals"))
        direct = Decimal(res["direct"])
        cat_sum = sum(cats.values(), Decimal(0))
    r = CalcResult("apu_matrix", {"output_unit": out_unit, "by_category": {k: _s(v) for k, v in cats.items()},
                                  **{k: res[k] for k in ("direct", "indirect", "financing", "profit",
                                                         "unit_price_before_tax")},
                                  "items": res["items"]},
                   "material = qty (1 + waste) x price; equipment/labour = (units x rate) / productivity; minor tools = "
                   "% of labour; indirect on direct; financing on direct+indirect; profit on direct+indirect+financing",
                   ["Unit-price analysis (APU) practice; exact decimal arithmetic (Python decimal, 60 digits)"],
                   record_inputs(raw, ("output_unit", "productivity", "hours_per_day", "materials", "equipment",
                                       "labor", "minor_tools_pct", "indirect_pct", "financing_pct", "profit_pct")),
                   assumptions=["rates include the charges the task specifies; no tax",
                                "productivity is the crew output that the equipment and labour listed achieve together"],
                   warnings=list(res["warnings"]), uncertainty="Exact arithmetic; accuracy depends on the inputs.")
    if "rounded" in res:
        r.outputs["rounded"] = res["rounded"]
    r.check("phys:categories sum to direct cost", abs(cat_sum - direct) <= Decimal("1e-40") * max(Decimal(1), direct),
            f"{_s(cat_sum)} vs {_s(direct)}")
    r.check("phys:costs non-negative", all(v >= 0 for v in cats.values()))
    r.warnings += [f"unused input '{k}'" for k in i.unused() if k != "decimals"]
    return r


def _pv(i: Inputs, rate: Decimal, years: int, where: str = ""):
    """Present value of one alternative's cash flows (costs positive, salvage negative)."""
    init = _d(i.get("initial", 0), where + "initial")
    annual = _d(i.get("annual", 0), where + "annual")
    esc = _d(i.get("escalation_pct", 0), where + "escalation_pct", pct=True) / 100
    salvage = _d(i.get("salvage", 0), where + "salvage")
    disc = 1 + rate
    pv_ann = sum((annual * (1 + esc) ** (t - 1) / disc ** t for t in range(1, years + 1)), Decimal(0))
    pv_rep = Decimal(0)
    for k, rp in enumerate(i.items("replacements", required=False, max_items=200)):
        ri = sub(rp, f"{where}replacements[{k}]")
        y = ri.n("year", lo=0, hi=years, integer=True)
        pv_rep += _d(ri.get("cost"), f"{where}replacements[{k}].cost") / disc ** y
    pv_salv = salvage / disc ** years
    total = init + pv_ann + pv_rep - pv_salv
    # closed form for the escalating annuity (float, independent check)
    r_, g_, n_ = float(rate), float(esc), years
    if abs(r_ - g_) < 1e-15:
        closed = float(annual) * n_ / (1 + r_)
    else:
        closed = float(annual) / (r_ - g_) * (1 - ((1 + g_) / (1 + r_)) ** n_)
    return {"initial": init, "pv_annual": pv_ann, "pv_replacements": pv_rep, "pv_salvage": pv_salv, "pv": total,
            "closed_annual": closed}


def _crf(rate: Decimal, years: int) -> Decimal:
    if rate == 0:
        return Decimal(1) / years
    f = (1 + rate) ** years
    return rate * f / (f - 1)


@with_readings
def lifecycle_cost(raw) -> CalcResult:
    i = Inputs(raw)
    with localcontext() as ctx:
        ctx.prec = PREC
        rate = _d(i.get("discount_pct"), "discount_pct", pct=True) / 100
        years = i.n("years", lo=1, hi=200, integer=True)
        v = _pv(i, rate, years)
        eac = v["pv"] * _crf(rate, years)
    r = CalcResult("lifecycle_cost", {"present_value": _m(v["pv"]), "equivalent_annual_cost": _m(eac),
                                      "pv_initial": _m(v["initial"]), "pv_annual": _m(v["pv_annual"]),
                                      "pv_replacements": _m(v["pv_replacements"]), "pv_salvage": _m(v["pv_salvage"])},
                   "PV = C0 + sum_t A (1+g)^(t-1)/(1+i)^t + sum R_y/(1+i)^y - S/(1+i)^n; EAC = PV i(1+i)^n/((1+i)^n - 1)",
                   ["ISO 15686-5 (life-cycle costing, buildings and constructed assets)",
                    "Newnan, D.G. et al. Engineering Economic Analysis, Oxford (discounting formulas)"],
                   record_inputs(raw, ("initial", "annual", "escalation_pct", "discount_pct", "years", "replacements",
                                       "salvage")),
                   assumptions=["discounted amounts reported to 10 decimal places", "end-of-year cash flows; constant real or nominal rates as supplied (consistently)",
                                "annual cost in year 1 is 'annual', growing at escalation_pct"],
                   uncertainty="Exact arithmetic; results are sensitive to the discount rate (see compare_alternatives "
                               "for rank stability).")
    r.cross("PV of annual costs", float(v["pv_annual"]), v["closed_annual"], "closed-form escalating annuity", 1e-9,
            1e-9)
    factor = years if rate == 0 else (1 - float(1 + rate) ** -years) / float(rate)
    r.check("phys:EAC x annuity factor = PV", abs(float(eac) * factor - float(v["pv"])) <= 1e-9 * max(1.0, abs(float(v["pv"]))))
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r


@with_readings
def compare_alternatives(raw) -> CalcResult:
    """Ranks alternatives by present value and by a weighted technical-economic score."""
    i = Inputs(raw)
    alts = i.items("alternatives", max_items=50)
    if len(alts) < 2:
        raise PtahError("give at least two alternatives")
    weights = i.get("weights") or {}
    if not isinstance(weights, dict):
        raise PtahError("weights must be an object {criterion: weight}, with 'cost' for the economic part")
    with localcontext() as ctx:
        ctx.prec = PREC
        rate = _d(i.get("discount_pct"), "discount_pct", pct=True) / 100
        years = i.n("years", lo=1, hi=200, integer=True)
        rows = []
        for k, a in enumerate(alts):
            ai = sub(a, f"alternatives[{k}]")
            v = _pv(ai, rate, years, f"alternatives[{k}].")
            scores = ai.get("scores") or {}
            if not isinstance(scores, dict):
                raise PtahError(f"alternatives[{k}].scores must be an object")
            rows.append({"name": str(ai.get("name", f"alternative {k + 1}")), "pv": v["pv"],
                         "eac": v["pv"] * _crf(rate, years),
                         "scores": {str(c): float(_d(s, f"alternatives[{k}].scores.{c}")) for c, s in scores.items()}})
    pvs = [float(rw["pv"]) for rw in rows]
    if min(pvs) <= 0:
        raise PtahError("weighted scoring needs positive present values (costs)")
    crit = sorted({c for rw in rows for c in rw["scores"]})
    w = {c: float(_d(weights.get(c, 0), f"weights.{c}")) for c in crit}
    w_cost = float(_d(weights.get("cost", 1 if not crit else 0), "weights.cost"))
    unknown = sorted(set(weights) - set(crit) - {"cost"})
    tot = w_cost + sum(w.values())
    if tot <= 0:
        raise PtahError("weights must add up to more than zero")
    best = {c: max(rw["scores"].get(c, 0.0) for rw in rows) or 1.0 for c in crit}

    def score(rw, wc):
        rest = sum(w.values())
        scale_other = (1 - wc) / rest if rest else 0.0
        s = wc * min(pvs) / float(rw["pv"])
        return s + sum(scale_other * w[c] * rw["scores"].get(c, 0.0) / best[c] for c in crit)

    wc_norm = w_cost / tot
    for rw in rows:
        rw["weighted_score"] = score(rw, wc_norm)
    by_pv = sorted(rows, key=lambda rw: rw["pv"])
    by_score = sorted(rows, key=lambda rw: -rw["weighted_score"])
    dominated = []
    for a in rows:
        for b in rows:
            if a is b:
                continue
            if b["pv"] <= a["pv"] and all(b["scores"].get(c, 0) >= a["scores"].get(c, 0) for c in crit) and (
                    b["pv"] < a["pv"] or any(b["scores"].get(c, 0) > a["scores"].get(c, 0) for c in crit)):
                dominated.append({"alternative": a["name"], "dominated_by": b["name"]})
                break
    stability = {f"{wc:.2f}": max(rows, key=lambda rw: score(rw, wc))["name"] for wc in (0.0, 0.25, 0.5, 0.75, 1.0)} \
        if crit else {}
    r = CalcResult("compare_alternatives", {
        "ranking_by_present_value": [{"name": rw["name"], "present_value": _m(rw["pv"]), "eac": _m(rw["eac"])}
                                     for rw in by_pv],
        "ranking_by_weighted_score": [{"name": rw["name"], "score": round(rw["weighted_score"], 9)} for rw in by_score],
        "dominated": dominated, "winner_by_cost_weight": stability,
        "weights_normalised": {"cost": wc_norm, **{c: v / tot for c, v in w.items()}}},
        "score = w_cost min(PV)/PV + sum_c w_c s_c / max(s_c); weights normalised to 1; Pareto dominance on (PV, scores)",
        ["Newnan et al. Engineering Economic Analysis (present-worth comparison)",
         "Triantaphyllou, E. (2000) Multi-Criteria Decision Making Methods (weighted sum model)"],
        record_inputs(raw, ("alternatives", "weights", "discount_pct", "years")),
        assumptions=["same study period and discount rate for every alternative", "technical scores: higher is better, "
                     "on a ratio scale", "cost scored by ratio to the cheapest alternative"],
        uncertainty="Weighted-sum rankings depend on the weights; winner_by_cost_weight shows sensitivity.")
    if unknown:
        r.warnings.append(f"weights for criteria no alternative scores: {', '.join(unknown)}")
    missing = [f"{rw['name']}:{c}" for rw in rows for c in crit if c not in rw["scores"]]
    if missing:
        r.warnings.append(f"missing scores treated as 0: {', '.join(missing[:10])}")
    r.check("phys:scores in [0, 1]", all(0 <= rw["weighted_score"] <= 1 + 1e-12 for rw in rows))
    if math.isclose(float(by_pv[0]["pv"]), float(by_pv[1]["pv"]), rel_tol=0.01):
        r.warnings.append("the two cheapest alternatives are within 1 % in present value")
    r.warnings += [f"unused input '{k}'" for k in i.unused()]
    return r
