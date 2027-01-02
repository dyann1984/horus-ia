"""IFC check behind AEGIS GATE 6: STEP syntax, the IFC4 schema, and the meaning of the model. Standard library only.

1. Syntax (ISO 10303-21): envelope, header, strings and their escapes, numbers, lists, references.
2. Schema: for IFC4, each entity exists, has all its attributes, and each value has the declared type
   (`ifc4_schema.json`, generated from IfcOpenShell). Other schemas get the syntax and the checks of part 3 only.
3. Meaning: global ids, one project with a length unit, the spatial tree, attached property sets with unique names,
   JSON texts that parse, footprints that are one simple polygon, solids with height, storeys inside their solid, gross floor areas
   that agree with footprint and storeys.
4. Conventions: when the task brings an example or template IFC, what ALL its objects of a class have (property sets
   and their names, a body, parts, text or number), and its schema and length unit, are expected of the same class in the deliverable. Nothing here knows any task.

A file without findings can be opened and is coherent in these respects. That is not a review of the design.
"""
from __future__ import annotations

import contextvars
import functools
import json
import math
import pathlib
import re

# The example and template IFC files of the task in this session: [(name, bytes)]. One session is one asyncio task.
REFERENCES: contextvars.ContextVar = contextvars.ContextVar("ifc_references", default=())
MAX_SHOWN = 12
LEX = re.compile(r"""\s+|/\*.*?\*/|(?P<str>'(?:[^']|'')*')|(?P<bin>"[0-9A-Fa-f]*")|(?P<ref>\#\d+)|(?P<enum>\.[A-Za-z_][A-Za-z0-9_]*\.)
|(?P<num>[+-]?\d+(?:\.\d*(?:[Ee][+-]?\d+)?)?(?![\w.]))|(?P<key>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>[(),=;$*])|(?P<bad>.)""", re.S | re.X)
ESCAPE = re.compile(r"\\(?:\\|S\\.|P[A-I]\\|X\\[0-9A-Fa-f]{2}|X2\\(?:[0-9A-Fa-f]{4})+\\X0\\|X4\\(?:[0-9A-Fa-f]{8})+\\X0\\)", re.S)
GUID = re.compile(r"[0-3][0-9A-Za-z_$]{21}")
GROSS = re.compile(r"gross_?floor_?area", re.I)  # what IFC calls GrossFloorArea: all storeys together
HEADER_ARGS = {"FILE_DESCRIPTION": 2, "FILE_NAME": 7, "FILE_SCHEMA": 1}


class StepError(ValueError):
    pass


class Ref(int):
    """#n"""


class Enum(str):
    """.NAME."""


class Typed(tuple):
    """KEYWORD(value): (keyword, [arguments])"""


class Omitted:
    def __repr__(self):
        return "*"


STAR = Omitted()


@functools.lru_cache(maxsize=1)
def schema() -> dict:
    return json.loads((pathlib.Path(__file__).parent / "ifc4_schema.json").read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=None)
def attributes(entity: str) -> tuple:
    """((name, optional, type, derived), ...) in the order of the STEP record, inherited ones first."""
    table, line, name = schema()["entities"], [], entity
    while name:
        line.append(name)
        name = table[name][0]
    out, derived = [], set()
    for name in reversed(line):
        out += [tuple(a) for a in table[name][2]]
        derived |= set(table[name][3])
    return tuple((*a, n in derived) for n, a in enumerate(out))


@functools.lru_cache(maxsize=None)
def is_a(entity: str, ancestor: str) -> bool:
    table = schema()["entities"]
    while entity in table:
        if entity == ancestor:
            return True
        entity = table[entity][0]
    return False


@functools.lru_cache(maxsize=None)
def members(select: str) -> frozenset:
    """Entities and defined types a SELECT admits, nested selects resolved."""
    out = set()
    for name in schema()["types"][select]["select"]:
        out |= members(name) if "select" in schema()["types"].get(name, {}) else {name}
    return frozenset(out)


