"""Plans and diagrams: DXF (ASCII), SVG and raster images, read with the standard library.

What comes out is what the file states, never a guess: layers, entity counts and lengths, texts and dimension
values (the measurement the CAD program stored, and any text override), units from $INSUNITS, and extents.
Raster images (PNG, JPEG, GIF, BMP) give their size here; their content can be shown to a vision-capable model
(see anubis.tools), since reading a scanned drawing needs a model, not a parser.
"""
from __future__ import annotations

import math
import re
import struct
import xml.etree.ElementTree as ET

MAX_ENTITIES = 500_000
MAX_TEXTS = 400
INSUNITS = {0: "unitless", 1: "in", 2: "ft", 3: "mi", 4: "mm", 5: "cm", 6: "m", 7: "km", 8: "microinch", 9: "mil",
            10: "yd", 13: "um", 14: "dm"}
MTEXT_CODES = re.compile(r"\\[ACcFfHhQTWp][^;]*;|\\[LlOoKkNn]|[{}]|\\S([^;]*);")


def sniff(name: str, data: bytes) -> str:
    low = name.lower()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:2] == b"BM":
        return "bmp"
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        return next((e for e in ("docx", "xlsx", "xlsm", "zip") if low.endswith("." + e)), "zip")
    head = data[:2048].lstrip()
    if low.endswith(".svg") or (head.startswith(b"<") and b"<svg" in data[:4096]):
        return "svg"
    if low.endswith(".dxf") or re.match(rb"\s*0\s*\r?\n\s*SECTION", data[:200]):
        return "dxf"
    if data.startswith(b"ISO-10303-21"):
        return "ifc"
    if b"AC10" == data[:4]:
        return "dwg"
    return low.rsplit(".", 1)[-1] if "." in low else "unknown"


# ---------------------------------------------------------------- raster

def image_info(data: bytes) -> dict:
    kind = sniff("", data)
    w = h = None
    extra = {}
    if kind == "png" and len(data) >= 26:
        w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
        extra = {"bit_depth": depth, "color": {0: "gray", 2: "rgb", 3: "palette", 4: "gray+alpha",
                                               6: "rgba"}.get(ctype, str(ctype))}
        m = re.search(rb"pHYs(.{4})(.{4})(.)", data[:4096], re.S)
        if m and m.group(3) == b"\x01":
            extra["dpi"] = round(struct.unpack(">I", m.group(1))[0] * 0.0254)
    elif kind == "jpeg":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                extra = {"components": data[i + 9]}
                break
            i += 2 + seg
    elif kind == "gif" and len(data) >= 10:
        w, h = struct.unpack("<HH", data[6:10])
    elif kind == "bmp" and len(data) >= 26:
        w, h = struct.unpack("<ii", data[18:26])
        h = abs(h)
    if w is None:
        raise ValueError("not a PNG, JPEG, GIF or BMP image, or its header is damaged")
    mime = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif", "bmp": "image/bmp"}[kind]
    return {"format": kind, "mime": mime, "width": w, "height": h, "bytes": len(data), **extra}


# ---------------------------------------------------------------- DXF

def _pairs(text: str):
    lines = text.splitlines()
    for i in range(0, len(lines) - 1, 2):
        try:
            yield int(lines[i].strip()), lines[i + 1].strip()
        except ValueError:
            continue


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _clean_mtext(s: str) -> str:
    s = s.replace("\\P", "\n").replace("%%c", "Ã˜").replace("%%d", "Â°").replace("%%p", "Â±")
    s = re.sub(r"\\S([^;^/#]*)[\^/#]([^;]*);", r"\1/\2", s)
    return MTEXT_CODES.sub("", s).strip()


