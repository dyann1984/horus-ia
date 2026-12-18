"""HORUS KHEPRI: deterministic cost arithmetic (MIDAS) and legacy role routing.

Only task-local evidence may be used. Cost estimates are not engineering approval.

`calculate_apu` is exposed to the model as a tool. It must never raise anything
but `ApuError` (a `ValueError`) for bad input, so a malformed model call becomes
an error message for the model instead of ending the task.
"""
from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

# Upper bounds that keep arithmetic exact at PRECISION significant digits.
MAX_ITEMS = 1000
MAX_VALUE = Decimal("1e15")  # quantity or unit price
MAX_PCT = Decimal("1000")  # a percentage
PRECISION = 60  # 15 + 15 integer digits + many decimals: products stay exact
MAX_TEXT = 500
MAX_UNIT = 40
ITEM_KEYS = {"description", "unit", "quantity", "unit_price", "price_unit", "category", "notes"}
_PLAIN_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")


class ApuError(ValueError):
    """Invalid APU input; the message is written for the model to fix its call."""


def amount(value, field: str = "value", *, pct: bool = False) -> Decimal:
    """Parses a non-negative finite decimal from a number or a plain numeric string.

    Accepts int, float (via its shortest repr) and strings such as "12.5",
    " 3 ", "1e3"; with `pct=True` also a trailing "%". Rejects booleans, None,
    NaN/Infinity, negatives, thousands separators and decimal commas (ambiguous:
    "1,234" could be 1234 or 1.234).
    """
    if isinstance(value, bool) or value is None:
        raise ApuError(f"{field}: {value!r} is not a number")
    if isinstance(value, (int, float)):
        text = repr(value) if isinstance(value, float) else str(value)
    elif isinstance(value, (str, Decimal)):
        text = str(value).strip()
        if pct and text.endswith("%"):
            text = text[:-1].strip()
    else:
        raise ApuError(f"{field}: a number or numeric string is required, not {type(value).__name__}")
    if "," in text:
        raise ApuError(f"{field}: {text!r} uses a comma; write plain decimals such as 1234.5")
    if not _PLAIN_NUMBER.fullmatch(text):
        raise ApuError(f"{field}: {text!r} is not a plain decimal number")
    try:
        d = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ApuError(f"{field}: {text!r} is not a decimal number") from exc
    if not d.is_finite():
        raise ApuError(f"{field}: must be finite")
    if d < 0:
        raise ApuError(f"{field}: must not be negative")
    limit = MAX_PCT if pct else MAX_VALUE
    if d > limit:
        raise ApuError(f"{field}: {d} exceeds the limit {limit}")
    return d


def _text(row: dict, key: str, limit: int, idx: int, required: bool = True) -> str:
    value = row.get(key)
    if value is None:
        if required:
            raise ApuError(f"item {idx}: '{key}' is mandatory")
        return ""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ApuError(f"item {idx}: '{key}' must be text")
    text = " ".join(str(value).split())
    if required and not text:
        raise ApuError(f"item {idx}: '{key}' is mandatory")
    if len(text) > limit:
        raise ApuError(f"item {idx}: '{key}' is longer than {limit} characters")
    return text


def _unit_key(unit: str) -> str:
    return unit.casefold().replace(" ", "")


def _reject_constant(name: str):
    raise ApuError(f"{name} is not allowed in items_json")


def parse_items(items) -> list:
    """Accepts a list of item objects, a JSON string of one, or {"items": [...]}."""
    if isinstance(items, (bytes, bytearray)):
        items = items.decode("utf-8", "replace")
    if isinstance(items, str):
        try:
            items = json.loads(items, parse_constant=_reject_constant)
        except ApuError:
            raise
        except ValueError as exc:
            raise ApuError(f"items_json is not valid JSON ({exc.__class__.__name__}: {exc})") from None
    if isinstance(items, dict) and isinstance(items.get("items"), list):
        items = items["items"]
    if not isinstance(items, list):
        raise ApuError("items must be a JSON array of item objects")
    if not 1 <= len(items) <= MAX_ITEMS:
        raise ApuError(f"1-{MAX_ITEMS} input items required, got {len(items)}")
    return items