def decode(text: str) -> str:
    """A STEP string as text; StepError names an escape that no reader accepts."""
    text, out, at = text[1:-1].replace("''", "'"), [], 0
    while True:
        cut = text.find("\\", at)
        if cut < 0:
            return "".join(out) + text[at:]
        m = ESCAPE.match(text, cut)
        if not m:
            raise StepError(f"illegal backslash {text[cut:cut + 2]!r} in a string: write a double quote as it is, an apostrophe "
                            "twice and a backslash twice")
        out.append(text[at:cut])
        code = m.group()
        if code == "\\\\":
            out.append("\\")
        elif code.startswith("\\X2\\"):
            out.append(bytes.fromhex(code[4:-4]).decode("utf-16-be", "replace"))
        elif code.startswith("\\X4\\"):
            out.append(bytes.fromhex(code[4:-4]).decode("utf-32-be", "replace"))
        elif code.startswith("\\X\\"):
            out.append(chr(int(code[3:], 16)))
        elif code.startswith("\\S\\"):
            out.append(chr(ord(code[3]) + 128))
        at = m.end()


def _tokens(text: str):
    for m in LEX.finditer(text):
        if m.lastgroup == "bad":
            raise StepError(f"unexpected {m.group()!r} near '{text[max(0, m.start() - 20):m.end() + 20].strip()}'")
        if m.lastgroup:
            yield m.lastgroup, m.group()


def _value(tokens, token):
    kind, text = token
    if kind == "str":
        return decode(text)
    if kind == "ref":
        return Ref(text[1:])
    if kind == "enum":
        return Enum(text[1:-1].upper())
    if kind == "num":
        return float(text) if "." in text else int(text)
    if kind == "bin":
        return text.encode()
    if text == "$":
        return None
    if text == "*":
        return STAR
    if text == "(":
        return _list(tokens)
    if kind == "key":
        if next(tokens, ("", ""))[1] != "(":
            raise StepError(f"{text} is not a STEP value")
        return Typed((text.upper(), _list(tokens)))
    raise StepError(f"missing or misplaced value before {text!r}")


def _list(tokens) -> list:
    out, token = [], next(tokens, ("", "end"))
    if token[1] == ")" and token[0] == "op":
        return out
    while True:
        out.append(_value(tokens, token))
        kind, text = next(tokens, ("", "end"))
        if kind == "op" and text == ")":
            return out
        if text != ",":
            raise StepError(f"expected ',' or ')' but found {text!r}" if text != "end" else "a parenthesis is not closed")
        token = next(tokens, ("", "end"))


def _call(text: str) -> tuple:
    """KEYWORD(arguments) -> (keyword, arguments)"""
    tokens = _tokens(text)
    first = next(tokens, ("", ""))
    if first[0] != "key":
        raise StepError("no entity name")
    value = _value(tokens, first)
    if next(tokens, None):
        raise StepError("text after the closing parenthesis")
    return value[0], value[1]


SPLIT = re.compile(r"/\*.*?\*/|'(?:[^']|'')*'|;", re.S)


def records(section: str):
    """The ';' terminated records of a section; the rest, if any, comes last with False."""
    at = 0
    for m in SPLIT.finditer(section):
        if m.group() == ";":
            yield section[at:m.start()], True
            at = m.end()
    rest = re.sub(r"/\*.*?\*/", "", section[at:], flags=re.S).strip()
    if rest:
        yield rest, False


