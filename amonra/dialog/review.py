"""Compares the prose of a model with what the engine returned: figures, contradictions and the verdict on its evidence."""
from __future__ import annotations

import json
import re

from amonra import i18n, worksheet
from amun.selfcheck import evidence as ptah_evidence
from ptah.units import Quantity, UnitError


def _load(value):
    return json.loads(value) if isinstance(value, str) else value


VALUE = re.compile(r"(?<![\w.])([-+]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*([A-Za-z%°µΩ][\w%°µΩ·*/^²³-]*)")
LATEX = re.compile(r"\\(?:text|mathrm|rm|,|;|:|!|quad|\s)\s*")
AMOUNT = re.compile(r"(?<![\w.,])(\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?:MXN|USD|EUR|COP|CLP|PEN|ARS|BRL|GBP|CAD)\b(?!\s*/)")
# 21 326,09 and 21,326.09 and 0,05: thousands may be spaces or commas, and the decimal sign a comma
NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?: \d{3})+(?!\d)(?:[.,]\d+)?|\d+(?:,\d+)+(?:\.\d+)?)(?![\d])")


def _point(m) -> str:
    """One number with a decimal point and no separators. A single comma before three digits separates thousands, except after 0."""
    n = m.group(0)
    if " " in n:
        return n.replace(" ", "").replace(",", ".")
    parts = n.split(",")
    if "." in n or len(parts) > 2:
        return n.replace(",", "")
    return "".join(parts) if len(parts[1]) == 3 and parts[0] != "0" else ".".join(parts)


def decimal_points(text: str) -> str:
    """LaTeX decimal commas as points: 10{,}125 beside 0{,}2 is 10.125, not ten thousand. In English a comma before three digits groups them."""
    groups = re.findall(r"(\d+)\s*\{,\}\s*(\d+)", text)
    if not groups or (i18n.lang() == "en" and all(len(b) == 3 and a != "0" for a, b in groups)):
        return text
    return re.sub(r"(\d)\s*\{,\}\s*(\d)", r"\1.\2", text)


