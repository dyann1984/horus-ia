"""Input handling shared by the PTAH calculators.

`Inputs` reads model-supplied JSON into checked quantities: units required for
dimensional values, explicit ranges, and a record of keys that were not used
(a misspelt key is reported instead of silently ignored).
"""
from __future__ import annotations

import math

from ptah.units import Quantity, UnitError, as_q, num

_ABS_TEMP = ("degC", "°C", "degF", "°F")


class PtahError(ValueError):
    """Invalid or insufficient input for a calculation."""


class Inputs:
    def __init__(self, raw):
        if not isinstance(raw, dict):
            raise PtahError("inputs must be a JSON object")
        self.raw = raw
        self.used: set = set()

    def has(self, name: str) -> bool:
        return name in self.raw and self.raw[name] is not None

    def get(self, name, default=None):
        self.used.add(name)
        return self.raw.get(name, default)

    def q(self, name: str, unit: str, *, default=None, required: bool = True, positive: bool = False,
          nonneg: bool = False, lo=None, hi=None, delta: bool = False):
        """A quantity with the dimensions of `unit`; lo/hi are numbers in `unit`.

        delta=True marks a temperature difference: absolute scales (degC, degF) are refused.
        """
        self.used.add(name)
        if not self.has(name):
            if default is not None:
                return default if isinstance(default, Quantity) else Quantity(default, unit)
            if required:
                raise PtahError(f"missing input '{name}' (in {unit})")
            return None
        value = self.raw[name]
        if delta:
            text = value.get("unit", "") if isinstance(value, dict) else value if isinstance(value, str) else ""
            if any(t in str(text) for t in _ABS_TEMP):
                raise UnitError(f"{name}: a temperature difference must be in K or delta_degC, not an absolute scale")
        try:
            q = as_q(value, unit, name)
        except UnitError:
            raise
        except (TypeError, ValueError) as exc:
            raise UnitError(f"{name}: {exc}") from exc
        v = q.to(unit) if unit not in ("degC", "degF") else q.to(unit)
        if positive and not v > 0:
            raise PtahError(f"{name} must be greater than zero")
        if nonneg and v < 0:
            raise PtahError(f"{name} must not be negative")
        if lo is not None and v < lo:
            raise PtahError(f"{name} = {v:g} {unit} is below the valid range ({lo:g} {unit})")
        if hi is not None and v > hi:
            raise PtahError(f"{name} = {v:g} {unit} is above the valid range ({hi:g} {unit})")
        return q

    def n(self, name: str, *, default=None, required: bool = True, lo=None, hi=None, integer: bool = False):
        """A dimensionless number."""
        self.used.add(name)
        if not self.has(name):
            if default is not None or not required:
                return default
            raise PtahError(f"missing input '{name}'")
        v = num(self.raw[name], name)
        if integer and (v != int(v)):
            raise PtahError(f"{name} must be a whole number")
        if lo is not None and v < lo:
            raise PtahError(f"{name} = {v:g} is below the valid range ({lo:g})")
        if hi is not None and v > hi:
            raise PtahError(f"{name} = {v:g} is above the valid range ({hi:g})")
        return int(v) if integer else v

    def choice(self, name: str, options, default=None):
        self.used.add(name)
        value = self.raw.get(name, default)
        if value is None:
            raise PtahError(f"missing input '{name}' (one of {', '.join(map(str, options))})")
        value = str(value).strip().lower() if isinstance(value, str) else value
        if value not in options:
            raise PtahError(f"{name} must be one of {', '.join(map(str, options))}")
        return value

    def items(self, name: str, *, required: bool = True, max_items: int = 500) -> list:
        self.used.add(name)
        value = self.raw.get(name)
        if value is None:
            if required:
                raise PtahError(f"missing input '{name}' (a list)")
            return []
        if not isinstance(value, list):
            raise PtahError(f"{name} must be a list")
        if len(value) > max_items:
            raise PtahError(f"{name} has {len(value)} entries; the limit is {max_items}")
        return value

    def unused(self) -> list:
        return sorted(k for k in self.raw if k not in self.used and k != "source")


def sub(raw, where: str) -> Inputs:
    """Inputs of a nested object (list entry, section spec ...)."""
    if not isinstance(raw, dict):
        raise PtahError(f"{where} must be an object")
    return Inputs(raw)


def finite(x: float, what: str) -> float:
    if not math.isfinite(x):
        raise PtahError(f"{what} is not finite for these inputs")
    return x


def solve_dense(a, b):
    """Gaussian elimination with partial pivoting; raises PtahError if singular."""
    n = len(b)
    m = [list(map(float, row)) + [float(bv)] for row, bv in zip(a, b)]
    scale = max((abs(x) for row in m for x in row[:n]), default=0.0) or 1.0
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) <= 1e-12 * scale:
            raise PtahError("the system is singular (unstable structure, floating node or missing reference)")
        m[col], m[piv] = m[piv], m[col]
        prow = m[col]
        inv = 1.0 / prow[col]
        for r in range(col + 1, n):
            row = m[r]
            f = row[col] * inv
            if f:
                for k in range(col, n + 1):
                    row[k] -= f * prow[k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        row = m[r]
        x[r] = (row[n] - sum(row[k] * x[k] for k in range(r + 1, n))) / row[r]
    return x


def solve_banded(a, b, half: int):
    """Solves a symmetric positive-definite banded system (Gaussian elimination, no pivoting)."""
    n = len(b)
    m = [list(map(float, row)) for row in a]
    rhs = list(map(float, b))
    scale = max((abs(m[i][i]) for i in range(n)), default=0.0) or 1.0
    for col in range(n):
        p = m[col][col]
        if p <= 1e-11 * scale:
            raise PtahError("the structure is unstable or insufficiently supported (singular stiffness)")
        for r in range(col + 1, min(n, col + half + 1)):
            f = m[r][col] / p
            if f:
                for k in range(col, min(n, col + half + 1)):
                    m[r][k] -= f * m[col][k]
                rhs[r] -= f * rhs[col]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = rhs[r] - sum(m[r][k] * x[k] for k in range(r + 1, min(n, r + half + 1)))
        x[r] = s / m[r][r]
    return x