class Model:
    """The entities of a file: {id: (TYPE, [values])}, and what was wrong while reading it."""

    def __init__(self, data: bytes):
        self.errors, self.items, self.schema = [], {}, ""
        text = data.decode("utf-8", "replace").lstrip("\ufeff").strip()
        masked = re.sub(r"/\*.*?\*/|'(?:[^']|'')*'", lambda m: "_" * len(m.group()), text, flags=re.S)
        envelope = re.fullmatch(r"ISO-10303-21\s*;[\s_]*HEADER\s*;(.*?)ENDSEC\s*;[\s_]*DATA\s*;(.*?)ENDSEC\s*;[\s_]*END-ISO-10303-21\s*;",
                                masked, re.S | re.I)
        if not envelope:
            self.errors.append("invalid STEP envelope (expected HEADER, DATA, ENDSEC and END-ISO-10303-21)")
            return
        self._header(text[slice(*envelope.span(1))])
        for record, closed in records(text[slice(*envelope.span(2))]):
            clean = re.sub(r"^(?:\s|/\*.*?\*/)+", "", record, flags=re.S)
            if not closed:
                self.errors.append("unterminated STEP entity record: " + clean[:60])
                continue
            m = re.match(r"#(\d+)\s*=\s*", clean)
            if not m:
                self.errors.append("invalid STEP entity record: " + clean.strip()[:70])
                continue
            number = int(m.group(1))
            try:
                item = _call(clean[m.end():])
            except (StepError, RecursionError) as exc:
                self.errors.append(f"#{number}: {exc}")
                item = ("", [])
            if number in self.items:
                self.errors.append(f"#{number}: duplicate entity ids (defined more than once)")
            self.items[number] = item

    def _header(self, section: str) -> None:
        found = {}
        for record, _ in records(section):
            try:
                name, values = _call(record)
                found[name] = values
            except StepError as exc:
                self.errors.append(f"HEADER: {exc}")
        for name, count in HEADER_ARGS.items():
            if name in found and len(found[name]) != count:
                self.errors.append(f"HEADER: {name} needs {count} values, found {len(found[name])}")
        names = found.get("FILE_SCHEMA") or [[]]
        self.schema = names[0][0].upper() if isinstance(names[0], list) and names[0] and isinstance(names[0][0], str) else ""
        if not re.fullmatch(r"IFC[0-9][0-9A-Z_]*", self.schema):
            self.errors.append("missing or invalid IFC FILE_SCHEMA")

    def of(self, kind: str) -> list:
        return [n for n, (t, _) in self.items.items() if t == kind or is_a(t, kind)]

    def get(self, number, name: str):
        """An attribute by name; None when it is not there."""
        kind, values = self.items.get(number, ("", []))
        if kind not in schema()["entities"]:
            return None
        for at, a in enumerate(attributes(kind)):
            if a[0] == name:
                return values[at] if at < len(values) else None
        return None

    def label(self, number) -> str:
        name = self.get(number, "Name")
        return f"#{number} {self.items[number][0]}" + (f" '{name}'" if isinstance(name, str) else "")


# ------------------------------------------------------------------ schema
def _expected(kind) -> str:
    if isinstance(kind, list):
        return f"a list of {_expected(kind[2])}"
    names = {"S": "a quoted text", "R": "a real number written with a point", "I": "an integer", "B": ".T. or .F.", "Y": "a binary"}
    if kind in names:
        return names[kind]
    if kind[0] == "E":
        return "a reference to " + kind[1:]
    spec = schema()["types"][kind[1:]]
    if "enum" in spec:
        return "one of ." + "., .".join(spec["enum"][:6]) + "."
    if "select" in spec:
        typed = sorted(m for m in members(kind[1:]) if m not in schema()["entities"])
        if "IFCLABEL" in typed:
            return "a typed value such as IFCLABEL('text'), IFCREAL(1.5) or IFCINTEGER(1)"
        return "one of " + ", ".join(sorted(members(kind[1:]))[:4])
    return _expected(spec["is"])


