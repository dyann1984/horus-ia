"""Visual processing of raster plans and diagrams (PNG), standard library only.

`decode_png` reads non-interlaced PNG (grey, grey+alpha, RGB, RGBA, palette; bit depths 1-8 and 16) into an
8-bit grey image, with limits against decompression bombs. `analyse_plan`:

* binarises it (Otsu threshold on a sample of at most 2 M pixels);
* finds horizontal and vertical line segments: runs of ink at least `min_len` pixels long, merged across
  neighbouring rows/columns into one line with its thickness;
* removes them and labels what is left into connected components (8-connected, run-length union-find),
  classifying each from its moments: a straight segment at any angle (`diagonals`), a circle or ring
  (`circles`) or another mark such as a symbol or text (`marks`);
* finds closed rectangles formed by the horizontal and vertical lines (`rectangles`: rooms, frames, columns);
* reports where the ink is (`regions`: a coarse tile density map) and can analyse a crop (`region`);
* and, given a scale, gives lengths in drawing units.

Speed: the per-pixel work runs in C (bytes.translate, regex scans over rows and strided columns, big-integer
SWAR for the PNG Up filter); images over `FAST_PIXELS` are OR-pooled 2x2 first (a 1-pixel line survives
pooling), and every result is mapped back to full-resolution pixels. It reads geometry, not text: labels need a
vision model (HORUS_VISION) or OCR in the task container.
"""
from __future__ import annotations

import math
import re
import struct
import time
import zlib
from itertools import accumulate

