"""Percent inputs read without guessing: decimal fractions, percentages, percentage points, basis points.

Why: a model asked for `discount_pct` once passed 0.08 meaning 8 % (a decimal fraction); PTAH read 0.08 %
and AMUN certified the wrong present value (live campaign, 2026-12-19). A bare number below 1 in a percent
field is ambiguous, so it is refused with the two readings spelled out; every other form says what it is.

Accepted for a percent field (result: the value in percent, e.g. 8 for 8 %):
  8, "8", "8%", "8 %"                      -> 8 %   (a bare number >= 1 is a percentage, as before)
  0                                        -> 0 %
  {"value": 0.08, "unit": "fraction"}      -> 8 %   (also "decimal", "ratio", "1")
  {"value": 8, "unit": "%"}                -> 8 %   (also "percent", "pct")
  {"value": 8, "unit": "pp"}, "8 pp"       -> 8 %   (a level stated in percentage points)
  {"value": 50, "unit": "bp"}, "50 bp"     -> 0.5 % (basis points)
  0.08 with no unit                        -> refused: 8 % (fraction) or 0.08 % ?  say which.
A dict may also carry "source" (kept by record_inputs).

`change()` applies a stated change to a percent level, keeping the two meanings of "2 %" apart:
  +2 pp (percentage points) on 8 %  -> 10 %;   +2 % (relative) on 8 %  -> 8.16 %.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .base import PtahError

FRACTION = {"fraction", "decimal", "ratio", "1", "frac"}
PERCENT = {"%", "percent", "pct", "per cent"}
POINTS = {"pp", "p.p.", "ppt", "percentage point", "percentage points", "points", "pts"}
BASIS = {"bp", "bps", "basis point", "basis points"}
_TEXT = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*(%|pp|p\.p\.|ppt|bps?|percentage points?|"
                   r"basis points?|percent|fraction|decimal)?\s*$", re.I)
MAX_PERCENT = Decimal(1000)


class Ambiguous(PtahError):
    """A bare number below 1 in a percent field."""


def _f(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _dec(x, field) -> Decimal:
    if isinstance(x, bool) or x is None:
        raise PtahError(f"{field}: {x!r} is not a number")
    try:
        d = Decimal(repr(x) if isinstance(x, float) else str(x).strip())
    except (InvalidOperation, ValueError) as exc:
        raise PtahError(f"{field}: {x!r} is not a number") from exc
    if not d.is_finite():
        raise PtahError(f"{field}: must be finite")
    return d


def parse(value, field: str, *, signed: bool = False) -> tuple[Decimal, str]:
    """(percent value, how it was read). Raises Ambiguous for a bare 0 < |x| < 1."""
    unit = None
    if isinstance(value, dict):
        if "value" not in value:
            raise PtahError(f"{field}: an object needs 'value' (and 'unit': %, fraction, pp or bp)")
        unit = str(value.get("unit") or "").strip().lower() or None
        value = value["value"]
    if isinstance(value, str):
        m = _TEXT.match(value)
        if not m:
            raise PtahError(f"{field}: {value!r} is not a percent; write 8, '8%', '8 pp', '50 bp' or "
                            f"{{'value': 0.08, 'unit': 'fraction'}}")
        if m.group(2):
            if unit and unit != m.group(2).lower():
                raise PtahError(f"{field}: the text says {m.group(2)!r} but unit says {unit!r}")
            unit = m.group(2).lower()
        value = m.group(1)
    d = _dec(value, field)
    if unit is None:
        if 0 < abs(d) < 1:
            f, p = _f(d * 100), _f(d)
            raise Ambiguous(f"{field}: {p} is ambiguous: a decimal fraction ({f} %) or {p} %? Pass '{f}%' "
                            f"(or {{'value': {p}, 'unit': 'fraction'}}) for {f} %, or '{p}%' for {p} %.")
        pct, how = d, "bare number >= 1 read as percent"
    elif unit in FRACTION:
        pct, how = d * 100, f"decimal fraction {_f(d)} = {_f(d * 100)} %"
    elif unit in PERCENT:
        pct, how = d, "percent"
    elif unit in POINTS or unit.startswith("percentage point"):
        pct, how = d, "percentage points (a level in points equals that percent)"
    elif unit in BASIS or unit.startswith("basis point"):
        pct, how = d / 100, f"{_f(d)} basis points = {_f(d / 100)} %"
    else:
        raise PtahError(f"{field}: unknown unit {unit!r}; use %, fraction, pp or bp")
    if not signed and pct < 0:
        raise PtahError(f"{field}: must not be negative")
    if abs(pct) > MAX_PERCENT:
        raise PtahError(f"{field}: {pct} % is beyond {MAX_PERCENT} %")
    return pct, how


def percent(value, field: str, *, signed: bool = False) -> Decimal:
    return parse(value, field, signed=signed)[0]


def change(level_pct: Decimal, delta, field: str = "change") -> Decimal:
    """Applies a change to a percent level: pp/bp add, % multiplies, fraction multiplies by (1 + f)."""
    unit = None
    raw = delta
    if isinstance(delta, dict):
        unit = str(delta.get("unit") or "").strip().lower() or None
        raw = delta.get("value")
    if isinstance(raw, str):
        m = _TEXT.match(raw)
        if not m:
            raise PtahError(f"{field}: {delta!r} is not a change; write '+2 pp', '+2%' or '+50 bp'")
        unit = (m.group(2) or unit or "").lower() or None
        raw = m.group(1)
    d = _dec(raw, field)
    if unit is None:
        raise PtahError(f"{field}: say whether {d} is percentage points (pp, added) or percent (%, relative)")
    if unit in POINTS or unit.startswith("percentage point"):
        return level_pct + d
    if unit in BASIS or unit.startswith("basis point"):
        return level_pct + d / 100
    if unit in PERCENT:
        return level_pct * (1 + d / 100)
    if unit in FRACTION:
        return level_pct * (1 + d)
    raise PtahError(f"{field}: unknown unit {unit!r}")
