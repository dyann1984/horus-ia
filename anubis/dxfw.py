"""DXF writer (ASCII, AutoCAD R12 / AC1009), standard library only.

R12 is the most widely readable DXF dialect (every CAD program and ezdxf open it) and needs no handles or
object dictionaries. `write_dxf(spec)` takes {units: 'mm'|'cm'|'m'|'in'|'ft', layers: {name: {color}},
entities: [...]} with entities
  {"type": "line", "layer", "start": [x, y], "end": [x, y]}
  {"type": "polyline", "layer", "points": [[x, y], ...], "closed": bool}
  {"type": "circle", "layer", "center": [x, y], "radius"}
  {"type": "arc", "layer", "center": [x, y], "radius", "start_angle", "end_angle"}  (degrees, counter-clockwise)
  {"type": "text", "layer", "insert": [x, y], "height", "text", "rotation"?}
  {"type": "dimension", "layer", "start": [x, y], "end": [x, y], "offset", "text_height"?, "text"?}
A dimension is drawn as a dimension line, two extension lines, two ticks and a text with the measured
distance (or the given text): plain entities, so every reader shows it the same. Returns (bytes, report).
"""
from __future__ import annotations

import math
import re

UNITS = {"in": 1, "ft": 2, "mm": 4, "cm": 5, "m": 6}
LAYER_NAME = re.compile(r"^[A-Za-z0-9_\-$]{1,31}$")
MAX_ENTITIES = 200_000


class DxfError(ValueError):
    pass


def _n(v, what) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError) as exc:
        raise DxfError(f"{what} must be a number") from exc
    if not math.isfinite(x):
        raise DxfError(f"{what} must be finite")
    return x


def _pt(p, what):
    if not isinstance(p, (list, tuple)) or len(p) < 2:
        raise DxfError(f"{what} must be [x, y]")
    return _n(p[0], what), _n(p[1], what)


def _g(code, value) -> str:
    if isinstance(value, float):
        value = f"{value:.10g}"
    return f"{code:>3}\n{value}\n"


def _clean(text) -> str:
    return re.sub(r"[\r\n\x00-\x1f]", " ", str(text))[:250]