MAX_PIXELS = 40_000_000
MAX_DIM = 20_000
MAX_SEGMENTS = 2_000
MAX_RUNS = 3_000_000
FAST_PIXELS = 12_000_000
TILE = 256
_AND255 = (255).__and__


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
    lo = int.from_bytes(b"\x7f" * stride, "big")
    hi = int.from_bytes(b"\x80" * stride, "big")
    out = bytearray(w * h)
    prev = bytes(stride)
    if ctype == 3 and palette is not None:
        grey_of = bytes((palette[3 * i] * 299 + palette[3 * i + 1] * 587 + palette[3 * i + 2] * 114) // 1000
                        if 3 * i + 2 < len(palette) else 0 for i in range(256))
        n_pal = len(palette) // 3
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)]
        if f == 0:
            line = bytes(line)
        elif f == 2:  # Up: byte-wise add without carries, as one big-integer operation
            x, p = int.from_bytes(line, "big"), int.from_bytes(prev, "big")
            line = (((x & lo) + (p & lo)) ^ ((x ^ p) & hi)).to_bytes(stride, "big")
        elif f == 1:  # Sub: a running sum per channel byte
            buf = bytearray(line)
            for c in range(bpp):
                buf[c::bpp] = bytes(map(_AND255, accumulate(buf[c::bpp])))
            line = bytes(buf)
        elif f in (3, 4):
            buf = bytearray(line)
            for i in range(stride):
                left = buf[i - bpp] if i >= bpp else 0
                if f == 3:
                    buf[i] = (buf[i] + ((left + prev[i]) >> 1)) & 0xFF
                else:
                    up_left = prev[i - bpp] if i >= bpp else 0
                    buf[i] = (buf[i] + _paeth(left, prev[i], up_left)) & 0xFF
            line = bytes(buf)
        else:
            raise RasterError(f"bad PNG filter {f}")
        prev = line
        row = y * w
        if depth < 8:
            per, mask = 8 // depth, (1 << depth) - 1
            vals = [(line[x // per] >> (8 - depth * (x % per + 1))) & mask for x in range(w)]
            if ctype == 3:
                if palette is None or max(vals) >= n_pal:
                    raise RasterError("palette index out of range")
                out[row:row + w] = bytes(vals).translate(grey_of)
            else:
                out[row:row + w] = bytes(v * 255 // mask for v in vals)
            continue
        b8 = depth // 8
        if ctype == 3:
            idx = line[:w]
            if palette is None or max(idx) >= n_pal:
                raise RasterError("palette index out of range")
            out[row:row + w] = idx.translate(grey_of)
        elif ctype == 0:
            out[row:row + w] = line[::b8]
        elif ctype == 4:
            step = 2 * b8
            out[row:row + w] = bytes((g * a + 255 * (255 - a)) // 255 for g, a in zip(line[::step], line[b8::step]))
        else:
            step = channels * b8
            rgb = zip(line[::step], line[b8::step], line[2 * b8::step])
            if channels == 3:
                out[row:row + w] = bytes((r * 299 + g * 587 + b * 114) // 1000 for r, g, b in rgb)
            else:
                out[row:row + w] = bytes((((r * 299 + g * 587 + b * 114) // 1000) * a + 255 * (255 - a)) // 255
                                         for (r, g, b), a in zip(rgb, line[3 * b8::step]))
    return w, h, out


def otsu(grey) -> int:
    step = max(1, len(grey) // 2_000_000)
    sample = grey[::step]
    hist = [sample.count(v) for v in range(256)] if len(sample) > 65536 else None
    if hist is None:
        hist = [0] * 256
        for v in sample:
            hist[v] += 1
    total, sum_all = len(sample), sum(i * c for i, c in enumerate(hist))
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


def _pool2(ink: bytes, w: int, h: int):
    """2x2 OR-pooling (ink stays ink), all in C via big-integer OR and strided slices."""
    w2, h2 = (w + 1) // 2, (h + 1) // 2
    out = bytearray(w2 * h2)
    for y in range(h2):
        a = ink[2 * y * w:(2 * y + 1) * w]
        b = ink[(2 * y + 1) * w:(2 * y + 2) * w] if 2 * y + 1 < h else a
        r = (int.from_bytes(a, "big") | int.from_bytes(b, "big")).to_bytes(w, "big")
        if w % 2:
            r += b"\x00"
        c = (int.from_bytes(r[0::2], "big") | int.from_bytes(r[1::2], "big")).to_bytes(w2, "big")
        out[y * w2:(y + 1) * w2] = c
    return bytes(out), w2, h2


def _runs(ink, w, h, horizontal, min_len):
    """Runs of ink along rows (horizontal) or columns, as (fixed, start, end)."""
    pat = re.compile(b"\x01{%d,}" % max(1, min_len))
    runs = []
    if horizontal:
        for y in range(h):
            row = ink[y * w:(y + 1) * w]
            if b"\x01" in row:
                runs.extend((y, m.start(), m.end() - 1) for m in pat.finditer(row))
    else:
        for x in range(w):
            col = ink[x::w]
            if b"\x01" in col:
                runs.extend((x, m.start(), m.end() - 1) for m in pat.finditer(col))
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


def _components(ink: bytes, w: int, h: int):
    """8-connected components by run-length union-find; per component: pixels, bbox and first/second moments."""
    pat = re.compile(b"\x01+")
    parent: list = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    runs, prev, n_runs = [], [], 0
    for y in range(h):
        row = ink[y * w:(y + 1) * w]
        cur = []
        if b"\x01" in row:
            j = 0
            for m in pat.finditer(row):
                s, e = m.start(), m.end() - 1
                k = len(parent)
                parent.append(k)
                while j < len(prev) and prev[j][1] < s - 1:
                    j += 1
                jj = j
                while jj < len(prev) and prev[jj][0] <= e + 1:
                    a, b = find(prev[jj][2]), find(k)
                    if a != b:
                        parent[max(a, b)] = min(a, b)
                    jj += 1
                cur.append((s, e, k))
                runs.append((y, s, e, k))
                n_runs += 1
                if n_runs > MAX_RUNS:
                    raise RasterError("too many ink fragments to label (noisy scan): crop it with `region`")
        prev = cur
    comps: dict = {}
    for i, (y, s, e, k) in enumerate(runs):
        r = find(k)
        runs[i] = (y, s, e, r)
        n = e - s + 1
        sx = (s + e) * n / 2
        sxx = (e * (e + 1) * (2 * e + 1) - (s - 1) * s * (2 * s - 1)) / 6
        c = comps.get(r)
        if c is None:
            comps[r] = [n, sx, y * n, sxx, y * y * n, y * sx, s, y, e, y]
        else:
            c[0] += n
            c[1] += sx
            c[2] += y * n
            c[3] += sxx
            c[4] += y * y * n
            c[5] += y * sx
            c[6] = min(c[6], s)
            c[8] = max(c[8], e)
            c[9] = y
    return comps, runs


def _merge_diagonals(diagonals, gap_px):
    """Joins collinear pieces of one straight line that a crossing line cut apart."""
    segs = sorted(diagonals, key=lambda d: -d["length_px"])
    out = []
    for d in segs:
        ang = math.radians(d["angle_deg"])
        for m in out:
            if abs((m["angle_deg"] - d["angle_deg"] + 90) % 180 - 90) > 1.5:
                continue
            ux, uy = math.cos(math.radians(m["angle_deg"])), -math.sin(math.radians(m["angle_deg"]))
            ax, ay = m["from"]
            off = [abs((px - ax) * uy - (py - ay) * ux) for px, py in (d["from"], d["to"])]
            if max(off) > max(m["thickness_px"], d["thickness_px"]) + 2:
                continue
            ts = sorted([((px - ax) * ux + (py - ay) * uy) for px, py in (m["from"], m["to"], d["from"], d["to"])])
            m_ts = sorted(((px - ax) * ux + (py - ay) * uy) for px, py in (m["from"], m["to"]))
            d_ts = sorted(((px - ax) * ux + (py - ay) * uy) for px, py in (d["from"], d["to"]))
            gap = max(d_ts[0] - m_ts[1], m_ts[0] - d_ts[1])
            if gap > gap_px:
                continue
            m["from"] = [round(ax + ts[0] * ux, 1), round(ay + ts[0] * uy, 1)]
            m["to"] = [round(ax + ts[-1] * ux, 1), round(ay + ts[-1] * uy, 1)]
            m["length_px"] = round(ts[-1] - ts[0], 1)
            m["pieces"] = m.get("pieces", 1) + 1
            break
        else:
            out.append(dict(d))
    return out


def _classify(c, min_len):
    n, sx, sy, sxx, syy, sxy, x0, y0, x1, y1 = c
    mx, my = sx / n, sy / n
    vxx, vyy, vxy = sxx / n - mx * mx + 1 / 12, syy / n - my * my + 1 / 12, sxy / n - mx * my
    tr, det = vxx + vyy, vxx * vyy - vxy * vxy
    disc = math.sqrt(max(0.0, tr * tr / 4 - det))
    l1, l2 = tr / 2 + disc, max(1e-9, tr / 2 - disc)
    length, thick = math.sqrt(12 * l1), math.sqrt(12 * l2)
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    if length >= min_len and length >= 4 * thick and 0.6 <= n / (length * thick) <= 1.5:
        ang = 0.5 * math.atan2(2 * vxy, vxx - vyy)
        dx, dy = math.cos(ang) * length / 2, math.sin(ang) * length / 2
        deg = (-math.degrees(ang)) % 180  # counter-clockwise from +x, image y pointing down
        return "diagonal", {"from": [round(mx - dx, 1), round(my - dy, 1)], "to": [round(mx + dx, 1), round(my + dy, 1)],
                            "length_px": round(length, 1), "thickness_px": round(thick, 1), "angle_deg": round(deg, 1)}
    r = (bw + bh) / 4
    if r >= 4 and 0.85 <= bw / bh <= 1.18 and l1 / l2 < 1.3:
        disk = math.pi * r * r
        centre = [round(mx, 1), round(my, 1)]
        if 0.8 <= n / disk <= 1.15:
            return "circle", {"centre": centre, "radius_px": round(r, 1), "filled": True}
        t = n / (2 * math.pi * r)
        if n / disk < 0.6 and abs(l1 - (r - t / 2) ** 2 / 2) <= 0.25 * l1:
            return "circle", {"centre": centre, "radius_px": round(r - t / 2, 1), "filled": False,
                              "thickness_px": round(t, 1)}
    return "mark", {"bbox": [x0, y0, x1, y1], "pixels": n}


def _rectangles(h_lines, v_lines, limit=200):
    """Closed boxes formed by two horizontal and two vertical lines (outer extent, in pixels)."""
    hs = sorted(h_lines, key=lambda L: L["first"])[:limit]
    vs = sorted(v_lines, key=lambda L: L["first"])[:limit]
    out = []
    for i, top in enumerate(hs):
        for bot in hs[i + 1:]:
            x0, x1 = max(top["s"], bot["s"]), min(top["e"], bot["e"])
            if x1 - x0 < 4:
                continue
            tol = max(top["last"] - top["first"], bot["last"] - bot["first"]) + 3
            sides = [v for v in vs if v["s"] <= top["first"] + tol and v["e"] >= bot["last"] - tol
                     and x0 - tol <= v["first"] and v["last"] <= x1 + tol]
            if len(sides) < 2:
                continue
            left, right = sides[0], sides[-1]
            if right["first"] - left["last"] < 4:
                continue
            ox0, ox1 = min(left["first"], top["s"]), max(right["last"], top["e"])
            oy0, oy1 = top["first"], bot["last"]
            if any(abs(r["outer"][0] - ox0) <= 2 and abs(r["outer"][1] - oy0) <= 2 and abs(r["outer"][2] - ox1) <= 2
                   and abs(r["outer"][3] - oy1) <= 2 for r in out):
                continue
            out.append({"outer": [ox0, oy0, ox1, oy1], "inner": [left["last"] + 1, top["last"] + 1, right["first"] - 1,
                                                                  bot["first"] - 1]})
            if len(out) >= 100:
                return out
    # smallest first: rooms before the frame that encloses them
    return sorted(out, key=lambda r: (r["outer"][2] - r["outer"][0]) * (r["outer"][3] - r["outer"][1]))


def analyse_plan(data: bytes, *, min_len: int | None = None, units_per_pixel: float | None = None,
                 threshold: int | None = None, region: list | None = None, fast: bool | None = None) -> dict:
    t0 = time.perf_counter()
    W, H, grey = decode_png(data)
    t_dec = time.perf_counter()
    ox = oy = 0
    if region:
        x0, y0, x1, y1 = (int(v) for v in region)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            raise RasterError(f"region {region} is empty for a {W}x{H} image")
        grey = b"".join(bytes(grey[y * W + x0:y * W + x1]) for y in range(y0, y1))
        ox, oy, w, h = x0, y0, x1 - x0, y1 - y0
    else:
        w, h = W, H
        grey = bytes(grey)
    thr = otsu(grey) if threshold is None else int(threshold)
    ink = grey.translate(bytes(1 if v <= thr else 0 for v in range(256)))
    count = ink.count(1)
    base = {"width": W, "height": H, "threshold": thr, "ink_ratio": round(count / (w * h), 5)}
    if region:
        base["region"] = [ox, oy, ox + w, oy + h]
    if count == 0:
        return {**base, "lines": [], "lines_total": 0, "diagonals": [], "circles": [], "rectangles": []}
    k = 1
    if fast or (fast is None and w * h > FAST_PIXELS):
        ink, w, h = _pool2(ink, w, h)
        k = 2
    min_len_px = min_len or max(10, min(W if not region else w * k, H if not region else h * k) // 20)
    ml = max(2, min_len_px // k)
    u = units_per_pixel

    def P(v):  # pooled coordinate -> full-resolution pixel
        return v * k

    rows = [y for y in range(h) if b"\x01" in ink[y * w:(y + 1) * w]]
    shapes, note = [], None
    try:  # pass 1: whole components that are a circle or a single straight segment leave the line search
        comps, runs = _components(ink, w, h)
        drop = set()
        for root, c in comps.items():
            if c[0] >= 3:
                kind, info = _classify(c, ml)
                if kind in ("circle", "diagonal"):
                    shapes.append((kind, info))
                    drop.add(root)
        if drop:
            ink = bytearray(ink)
            for y, s, e, r in runs:
                if r in drop:
                    ink[y * w + s:y * w + e + 1] = bytes(e - s + 1)
            ink = bytes(ink)
        del comps, runs
    except RasterError as exc:
        note = str(exc)
    cols_lo = min(ink[y * w:(y + 1) * w].find(1) for y in rows)
    cols_hi = max(ink[y * w:(y + 1) * w].rfind(1) for y in rows)
    lines, h_lines, v_lines = [], [], []
    for horizontal in (True, False):
        for L in _merge(_runs(ink, w, h, horizontal, ml)):
            length = L["e"] - L["s"] + 1
            thick = L["last"] - L["first"] + 1
            if length < 3 * thick:  # a filled block, not a line
                continue
            (h_lines if horizontal else v_lines).append(L)
            centre = (L["first"] + L["last"]) / 2
            seg = {"orientation": "horizontal" if horizontal else "vertical", "thickness_px": P(thick),
                   "length_px": P(length),
                   "from": [P(L["s"]) + ox, P(centre) + oy] if horizontal else [P(centre) + ox, P(L["s"]) + oy],
                   "to": [P(L["e"]) + ox, P(centre) + oy] if horizontal else [P(centre) + ox, P(L["e"]) + oy]}
            if u:
                seg["length"] = round(seg["length_px"] * u, 6)
                seg["thickness"] = round(seg["thickness_px"] * u, 6)
            lines.append(seg)
    lines.sort(key=lambda s: -s["length_px"])
    t_lines = time.perf_counter()
    # what the straight horizontal/vertical lines do not explain
    rest = bytearray(ink)
    for L in h_lines:
        for y in range(L["first"], L["last"] + 1):
            rest[y * w + L["s"]:y * w + L["e"] + 1] = bytes(L["e"] - L["s"] + 1)
    for L in v_lines:
        for y in range(L["s"], L["e"] + 1):
            rest[y * w + L["first"]:y * w + L["last"] + 1] = bytes(L["last"] - L["first"] + 1)
    diagonals, circles, marks = [], [], []
    try:  # pass 2: what is left after the lines (diagonals that touch a wall, symbols, text)
        comps = list(_components(bytes(rest), w, h)[0].values()) if note is None else []
    except RasterError as exc:
        comps, note = [], str(exc)
    found = list(shapes) + [_classify(c, ml) for c in comps if c[0] >= 3]
    for kind, info in found:
        for key in ("from", "to", "centre"):
            if key in info:
                info[key] = [round(info[key][0] * k + ox, 1), round(info[key][1] * k + oy, 1)]
        for key in ("length_px", "thickness_px", "radius_px"):
            if key in info:
                info[key] = round(info[key] * k, 1)
        if "bbox" in info:
            b = info["bbox"]
            info["bbox"] = [b[0] * k + ox, b[1] * k + oy, b[2] * k + ox, b[3] * k + oy]
        if u:
            for key in ("length_px", "radius_px", "thickness_px"):
                if key in info:
                    info[key.replace("_px", "")] = round(info[key] * u, 6)
        {"diagonal": diagonals, "circle": circles, "mark": marks}[kind].append(info)
    diagonals = _merge_diagonals(diagonals, max(6, 3 * max([d["thickness_px"] for d in diagonals] or [1])))
    if u:
        for d in diagonals:
            d["length"] = round(d["length_px"] * u, 6)
    diagonals.sort(key=lambda d: -d["length_px"])
    rects = []
    for r in _rectangles(h_lines, v_lines):
        o, i = r["outer"], r["inner"]
        rect = {"outer_px": [P(o[0]) + ox, P(o[1]) + oy, P(o[2] + 1) - 1 + ox, P(o[3] + 1) - 1 + oy],
                "inner_px": [P(i[0]) + ox, P(i[1]) + oy, P(i[2] + 1) - 1 + ox, P(i[3] + 1) - 1 + oy]}
        if u:
            ow, oh = rect["outer_px"][2] - rect["outer_px"][0] + 1, rect["outer_px"][3] - rect["outer_px"][1] + 1
            iw, ih = rect["inner_px"][2] - rect["inner_px"][0] + 1, rect["inner_px"][3] - rect["inner_px"][1] + 1
            rect.update(outer_size=[round(ow * u, 6), round(oh * u, 6)], inner_size=[round(iw * u, 6), round(ih * u, 6)])
        rects.append(rect)
    tile = max(1, TILE // k)
    regions = []
    for ty in range(0, h, tile):
        for tx in range(0, w, tile):
            n = sum(ink[y * w + tx:y * w + min(w, tx + tile)].count(1) for y in range(ty, min(h, ty + tile)))
            if n:
                area = min(tile, w - tx) * min(tile, h - ty)
                regions.append({"tile_px": [tx * k + ox, ty * k + oy, min(w, tx + tile) * k - 1 + ox,
                                            min(h, ty + tile) * k - 1 + oy], "ink_ratio": round(n / area, 4)})
    regions.sort(key=lambda r: -r["ink_ratio"])
    thick = sorted({s["thickness_px"] for s in lines})
    out = {**base, "ink_bbox": [P(cols_lo) + ox, P(rows[0]) + oy, P(cols_hi + 1) - 1 + ox, P(rows[-1] + 1) - 1 + oy],
           "lines_total": len(lines), "line_thickness_classes_px": thick[:10], "lines": lines[:MAX_SEGMENTS],
           "truncated": len(lines) > MAX_SEGMENTS, "diagonals": diagonals[:500], "circles": circles[:500],
           "rectangles": rects, "marks_total": len(marks),
           "marks": sorted(marks, key=lambda m: -m["pixels"])[:50], "regions": regions[:64],
           "pooling": k, "timing_ms": {"decode": round((t_dec - t0) * 1000), "lines": round((t_lines - t_dec) * 1000),
                                       "total": round((time.perf_counter() - t0) * 1000)},
           "note": "geometry only; lengths assume the given scale and an unrotated, undistorted scan"
                   + ("; image OR-pooled 2x2 for speed: positions are +-1 px" if k > 1 else "")}
    if not region:
        out.pop("region", None)
    if note:
        out["components_note"] = note
    return out


def write_png_grey(w: int, h: int, grey: bytes, filt: int = 0) -> bytes:
    """A minimal 8-bit grey PNG (for tests and synthetic benchmark drawings); `filt` 0 (None) or 2 (Up)."""
    rows = []
    prev = bytes(w)
    for y in range(h):
        line = bytes(grey[y * w:(y + 1) * w])
        if filt == 2:
            rows.append(b"\x02" + bytes((a - b) & 255 for a, b in zip(line, prev)))
        elif filt == 1:
            rows.append(b"\x01" + bytes((line[i] - (line[i - 1] if i else 0)) & 255 for i in range(w)))
        else:
            rows.append(b"\x00" + line)
        prev = line

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))
