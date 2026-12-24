"""PTAH units: a small, exact-factor dimensional-analysis system (SI base dimensions).

Every engineering input enters PTAH as a `Quantity`; mixing incompatible
dimensions raises `UnitError` (AEGIS GATE 2 at the input boundary). Conversion
factors are exact by definition where a definition exists (inch = 0.0254 m,
lb = 0.45359237 kg, standard gravity 9.80665 m/s^2, IT Btu = 1055.05585262 J,
US gallon = 231 in^3). No engineering parameter lives here.
"""
from __future__ import annotations

import math
import re

DIMS = ("L", "M", "T", "I", "TH", "N", "J")  # length, mass, time, current, temperature, amount, luminous
ZERO = (0, 0, 0, 0, 0, 0, 0)


class UnitError(ValueError):
    """Unknown unit, malformed unit expression or incompatible dimensions."""


def _d(L=0, M=0, T=0, I=0, TH=0, N=0, J=0):  # noqa: E741
    return (L, M, T, I, TH, N, J)


G0 = 9.80665
LB = 0.45359237
IN = 0.0254
FT = 0.3048
LBF = LB * G0
BTU = 1055.05585262
GAL = 231 * IN ** 3

# name -> (factor to SI, dimensions)
UNITS = {
    "1": (1.0, ZERO), "percent": (0.01, ZERO), "rad": (1.0, ZERO), "deg": (math.pi / 180, ZERO),
    "m": (1.0, _d(L=1)), "mm": (1e-3, _d(L=1)), "cm": (1e-2, _d(L=1)), "km": (1e3, _d(L=1)),
    "in": (IN, _d(L=1)), "ft": (FT, _d(L=1)), "yd": (0.9144, _d(L=1)), "mi": (1609.344, _d(L=1)),
    "kg": (1.0, _d(M=1)), "g": (1e-3, _d(M=1)), "t": (1e3, _d(M=1)), "lb": (LB, _d(M=1)),
    "s": (1.0, _d(T=1)), "min": (60.0, _d(T=1)), "h": (3600.0, _d(T=1)), "d": (86400.0, _d(T=1)),
    "A": (1.0, _d(I=1)), "kA": (1e3, _d(I=1)), "mA": (1e-3, _d(I=1)),
    "K": (1.0, _d(TH=1)), "delta_degC": (1.0, _d(TH=1)), "delta_degF": (5 / 9, _d(TH=1)),
    "mol": (1.0, _d(N=1)),
    "N": (1.0, _d(L=1, M=1, T=-2)), "kN": (1e3, _d(L=1, M=1, T=-2)), "MN": (1e6, _d(L=1, M=1, T=-2)),
    "lbf": (LBF, _d(L=1, M=1, T=-2)), "kip": (1e3 * LBF, _d(L=1, M=1, T=-2)), "kgf": (G0, _d(L=1, M=1, T=-2)),
    "tf": (1e3 * G0, _d(L=1, M=1, T=-2)),
    "Pa": (1.0, _d(L=-1, M=1, T=-2)), "kPa": (1e3, _d(L=-1, M=1, T=-2)), "MPa": (1e6, _d(L=-1, M=1, T=-2)),
    "GPa": (1e9, _d(L=-1, M=1, T=-2)), "bar": (1e5, _d(L=-1, M=1, T=-2)), "atm": (101325.0, _d(L=-1, M=1, T=-2)),
    "psi": (LBF / IN ** 2, _d(L=-1, M=1, T=-2)), "ksi": (1e3 * LBF / IN ** 2, _d(L=-1, M=1, T=-2)),
    "psf": (LBF / FT ** 2, _d(L=-1, M=1, T=-2)), "ksf": (1e3 * LBF / FT ** 2, _d(L=-1, M=1, T=-2)),
    "J": (1.0, _d(L=2, M=1, T=-2)), "kJ": (1e3, _d(L=2, M=1, T=-2)), "MJ": (1e6, _d(L=2, M=1, T=-2)),
    "Wh": (3600.0, _d(L=2, M=1, T=-2)), "kWh": (3.6e6, _d(L=2, M=1, T=-2)), "MWh": (3.6e9, _d(L=2, M=1, T=-2)),
    "Btu": (BTU, _d(L=2, M=1, T=-2)),
    "W": (1.0, _d(L=2, M=1, T=-3)), "kW": (1e3, _d(L=2, M=1, T=-3)), "MW": (1e6, _d(L=2, M=1, T=-3)),
    "hp": (550 * FT * LBF, _d(L=2, M=1, T=-3)), "Btu_h": (BTU / 3600, _d(L=2, M=1, T=-3)),
    "ton_r": (12000 * BTU / 3600, _d(L=2, M=1, T=-3)),
    "VA": (1.0, _d(L=2, M=1, T=-3)), "kVA": (1e3, _d(L=2, M=1, T=-3)), "MVA": (1e6, _d(L=2, M=1, T=-3)),
    "var": (1.0, _d(L=2, M=1, T=-3)), "kvar": (1e3, _d(L=2, M=1, T=-3)), "Mvar": (1e6, _d(L=2, M=1, T=-3)),
    "V": (1.0, _d(L=2, M=1, T=-3, I=-1)), "kV": (1e3, _d(L=2, M=1, T=-3, I=-1)),
    "ohm": (1.0, _d(L=2, M=1, T=-3, I=-2)), "mohm": (1e-3, _d(L=2, M=1, T=-3, I=-2)),
    "Hz": (1.0, _d(T=-1)),
    "L": (1e-3, _d(L=3)), "gal": (GAL, _d(L=3)),
    "gpm": (GAL / 60, _d(L=3, T=-1)), "cfm": (FT ** 3 / 60, _d(L=3, T=-1)),
}
_ALIASES = {"Ω": "ohm", "°": "deg", "%": "percent", "kips": "kip", "sec": "s", "hr": "h", "tonne": "t",
            "lbm": "lb", "Btu/h": "Btu_h", "BTU": "Btu", "TR": "ton_r", "liter": "L", "l": "L"}