def _plain(source: str) -> str:
    if "\\" in source:
        source = re.sub(r"\\[dt]?frac\s*\{\\(?:text|mathrm)\{([^{}]+)\}\}\s*\{\\(?:text|mathrm)\{([^{}]+)\}((?:\^\{?\d\}?)?)\}", r"\1/\2\3", source)
        source = source.replace("\\mathbf", "").replace("\\boxed", "")
        source = LATEX.sub(" ", source).replace("\\cdot", "·").replace("\\times", "×").replace("{", "").replace("}", "")
    source = re.sub(r"[\u202f\u00a0\u2009]", " ", source.replace("**", " ").replace("\u2011", "-"))
    source = re.sub(r"(?<=[A-Za-z])\s*·\s*(?=[A-Za-z])", "·", re.sub(r"(?<=[\w)])/\s+(?=[A-Za-z])", "/", source))
    # SI style: a space for the product and a negative power for the quotient, as in "15 kN m⁻¹" and "91.9 kN m"
    source = re.sub(r"(?<=[A-Za-z])[ ·⋅]+([A-Za-z]{1,3})(?:\^\(?-|⁻)([1-4¹²³⁴])\)?", lambda m: "/" + m.group(1) + {"1": "", "¹": ""}.get(
        m.group(2), "^" + m.group(2).translate(str.maketrans("²³⁴", "234"))), source)
    source = re.sub(r"(?<=\d)\s*[×x·]\s*10(?:\^\(?([-+]?\d+)\)?|([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+))", lambda m: "e" + (m.group(1) or m.group(2).translate(
        str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789"))), source)
    source = re.sub(r"\b([kM]?N)[ ⋅](m|mm)\b(?![\w/^²³⁴])", r"\1·\2", source)
    return NUMBER.sub(_point, source)


def _quantities(source: str):
    """(as written, SI value, dimensions) of every number with a physical unit."""
    clean = lambda s: s.replace("·", "*").replace("²", "^2").replace("³", "^3").replace("°", "deg").replace("Ω", "ohm")
    for m in VALUE.finditer(source):
        try:
            q = Quantity(float(m.group(1).replace(",", "")), clean(m.group(2)).rstrip("*/^-"))
        except (UnitError, ValueError, OverflowError):
            continue
        yield m.group(0).strip(), q.si, tuple(q.dims)


def priced(contents: list) -> tuple[list[float], list]:
    """The money amounts of the unit prices already calculated, which PTAH gives as exact text, and their quantities with unit."""
    amounts, measured = [], []
    for c in contents:
        try:
            o = json.loads(c)
            o = o.get("outputs") or o.get("result", {}).get("outputs") or {}
            if "unit_price_before_tax" not in o:
                continue
            amounts += [float(o[k]) for k in ("direct", "indirect", "financing", "profit", "unit_price_before_tax")]
            amounts += [float(v) for v in (o.get("by_category") or {}).values()]
            for i in o.get("items") or []:
                amounts += [float(i["cost"]), float(i["unit_price"])]
                measured += [(si, d) for _, si, d in _quantities("{0:.12g} {1}; {0:.12g} {1}/{2}".format(float(i["quantity"]), i["unit"], o["output_unit"]))]
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return amounts, measured


def mark_given(sheet: dict, text: str, contents: list = ()) -> None:
    """Says of each value of a worksheet whether the visitor or a document gave it. The rest are the model's assumptions."""
    plain = _plain(text)
    known, numbers = [(si, d) for _, si, d in _quantities(plain)], [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", plain)]
    done = [(e["si"], tuple(e["dims"])) for e in ptah_evidence(list(contents)) if e.get("dims") and tuple(e["dims"]) != worksheet.ZERO]
    for v in sheet["values"]:
        q, first = worksheet.read(v["value"]), re.search(r"\d[\d,]*(?:\.\d+)?", v["value"])
        same = lambda a, b: abs(a - b) <= 1e-6 * max(abs(a), abs(b), 1e-12)
        plain_number = q.dims == worksheet.ZERO or worksheet.MONEY.search(v["value"])
        v["given"] = any(d == tuple(q.dims) and same(si, q.si) for si, d in known) or bool(
            plain_number and any(same(n, k) for n in numbers for k in (q.si, float(first.group(0).replace(",", "")) if first else q.si)))
        if not v["given"] and any(d == tuple(q.dims) and abs(si - q.si) <= 1e-3 * abs(q.si) for si, d in done):
            v["given"] = v["earlier"] = True  # the result of a calculation of this same reply
        if not v["given"] and plain_number and first and any(abs(a - float(first.group(0).replace(",", ""))) <= 0.00501 for a in priced(contents)[0]):
            v["given"] = v["earlier"] = True  # a unit price of this same reply, exact or rounded to cents


def grounding(text: str, contents: list, given: str, tol: float = 0.006) -> dict:
    """Which quantities of the reply agree with a PTAH output or were given by the user. A heuristic, not a proof."""
    evid = [e for e in ptah_evidence(contents) if e.get("dims") is not None]
    text, given = _plain(text), _plain(given)
    known = [(e["si"], tuple(e["dims"])) for e in evid] + [(si, d) for _, si, d in _quantities(given)]
    amounts = [e["si"] for e in ptah_evidence(contents) if e.get("dims") in (None, worksheet.ZERO)] + [
        float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", given)]
    money, measured = priced(contents)
    known, amounts = known + measured, amounts + money
    seen, missing = 0, []
    for shown, si, dims in _quantities(text):
        seen += 1
        if not any(d == dims and abs(abs(v) - abs(si)) <= tol * max(abs(v), abs(si), 1e-12) for v, d in known):
            missing.append(shown)
    for m in AMOUNT.finditer(text):
        seen, v = seen + 1, float(re.sub(r"[,\s]", "", m.group(1)))
        if not any(abs(abs(k) - v) <= 1e-3 * max(abs(k), v, 1e-12) for k in amounts):  # money is copied, not measured
            missing.append(m.group(0))
    return {"quantities": seen, "traced": seen - len(missing), "untraced": missing[:12]}


def contradicted(text: str, cards: list, contents: list, given: str) -> list[str]:
    """Figures of the reply that the engine did not return, of a kind that it did return: another stress, another moment. Lengths do not
    count, because a reply may propose a section or name a position."""
    if not cards or cards[-1]["calc"] == "apu_matrix":
        return []
    length = tuple(Quantity(1.0, "m").dims)
    kinds = {tuple(e["dims"]) for e in ptah_evidence(contents) if e.get("dims") and tuple(e["dims"]) not in (worksheet.ZERO, length)}
    loose = set(grounding(text, contents, given)["untraced"])
    return [shown for shown, _, d in _quantities(_plain(text)) if shown in loose and d in kinds]


LIMIT = re.compile(r"admisible|permisible|fluencia|allowable|permissible|yield|\bf[yc]\b", re.I)
DECIMAL = re.compile(r"(?<![\w.])-?\d+\.(\d+)(?![\w.]*\d)")


def math_grounding(text: str, curves: list, given: str) -> dict:
    """Which decimal numbers of a reply about a function agree with its numerical study. Exact forms are not evaluated."""
    known = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", given)]
    for c in curves:
        known += [c["a"], c["b"], *c["roots"], *(v for e in [*c["extrema"], c["min"], c["max"]] for v in (e["x"], e["y"]))]
        known += [c["integral"]] if c["integral"] is not None else []
    seen, missing, text = 0, [], _plain(text)
    for m in DECIMAL.finditer(text):
        seen += 1
        v, rounding = float(m.group(0)), 1.001 * 10 ** -len(m.group(1))  # one unit of the last digit shown
        if not any(abs(abs(v) - abs(k)) <= max(rounding, 1e-6 * abs(k)) for k in known):
            missing.append(m.group(0))
    results = {abs(v) for c in curves for v in [*c["roots"], *(e[k] for e in c["extrema"] for k in "xy"), c["integral"]] if v is not None}
    whole = {float(n) for n in re.findall(r"(?<![\w.^/])\d+(?![\w./^]*\d)", text)}
    seen += sum(any(abs(n - v) < 1e-7 for n in whole) for v in results)  # a whole number only counts when it is a result
    return {"quantities": seen, "traced": seen - len(missing), "untraced": list(dict.fromkeys(missing))[:12]}


def math_facts(curves: list) -> str:
    return json.dumps([{k: c[k] for k in ("expression", "a", "b", "roots", "extrema", "min", "max", "integral")} for c in curves],
                      ensure_ascii=False)


def verdict_of(contents: list, ground: dict) -> str:
    calcs = [e for e in ptah_evidence(contents)]
    if not calcs:
        return "UNVERIFIED"
    if any(e.get("integrity") == "FAIL" for e in calcs):
        return "FAIL"
    return "TRACED" if ground["quantities"] and not ground["untraced"] else "PARTIAL"
