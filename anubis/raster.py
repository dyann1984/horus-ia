"""Visual processing of raster plans and diagrams (PNG), standard library only.

`decode_png` reads non-interlaced PNG (grey, grey+alpha, RGB, RGBA, palette; bit depths 1-8 and 16) into an
8-bit grey image, with limits against decompression bombs. `analyse_plan` binarises it (Otsu threshold),
finds horizontal and vertical line segments (runs of ink at least `min_len` pixels, merged across
neighbouring rows/columns into one line with its thickness), the ink bounding box, and, given a scale
(units per pixel or a known length in pixels), the segment lengths in drawing units. It reads geometry, not
text: labels need a vision model (HORUS_VISION) or OCR in the task container.
"""
from __future__ import annotations

import struct
import zlib

MAX_PIXELS = 40_000_000
MAX_DIM = 20_000
MAX_SEGMENTS = 2_000


class RasterError(ValueError):
    pass


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def decode_png(data: bytes) -> tuple[int, int, bytearray]:
    """(width, height, grey bytes row-major)."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RasterError("not a PNG")
    pos, idat, palette, ihdr = 8, [], None, None
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        if len(chunk) != length:
            raise RasterError("truncated PNG chunk")
        pos += 12 + length
        if kind == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"PLTE":
            palette = chunk
        elif kind == b"IDAT":
            idat.append(chunk)
        elif kind == b"IEND":
            break
    if ihdr is None:
        raise RasterError("PNG without IHDR")
    w, h, depth, ctype, _, _, interlace = ihdr
    if not (0 < w <= MAX_DIM and 0 < h <= MAX_DIM) or w * h > MAX_PIXELS:
        raise RasterError(f"image {w}x{h} is over the {MAX_PIXELS}-pixel limit")
    if interlace:
        raise RasterError("interlaced PNG is not supported; re-save it without interlacing")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None or depth not in (1, 2, 4, 8, 16) or (ctype in (2, 4, 6) and depth < 8):
        raise RasterError(f"unsupported PNG colour type {ctype} / depth {depth}")
    bpp_bits = channels * depth
    stride = (w * bpp_bits + 7) // 8
    expected = (stride + 1) * h
    d = zlib.decompressobj()
    raw = d.decompress(b"".join(idat), expected + 1)
    if len(raw) < expected or d.unconsumed_tail:
        raise RasterError("PNG data is shorter or longer than its header says")
    bpp = max(1, bpp_bits // 8)
    out = bytearray(w * h)
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                up_left = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], up_left)) & 0xFF
        elif f != 0:
            raise RasterError(f"bad PNG filter {f}")
        prev = line
        row = y * w
        if depth < 8:
            per, mask = 8 // depth, (1 << depth) - 1
            for x in range(w):
                v = (line[x // per] >> (8 - depth * (x % per + 1))) & mask
                if ctype == 3:
                    if palette is None or 3 * v + 2 >= len(palette):
                        raise RasterError("palette index out of range")
                    r, g, b = palette[3 * v:3 * v + 3]
                    out[row + x] = (r * 299 + g * 587 + b * 114) // 1000
                else:
                    out[row + x] = v * 255 // mask
        else:
            step = channels * (depth // 8)
            for x in range(w):
                o = x * step
                if ctype == 3:
                    v = line[o]
                    if palette is None or 3 * v + 2 >= len(palette):
                        raise RasterError("palette index out of range")
                    r, g, b = palette[3 * v:3 * v + 3]
                    out[row + x] = (r * 299 + g * 587 + b * 114) // 1000
                elif channels in (1, 2):
                    gv = line[o]
                    if channels == 2:  # composite on white
                        a = line[o + (depth // 8)]
                        gv = (gv * a + 255 * (255 - a)) // 255
                    out[row + x] = gv
                else:
                    b8 = depth // 8
                    r, g, b = line[o], line[o + b8], line[o + 2 * b8]
                    gv = (r * 299 + g * 587 + b * 114) // 1000
                    if channels == 4:
                        a = line[o + 3 * b8]
                        gv = (gv * a + 255 * (255 - a)) // 255
                    out[row + x] = gv
    return w, h, out


def otsu(grey: bytearray) -> int:
    hist = [0] * 256
    for v in grey:
        hist[v] += 1
    total, sum_all = len(grey), sum(i * c for i, c in enumerate(hist))
    best, thr, wb, sb = -1.0, 127, 0, 0
    for t in range(256):
        wb += hist[t]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += t * hist[t]
        mb, mf = sb / wb, (sum_all - sb) / wf
        between = wb * wf * (mb - mf) ** 2
        if between > best:
            best, thr = between, t
    return thr


def _runs(ink, w, h, horizontal, min_len):
    """Runs of ink along rows (horizontal) or columns, as (fixed, start, end)."""
    runs = []
    outer, inner = (h, w) if horizontal else (w, h)
    for a in range(outer):
        start = None
        for b in range(inner + 1):
            on = b < inner and ink[(a * w + b) if horizontal else (b * w + a)]
            if on and start is None:
                start = b
            elif not on and start is not None:
                if b - start >= min_len:
                    runs.append((a, start, b - 1))
                start = None
    return runs


def _merge(runs, tol=2):
    """Joins runs on neighbouring rows/columns that overlap into one line with a thickness."""
    lines = []
    open_: list = []
    for fixed, s, e in sorted(runs):
        hit = None
        for L in open_:
            if fixed - L["last"] <= 1 and abs(s - L["s"]) <= tol and abs(e - L["e"]) <= tol:
                hit = L
                break
        if hit:
            hit["last"], hit["n"] = fixed, hit["n"] + 1
            hit["s"], hit["e"] = min(hit["s"], s), max(hit["e"], e)
        else:
            L = {"first": fixed, "last": fixed, "s": s, "e": e, "n": 1}
            open_.append(L)
            lines.append(L)
        open_ = [L for L in open_ if fixed - L["last"] <= 1]
    return lines


def analyse_plan(data: bytes, *, min_len: int | None = None, units_per_pixel: float | None = None,
                 threshold: int | None = None) -> dict:
    w, h, grey = decode_png(data)
    thr = otsu(grey) if threshold is None else int(threshold)
    ink = bytearray(1 if v <= thr else 0 for v in grey)
    count = sum(ink)
    min_len = min_len or max(10, min(w, h) // 20)
    if count == 0:
        return {"width": w, "height": h, "threshold": thr, "ink_ratio": 0.0, "lines": []}
    xs = [i % w for i, v in enumerate(ink) if v]
    ys = [i // w for i, v in enumerate(ink) if v]
    out = []
    for horizontal in (True, False):
        for L in _merge(_runs(ink, w, h, horizontal, min_len)):
            length = L["e"] - L["s"] + 1
            thick = L["last"] - L["first"] + 1
            if length < 3 * thick:  # a filled block, not a line
                continue
            centre = (L["first"] + L["last"]) / 2
            seg = {"orientation": "horizontal" if horizontal else "vertical", "thickness_px": thick,
                   "length_px": length,
                   "from": [L["s"], centre] if horizontal else [centre, L["s"]],
                   "to": [L["e"], centre] if horizontal else [centre, L["e"]]}
            if units_per_pixel:
                seg["length"] = round(length * units_per_pixel, 6)
                seg["thickness"] = round(thick * units_per_pixel, 6)
            out.append(seg)
    out.sort(key=lambda s: -s["length_px"])
    thick = sorted({s["thickness_px"] for s in out})
    return {"width": w, "height": h, "threshold": thr, "ink_ratio": round(count / (w * h), 5),
            "ink_bbox": [min(xs), min(ys), max(xs), max(ys)], "lines_total": len(out),
            "line_thickness_classes_px": thick[:10], "lines": out[:MAX_SEGMENTS],
            "truncated": len(out) > MAX_SEGMENTS,
            "note": "geometry only; lengths assume the given scale and an unrotated, undistorted scan"}


def write_png_grey(w: int, h: int, grey: bytes) -> bytes:
    """A minimal 8-bit grey PNG (for tests and synthetic benchmark drawings)."""
    raw = b"".join(b"\x00" + bytes(grey[y * w:(y + 1) * w]) for y in range(h))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