def write_dxf(spec: dict) -> tuple[bytes, dict]:
    if not isinstance(spec, dict):
        raise DxfError("spec must be an object")
    unit = spec.get("units", "mm")
    if unit not in UNITS:
        raise DxfError(f"units must be one of {sorted(UNITS)}")
    ents = spec.get("entities")
    if not isinstance(ents, list) or not ents:
        raise DxfError("give entities: a non-empty list")
    if len(ents) > MAX_ENTITIES:
        raise DxfError(f"more than {MAX_ENTITIES} entities")
    layers = dict(spec.get("layers") or {})
    xs, ys, out, counts = [], [], [], {}

    def layer_of(e):
        name = str(e.get("layer") or "0")
        if not LAYER_NAME.match(name):
            raise DxfError(f"bad layer name {name!r} (letters, digits, _ - $; up to 31)")
        layers.setdefault(name, {})
        return name

    def add(code_values):
        out.append("".join(_g(c, v) for c, v in code_values))

    def line(layer, a, b):
        add([(0, "LINE"), (8, layer), (10, a[0]), (20, a[1]), (30, 0.0), (11, b[0]), (21, b[1]), (31, 0.0)])
        xs.extend((a[0], b[0]))
        ys.extend((a[1], b[1]))

    def text(layer, at, h, s, rot=0.0):
        if h <= 0:
            raise DxfError("text height must be positive")
        add([(0, "TEXT"), (8, layer), (10, at[0]), (20, at[1]), (30, 0.0), (40, h), (1, _clean(s)), (50, rot)])
        xs.append(at[0])
        ys.append(at[1])

    measured = []
    for n, e in enumerate(ents, 1):
        if not isinstance(e, dict):
            raise DxfError(f"entity {n} must be an object")
        kind = e.get("type")
        lay = layer_of(e)
        counts[kind] = counts.get(kind, 0) + 1
        w = f"entity {n} ({kind})"
        if kind == "line":
            line(lay, _pt(e.get("start"), w + " start"), _pt(e.get("end"), w + " end"))
        elif kind == "polyline":
            pts = [_pt(p, w + " point") for p in e.get("points") or []]
            if len(pts) < 2:
                raise DxfError(f"{w}: at least 2 points")
            add([(0, "POLYLINE"), (8, lay), (66, 1), (10, 0.0), (20, 0.0), (30, 0.0), (70, 1 if e.get("closed") else 0)])
            for p in pts:
                add([(0, "VERTEX"), (8, lay), (10, p[0]), (20, p[1]), (30, 0.0)])
                xs.append(p[0])
                ys.append(p[1])
            add([(0, "SEQEND"), (8, lay)])
        elif kind in ("circle", "arc"):
            c, r = _pt(e.get("center"), w + " center"), _n(e.get("radius"), w + " radius")
            if r <= 0:
                raise DxfError(f"{w}: radius must be positive")
            codes = [(0, kind.upper()), (8, lay), (10, c[0]), (20, c[1]), (30, 0.0), (40, r)]
            if kind == "arc":
                codes += [(50, _n(e.get("start_angle"), w + " start_angle")), (51, _n(e.get("end_angle"), w + " end_angle"))]
            add(codes)
            xs.extend((c[0] - r, c[0] + r))
            ys.extend((c[1] - r, c[1] + r))
        elif kind == "text":
            text(lay, _pt(e.get("insert"), w + " insert"), _n(e.get("height", 2.5), w + " height"),
                 e.get("text", ""), _n(e.get("rotation", 0), w + " rotation"))
        elif kind == "dimension":
            a, b = _pt(e.get("start"), w + " start"), _pt(e.get("end"), w + " end")
            off = _n(e.get("offset", 0), w + " offset")
            dist = math.hypot(b[0] - a[0], b[1] - a[1])
            if dist <= 0:
                raise DxfError(f"{w}: start and end coincide")
            ux, uy = (b[0] - a[0]) / dist, (b[1] - a[1]) / dist
            nx, ny = -uy, ux
            a2, b2 = (a[0] + nx * off, a[1] + ny * off), (b[0] + nx * off, b[1] + ny * off)
            h = _n(e.get("text_height", max(dist / 40, 1e-6)), w + " text_height")
            line(lay, a, a2)
            line(lay, b, b2)
            line(lay, a2, b2)
            for p in (a2, b2):  # 45-degree ticks
                t = h / 2
                line(lay, (p[0] - (ux + nx) * t, p[1] - (uy + ny) * t), (p[0] + (ux + nx) * t, p[1] + (uy + ny) * t))
            label = e.get("text") if e.get("text") not in (None, "") else f"{dist:.6g}"
            mid = ((a2[0] + b2[0]) / 2 + nx * h * 0.6, (a2[1] + b2[1]) / 2 + ny * h * 0.6)
            text(lay, mid, h, label, math.degrees(math.atan2(uy, ux)))
            measured.append({"entity": n, "measured": round(dist, 9), "text": str(label)})
        else:
            raise DxfError(f"entity {n}: type must be line, polyline, circle, arc, text or dimension")
    for name, props in layers.items():
        if not LAYER_NAME.match(name):
            raise DxfError(f"bad layer name {name!r}")
        color = int((props or {}).get("color", 7)) if isinstance(props, dict) else 7
        if not 1 <= color <= 255:
            raise DxfError(f"layer {name}: color must be 1-255")
        layers[name] = color
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    head = (_g(0, "SECTION") + _g(2, "HEADER") + _g(9, "$ACADVER") + _g(1, "AC1009") + _g(9, "$DWGCODEPAGE") + _g(3, "ANSI_1252") + _g(9, "$INSUNITS")
            + _g(70, UNITS[unit]) + _g(9, "$EXTMIN") + _g(10, xmin) + _g(20, ymin) + _g(30, 0.0) + _g(9, "$EXTMAX")
            + _g(10, xmax) + _g(20, ymax) + _g(30, 0.0) + _g(0, "ENDSEC"))
    tables = (_g(0, "SECTION") + _g(2, "TABLES") + _g(0, "TABLE") + _g(2, "LTYPE") + _g(70, 1) + _g(0, "LTYPE")
              + _g(2, "CONTINUOUS") + _g(70, 0) + _g(3, "Solid line") + _g(72, 65) + _g(73, 0) + _g(40, 0.0)
              + _g(0, "ENDTAB") + _g(0, "TABLE") + _g(2, "LAYER") + _g(70, len(layers))
              + "".join(_g(0, "LAYER") + _g(2, k) + _g(70, 0) + _g(62, c) + _g(6, "CONTINUOUS")
                        for k, c in sorted(layers.items()))
              + _g(0, "ENDTAB") + _g(0, "ENDSEC"))
    body = _g(0, "SECTION") + _g(2, "ENTITIES") + "".join(out) + _g(0, "ENDSEC") + _g(0, "EOF")
    data = (head + tables + body).encode("cp1252", "replace")
    return data, {"format": "dxf R12", "units": unit, "entities": counts, "layers": sorted(layers),
                  "extents": {"min": [xmin, ymin], "max": [xmax, ymax]}, "dimensions": measured}