def _fits(model: Model, value, kind) -> str:
    """'' or what is wrong with a value for a declared type."""
    bad = f"needs {_expected(kind)}"
    if value is None or value is STAR:
        return bad
    if isinstance(kind, list):
        if not isinstance(value, list):
            return bad
        low, high, inner = kind
        if len(value) < low or (high >= 0 and len(value) > high):
            return f"needs {low}{'' if high == low else ' or more' if high < 0 else f' to {high}'} elements, found {len(value)}"
        return next((e for e in (_fits(model, v, inner) for v in value) if e), "")
    if kind[0] == "E":
        if not isinstance(value, Ref):
            return bad
        target = model.items.get(value, ("", []))[0]
        return "" if not target or is_a(target, kind[1:]) else f"{bad}, but #{int(value)} is {target}"
    if kind[0] == "T":
        spec = schema()["types"][kind[1:]]
        if "enum" in spec:
            return "" if isinstance(value, Enum) and value in spec["enum"] else bad
        if "is" in spec:
            return _fits(model, value, spec["is"])
        allowed = members(kind[1:])
        if isinstance(value, Ref):
            target = model.items.get(value, ("", []))[0]
            return "" if not target or any(is_a(target, a) for a in allowed) else f"{bad}, but #{int(value)} is {target}"
        if not isinstance(value, Typed):
            return bad
        if value[0] in schema()["entities"]:
            return f"has {value[0]}(...) inside another record: give it its own #number and refer to it"
        if value[0] not in allowed:
            return bad
        inner = schema()["types"][value[0]]["is"]
        if len(value[1]) != 1:
            return f"{value[0]} takes one value"
        return _fits(model, value[1][0], inner)
    if kind == "S":
        return "" if isinstance(value, str) and not isinstance(value, Enum) else bad
    if kind == "R":
        return "" if isinstance(value, float) and math.isfinite(value) else bad
    if kind == "I":
        return "" if isinstance(value, int) and not isinstance(value, Ref) else bad
    if kind == "B":
        return "" if isinstance(value, Enum) and value in ("T", "F", "U") else bad
    return "" if isinstance(value, bytes) else bad


def _nested(value):
    """An entity written inside a value, or ''."""
    if isinstance(value, Typed):
        return value[0] if value[0] in schema()["entities"] else _nested(value[1])
    if isinstance(value, list):
        return next((n for n in map(_nested, value) if n), "")
    return ""


def check_schema(model: Model) -> list:
    table, out = schema()["entities"], []
    for number, (kind, values) in model.items.items():
        if not kind:
            continue  # already reported as unreadable
        if kind not in table:
            out.append(f"#{number}: {kind} does not exist in IFC4")
            continue
        if table[kind][1]:
            out.append(f"#{number}: {kind} is abstract; use one of its subtypes")
            continue
        wanted = attributes(kind)
        if len(values) != len(wanted):
            out.append(f"#{number}: {kind} requires {len(wanted)} attributes, found {len(values)}: "
                       + ", ".join(a[0] + ("?" if a[1] else "") for a in wanted))
            continue
        for value, (name, optional, type_, derived) in zip(values, wanted):
            if derived and value is STAR or optional and value is None:
                continue
            inner = _nested(value)
            why = (f"has {inner}(...) inside another record: give it its own #number and refer to it" if inner
                   else _fits(model, value, type_))
            if why:
                out.append(f"#{number}: {kind}.{name} {why}")
    return out


# ------------------------------------------------------------------ meaning
def _refs(value):
    if isinstance(value, Ref):
        yield int(value)
    elif isinstance(value, (list, Typed)):
        for v in value:
            yield from _refs(v)


def _plain(value):
    """The value inside IFCLABEL('x'), IFCREAL(1.) ..."""
    return value[1][0] if isinstance(value, Typed) and len(value[1]) == 1 else value


def psets(model: Model) -> dict:
    """{object id: {set name: {property name: value}}} of the directly attached property sets."""
    out: dict = {}
    for rel in model.of("IFCRELDEFINESBYPROPERTIES"):
        for definition in _refs(model.get(rel, "RelatingPropertyDefinition")):
            if model.items.get(definition, ("",))[0] != "IFCPROPERTYSET":
                continue
            values = {model.get(p, "Name"): _plain(model.get(p, "NominalValue")) for p in _refs(model.get(definition, "HasProperties"))}
            for target in _refs(model.get(rel, "RelatedObjects")):
                out.setdefault(target, {})[model.get(definition, "Name")] = values
    return out