def read_dxf(data: bytes, max_texts: int = MAX_TEXTS) -> dict:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1252", "replace")
    if "SECTION" not in text[:2000]:
        raise ValueError("not an ASCII DXF (binary DXF and DWG are not read)")
    header, layers, ents = {}, {}, []
    section, cur, var = None, None, None
    it = _pairs(text)
    for code, val in it:
        if code == 0:
            if cur is not None:
                ents.append(cur)
                cur = None
            if val == "SECTION":
                section = None
                continue
            if val == "ENDSEC":
                section = None
                continue
            if section == "ENTITIES" or (section == "TABLES" and val == "LAYER"):
                if len(ents) >= MAX_ENTITIES:
                    break
                cur = {"type": val, "codes": [], "section": section}
            continue
        if code == 2 and section is None:
            section = val
            continue
        if section == "HEADER":
            if code == 9:
                var = val
                header.setdefault(var, [])
            elif var:
                header[var].append((code, val))
            continue
        if cur is not None:
            cur["codes"].append((code, val))
    if cur is not None:
        ents.append(cur)
    out_ents = []
    for e in ents:
        if e["section"] == "TABLES":
            d = dict(e["codes"])
            layers[d.get(2)] = {"color": int(_f(d.get(62), 7)), "linetype": d.get(6)}
            continue
        out_ents.append(e)
    units_code = int(_f((header.get("$INSUNITS") or [(70, "0")])[0][1]))
    counts, per_layer, texts, dims, lengths = {}, {}, [], [], {}
    xs, ys = [], []
    poly = None  # an R12 POLYLINE being collected: [layer, closed, points]
    for e in out_ents:
        t = e["type"]
        if t in ("VERTEX", "SEQEND"):
            if poly is not None and t == "VERTEX":
                vd = dict(e["codes"])
                poly[2].append((_f(vd.get(10)), _f(vd.get(20))))
                xs.append(poly[2][-1][0])
                ys.append(poly[2][-1][1])
            elif poly is not None:
                seq = poly[2] + poly[2][:1] if poly[1] else poly[2]
                plen = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(seq, seq[1:]))
                if plen:
                    lengths[poly[0]] = lengths.get(poly[0], 0.0) + plen
                poly = None
            continue
        d: dict = {}
        multi: dict = {}
        for c, v in e["codes"]:
            d.setdefault(c, v)
            multi.setdefault(c, []).append(v)
        layer = d.get(8, "0")
        counts[t] = counts.get(t, 0) + 1
        per_layer[layer] = per_layer.get(layer, 0) + 1
        length = 0.0
        if t == "LINE":
            x1, y1, x2, y2 = _f(d.get(10)), _f(d.get(20)), _f(d.get(11)), _f(d.get(21))
            xs += [x1, x2]
            ys += [y1, y2]
            length = math.hypot(x2 - x1, y2 - y1)
        elif t in ("LWPOLYLINE",):
            px, py = [_f(v) for v in multi.get(10, [])], [_f(v) for v in multi.get(20, [])]
            pts = list(zip(px, py))
            xs += px
            ys += py
            closed = int(_f(d.get(70))) & 1
            seq = pts + pts[:1] if closed else pts
            length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(seq, seq[1:]))
        elif t == "POLYLINE":
            poly = [layer, int(_f(d.get(70))) & 1, []]
        elif t in ("CIRCLE", "ARC"):
            cx, cy, r = _f(d.get(10)), _f(d.get(20)), _f(d.get(40))
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
            if t == "CIRCLE":
                length = 2 * math.pi * r
            else:
                a0, a1 = _f(d.get(50)), _f(d.get(51))
                length = math.radians((a1 - a0) % 360 or 360) * r
        elif t in ("TEXT", "MTEXT", "ATTRIB"):
            raw = "".join(multi.get(3, [])) + d.get(1, "")
            s = _clean_mtext(raw) if t == "MTEXT" else raw
            if s and len(texts) < max_texts:
                texts.append({"text": s, "layer": layer, "x": round(_f(d.get(10)), 4), "y": round(_f(d.get(20)), 4),
                              "height": _f(d.get(40)) or None})
            xs.append(_f(d.get(10)))
            ys.append(_f(d.get(20)))
        elif t == "DIMENSION":
            meas = d.get(42)
            override = d.get(1, "")
            dims.append({"measured": round(_f(meas), 6) if meas is not None else None,
                         "text": _clean_mtext(override) if override not in ("", "<>") else None,
                         "overridden": override not in ("", "<>") and "<>" not in override,
                         "layer": layer, "style": d.get(3)})
        if length:
            lengths[layer] = lengths.get(layer, 0.0) + length
    ext = None
    if xs and ys:
        ext = {"min": [round(min(xs), 6), round(min(ys), 6)], "max": [round(max(xs), 6), round(max(ys), 6)],
               "width": round(max(xs) - min(xs), 6), "height": round(max(ys) - min(ys), 6)}
    hdr_ext = {}
    for k in ("$EXTMIN", "$EXTMAX"):
        if k in header:
            hdr_ext[k] = [_f(v) for c, v in header[k] if c in (10, 20)]
    flags = []
    over = [x for x in dims if x["overridden"]]
    if over:
        flags.append(f"{len(over)} dimension text(s) override the measured value: check them against the geometry")
    return {"format": "dxf", "version": (header.get("$ACADVER") or [(1, None)])[0][1],
            "units": INSUNITS.get(units_code, str(units_code)), "layers": layers or None,
            "entities": counts, "entities_per_layer": per_layer,
            "length_per_layer": {k: round(v, 6) for k, v in lengths.items()},
            "extents": ext, "header_extents": hdr_ext or None, "texts": texts, "dimensions": dims[:max_texts],
            "flags": flags}


# ---------------------------------------------------------------- SVG

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_svg(data: bytes, max_texts: int = MAX_TEXTS) -> dict:
    if re.search(rb"<!DOCTYPE|<!ENTITY", data[:4096], re.I):
        raise ValueError("the SVG declares a DOCTYPE; not parsed")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"not well-formed SVG: {exc}") from exc
    if _local(root.tag) != "svg":
        raise ValueError("the root element is not <svg>")
    counts, texts, titles = {}, [], []
    for el in root.iter():
        tag = _local(el.tag)
        counts[tag] = counts.get(tag, 0) + 1
        if tag in ("text",) and len(texts) < max_texts:
            s = "".join(el.itertext()).strip()
            if s:
                texts.append({"text": s, "x": el.get("x"), "y": el.get("y")})
        elif tag in ("title", "desc") and (el.text or "").strip():
            titles.append({tag: el.text.strip()})
    return {"format": "svg", "width": root.get("width"), "height": root.get("height"), "viewBox": root.get("viewBox"),
            "elements": counts, "texts": texts, "titles": titles}
