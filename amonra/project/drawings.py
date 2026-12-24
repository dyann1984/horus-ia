"""Technical drawings of a project as a list of strokes, written as SVG, PDF or PNG. The same strokes in every format."""
from __future__ import annotations

import io
import math
import os
from xml.sax.saxutils import escape

from amonra.i18n import lang, tr

INK, STEEL, ORANGE, CYAN, PALE, PAPER, MUTE = "#14202E", "#0B1B33", "#B23A17", "#1F5F99", "#DDE3EA", "#FFFFFF", "#566375"
GOLD = "#C9962E"  # only the brand uses it
W, H = 1190, 842  # an A3 sheet in points
FONTS = {b: os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brand", "fonts", f"Archivo-{n}.ttf") for b, n in ((False, "Regular"), (True, "SemiBold"))}


def face(bold: bool = False) -> str:
    """The name of our type in reportlab, registered the first time."""
    from reportlab.pdfbase import pdfmetrics  # pylint: disable=import-outside-toplevel
    from reportlab.pdfbase.ttfonts import TTFont  # pylint: disable=import-outside-toplevel
    name = "Archivo-Bold" if bold else "Archivo"
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, FONTS[bold]))
    return name


class Sheet:
    def __init__(self, w=W, h=H):
        self.w, self.h, self.ops = w, h, []

    def line(self, x1, y1, x2, y2, color=INK, width=1.0, dash=None):
        self.ops.append(("line", x1, y1, x2, y2, color, width, dash))

    def poly(self, points, fill=None, color=None, width=1.0):
        self.ops.append(("poly", points, fill, color, width))

    def rect(self, x, y, w, h, fill=None, color=None, width=1.0):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, color, width)

    def text(self, x, y, text, size=11, color=INK, anchor="start", bold=False, turn=0):
        self.ops.append(("text", x, y, str(tr(text)), size, color, anchor, bold, turn))

    def svg(self, title: str) -> str:
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" font-family="Archivo, Arial, Helvetica, sans-serif" role="img"><title>{escape(title)}</title><rect width="{self.w}" height="{self.h}" fill="{PAPER}"/>']
        n = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")
        for op in self.ops:
            if op[0] == "line":
                _, a, b, c, d, color, width, dash = op
                out.append(f'<path d="M{n(a)} {n(b)}L{n(c)} {n(d)}" stroke="{color}" stroke-width="{n(width)}"' + (f' stroke-dasharray="{dash[0]} {dash[1]}"' if dash else "") + "/>")
            elif op[0] == "poly":
                _, pts, fill, color, width = op
                out.append(f'<path d="M{"L".join(f"{n(x)} {n(y)}" for x, y in pts)}Z" fill="{fill or "none"}"' + (f' stroke="{color}" stroke-width="{n(width)}"' if color else "") + "/>")
            else:
                _, x, y, text, size, color, anchor, bold, turn = op
                out.append(f'<text x="{n(x)}" y="{n(y)}" font-size="{n(size)}" fill="{color}" text-anchor="{anchor}"' + (' font-weight="600"' if bold else "") + (f' transform="rotate({turn} {n(x)} {n(y)})"' if turn else "") + f">{escape(text)}</text>")
        return "".join(out) + "</svg>"

    def draw(self, canvas, x: float, y: float, scale: float) -> None:
        """On a reportlab canvas, with (x, y) the lower left corner."""
        from reportlab.lib.colors import HexColor  # pylint: disable=import-outside-toplevel
        canvas.saveState()
        canvas.translate(x, y + self.h * scale)
        canvas.scale(scale, scale)
        for op in self.ops:
            if op[0] == "line":
                _, a, b, c, d, color, width, dash = op
                canvas.setStrokeColor(HexColor(color))
                canvas.setLineWidth(width)
                canvas.setDash(*(dash or ()))
                canvas.line(a, -b, c, -d)
            elif op[0] == "poly":
                _, pts, fill, color, width = op
                path = canvas.beginPath()
                path.moveTo(pts[0][0], -pts[0][1])
                for px, py in pts[1:]:
                    path.lineTo(px, -py)
                path.close()
                canvas.setDash()
                canvas.setLineWidth(width)
                if fill:
                    canvas.setFillColor(HexColor(fill))
                if color:
                    canvas.setStrokeColor(HexColor(color))
                canvas.drawPath(path, stroke=bool(color), fill=bool(fill))
            else:
                _, tx, ty, text, size, color, anchor, bold, turn = op
                canvas.saveState()
                canvas.translate(tx, -ty)
                canvas.rotate(-turn)
                canvas.setFillColor(HexColor(color))
                canvas.setFont(face(bold), size)
                {"start": canvas.drawString, "middle": canvas.drawCentredString, "end": canvas.drawRightString}[anchor](0, 0, text)
                canvas.restoreState()
        canvas.restoreState()

    def png(self, scale: float = 2.0) -> bytes:
        from PIL import Image, ImageDraw, ImageFont  # pylint: disable=import-outside-toplevel
        img = Image.new("RGB", (round(self.w * scale), round(self.h * scale)), PAPER)
        d, fonts = ImageDraw.Draw(img), {}
        for op in self.ops:
            if op[0] == "line":
                _, a, b, c, e, color, width, dash = op
                pieces = [(a, b, c, e)]
                if dash:
                    size = ((c - a) ** 2 + (e - b) ** 2) ** 0.5 or 1
                    step, pieces, at = sum(dash), [], 0.0
                    while at < size:
                        t0, t1 = at / size, min(1, (at + dash[0]) / size)
                        pieces.append((a + (c - a) * t0, b + (e - b) * t0, a + (c - a) * t1, b + (e - b) * t1))
                        at += step
                for p in pieces:
                    d.line([v * scale for v in p], fill=color, width=max(1, round(width * scale)))
            elif op[0] == "poly":
                _, pts, fill, color, width = op
                pts = [(x * scale, y * scale) for x, y in pts]
                if fill:
                    d.polygon(pts, fill=fill)
                if color:
                    d.line([*pts, pts[0]], fill=color, width=max(1, round(width * scale)))
            else:
                _, x, y, text, size, color, anchor, bold, turn = op
                font = fonts.get((size, bold)) or fonts.setdefault((size, bold), ImageFont.truetype(FONTS[bold], size * scale))
                at = {"start": "ls", "middle": "ms", "end": "rs"}[anchor]
                if turn:
                    w, h = d.textlength(text, font), size * scale * 1.5
                    tile = Image.new("RGBA", (int(w) + 4, int(h) + 4), (255, 255, 255, 0))
                    ImageDraw.Draw(tile).text((2, h * 0.75), text, fill=color, font=font, anchor="ls")
                    tile = tile.rotate(-turn, expand=True)
                    img.paste(tile, (round(x * scale - h * 0.75), round(y * scale - tile.height / 2)), tile)
                else:
                    d.text((x * scale, y * scale), text, fill=color, font=font, anchor=at)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()