_TOKEN = re.compile(r"\s*([A-Za-z_ΩΩ°%][A-Za-z_0-9ΩΩ°]*|\d+(?:\.\d+)?|\^|\*\*|\*|·|/|\(|\)|-)")


def _parse(expr: str):
    """Recursive-descent parse of a unit expression into (factor, dims)."""
    text = expr.replace("²", "^2").replace("³", "^3").replace("·", "*").strip()
    if text in ("", "1", "-", "dimensionless"):
        return 1.0, ZERO
    tokens, pos = [], 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise UnitError(f"cannot parse unit {expr!r} near {text[pos:]!r}")
        tokens.append(m.group(1))
        pos = m.end()
    idx = 0

    def peek():
        return tokens[idx] if idx < len(tokens) else None

    def take():
        nonlocal idx
        if idx >= len(tokens):
            raise UnitError(f"incomplete unit {expr!r}")
        idx += 1
        return tokens[idx - 1]

    def atom():
        tok = take() if peek() is not None else None
        if tok is None:
            raise UnitError(f"incomplete unit {expr!r}")
        if tok == "(":
            f, d = product()
            if take() != ")":
                raise UnitError(f"unbalanced parentheses in {expr!r}")
        elif re.fullmatch(r"\d+(\.\d+)?", tok):
            f, d = float(tok), ZERO
        else:
            name = _ALIASES.get(tok, tok)
            if name not in UNITS:
                m = re.fullmatch(r"([A-Za-z_]+?)([23])", name)  # m2, m3, ft2 ...
                if m and _ALIASES.get(m.group(1), m.group(1)) in UNITS:
                    f0, d0 = UNITS[_ALIASES.get(m.group(1), m.group(1))]
                    n = int(m.group(2))
                    return f0 ** n, tuple(x * n for x in d0)
                raise UnitError(f"unknown unit {tok!r} in {expr!r}")
            f, d = UNITS[name]
        if peek() in ("^", "**"):
            take()
            sign = -1 if peek() == "-" else 1
            if sign < 0:
                take()
            exp = take() if peek() else None
            if exp is None or not re.fullmatch(r"\d+", exp):
                raise UnitError(f"integer exponent required in {expr!r}")
            n = sign * int(exp)
            f, d = f ** n, tuple(x * n for x in d)
        return f, d

    def product():
        f, d = atom()
        while peek() in ("*", "/"):
            op = take()
            f2, d2 = atom()
            if op == "*":
                f, d = f * f2, tuple(a + b for a, b in zip(d, d2))
            else:
                if f2 == 0:
                    raise UnitError(f"division by zero in unit {expr!r}")
                f, d = f / f2, tuple(a - b for a, b in zip(d, d2))
        if f == 0:
            raise UnitError(f"unit {expr!r} has a zero scale factor")
        return f, d

    result = product()
    if idx != len(tokens):
        raise UnitError(f"unexpected {tokens[idx]!r} in unit {expr!r}")
    return result