def parts(model: Model) -> dict:
    """{whole id: [part ids]} from IfcRelAggregates."""
    out: dict = {}
    for rel in model.of("IFCRELAGGREGATES"):
        whole = model.get(rel, "RelatingObject")
        out.setdefault(int(whole) if isinstance(whole, Ref) else 0, []).extend(_refs(model.get(rel, "RelatedObjects")))
    return out


def bodies(model: Model, product: int) -> list:
    """The items of a product's shape representations, except axes and footprints given beside the body."""
    shape, out = model.get(product, "Representation"), []
    for rep in _refs(model.get(shape, "Representations")) if isinstance(shape, Ref) else ():
        if model.get(rep, "RepresentationIdentifier") in ("Body", "Facetation", None):
            out += list(_refs(model.get(rep, "Items")))
    return out


def outline(model: Model, curve) -> list | None:
    """The points of a polygonal curve, without the repeated last one; None for curves that are not polygons."""
    kind = model.items.get(curve, ("",))[0]
    if kind == "IFCPOLYLINE":
        points = [model.get(p, "Coordinates") for p in _refs(model.get(curve, "Points"))]
    elif kind == "IFCINDEXEDPOLYCURVE":
        points = model.get(model.get(curve, "Points"), "CoordList")
        segments = model.get(curve, "Segments")
        if not isinstance(points, list):
            return None
        if segments:
            if any(not isinstance(s, Typed) or s[0] != "IFCLINEINDEX" for s in segments):
                return None
            order = [i for s in segments for i in s[1][0]]
            if any(not 1 <= i <= len(points) for i in order):
                raise StepError("an index points outside its point list")
            points = [points[i - 1] for n, i in enumerate(order) if n == 0 or order[n - 1] != i]
    else:
        return None
    if not isinstance(points, list) or any(not isinstance(p, list) or len(p) < 2 for p in points):
        return None
    points = [(float(p[0]), float(p[1])) for p in points]
    points = [p for n, p in enumerate(points) if n == 0 or math.dist(p, points[n - 1]) > 1e-9]  # a corner given twice is one corner
    if len(points) > 1 and math.dist(points[0], points[-1]) < 1e-6:
        return points[:-1]
    raise StepError("its outline is not closed: repeat the first point at the end")


def polygon_error(points: list) -> str:
    """Why a closed outline is not one simple polygon, or ''."""
    n = len(points)
    if n < 3:
        return "its outline has fewer than 3 corners"
    area = sum(points[i - 1][0] * points[i][1] - points[i][0] * points[i - 1][1] for i in range(n)) / 2
    if abs(area) < 1e-9:
        return "its outline has no area"

    def side(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-9 else 1 if v > 0 else -1

    def on(a, b, c):
        return min(a[0], b[0]) - 1e-9 <= c[0] <= max(a[0], b[0]) + 1e-9 and min(a[1], b[1]) - 1e-9 <= c[1] <= max(a[1], b[1]) + 1e-9

    if n > 400:
        return ""  # the pairwise test is for drawn footprints, not for fine meshes
    for i in range(n):
        for j in range(i + 2, n - (i == 0)):  # the next side and the previous one share a corner
            a, b, c, d = points[i], points[i + 1], points[j], points[(j + 1) % n]
            s = side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b)
            crosses = s[0] * s[1] < 0 and s[2] * s[3] < 0
            touches = any(k == 0 and on(*seg) for k, seg in zip(s, ((a, b, c), (a, b, d), (c, d, a), (c, d, b))))
            if crosses or touches:
                return "its outline crosses or touches itself"
    return ""