def frame(sheet: Sheet, title: str, lines: list, version: str) -> tuple:
    """Border with grid references and the title block. Returns the free area (x, y, w, h)."""
    m, w, h = 22, sheet.w, sheet.h
    sheet.rect(m, m, w - 2 * m, h - 2 * m, color=INK, width=1.6)
    for k in range(8):
        x = m + (w - 2 * m) * (k + 0.5) / 8
        sheet.text(x, m - 7, k + 1, 9, MUTE, "middle")
        if k:
            sheet.line(m + (w - 2 * m) * k / 8, m - 7, m + (w - 2 * m) * k / 8, m, MUTE, 0.7)
    for k, c in enumerate("ABCDEF"):
        y = m + (h - 2 * m) * (k + 0.5) / 6
        sheet.text(m - 12, y + 3, c, 9, MUTE, "middle")
        if k:
            sheet.line(m - 7, m + (h - 2 * m) * k / 6, m, m + (h - 2 * m) * k / 6, MUTE, 0.7)
    top = h - m - 84
    sheet.line(m, top, w - m, top, INK, 1.6)
    sheet.rect(m, top, 214, 84, STEEL)
    sheet.rect(m + 16, top + 43, 30, 2, GOLD)
    sheet.text(m + 16, top + 34, "HORUS IA", 24, "#FFFFFF", bold=True)
    sheet.text(m + 16, top + 60, "ENGINEERING INTELLIGENCE", 9, "#FFFFFF")
    sheet.text(m + 16, top + 73, "ANURYX SYSTEMS", 9, "#B9C6D2")
    sheet.text(m + 232, top + 28, title[:64], 16, INK, bold=True)
    for k, t in enumerate(lines[:3]):
        sheet.text(m + 232, top + 46 + 14 * k, t[:112], 10, MUTE)
    x = w - m - 236
    sheet.line(x, top, x, h - m, INK, 1)
    sheet.rect(x, top, 236, 30, ORANGE)
    sheet.text(x + 118, top + 20, "ANTEPROYECTO: NO CONSTRUIR", 12 if lang() == "es" else 10.5, "#FFFFFF", "middle", True)
    sheet.text(x + 12, top + 48, version, 11, INK, bold=True)
    sheet.text(x + 12, top + 66, "Requiere revisión y firma profesional", 10, MUTE)
    return m, m, w - 2 * m, top - m