def unit_info(unit: str):
    return _parse(unit)


def dims_str(dims) -> str:
    parts = [f"{n}^{p}" if p != 1 else n for n, p in zip(("m", "kg", "s", "A", "K", "mol", "cd"), dims) if p]
    return "*".join(parts) or "1"


SI_MIN, SI_MAX = 1e-150, 1e150


class Quantity:
    """A float value in SI with its dimensions."""

    __slots__ = ("si", "dims")

    def __init__(self, value, unit: str = "1", *, si: bool = False):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise UnitError(f"value must be a number, not {type(value).__name__}")
        if not math.isfinite(value):
            raise UnitError("value must be finite")
        if si:
            self.si, self.dims = float(value), tuple(unit)
            return
        if unit in ("degC", "°C"):
            self.si, self.dims = value + 273.15, _d(TH=1)
        elif unit in ("degF", "°F"):
            self.si, self.dims = (value + 459.67) * 5 / 9, _d(TH=1)
        else:
            f, d = _parse(unit)
            self.si, self.dims = float(value) * f, d
        # MAAT: magnitudes far outside any engineering quantity underflow or overflow in powers
        if self.si != 0 and not SI_MIN <= abs(self.si) <= SI_MAX:
            raise UnitError(f"magnitude {self.si:.3g} (SI) is outside the supported range "
                            f"[{SI_MIN:g}, {SI_MAX:g}]")

    @classmethod
    def of(cls, si_value, dims):
        return cls(si_value, dims, si=True)

    def to(self, unit: str) -> float:
        if unit in ("degC", "°C", "degF", "°F"):
            self.require("K")
            return self.si - 273.15 if unit in ("degC", "°C") else self.si * 9 / 5 - 459.67
        f, d = _parse(unit)
        if d != self.dims:
            raise UnitError(f"cannot express {dims_str(self.dims)} in {unit} ({dims_str(d)})")
        return self.si / f

    def require(self, unit_or_dims, name: str = "quantity"):
        dims = _parse(unit_or_dims)[1] if isinstance(unit_or_dims, str) else tuple(unit_or_dims)
        if dims != self.dims:
            raise UnitError(f"{name}: expected dimensions {dims_str(dims)}, got {dims_str(self.dims)}")
        return self

    def _same(self, other, op):
        other = other if isinstance(other, Quantity) else Quantity(other)
        if other.dims != self.dims:
            raise UnitError(f"cannot {op} {dims_str(self.dims)} and {dims_str(other.dims)}")
        return other

    def __add__(self, o):
        return Quantity.of(self.si + self._same(o, "add").si, self.dims)

    __radd__ = __add__

    def __sub__(self, o):
        return Quantity.of(self.si - self._same(o, "subtract").si, self.dims)

    def __rsub__(self, o):
        return Quantity.of(self._same(o, "subtract").si - self.si, self.dims)

    def __mul__(self, o):
        if isinstance(o, Quantity):
            return Quantity.of(self.si * o.si, tuple(a + b for a, b in zip(self.dims, o.dims)))
        return Quantity.of(self.si * o, self.dims)

    __rmul__ = __mul__

    def __truediv__(self, o):
        if isinstance(o, Quantity):
            return Quantity.of(self.si / o.si, tuple(a - b for a, b in zip(self.dims, o.dims)))
        return Quantity.of(self.si / o, self.dims)

    def __rtruediv__(self, o):
        return Quantity.of(o / self.si, tuple(-a for a in self.dims))

    def __pow__(self, n):
        if isinstance(n, float) and n.is_integer():
            n = int(n)
        if isinstance(n, int):
            return Quantity.of(self.si ** n, tuple(a * n for a in self.dims))
        if self.dims == ZERO:
            return Quantity.of(self.si ** n, ZERO)
        frac = [a * n for a in self.dims]
        if all(abs(x - round(x)) < 1e-12 for x in frac):
            return Quantity.of(self.si ** n, tuple(int(round(x)) for x in frac))
        raise UnitError(f"{dims_str(self.dims)} raised to {n} has fractional dimensions")

    def __neg__(self):
        return Quantity.of(-self.si, self.dims)

    def __abs__(self):
        return Quantity.of(abs(self.si), self.dims)

    def _cmp(self, o):
        return self._same(o, "compare").si

    def __lt__(self, o):
        return self.si < self._cmp(o)

    def __le__(self, o):
        return self.si <= self._cmp(o)

    def __gt__(self, o):
        return self.si > self._cmp(o)

    def __ge__(self, o):
        return self.si >= self._cmp(o)

    def __float__(self):
        if self.dims != ZERO:
            raise UnitError(f"{dims_str(self.dims)} is not dimensionless")
        return self.si

    def __repr__(self):
        return f"Quantity({self.si:g} {dims_str(self.dims)})"


