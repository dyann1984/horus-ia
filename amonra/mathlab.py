"""Numerical mathematics on one expression of x: values, curve, roots, extremes and a definite integral.

The expression is parsed with `ast` and walked by an allow list: there is no eval, no names beyond the ones below and
every constant is a float, so no request can build a huge integer. It is numerical, not symbolic: roots are sign
changes refined by bisection, so a root where the curve only touches zero may be missed, and the reply says so.
"""
from __future__ import annotations

import ast
import math
import operator
import re

NAMES = {"pi": math.pi, "e": math.e}
FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
         "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "exp": math.exp, "ln": math.log, "log": math.log10,
         "sqrt": math.sqrt, "abs": abs}
SPANISH = {"sen": "sin", "raiz": "sqrt", "tg": "tan"}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
MAX_CHARS, MAX_NODES, POINTS = 200, 120, 240


class MathError(ValueError):
    pass


def compile_expr(text: str):
    """A function of x for `text`. '^' is a power; 2x and 3sin(x) are read as products."""
    source = text.strip().lower().replace("^", "**").replace("·", "*").replace("−", "-").replace("π", "pi")
    source = re.sub(r"(?<![a-z\d_.])(\d+(?:\.\d+)?)\s*(?=[a-z(])(?!e[-+]?\d)", r"\1*", source)
    source = re.sub(r"\)\s*(?=[a-z\d(])", ")*", source)
    source = re.sub(r"\b(sen|raiz|tg)\b(?=\s*\()", lambda m: SPANISH[m.group(1)], source)
    if not source or len(source) > MAX_CHARS:
        raise MathError(f"escribe una expresión de hasta {MAX_CHARS} caracteres")
    try:
        tree = ast.parse(source, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise MathError("no entiendo la expresión; usa x, + - * / ^ y paréntesis") from exc
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise MathError("la expresión es demasiado larga")

    def build(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            try:
                c = float(n.value)
            except OverflowError as exc:
                raise MathError("hay un número demasiado grande") from exc
            return lambda x: c
        if isinstance(n, ast.Name):
            if n.id == "x":
                return lambda x: x
            if n.id in NAMES:
                c = NAMES[n.id]
                return lambda x: c
            raise MathError(f"no conozco «{n.id}»; la única variable es x")
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            f, a, b = OPS[type(n.op)], build(n.left), build(n.right)
            return lambda x: f(a(x), b(x))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            a, sign = build(n.operand), -1.0 if isinstance(n.op, ast.USub) else 1.0
            return lambda x: sign * a(x)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and len(n.args) == 1 and not n.keywords:
            if n.func.id not in FUNCS:
                raise MathError(f"no conozco la función «{n.func.id}»; admito {', '.join(FUNCS)}")
            f, a = FUNCS[n.func.id], build(n.args[0])
            return lambda x: f(a(x))
        raise MathError("la expresión usa algo que no admito")
    inner = build(tree)

    def fn(x):
        try:
            y = inner(x)
        except (ValueError, ZeroDivisionError, OverflowError):
            return None
        return y if isinstance(y, float) and math.isfinite(y) else None
    return fn, source.replace("**", "^")


def _refine(fn, a, b, fa):
    for _ in range(80):
        m = (a + b) / 2
        fm = fn(m)
        if fm is None:
            return None
        if fm == 0:
            return m
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
    return (a + b) / 2


def _simpson(fn, a, b, n):
    h, total = (b - a) / n, 0.0
    for i in range(n + 1):
        y = fn(a + i * h)
        if y is None:
            return None
        total += y * (1 if i in (0, n) else 4 if i % 2 else 2)
    return total * h / 3


def _turning(fn, xs, ys, scale) -> list:
    """Interior local extremes: three neighbouring points bracket one and golden-section search refines it."""
    out, ratio = [], (math.sqrt(5) - 1) / 2
    for i in range(1, len(xs) - 1):
        l, m, r = ys[i - 1:i + 2]
        if l is None or m is None or r is None:
            continue
        sign = 1 if m > l and m >= r else -1 if m < l and m <= r else 0
        if not sign or max(abs(m - l), abs(m - r)) <= 1e-12 * max(1.0, scale):
            continue
        a, b = xs[i - 1], xs[i + 1]
        for _ in range(60):
            c, d = b - ratio * (b - a), a + ratio * (b - a)
            fc, fd = fn(c), fn(d)
            if fc is None or fd is None:
                break
            a, b = (a, d) if sign * fc >= sign * fd else (c, b)
        x = (a + b) / 2
        y = fn(x)
        if y is not None and abs(y - m) <= max(abs(m - l), abs(m - r)):  # next to a pole the value runs away instead
            out.append({"kind": "max" if sign > 0 else "min", "x": round(x, 7) + 0.0, "y": round(y, 9) + 0.0})
    return out


def study(expr: str, a: float = -10.0, b: float = 10.0) -> dict:
    fn, shown = compile_expr(expr)
    if not (math.isfinite(a) and math.isfinite(b)) or b <= a or max(abs(a), abs(b)) > 1e9:
        raise MathError("el intervalo debe ir de un número menor a uno mayor")
    fine = 8 * POINTS
    xs = [a + (b - a) * i / fine for i in range(fine + 1)]
    ys = [fn(x) for x in xs]
    good = [(x, y) for x, y in zip(xs, ys) if y is not None]
    if not good:
        raise MathError("la expresión no tiene valores reales en ese intervalo")
    scale, roots = max(abs(y) for _, y in good), []
    for i in range(fine + 1):
        if ys[i] == 0:
            roots.append(xs[i])
        elif i and ys[i] is not None and ys[i - 1] and ys[i] * ys[i - 1] < 0:
            r = _refine(fn, xs[i - 1], xs[i], ys[i - 1])
            # a pole also changes sign, but there the value grows instead of vanishing
            if r is not None and abs(fn(r) or 0.0) <= 1e-6 * max(1.0, min(scale, 1e6)):
                roots.append(r)
    whole = all(y is not None for y in ys)
    coarse, exact = (_simpson(fn, a, b, 1000), _simpson(fn, a, b, 2000)) if whole else (None, None)
    settled = exact is not None and coarse is not None and abs(exact - coarse) <= 1e-6 * max(1.0, abs(exact))
    if settled and abs(exact) <= 1e-13 * scale * (b - a):  # rounding noise around an exact zero
        exact = coarse = 0.0
    turning = _turning(fn, xs, ys, scale)
    lo, hi = min(good, key=lambda p: p[1]), max(good, key=lambda p: p[1])
    return {"kind": "curve", "expression": shown, "a": a, "b": b, "x": xs[::8], "y": ys[::8],
            "roots": [round(r, 10) + 0.0 for r in roots[:20]], "more_roots": len(roots) > 20,
            "extrema": turning[:20],
            "min": {"x": lo[0], "y": lo[1]}, "max": {"x": hi[0], "y": hi[1]},
            "integral": exact if settled else None, "integral_error": abs(exact - coarse) if settled else None,
            "notes": ["Cálculo numérico, no simbólico. Una raíz que solo toca el eje puede no aparecer.",
                      "El mínimo y el máximo son los de los puntos evaluados en el intervalo."]
            + ([] if settled else ["La integral no se da: la función no está definida o no converge en todo el intervalo."])}