def _dim(s: Sheet, x1, y1, x2, y2, text, off):
    """A dimension line parallel to an axis, off points away from it."""
    if y1 == y2:
        y = y1 + off
        s.line(x1, y, x2, y, CYAN, 0.8)
        for x in (x1, x2):
            s.line(x, y1 + (4 if off > 0 else -4), x, y + (4 if off > 0 else -4), CYAN, 0.6)
            s.line(x - 3.5, y + 3.5, x + 3.5, y - 3.5, CYAN, 1.4)
        s.text((x1 + x2) / 2, y - 4, text, 10, CYAN, "middle")
    else:
        x = x1 + off
        s.line(x, y1, x, y2, CYAN, 0.8)
        for y in (y1, y2):
            s.line(x1 + (4 if off > 0 else -4), y, x + (4 if off > 0 else -4), y, CYAN, 0.6)
            s.line(x - 3.5, y + 3.5, x + 3.5, y - 3.5, CYAN, 1.4)
        s.text(x - 4, (y1 + y2) / 2, text, 10, CYAN, "middle", turn=-90)


def plan_sheet(plan: dict, title: str, lines: list, version: str) -> Sheet:
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    n = plan["levels"]
    k = min((w / n - 130) / plan["width"], (h - 118) / plan["depth"])
    for level in range(1, n + 1):
        ox = x0 + (w / n) * (level - 0.5) - plan["width"] * k / 2 + 14
        oy = y0 + 46 + (h - 118 - plan["depth"] * k) / 2  # the back of the house is up, the street down
        X, Y = (lambda x, ox=ox: ox + x * k), (lambda y, oy=oy: oy + (plan["depth"] - y) * k)
        half = plan["thickness"] / 2
        for r in plan["rooms"]:
            if r["level"] == level:
                if r["kind"] in ("bano", "lavado", "cocina"):
                    s.rect(X(r["x"]), Y(r["y"] + r["d"]), r["w"] * k, r["d"] * k, "#EEF5F7")
                if r["kind"] == "escalera":
                    for i in range(1, 9):
                        x = X(r["x"] + r["w"] * i / 9)
                        s.line(x, Y(r["y"] + r["d"]), x, Y(r["y"]), MUTE, 0.6)
                    s.line(X(r["x"]), Y(r["y"] + r["d"] / 2), X(r["x"] + r["w"]), Y(r["y"] + r["d"] / 2), MUTE, 1)
        for m in plan["walls"]:
            if m["level"] == level:
                flat = m["y1"] == m["y2"]
                a, b = (m["x1"] - half, m["x2"] + half) if flat else (m["x1"] - half, m["x1"] + half)
                c, d = (m["y1"] - half, m["y1"] + half) if flat else (m["y1"] - half, m["y2"] + half)
                s.rect(X(a), Y(d), (b - a) * k, (d - c) * k, INK if m["bearing"] else MUTE)
        by = {m["id"]: m for m in plan["walls"]}
        for o in plan["openings"]:
            if o["level"] != level:
                continue
            m = by[o["wall"]]
            flat, pad = m["y1"] == m["y2"], half + 0.02
            at = (m["x1"] if flat else m["y1"]) + o["at"]
            a, b = at - o["w"] / 2, at + o["w"] / 2
            if flat:
                s.rect(X(a), Y(m["y1"] + pad), o["w"] * k, 2 * pad * k, PAPER)
            else:
                s.rect(X(m["x1"] - pad), Y(b), 2 * pad * k, o["w"] * k, PAPER)
            if o["kind"] == "ventana":
                for q in (-half, 0, half):
                    if flat:
                        s.line(X(a), Y(m["y1"] + q), X(b), Y(m["y1"] + q), CYAN, 0.9)
                    else:
                        s.line(X(m["x1"] + q), Y(a), X(m["x1"] + q), Y(b), CYAN, 0.9)
            else:
                room = next(r for r in plan["rooms"] if r["name"] == o["room"] and r["level"] == level)
                into = 1 if (room["y"] + room["d"] / 2 > m["y1"] if flat else room["x"] + room["w"] / 2 > m["x1"]) else -1
                arc = []
                for q in range(0, 7):
                    t = q * math.pi / 12
                    arc.append((X(a + o["w"] * math.cos(t)), Y(m["y1"] + into * o["w"] * math.sin(t))) if flat else (X(m["x1"] + into * o["w"] * math.sin(t)), Y(a + o["w"] * math.cos(t))))
                hinge = (X(a), Y(m["y1"])) if flat else (X(m["x1"]), Y(a))
                s.line(*hinge, *arc[-1], ORANGE, 1.6)
                for p, q in zip(arc, arc[1:]):
                    s.line(*p, *q, ORANGE, 0.7)
        for r in plan["rooms"]:
            if r["level"] != level:
                continue
            cx, cy = X(r["x"] + r["w"] / 2), Y(r["y"] + r["d"] / 2)
            if r["kind"] == "pasillo":
                s.text(cx + 3, cy, "Pasillo", 9, MUTE, "middle", turn=-90)
                continue
            size = min(11.5, max(7.5, r["w"] * k / max(7, len(r["name"])) * 1.55))
            if r["kind"] == "escalera":
                s.rect(cx - len(r["name"]) * size * 0.31, cy - size - 1, len(r["name"]) * size * 0.62, 2.5 * size, PAPER)
            s.text(cx, cy - 1, r["name"], size, INK, "middle", True)
            s.text(cx, cy + size + 1, f"{r['area']:.2f} m²", size * 0.88, MUTE, "middle")
        right = X(plan["width"])
        cuts = sorted({0.0, plan["width"], *(m["x1"] for m in plan["walls"] if m["level"] == level and m["x1"] == m["x2"] and m["y2"] > plan["depth"] - 0.01)})
        for a, b in zip(cuts, cuts[1:]):
            _dim(s, X(a), Y(plan["depth"]), X(b), Y(plan["depth"]), f"{b - a:.2f}", -16)
        _dim(s, X(0), Y(0), right, Y(0), f"{plan['width']:.2f} m", 24)
        _dim(s, X(0), Y(plan["depth"]), X(0), Y(0), f"{plan['depth']:.2f} m", -40)
        _dim(s, X(0), Y(plan["front"]), X(0), Y(0), f"{plan['front']:.2f}", -20)
        s.text(X(plan["width"] / 2), Y(0) + 46, ("Planta única" if n == 1 else "Planta baja" if level == 1 else "Planta alta"), 13, STEEL, "middle", True)
    bar = x0 + 18
    for i in range(3):
        s.rect(bar + i * k, y0 + h - 22, k, 6, INK if i % 2 == 0 else PAPER, INK, 0.8)
    s.text(bar, y0 + h - 27, "Escala gráfica: 3 m", 9, MUTE)
    s.line(x0 + w - 200, y0 + h - 18, x0 + w - 176, y0 + h - 18, CYAN, 2)
    s.text(x0 + w - 170, y0 + h - 15, "Ventana y cota", 9, MUTE)
    s.line(x0 + w - 90, y0 + h - 18, x0 + w - 66, y0 + h - 18, ORANGE, 2)
    s.text(x0 + w - 60, y0 + h - 15, "Puerta", 9, MUTE)
    return s


