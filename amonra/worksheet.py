"""A chain of arithmetic with units: named values, then named steps that use them. Deterministic, without eval.

It covers what no PTAH calculator does (hydraulic power, energy, cost chains), so the model does not calculate by hand.
Units come from ptah.units, which refuses to add or convert incompatible dimensions. Money has no dimension of its own
here: a currency code is kept as a label and checked for consistency only by name.
"""
from __future__ import annotations

import ast
import math
import re

from ptah.units import Quantity, UnitError, ZERO, dims_str

MAX_ITEMS, MAX_EXPR = 40, 240
NAME = re.compile(r"^[A-Za-z_]\w{0,30}$")
VALUE = re.compile(r"^\s*([-+]?(?:\d[\d,]*\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*?)\s*$")
MONEY = re.compile(r"\b(MXN|USD|EUR|COP|CLP|PEN|ARS|BRL|GBP|CAD)\b")
# A year is a count of periods here ("10 años", "6000 h/año"); converting it to hours would be a different question
PERIOD = re.compile(r"\b(?:años?|anos?|years?|yrs?)\b", re.I)
HOURS = re.compile(r"\b(?:horas?|hours?|hrs?)\b", re.I)
FUNCS = {"exp": math.exp, "ln": math.log, "log10": math.log10, "sin": math.sin, "cos": math.cos, "tan": math.tan}
_ONE = Quantity(1.0)


class SheetError(ValueError):
    """A value or step that cannot be read or calculated."""


def _unit(text: str) -> tuple[str, str]:
    """(unit without currency, currency code)."""
    text = "" if re.fullmatch(r"[\s{}()\-\u2013\u2014]*|adim\w*\.?", text) else text  # the ways a model writes "no unit"
    text = HOURS.sub("h", PERIOD.sub("1", text))
    codes = set(MONEY.findall(text))
    if len(codes) > 1:
        raise SheetError(f"two currencies in {text!r}")
    return (MONEY.sub("1", text).strip() or "1"), (codes.pop() if codes else "")


def read(raw, name: str = "value") -> Quantity:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return Quantity(float(raw))
    m = VALUE.match(raw) if isinstance(raw, str) else None
    if not m:
        raise SheetError(f"{name}: cannot read {raw!r}; write a number and its unit, such as '50 L/s'")
    unit, _ = _unit(m.group(2))
    return Quantity(float(m.group(1).replace(",", "")), unit)


def _eval(node, names: dict):
    if isinstance(node, ast.Expression):
        return _eval(node.body, names)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Quantity(float(node.value))
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id == "pi":
            return Quantity(math.pi)
        raise SheetError(f"{node.id!r} is not defined yet")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand, names)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left, names), _eval(node.right, names)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
        if isinstance(node.op, ast.Pow):
            n = float(b)
            if abs(n) > 1000 or (a.si < 0 and not n.is_integer()):
                raise SheetError("that power is outside the supported range")
            return a ** n
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        args = [_eval(a, names) for a in node.args]
        if node.func.id == "sqrt" and len(args) == 1 and args[0].si >= 0:
            return args[0] ** 0.5
        if node.func.id == "abs" and len(args) == 1:
            return abs(args[0])
        if node.func.id in ("min", "max") and args:
            return (min if node.func.id == "min" else max)(args)
        if node.func.id in FUNCS and len(args) == 1:
            return Quantity(FUNCS[node.func.id](float(args[0])))
    raise SheetError("only + - * / ^, parentheses, names and sqrt, abs, min, max, exp, ln, log10, sin, cos, tan are allowed")


def _show(q: Quantity, unit: str) -> tuple[float, str]:
    plain, money = _unit(unit) if unit else ("", "")
    if not unit:
        return q.si, dims_str(q.dims) if q.dims != ZERO else ""
    return q.to(plain), unit if money or plain != "1" else ""


def run(values: dict, steps: list) -> dict:
    """Calculates every step in order. Raises SheetError naming the step that failed."""
    if not isinstance(values, dict) or not isinstance(steps, list) or not steps or max(len(values), len(steps)) > MAX_ITEMS:
        raise SheetError(f"give an object of values and a list of 1 to {MAX_ITEMS} steps")
    names, inputs, rows = {}, [], []
    for name, raw in values.items():
        if not NAME.match(str(name)):
            raise SheetError(f"{name!r} is not a valid name")
        try:
            names[name] = read(raw, name)
        except UnitError as exc:
            raise SheetError(f"{name}: {exc}") from exc
        inputs.append({"name": name, "value": str(raw)[:60]})
    for step in steps:
        if not isinstance(step, dict):
            raise SheetError("each step is an object with name, expr and unit")
        name, expr, unit = str(step.get("name", "")), str(step.get("expr", "")), str(step.get("unit") or "")[:40]
        if not NAME.match(name) or name in names:
            raise SheetError(f"{name!r} is not a valid new name")
        if not expr or len(expr) > MAX_EXPR:
            raise SheetError(f"{name}: the expression is empty or too long")
        try:
            q = _eval(ast.parse(expr.replace("^", "**").replace("·", "*").replace("×", "*"), mode="eval"), names)
            value, label = _show(q, unit)
        except SyntaxError as exc:
            raise SheetError(f"{name}: cannot read {expr!r}; use names for quantities, not units inside the expression") from exc
        except (ZeroDivisionError, OverflowError, ValueError, RecursionError) as exc:  # UnitError and SheetError are ValueErrors
            bare = [v["name"] for v in inputs if isinstance(exc, UnitError) and not re.search(r"[A-Za-z%]", v["value"])]
            raise SheetError(f"{name}: {exc}" + (f". These values came without a unit: {', '.join(bare)}. Send again every physical one as "
                                                 "text with its unit, such as \"50 L/s\", \"30 m\", \"1000 kg/m^3\", \"9.81 m/s^2\", \"480 V\""
                                                 if bare else "")) from exc
        if not math.isfinite(value):
            raise SheetError(f"{name}: the result is not finite")
        names[name] = q
        rows.append({"name": name, "expr": expr, "value": value, "unit": label})
    return {"values": inputs, "steps": rows}


def content(sheet: dict) -> dict:
    """What the model receives; the shape PTAH results have, so AMUN traces it the same way."""
    return {"calc": "worksheet", "result": {"outputs": {r["name"]: float(f"{r['value']:.9g}") if MONEY.search(r["unit"]) else f"{r['value']:.9g} {r['unit'] or '1'}"
                                                        for r in sheet["steps"]}}}
