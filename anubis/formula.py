"""A small spreadsheet formula evaluator: numbers, strings, booleans, cell references and ranges (optionally
sheet-qualified), + - * / ^ & and comparisons, and a fixed list of functions. It never calls eval.

`evaluate(formula, lookup)` takes the formula text (with or without '=') and a function lookup(sheet, ref)
that returns a cell's value (sheet is None for the current sheet). Unsupported syntax raises FormulaError;
Excel errors (#DIV/0! and the like) come back as XLError values, as a spreadsheet would show them.
"""
from __future__ import annotations

import math
import re


class FormulaError(ValueError):
    """The formula uses something this evaluator does not support."""


class XLError(str):
    """An Excel error value such as #DIV/0!."""


DIV0, VALUE, NAME, NA, REF, NUM = (XLError(x) for x in ("#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#REF!", "#NUM!"))
MAX_RANGE = 100_000
MAX_FORMULA = 8192
MAX_NESTING = 64
RISKY = re.compile(r"\||\b(?:CALL|REGISTER(?:\.ID)?|EXEC|WEBSERVICE|FILTERXML|HYPERLINK|RTD|INFO|DDE|IMPORT(?:DATA|XML|HTML|RANGE|FEED)|IMAGE)\s*\(", re.I)
TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>"(?:[^"]|"")*")
  | (?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?)
  | (?P<num>\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<func>[A-Za-z][A-Za-z0-9.]*(?=\())
  | (?P<bool>TRUE|FALSE)\b
  | (?P<op><>|<=|>=|[-+*/^&=<>(),%:;])
""", re.X | re.I)


def col_index(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n


def col_letters(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def split_ref(ref: str) -> tuple[int, int]:
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d+)", ref)
    if not m:
        raise FormulaError(f"bad cell reference {ref!r}")
    return col_index(m.group(1)), int(m.group(2))


def tokenize(text: str) -> list:
    out, pos = [], 0
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            raise FormulaError(f"cannot read the formula at {text[pos:pos + 12]!r}")
        pos = m.end()
        kind = m.lastgroup
        if kind != "ws":
            out.append((kind, m.group()))
    return out


def _num(v):
    if isinstance(v, XLError):
        raise _Err(v)
    if isinstance(v, bool):
        return float(v)
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except ValueError as exc:
        raise _Err(VALUE) from exc


def _text(v):
    if isinstance(v, XLError):
        raise _Err(v)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


class _Err(Exception):
    def __init__(self, err):
        super().__init__(err)
        self.err = err


def _flat(args):
    for a in args:
        if isinstance(a, list):
            yield from a
        else:
            yield a


def _numbers(args):
    out = []
    for a in args:
        if isinstance(a, list):  # ranges: text and blanks are skipped, as in Excel
            for v in a:
                if isinstance(v, XLError):
                    raise _Err(v)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append(float(v))
        else:
            out.append(_num(a))
    return out


def _round(x, digits=0):
    x, d = _num(x), int(_num(digits))
    q = 10.0 ** d
    return math.copysign(math.floor(abs(x) * q + 0.5 + 1e-9) / q, x)


def _avg(*a):
    n = _numbers(a)
    if not n:
        raise _Err(DIV0)
    return sum(n) / len(n)


FUNCS = {
    "SUM": lambda *a: sum(_numbers(a)),
    "PRODUCT": lambda *a: math.prod(_numbers(a)) if _numbers(a) else 0.0,
    "AVERAGE": _avg,
    "MIN": lambda *a: min(_numbers(a), default=0.0),
    "MAX": lambda *a: max(_numbers(a), default=0.0),
    "COUNT": lambda *a: float(sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in _flat(a))),
    "COUNTA": lambda *a: float(sum(v not in (None, "") for v in _flat(a))),
    "ROUND": _round,
    "ROUNDUP": lambda x, d=0: math.copysign(math.ceil(abs(_num(x)) * 10 ** _num(d) - 1e-9) / 10 ** _num(d), _num(x)),
    "ROUNDDOWN": lambda x, d=0: math.copysign(math.floor(abs(_num(x)) * 10 ** _num(d) + 1e-9) / 10 ** _num(d),
                                              _num(x)),
    "ABS": lambda x: abs(_num(x)),
    "SQRT": lambda x: math.sqrt(_num(x)) if _num(x) >= 0 else (_ for _ in ()).throw(_Err(NUM)),
    "POWER": lambda x, y: _num(x) ** _num(y),
    "PI": lambda: math.pi,
    "SIN": lambda x: math.sin(_num(x)), "COS": lambda x: math.cos(_num(x)), "TAN": lambda x: math.tan(_num(x)),
    "RADIANS": lambda x: math.radians(_num(x)), "DEGREES": lambda x: math.degrees(_num(x)),
    "LN": lambda x: math.log(_num(x)), "LOG10": lambda x: math.log10(_num(x)), "EXP": lambda x: math.exp(_num(x)),
    "INT": lambda x: float(math.floor(_num(x))),
    "MOD": lambda x, y: (_num(x) % _num(y)) if _num(y) else (_ for _ in ()).throw(_Err(DIV0)),
    "IF": None,  # lazy: handled by the parser
    "AND": lambda *a: all(bool(_num(v)) if not isinstance(v, bool) else v for v in _flat(a)),
    "OR": lambda *a: any(bool(_num(v)) if not isinstance(v, bool) else v for v in _flat(a)),
    "NOT": lambda x: not (x if isinstance(x, bool) else bool(_num(x))),
    "CONCATENATE": lambda *a: "".join(_text(v) for v in a),
    "LEN": lambda x: float(len(_text(x))),
    "SUMPRODUCT": None,  # handled below (needs ranges of equal size)
}


def _sumproduct(*ranges):
    if not ranges or any(not isinstance(r, list) for r in ranges) or len({len(r) for r in ranges}) != 1:
        raise _Err(VALUE)
    total = 0.0
    for row in zip(*ranges):
        p = 1.0
        for v in row:
            p *= v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
        total += p
    return total


class _Parser:
    def __init__(self, tokens, lookup):
        self.t, self.i, self.lookup, self.depth = tokens, 0, lookup, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self, value=None):
        tok = self.peek()
        if tok[0] is None or (value is not None and tok[1] != value):
            raise FormulaError(f"expected {value or 'more'} in the formula")
        self.i += 1
        return tok

    def parse(self):
        v = self.compare()
        if self.i != len(self.t):
            raise FormulaError(f"unexpected {self.peek()[1]!r}")
        return v

    def compare(self):
        a = self.concat()
        while self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            b = self.concat()
            a = _cmp(op, a, b)
        return a

    def concat(self):
        a = self.add()
        while self.peek()[1] == "&":
            self.take()
            a = _text(a) + _text(self.add())
        return a

    def add(self):
        a = self.mul()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            b = self.mul()
            a = _num(a) + _num(b) if op == "+" else _num(a) - _num(b)
        return a

    def mul(self):
        a = self.power()
        while self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            b = self.power()
            if op == "*":
                a = _num(a) * _num(b)
            else:
                d = _num(b)
                if d == 0:
                    raise _Err(DIV0)
                a = _num(a) / d
        return a

    def power(self):
        a = self.unary()
        while self.peek()[1] == "^":
            self.take()
            a = _num(a) ** _num(self.unary())
        return a

    def unary(self):
        if self.peek()[1] in ("-", "+"):
            op = self.take()[1]
            v = _num(self.unary())
            return -v if op == "-" else v
        v = self.primary()
        while self.peek()[1] == "%":
            self.take()
            v = _num(v) / 100.0
        return v

    def primary(self):
        self.depth += 1
        if self.depth > MAX_NESTING:
            raise FormulaError(f"formula nested deeper than {MAX_NESTING}")
        try:
            return self._primary()
        finally:
            self.depth -= 1

    def _primary(self):
        kind, val = self.take()
        if kind == "num":
            return float(val)
        if kind == "str":
            return val[1:-1].replace('""', '"')
        if kind == "bool":
            return val.upper() == "TRUE"
        if kind == "ref":
            return self.ref(val)
        if kind == "func":
            return self.call(val.upper())
        if val == "(":
            v = self.compare()
            self.take(")")
            return v
        raise FormulaError(f"unexpected {val!r}")

    def ref(self, text):
        sheet = None
        if "!" in text:
            sheet, text = text.rsplit("!", 1)
            sheet = sheet[1:-1].replace("''", "'") if sheet.startswith("'") else sheet
        if ":" in text:
            a, b = text.split(":")
            (c1, r1), (c2, r2) = split_ref(a), split_ref(b)
            c1, c2, r1, r2 = min(c1, c2), max(c1, c2), min(r1, r2), max(r1, r2)
            if (c2 - c1 + 1) * (r2 - r1 + 1) > MAX_RANGE:
                raise FormulaError("range too large")
            return [self.lookup(sheet, f"{col_letters(c)}{r}") for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]
        c, r = split_ref(text)
        return self.lookup(sheet, f"{col_letters(c)}{r}")

    def args(self):
        self.take("(")
        out = []
        if self.peek()[1] == ")":
            self.take()
            return out
        while True:
            out.append(self.compare())
            if self.peek()[1] in (",", ";"):
                self.take()
                continue
            self.take(")")
            return out

    def call(self, name):
        if name not in FUNCS:
            raise FormulaError(f"function {name} is not supported")
        if name == "IF":  # evaluate only the branch taken
            self.take("(")
            cond = self.compare()
            results = []  # both branches are parsed; an error in the branch not taken does not surface
            while self.peek()[1] in (",", ";"):
                self.take()
                try:
                    results.append(("ok", self.compare()))
                except _Err as e:
                    results.append(("err", e))
            self.take(")")
            c =cond if isinstance(cond, bool) else bool(_num(cond))
            pick = results[0] if c else (results[1] if len(results) > 1 else ("ok", False))
            if pick[0] == "err":
                raise pick[1]
            return pick[1]
        args = self.args()
        if name == "SUMPRODUCT":
            return _sumproduct(*args)
        try:
            return FUNCS[name](*args)
        except TypeError as exc:
            raise FormulaError(f"{name}: wrong number of arguments") from exc
        except (ValueError, OverflowError) as exc:
            raise _Err(NUM) from exc


def _cmp(op, a, b):
    if isinstance(a, XLError) or isinstance(b, XLError):
        raise _Err(a if isinstance(a, XLError) else b)
    if isinstance(a, str) or isinstance(b, str):
        a, b = _text(a).lower(), _text(b).lower()
    else:
        a, b = _num(a), _num(b)
    return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]


def risky(formula: str) -> bool:
    """DDE links and functions that reach outside the workbook (network, files, macros)."""
    return bool(RISKY.search(re.sub(r'"(?:[^"]|"")*"', '""', formula)))


def evaluate(formula: str, lookup):
    text = formula[1:] if formula.startswith("=") else formula
    if len(text) > MAX_FORMULA:
        raise FormulaError(f"formula longer than {MAX_FORMULA} characters")
    try:
        value = _Parser(tokenize(text), lookup).parse()
    except _Err as e:
        return e.err
    if isinstance(value, list):
        raise FormulaError("a range is not a single value")
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return NUM
    return value