def as_q(x, expected: str, name: str = "value") -> Quantity:
    """Coerces model input to a Quantity with the dimensions of `expected`.

    Accepts a Quantity, "12.5 kN", {"value": 12.5, "unit": "kN"} or, only for a
    dimensionless expected unit, a bare number. A bare number for a dimensional
    input is refused: a value without a unit is ambiguous.
    """
    exp_dims = _parse(expected)[1] if expected not in ("degC", "degF") else _d(TH=1)
    # A dimensionless input without a unit is read in the expected unit (30 -> 30 deg, 5 -> 5 percent).
    bare = expected if exp_dims == ZERO else None
    if isinstance(x, Quantity):
        q = x
    elif isinstance(x, dict):
        if "value" not in x:
            raise UnitError(f"{name}: object needs 'value' and 'unit'")
        unit = x.get("unit")
        if unit in (None, "") and bare is None:
            raise UnitError(f"{name}: a unit is required (expected {expected})")
        q = Quantity(x["value"], str(unit) if unit not in (None, "") else bare)
    elif isinstance(x, str):
        m = re.fullmatch(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*?)\s*", x)
        if not m:
            raise UnitError(f"{name}: cannot read {x!r}; write e.g. '12.5 kN'")
        if not m.group(2) and bare is None:
            raise UnitError(f"{name}: a unit is required (expected {expected})")
        q = Quantity(float(m.group(1)), m.group(2) or bare)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        if bare is None:
            raise UnitError(f"{name}: a unit is required (expected {expected})")
        q = Quantity(x, bare)
    else:
        raise UnitError(f"{name}: expected a quantity in {expected}, got {type(x).__name__}")
    if q.dims != exp_dims and tuple(a - b for a, b in zip(exp_dims, q.dims)) == _d(L=1, T=-2):
        # "200 kg/cm2" is common on site for a stress, but kg is a mass: say it instead of guessing
        raise UnitError(f"{name}: kg and t are masses; for a force write kgf or tf")
    return q.require(exp_dims, name)


def num(x, name: str = "value") -> float:
    """A plain dimensionless number (accepts 'value' objects and numeric strings)."""
    return as_q(x, "1", name).si