def calculate_apu(items, indirect_pct=0, profit_pct=0, financing_pct=0, decimals=None):
    """Exact decimal unit-price analysis for one explicitly defined output unit.

    Each item: quantity per output unit * unit_price per input unit. If an item
    states `price_unit`, it must match `unit` (same unit for quantity and price).
    Indirects apply to direct cost; financing to direct+indirect; profit to
    direct+indirect+financing. No tax. Exact values are always returned; with
    `decimals` (0-10) a ROUND_HALF_UP copy of the totals is added.
    Percentages and prices must come from the task, never invented.
    """
    rows = parse_items(items)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        lines, warnings, seen = [], [], set()
        for idx, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise ApuError(f"item {idx}: must be an object with description, unit, quantity, unit_price")
            desc = _text(row, "description", MAX_TEXT, idx)
            unit = _text(row, "unit", MAX_UNIT, idx)
            price_unit = _text(row, "price_unit", MAX_UNIT, idx, required=False)
            if price_unit and _unit_key(price_unit) != _unit_key(unit):
                raise ApuError(f"item {idx}: quantity unit '{unit}' differs from price unit '{price_unit}'; convert first")
            for key in ("quantity", "unit_price"):
                if key not in row:
                    raise ApuError(f"item {idx}: '{key}' is mandatory")
            q = amount(row["quantity"], f"item {idx} quantity")
            p = amount(row["unit_price"], f"item {idx} unit_price")
            if q == 0:
                warnings.append(f"item {idx}: quantity is zero")
            key = (desc.casefold(), _unit_key(unit))
            if key in seen:
                warnings.append(f"item {idx}: duplicates an earlier description and unit")
            seen.add(key)
            unknown = sorted(set(row) - ITEM_KEYS)
            if unknown:
                warnings.append(f"item {idx}: ignored fields {', '.join(map(str, unknown))[:120]}")
            line = {"description": desc, "unit": unit, "quantity": str(q), "unit_price": str(p), "cost": str(q * p)}
            for extra in ("category", "notes"):
                if extra in row:
                    line[extra] = _text(row, extra, MAX_TEXT, idx, required=False)
            lines.append(line)
        ind, prof, fin = (amount(v if v not in (None, "") else 0, n, pct=True)
                          for v, n in ((indirect_pct, "indirect_pct"), (profit_pct, "profit_pct"),
                                       (financing_pct, "financing_pct")))
        direct = sum((Decimal(x["cost"]) for x in lines), Decimal(0))
        indirect = direct * ind / 100
        financing = (direct + indirect) * fin / 100
        profit = (direct + indirect + financing) * prof / 100
        total = direct + indirect + financing + profit
        result = {
            "items": lines, "direct": str(direct), "indirect": str(indirect),
            "financing": str(financing), "profit": str(profit),
            "unit_price_before_tax": str(total),
            "method": "indirect on direct; financing on direct+indirect; profit on direct+indirect+financing; no tax",
            "warnings": warnings,
        }
        if decimals not in (None, ""):
            if isinstance(decimals, bool) or not str(decimals).isdigit() or not 0 <= int(decimals) <= 10:
                raise ApuError("decimals must be an integer from 0 to 10")
            step = Decimal(1).scaleb(-int(decimals))
            result["rounded"] = {k: str(Decimal(result[k]).quantize(step, ROUND_HALF_UP))
                                 for k in ("direct", "indirect", "financing", "profit", "unit_price_before_tax")}
    return result


def route_roles(instruction: str) -> tuple[str, ...]:
    """Legacy API: the roles the adaptive router activates for `instruction` alone."""
    from horus_router import triage  # local import: horus_router has no other dependency here

    return triage(instruction).active