def gantt_sheet(sched: dict, title: str, lines: list, version: str) -> Sheet:
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    acts, left = sched["activities"], x0 + 250
    row, k = min(34, (h - 90) / len(acts)), (w - 290) / sched["days"]
    weeks = -(-sched["days"] // sched["week"])
    step = 1 if weeks <= 30 else 2 if weeks <= 60 else 4
    for i in range(0, weeks + 1, step):
        x = left + min(sched["days"], i * sched["week"]) * k
        s.line(x, y0 + 40, x, y0 + 46 + row * len(acts), PALE, 0.8)
        if i < weeks:
            s.text(x + 2, y0 + 36, f"S{i + 1}", 9, MUTE)
    for i, a in enumerate(acts):
        y = y0 + 48 + i * row
        s.text(x0 + 16, y + row * 0.55, a["name"], 11, INK)
        x, bar = left + a["start"] * k, a["days"] * k
        if a["slack"]:
            s.rect(x + bar, y + row * 0.38, a["slack"] * k, row * 0.16, PALE)
        s.rect(x, y + row * 0.18, bar, row * 0.56, ORANGE if a["critical"] else STEEL)
        inside = bar > 34
        s.text(x + bar / 2 if inside else x + bar + 5, y + row * 0.56, f"{a['days']} d", 9.5, "#FFFFFF" if inside else INK, "middle" if inside else "start", inside)
    y = y0 + h - 16
    for x, color, text in ((x0 + 16, ORANGE, "Ruta crítica"), (x0 + 116, STEEL, "Con holgura"), (x0 + 216, PALE, "Holgura")):
        s.rect(x, y - 9, 14, 9, color)
        s.text(x + 20, y, text, 10, MUTE)
    s.text(x0 + w - 16, y, f"{sched['days']} días hábiles, seis por semana", 10, INK, "end", True)
    return s


HEAT = {"bajo": "#E4EBF1", "medio": "#F3E3B6", "alto": "#EDB48C", "crítico": "#CF6A48"}


def risk_sheet(k: dict, title: str, lines: list, version: str) -> Sheet:
    """Probability against effect, five by five, with the number of each risk in its cell and the list beside it."""
    from amonra.project.risk import LEVELS  # pylint: disable=import-outside-toplevel  # risk imports nothing of ours
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    side, left, top = min(104, (h - 150) / 5), x0 + 96, y0 + 54
    s.text(left, top - 18, "Matriz de probabilidad y efecto", 13, STEEL, bold=True)
    for a in range(1, 6):
        for b in range(1, 6):
            x, y = left + (b - 1) * side, top + (5 - a) * side
            s.rect(x, y, side, side, HEAT[next(n for least, n in LEVELS if a * b >= least)], PAPER, 2)
            here = [str(n) for n, i in enumerate(k["items"], 1) if (i["chance"], i["impact"]) == (a, b)]
            if here:
                s.text(x + side / 2, y + side / 2 + 7, ", ".join(here), 20, INK, "middle", True)
        s.text(left - 10, top + (5 - a) * side + side / 2 + 4, f"{k['chance'][str(a)] * 100:.0f} %", 10.5, MUTE, "end")
        s.text(left + (a - 0.5) * side, top + 5 * side + 18, a, 10.5, MUTE, "middle")
    s.text(left - 58, top + 2.5 * side, "Probabilidad", 11, INK, "middle", True, -90)
    s.text(left + 2.5 * side, top + 5 * side + 38, "Efecto en costo o plazo, de 1 a 5", 11, INK, "middle", True)
    x, row = left + 5 * side + 44, min(58, (h - 110) / max(1, len(k["items"])))
    s.text(x, top - 18, "Riesgo", 13, STEEL, bold=True)
    for n, i in enumerate(k["items"], 1):
        y = top + (n - 1) * row
        s.rect(x, y + 4, 26, 22, HEAT[i["level"]])
        s.text(x + 13, y + 20, n, 12, INK, "middle", True)
        s.text(x + 38, y + 14, i["title"], 11, INK, bold=True)
        s.text(x + 38, y + 29, "Sin cuantificar" if i["cost"] is None else f"{i['cost']:+,.0f} MXN, {i['days']:+d} días", 10, MUTE)
    return s


# ---------------------------------------------------------------- V9: façades, sections, single-line diagram and cash flow
LOOK = {"muro": ("#F2F5F8", INK, 1.2), "losa": (MUTE, INK, 1.0), "ventana": ("#DDEFF4", CYAN, 1.1), "puerta": ("#F6E7D8", ORANGE, 1.1), "divisorio": (PALE, MUTE, 0.8), "zapata": (MUTE, INK, 1.0), "contratrabe": (STEEL, INK, 1.0), "enrase": (PALE, INK, 0.8), "firme": (PALE, MUTE, 0.8)}


def _shapes(s: Sheet, item: dict, x: float, ground: float, k: float, cut: bool) -> None:
    """x: where the outer face of the drawing starts; ground: the height of the sheet where z = 0."""
    start = item["shapes"][0][1]
    for kind, a, low, b, high in item["shapes"]:
        fill, color, width = LOOK[kind]
        if cut and kind == "muro":
            fill = STEEL
        s.rect(x + (a - start) * k, ground - high * k, (b - a) * k, (high - low) * k, fill, color, width)
        if kind == "ventana" and not cut:
            mid = x + ((a + b) / 2 - start) * k
            s.line(mid, ground - high * k, mid, ground - low * k, CYAN, 0.8)
    s.line(x - 26, ground, x + item["width"] * k + 26, ground, INK, 2)


def facades_sheet(e: dict, title: str, lines: list, version: str) -> Sheet:
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    k = min((w / 2 - 150) / max(f["width"] for f in e["facades"]), (h / 2 - 86) / e["height"])
    for n, f in enumerate(e["facades"]):
        x = x0 + (w / 2) * (n % 2 + 0.5) - f["width"] * k / 2 + 10
        ground = y0 + (h / 2) * (n // 2 + 1) - 54
        _shapes(s, f, x, ground, k, False)
        _dim(s, x, ground, x + f["width"] * k, ground, f"{f['width']:.2f} m", 22)
        _dim(s, x, ground - f["height"] * k, x, ground, f"{f['height']:.2f} m", -30)
        s.text(x + f["width"] * k / 2, ground + 44, f["title"], 13, STEEL, "middle", True)
    return s


def sections_sheet(e: dict, title: str, lines: list, version: str) -> Sheet:
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    deep, wide = e["sections"][0]["depth"], sum(c["width"] for c in e["sections"])
    k = min((w - 290) / wide, (h - 130) / (e["height"] + deep))
    gap, ground = (w - wide * k) / 3, y0 + 40 + (h - 110 + (e["height"] - deep) * k) / 2
    x = x0 + gap
    for c in e["sections"]:
        _shapes(s, c, x, ground, k, True)
        _dim(s, x, ground + deep * k, x + c["width"] * k, ground + deep * k, f"{c['width']:.2f} m", 24)
        _dim(s, x, ground - c["height"] * k, x, ground, f"{c['height']:.2f} m", -30)
        _dim(s, x, ground, x, ground + deep * k, f"{deep:.2f}", -30)
        s.text(x + c["width"] * k / 2, ground + deep * k + 46, c["title"], 13, STEEL, "middle", True)
        x += c["width"] * k + gap
    return s


def single_line_sheet(d: dict, title: str, lines: list, version: str) -> Sheet:
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    m, n = d["main"], len(d["circuits"])
    mid = x0 + 120
    for y, name, detail in ((y0 + 70, "Acometida", f"{m['volts']} V"), (y0 + 170, "Medidor", "De la compañía suministradora")):
        s.rect(mid - 62, y - 24, 124, 48, PAPER, INK, 1.4)
        s.text(mid, y + 4, name, 12, INK, "middle", True)
        s.text(mid + 76, y + 4, detail, 10, MUTE)
    s.line(mid, y0 + 94, mid, y0 + 146, INK, 1.8)
    s.line(mid, y0 + 194, mid, y0 + 250, INK, 1.8)
    _breaker(s, mid, y0 + 268, f"{m['breaker']} A", "Interruptor principal")
    s.line(mid, y0 + 286, mid, y0 + 440, INK, 1.8)
    s.text(mid + 14, y0 + 340, f"Alimentador de cobre calibre {m['awg']}", 11, INK, bold=True)
    s.text(mid + 14, y0 + 356, f"{m['length_m']:g} m, {m['amps']:.1f} A demandados", 10, MUTE)
    s.text(mid + 14, y0 + 371, f"Caída de tensión: {m['drop_pct']:.2f} %", 10, MUTE)
    bus = x0 + 400
    row = min(34, (h - 100) / n)
    top = y0 + 60 + (h - 100 - row * n) / 2
    s.line(mid, y0 + 440, bus, y0 + 440, INK, 1.8)
    s.line(bus, top, bus, max(top + row * (n - 1), y0 + 440), INK, 4)
    s.text(bus, top - 18, "Centro de carga", 12, STEEL, "middle", True)
    for x, t in ((bus + 150, "Circuito"), (bus + 420, "Carga"), (bus + 520, "Corriente"), (bus + 620, "Conductor")):
        s.text(x, top - 18, t, 10, MUTE)
    for i, c in enumerate(d["circuits"]):
        y = top + i * row
        s.line(bus, y, bus + 44, y, INK, 1.3)
        s.rect(bus + 44, y - 8, 34, 16, PAPER, ORANGE, 1.3)
        s.text(bus + 61, y + 3.5, f"{c['breaker']} A", 9, INK, "middle", True)
        s.line(bus + 78, y, bus + 136, y, INK, 1.3)
        s.text(bus + 150, y + 4, f"C{c['n']}", 11, INK, bold=True)
        s.text(bus + 180, y + 4, c["name"], 11, INK)
        s.text(bus + 420, y + 4, f"{c['va']:,.0f} VA", 10.5, INK)
        s.text(bus + 520, y + 4, f"{c['amps']:.1f} A", 10.5, INK)
        s.text(bus + 620, y + 4, f"Calibre {c['awg']}", 10.5, INK)
    s.text(x0 + 16, y0 + h - 14, f"Carga instalada {m['installed_va']:,} VA más la bomba. Carga demandada {m['demand_va']:,} VA.", 10, MUTE)
    return s


def _breaker(s: Sheet, x, y, size, name):
    s.rect(x - 26, y - 18, 52, 36, PAPER, ORANGE, 1.6)
    s.text(x, y + 4, size, 12, INK, "middle", True)
    s.text(x + 40, y + 4, name, 11, INK)


def cash_sheet(c: dict, title: str, lines: list, version: str) -> Sheet:
    """Weekly spending as bars and the running total as a line, each with its own scale and its own colour."""
    s = Sheet()
    x0, y0, w, h = frame(s, title, lines, version)
    weeks, left, right, top, low = c["weeks"], x0 + 96, x0 + w - 96, y0 + 66, y0 + h - 58
    k, high = (right - left) / len(weeks), max(x["amount"] for x in weeks)
    for i in range(5):
        y = low - (low - top) * i / 4
        s.line(left, y, right, y, PALE, 0.8)
        s.text(left - 8, y + 4, f"${high * i / 4:,.0f}", 9.5, STEEL, "end")
        s.text(right + 8, y + 4, f"${c['total'] * i / 4:,.0f}", 9.5, ORANGE)
    before = (left, low)
    for i, x in enumerate(weeks):
        a = left + i * k
        s.rect(a + k * 0.14, low - (low - top) * x["amount"] / high, k * 0.72, (low - top) * x["amount"] / high, STEEL)
        now = (a + k, low - (low - top) * x["cumulative"] / c["total"])
        s.line(*before, *now, ORANGE, 2.4)
        before = now
        if len(weeks) <= 30 or i % 2 == 0:
            s.text(a + k / 2, low + 16, x["n"], 9.5, MUTE, "middle")
    s.text((left + right) / 2, low + 36, "Semana de obra", 10, MUTE, "middle")
    s.text(left - 80, top - 20, "Gasto de la semana, MXN", 10.5, STEEL, bold=True)
    s.text(right + 80, top - 20, "Gasto acumulado, MXN", 10.5, ORANGE, "end", True)
    s.text((left + right) / 2, top - 20, f"Total sin IVA: ${c['total']:,.2f}", 12, INK, "middle", True)
    return s