def footprint_area(model: Model, product: int) -> float | None:
    """Area of the one polygon a product is extruded from; None when its body is anything else."""
    items = bodies(model, product)
    if len(items) != 1 or model.items.get(items[0], ("",))[0] != "IFCEXTRUDEDAREASOLID":
        return None
    try:
        points = outline(model, model.get(model.get(items[0], "SweptArea"), "OuterCurve"))
    except StepError:
        return None
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2 if points else None


def extrusion(model: Model, item: int) -> tuple:
    """(error, (bottom, top) in the object's own axes or None) of one IfcExtrudedAreaSolid."""
    depth, profile = model.get(item, "Depth"), model.get(item, "SweptArea")
    if not isinstance(depth, float) or depth <= 0:
        return "its solid has no height (Depth must be greater than 0)", None
    way = model.get(model.get(item, "ExtrudedDirection"), "DirectionRatios") or [0.0, 0.0, 1.0]
    size = math.hypot(*way)
    if len(way) != 3 or size < 1e-12 or abs(way[2]) / size < 1e-9:
        return "its solid is extruded along its own profile", None
    if model.get(profile, "ProfileType") == "CURVE":
        return "its profile is .CURVE.; a solid needs .AREA.", None
    curve = model.get(profile, "OuterCurve")
    if curve is not None:
        try:
            points = outline(model, curve)
        except StepError as exc:
            return str(exc), None
        if points is not None:
            why = polygon_error(points)
            if why:
                return why, None
    place = model.get(item, "Position")
    axis = model.get(model.get(place, "Axis"), "DirectionRatios") if place is not None else None
    if axis and (abs(axis[0]) > 1e-9 or abs(axis[1]) > 1e-9 or axis[2] <= 0):
        return "", None  # tilted: its height range is not worked out here
    base = (model.get(model.get(place, "Location"), "Coordinates") or [0.0] * 3) if place is not None else [0.0] * 3
    low = base[2] if len(base) > 2 else 0.0
    return "", tuple(sorted((low, low + depth * way[2] / size)))


def check_meaning(model: Model) -> list:
    out = []
    projects = model.of("IFCPROJECT")
    if len(projects) != 1:
        out.append(f"an IFC file needs exactly one IFCPROJECT, found {len(projects)}")
    seen: dict = {}
    for n in model.of("IFCROOT"):
        guid = model.get(n, "GlobalId")
        if not isinstance(guid, str) or not GUID.fullmatch(guid):
            out.append(f"#{n}: GlobalId {guid!r} is not valid: 22 characters of 0-9 A-Z a-z _ $, the first one 0 to 3")
        elif guid in seen:
            out.append(f"#{n}: GlobalId repeated from #{seen[guid]}; every object and relation needs its own")
        else:
            seen[guid] = n
    for p in projects:
        units = list(_refs(model.get(model.get(p, "UnitsInContext"), "Units")))
        if not any(model.get(u, "UnitType") == "LENGTHUNIT" for u in units):
            out.append("the project has no length unit (IFCUNITASSIGNMENT with a LENGTHUNIT)")

    tree, above = parts(model), {}
    for whole, children in tree.items():
        for child in children:
            if child in above:
                out.append(f"{model.label(child)} is part of two wholes")
            above[child] = whole
    for n in model.of("IFCSPATIALSTRUCTUREELEMENT"):
        at, steps = n, 0
        while at in above and steps <= len(above):
            at, steps = above[at], steps + 1
        if projects and at != projects[0]:
            out.append(f"{model.label(n)} is not under the project (IFCRELAGGREGATES: project, site, building, storey)")

    used = {r for n, (t, v) in model.items.items() if t != "IFCPROPERTYSET" for r in _refs(v)}
    for n in model.of("IFCPROPERTYSET"):
        names = [model.get(p, "Name") for p in _refs(model.get(n, "HasProperties"))]
        if n not in used:
            out.append(f"{model.label(n)} is not attached to any object (IFCRELDEFINESBYPROPERTIES)")
        if len(names) != len(set(names)):
            out.append(f"{model.label(n)} repeats a property name")
    for n in model.of("IFCPROPERTYSINGLEVALUE"):
        value = _plain(model.get(n, "NominalValue"))
        if isinstance(value, str) and value.lstrip()[:1] in ("{", "["):
            try:
                json.loads(value)
            except ValueError as exc:
                out.append(f"{model.label(n)} holds JSON that does not parse: {exc}")

    sets = psets(model)
    metres = length_unit(model) == "METRE"
    for n in model.of("IFCPRODUCT"):
        ranges, whole = [], True
        for item in bodies(model, n):
            if model.items.get(item, ("",))[0] != "IFCEXTRUDEDAREASOLID":
                whole = False
                continue
            why, span = extrusion(model, item)
            if why:
                out.append(f"{model.label(n)}: {why}")
            if span is None:
                whole = False
            else:
                ranges.append(span)
        storeys = [s for s in tree.get(n, []) if model.items.get(s, ("",))[0] == "IFCBUILDINGSTOREY"]
        levels = [model.get(s, "Elevation") for s in storeys]
        known = [e for e in levels if isinstance(e, float)]
        if len(known) != len({round(e, 6) for e in known}):
            out.append(f"{model.label(n)} has two storeys at the same elevation")
        area = footprint_area(model, n) if storeys else None
        for name, value in ((p, v) for s in sets.get(n, {}).values() for p, v in s.items() if GROSS.search(str(p))):
            if area and metres and isinstance(value, (int, float)) and abs(value - area * len(storeys)) > 0.01 * area * len(storeys):
                out.append(f"{model.label(n)}: {name} is {value:g}, but its footprint of {area:g} m2 x {len(storeys)} storey(s) gives "
                           f"{area * len(storeys):g}")
        if whole and ranges and model.items[n][0] == "IFCBUILDING":
            low, high = min(r[0] for r in ranges), max(r[1] for r in ranges)
            off = [e for e in known if not low - 1e-6 <= e <= high + 1e-6]
            if off:
                out.append(f"{model.label(n)} has a storey at {off[0]:g}, outside its solid ({low:g} to {high:g})")
    return out


# ------------------------------------------------------------------ conventions of the task's own example
def conventions(model: Model) -> dict:
    """{class: what every object of that class has}: property sets with their names, a body, classes of its parts."""
    sets, tree, out = psets(model), parts(model), {}
    for n in model.of("IFCOBJECTDEFINITION"):
        kind = model.items[n][0]
        mine = {"sets": {(s, p) for s, props in sets.get(n, {}).items() for p in props},
                "body": bool(bodies(model, n)) if is_a(kind, "IFCPRODUCT") else False,
                "parts": {model.items[c][0] for c in tree.get(n, []) if c in model.items}}
        old = out.get(kind)
        out[kind] = mine if old is None else {"sets": old["sets"] & mine["sets"], "body": old["body"] and mine["body"],
                                              "parts": old["parts"] & mine["parts"]}
    return out


def kind_of(value) -> str:
    return "a text" if isinstance(value, str) and not isinstance(value, Enum) else "a number" if isinstance(value, (int, float)) else "another value"


def value_kinds(model: Model) -> dict:
    """{(class, set, property): text or number} where all objects of the class agree."""
    seen: dict = {}
    for n, groups in psets(model).items():
        for s, props in groups.items():
            for p, v in props.items():
                seen.setdefault((model.items[n][0], s, p), set()).add(kind_of(v))
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1 and v != {"another value"}}


def length_unit(model: Model) -> str:
    """For example METRE or MILLI METRE; '' when the project states none."""
    for project in model.of("IFCPROJECT"):
        for u in _refs(model.get(model.get(project, "UnitsInContext"), "Units")):
            if model.get(u, "UnitType") == "LENGTHUNIT":
                return " ".join(str(x) for x in (model.get(u, "Prefix"), model.get(u, "Name")) if x)
    return ""


def check_conventions(model: Model, references) -> list:
    out, sets, tree = [], psets(model), parts(model)
    for name, data in references:
        ref = Model(data)
        if ref.errors:
            continue
        if ref.schema != model.schema:
            out.append(f"the file is {model.schema}, but {name} is {ref.schema}")
            continue
        if length_unit(ref) and length_unit(model) != length_unit(ref):
            out.append(f"the length unit is {length_unit(model)}, but {name} uses {length_unit(ref)}")
        kinds = value_kinds(ref)
        for kind, rule in conventions(ref).items():
            mine = [n for n, (t, _) in model.items.items() if t == kind]
            if not mine and (rule["sets"] or rule["body"]):
                out.append(f"no {kind} in the file, but {name} has it")
            for n in mine:
                have = {(s, p) for s, props in sets.get(n, {}).items() for p in props}
                missing = sorted(f"{s}.{p}" for s, p in rule["sets"] - have if isinstance(s, str) and isinstance(p, str))
                for s, props in sets.get(n, {}).items():
                    for p, v in props.items():
                        if kinds.get((kind, s, p), kind_of(v)) != kind_of(v):
                            out.append(f"{model.label(n)}: {s}.{p} is {kind_of(v)}, but {name} has {kinds[kind, s, p]} there")
                if missing:
                    out.append(f"{model.label(n)} lacks the properties {', '.join(missing[:8])} that every {kind} of {name} has")
                if rule["body"] and not bodies(model, n):
                    out.append(f"{model.label(n)} has no Body representation; every {kind} of {name} has one")
                lost = rule["parts"] - {model.items[c][0] for c in tree.get(n, []) if c in model.items}
                if lost and kind != "IFCPROJECT":
                    out.append(f"{model.label(n)} has no {', '.join(sorted(lost))} under it; every {kind} of {name} has")
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ all together
def grouped(errors: list) -> list:
    """Errors that differ only in the record they name are shown once, with their number."""
    groups: dict = {}
    for e in errors:
        key = re.sub(r"^#\d+(?= IFC)|^#\d+:|'[^']*'", "", e)
        groups.setdefault(key, []).append(e)
    lines = [g[0] + (f" [and {len(g) - 1} more like this]" if len(g) > 1 else "") for g in groups.values()]
    return lines[:MAX_SHOWN] + ([f"and {len(lines) - MAX_SHOWN} other kinds of error"] if len(lines) > MAX_SHOWN else [])


def solids(data: bytes) -> int:
    """Objects with a body in a file whose every record can be read; 0 for a file no reader would accept, or an empty one."""
    model = Model(data)
    if model.errors or {r for _, v in model.items.values() for r in _refs(v)} - set(model.items):
        return 0
    if model.schema == "IFC4" and check_schema(model):
        return 0
    return sum(1 for n in model.of("IFCPRODUCT") if bodies(model, n))


def check(data: bytes, references=None) -> tuple:
    """(errors, one-line summary) of an IFC file."""
    model = Model(data)
    errors = list(model.errors)
    if not model.items:
        if not errors:
            errors.append("no entities in DATA section")
        return grouped(errors), "no entities"
    dangling = sorted({r for _, v in model.items.values() for r in _refs(v)} - set(model.items))
    if dangling:
        errors.append(f"{len(dangling)} references to undefined entities, e.g. #{dangling[0]}")
    if model.schema == "IFC4":
        errors += check_schema(model)
    if not errors:  # the meaning of a file is read only when its records can be
        errors += check_meaning(model)
        errors += check_conventions(model, REFERENCES.get() if references is None else references)
    products = {}
    for kind, _ in model.items.values():
        if is_a(kind, "IFCPRODUCT"):
            products[kind] = products.get(kind, 0) + 1
    summary = f"schema {model.schema or '?'}, {len(model.items)} entities, {len(model.of('IFCPROJECT'))} IFCPROJECT"
    return grouped(errors), summary + "".join(f", {n} {k}" for k, n in sorted(products.items()))
