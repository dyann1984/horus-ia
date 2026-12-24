"""Deliverables of a project. Each file is written from a fresh run, opened again and compared with it before it is given out."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import zipfile
from xml.etree import ElementTree

from amonra import i18n, integrity
from amonra.i18n import tr
from amonra.project import costs, drawings, schedule
from amonra.project.run import execute
from amonra.workbook import BANNER, GOLD, NAVY, Book, Formula
from anubis import dxfw, drawings as cad, package

FORMATS = {"pdf": ("Memoria de cálculo", "application/pdf"), "docx": ("Expediente técnico", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
           "xlsx": ("Presupuesto con fórmulas", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), "csv": ("Cantidades y precios", "text/csv; charset=utf-8"),
           "svg": ("Planta arquitectónica", "image/svg+xml"), "gantt": ("Programa de obra", "image/svg+xml"), "dxf": ("Planta para CAD", "application/dxf"), "json": ("Datos completos", "application/json"),
           "facades": ("Fachadas", "image/svg+xml"), "sections": ("Cortes", "image/svg+xml"), "elevations_dxf": ("Fachadas y cortes para CAD", "application/dxf"), "single_line": ("Diagrama unifilar", "image/svg+xml"),
           "single_line_dxf": ("Unifilar para CAD", "application/dxf"), "cashflow": ("Flujo de efectivo", "text/csv; charset=utf-8"), "cash_curve": ("Curva de gasto", "image/svg+xml"),
           "takeoff": ("Generadores de obra", "application/pdf"), "takeoff_csv": ("Generadores en tabla", "text/csv; charset=utf-8"), "risk_matrix": ("Matriz de riesgos", "image/svg+xml"),
           "zip": ("Paquete completo", "application/zip")}
# format: (which drawing it is, the word in its file name in Spanish and in English)
DRAWN = {"svg": ("plan", "planta", "plan"), "gantt": ("gantt", "programa", "schedule"), "facades": ("facades", "fachadas", "facades"), "sections": ("sections", "cortes", "sections"), "single_line": ("single_line", "unifilar", "single-line"), "cash_curve": ("cash", "curva-de-gasto", "spending-curve"), "risk_matrix": ("risk", "riesgos", "risks")}
WORD = {**{k: v[1:] for k, v in DRAWN.items()}, "dxf": ("planta", "plan"), "elevations_dxf": ("fachadas-y-cortes", "facades-and-sections"), "single_line_dxf": ("unifilar", "single-line"), "cashflow": ("flujo-de-efectivo", "cash-flow"), "takeoff": ("generadores", "take-off"), "takeoff_csv": ("generadores", "take-off")}
EXT = {**{k: "svg" for k in DRAWN}, "elevations_dxf": "dxf", "single_line_dxf": "dxf", "cashflow": "csv", "takeoff": "pdf", "takeoff_csv": "csv"}
ORIGIN = {"texto": "Tu encargo", "tuyo": "Editado por ti", "supuesto": "Supuesto de HORUS", "falta": "Sin definir"}
STATE = {"ok": "Correcta", "aviso": "Aviso", "falla": "Falla"}
GATE = {"PASS": "correcta", "FAIL": "falla", "UNKNOWN": "sin dato", "NOT APPLICABLE": "no aplica"}
GATE_NAME = {"GATE 1": "evidencia", "GATE 2": "fórmulas y unidades", "GATE 3": "física", "GATE 4": "normas", "GATE 5": "geometría", "GATE 6": "entregables"}
mxn = lambda v: f"${v:,.2f}"


def _num(v) -> str:
    if v is None:
        return "Sin definir"
    return v if isinstance(v, str) else f"{v:,.2f}".rstrip("0").rstrip(".")


def _value(o) -> str:
    if isinstance(o, dict) and "value" in o:
        v = o["value"]
        return (f"{v:,.4g}" if isinstance(v, float) and abs(v) < 1e5 else f"{v:,}") + ("" if o.get("unit") in ("1", None) else f" {o['unit'].replace('^2', '²').replace('^3', '³').replace('*', '·')}")
    return f"{o:.4g}" if isinstance(o, float) else str(o)


def lines(r: dict) -> list:
    s = r["spec"]
    return [s["place"] or tr("Ubicación por definir"), tr(f"{s['area']:g} m² en {s['levels']} {'nivel' if s['levels'] == 1 else 'niveles'}, {s['bedrooms']} recámaras, {s['bathrooms']} {'baño' if s['bathrooms'] == 1 else 'baños'}"),
            tr(f"Elaborado el {i18n.day(dt.date.today())} por HORUS IA")]


def sheets(r: dict, version: int) -> dict:
    name = tr(r["spec"]["name"])
    tail = (name, lines(r), tr(f"Versión {version}"))
    return {"plan": drawings.plan_sheet(r["plan"], *tail), "gantt": drawings.gantt_sheet(r["schedule"], *tail), "facades": drawings.facades_sheet(r["elevations"], *tail), "sections": drawings.sections_sheet(r["elevations"], *tail),
            "single_line": drawings.single_line_sheet(r["single_line"], *tail), "cash": drawings.cash_sheet(r["cashflow"], *tail), "risk": drawings.risk_sheet(r["risk"], *tail)}


def blocks(r: dict, full: bool) -> list:
    """The report as plain blocks: (kind, content, ...). full adds the record of every calculation."""
    s, d, q, b, t = r["spec"], r["design"], r["design"]["quantities"], r["budget"], r["schedule"]
    out = [("note", r["disclaimer"]), ("h1", "Resumen"),
           ("table", [["Indicador", "Resultado"], ["Superficie construida", f"{s['area']:g} m²"], ["Costo sin IVA", f"{mxn(b['total'])} MXN"], ["Costo por m²", f"{mxn(b['per_m2'])} MXN"], ["Duración", f"{t['days']} días hábiles ({t['weeks']:g} semanas)"],
                      ["Concreto", f"{q['concrete_total']:.2f} m³"], ["Acero de refuerzo", f"{q['steel']:,.1f} kg"], ["Muros", f"{q['wall_area']:.2f} m²"], ["Comprobaciones", f"{r['summary']['passed']} de {r['summary']['checks']} correctas"]], [2, 2])]
    if r["alerts"]:
        out += [("h2", "Alertas técnicas"), ("list", [f"{a['title']}: {a['detail']}" for a in r["alerts"]])]
    out += [("h1", "Requisitos y su origen"), ("table", [["Requisito", "Valor", "Origen"], *[[n["label"], _num(n["value"]) + (f" {n['unit']}" if n["unit"] and n["value"] is not None else ""), ORIGIN[n["origin"]]] for n in r["requirements"]]], [2, 2.2, 1.5]),
            ("h1", "Anteproyecto"), ("drawing", "plan"),
            ("table", [["Local", "Nivel", "Ancho útil (m)", "Fondo útil (m)", "Superficie (m²)"], *[[x["name"], str(x["level"]), f"{x['net_w']:.2f}", f"{x['net_d']:.2f}", f"{x['area']:.2f}"] for x in r["plan"]["rooms"]]], [2.2, 0.7, 1.2, 1.2, 1.3]),
            ("h1", "Fachadas y cortes"), ("p", r["elevations"]["note"]), ("drawing", "facades"), ("drawing", "sections"),
            ("h1", "Estructura"), ("p", f"Claro crítico de {d['slab']['span']:.2f} m. Losa de {d['slab']['thickness_cm']:g} cm con peso propio de {d['slab']['own_kpa']:g} kPa."),
            ("table", [["Losa", "Muerta (kPa)", "Viva (kPa)", "Última (kPa)", "Mu (kN·m/m)", "Vu (kN/m)"], *[[x["kind"].capitalize(), f"{x['dead']:.2f}", f"{x['live']:.2f}", f"{x['wu']:.2f}", f"{x['Mu']:.2f}", f"{x['Vu']:.2f}"] for x in d["slab"]["levels"]]], [1.2, 1, 1, 1, 1.1, 1])]
    if s["roof"] == "maciza":
        out.append(("table", [["Losa", "Acero requerido (mm²/m)", "Acero mínimo (mm²/m)", "Flecha inmediata (mm)", "Flecha total (mm)", "Flecha de referencia (mm)"], *[[x["kind"].capitalize(), f"{x['As']:.0f}", f"{x['As_min']:.0f}", f"{x['sag_now_mm']:.1f}", f"{x['sag_mm']:.1f}", f"{x['sag_limit_mm']:.1f}"] for x in d["slab"]["levels"]]], [1, 1.3, 1.2, 1.1, 1, 1.3]))
    f, e, w = d["foundation"], d["electric"], d["water"]
    out += [("h1", "Cimentación"), ("p", f"El muro de carga más solicitado transmite {f['line_kn_m']:.2f} kN/m; con el peso de la cimentación son {f['total_kn_m']:.2f} kN/m. Una zapata corrida de {f['width']:.2f} m de ancho y {f['thickness']:.2f} m de peralte, "
            f"desplantada a {f['depth']:.2f} m, presiona el terreno con {f['pressure_kpa']:.1f} kPa de los {f['allowable_kpa']:g} kPa admisibles."),
            ("h1", "Instalaciones"), ("table", [["Concepto", "Resultado"], ["Carga eléctrica instalada", f"{e['installed_va']:,} VA"], ["Carga demandada", f"{e['demand_va']:,} VA a {e['volts']} V"], ["Corriente", f"{e['amps']:.2f} A"],
             ["Alimentador de cobre", f"Calibre {e['awg']}, {e['length_m']:g} m, {e['ampacity']} A"], ["Interruptor principal", f"{e['breaker']} A"], ["Caída de tensión", f"{e['drop_pct']:.2f} %"], ["Consumo de agua", f"{w['daily_l']:,} L al día para {w['people']} personas"],
             ["Carga de la bomba", f"{w['pump_head_m']:.2f} m"], ["Drenaje de 4 pulgadas", f"{w['drain_peak_ls']} L/s de {w['drain_capacity_ls']} L/s"], ["Transmitancia del muro", f"{d['envelope']['U']:.2f} W/m²K"]], [2, 2.4]),
            ("h1", "Presupuesto"), ("table", [["Capítulo", "Importe (MXN)", "Parte"], *[[c["name"], mxn(c["amount"]), f"{c['share'] * 100:.1f} %"] for c in b["chapters"]], ["Total sin IVA", mxn(b["total"]), "100.0 %"]], [2.6, 1.4, 0.8], True),
            ("table", [["Concepto", "Unidad", "Cantidad", "P. unitario", "Importe"], *[[i["text"], i["unit"], f"{i['quantity']:,.2f}", mxn(i["price"]), mxn(i["amount"])] for i in b["items"]]], [3, 0.7, 0.9, 1.1, 1.3]),
            ("h1", "Materiales"), ("table", [["Material", "Unidad", "Cantidad", "Precio", "Origen del precio"], *[[i["name"], i["unit"], f"{i['quantity']:,.2f}", mxn(i["price"]), i["source"] + (f" ({i['date']})" if i["date"] else "")] for i in r["supplies"]]], [2, 0.9, 0.9, 0.9, 2.4]),
            ("h1", "Programa de obra"), ("drawing", "gantt"),
            ("table", [["Actividad", "Días", "Inicia", "Termina", "Holgura", "Crítica"], *[[a["name"], str(a["days"]), a.get("date_start") or f"día {a['start'] + 1}", a.get("date_end") or f"día {a['end']}", str(a["slack"]), "Sí" if a["critical"] else "No"] for a in t["activities"]]], [2.6, 0.6, 1, 1, 0.8, 0.8]),
            ("h1", "Flujo de efectivo"), ("p", r["cashflow"]["note"]), ("drawing", "cash"),
            ("table", [["Semana", "Días", "Gasto (MXN)", "Acumulado (MXN)", "Avance"], *[[str(x["n"]), f"{x['from_day']} a {x['to_day']}", mxn(x["amount"]), mxn(x["cumulative"]), f"{x['share'] * 100:.1f} %"] for x in r["cashflow"]["weeks"]]], [0.7, 1, 1.3, 1.4, 0.8]),
            ("h1", "Evaluación de riesgos"), ("p", r["risk"]["note"]), ("drawing", "risk"),
            ("table", [["Riesgo", "Nivel de riesgo", "Efecto en costo (MXN)", "Días", "Cómo se calculó", "Qué hacer"], *[[x["title"], tr(x["level"]).capitalize(), "Sin cuantificar" if x["cost"] is None else mxn(x["cost"]), "" if x["days"] is None else str(x["days"]), x["basis"], x["measure"]] for x in r["risk"]["items"]],
                       ["Reserva sugerida", "", mxn(r["risk"]["reserve"]), "", "No está incluida en el presupuesto", ""]], [1.7, 0.7, 1.2, 0.5, 2, 2], True),
            ("h1", "Diagrama unifilar"), ("p", r["single_line"]["note"]), ("drawing", "single_line"),
            ("h1", "Validación"), ("table", [["Comprobación", "Resultado", "Detalle", "Por"], *[[c["title"], STATE[c["state"]], c["detail"], c.get("by", "Segunda ruta")] for c in (*r["checks"], *r["cashflow"]["checks"], *r["single_line"]["checks"], *r["elevations"]["checks"], *r["takeoff"]["checks"], *r["risk"]["checks"])]], [1.7, 0.8, 3, 1]),
            ("h1", "Trazabilidad"), ("table", [["Tarea", "Especialista", "Herramienta", "Resultado"], *[[x["title"], x["agent"], ", ".join(x["tools"]), x["result"]] for x in r["tasks"]]], [1.7, 1, 1.4, 2.6]),
            ("h1", "Supuestos"), ("list", r["assumptions"])]
    if full:
        out.append(("h1", "Registro de cálculos"))
        for c in r["calcs"]:
            if c["calc"] == "apu_matrix":
                continue
            inputs = "; ".join(f"{k} = {v}" for k, v in c["inputs"].items() if isinstance(v, (str, int, float)))
            results = [f"{k} = {_value(v)}" for k, v in c["outputs"].items() if isinstance(v, (int, float)) or (isinstance(v, dict) and "value" in v)][:7]
            out += [("h2", f"{c['id']}. {c['purpose']}"), ("p", f"Calculadora {c['calc']} de PTAH. Fórmula: {c['formula']}")]
            out += [("p", f"Datos: {inputs}")] if inputs else []
            out += [("p", f"Resultados: {'; '.join(results)}")] if results else []
            out.append(("note", "AEGIS: " + ", ".join(tr(GATE_NAME[k[:6]]) + (": " if i18n.lang() == "en" else " ") + tr(GATE[v]) for k, v in c["gates"].items()) + ". " + tr("Referencias") + ": " + "; ".join(c["references"])))
        out += [("h2", "Matrices de precios unitarios"), ("p", f"{sum(c['calc'] == 'apu_matrix' for c in r['calcs'])} matrices calculadas con apu_matrix. Están completas, con fórmulas, en el libro de Excel del proyecto.")]
    return _said(out)


def _said(out: list) -> list:
    said = lambda node: [said(x) for x in node] if isinstance(node, list) else tr(node)
    return [b if b[0] == "drawing" else (b[0], said(b[1]), *b[2:]) for b in out]


SIZES = ("Localización", "Elemento", "Piezas", "Largo", "Ancho", "Alto", "Factor", "Parcial")
size = lambda v: "" if v is None else f"{v:,.3f}".rstrip("0").rstrip(".")


def takeoff_blocks(r: dict) -> list:
    """One table for each item of the budget: what was measured, where, and the sum that the budget uses."""
    t, out = r["takeoff"], []
    out += [("note", r["disclaimer"]), ("p", t["note"]), ("p", f"{len(t['items'])} conceptos en {t['lines']} renglones. Cada suma se compara con la cantidad del presupuesto.")]
    chapter = None
    for n, i in enumerate(t["items"], 1):
        if i["chapter"] != chapter:
            chapter = i["chapter"]
            out.append(("h1", chapter))
        out += [("h2", f"{n}. {tr(i['text'])}"), ("table", [[*SIZES[:-1], f"{tr('Parcial')} ({tr(i['unit'])})"], *[[x[0], x[1], *map(size, x[2:7]), f"{x[7]:,.3f}"] for x in i["rows"]], ["Total", "", "", "", "", "", "", f"{i['quantity']:,.2f}"]], [1.1, 3.1, 0.8, 0.8, 0.7, 0.7, 0.8, 1.1], True)]
    return _said(out)


def _pdf(r: dict, version: int) -> bytes:
    return press(tr(r["spec"]["name"]), "Memoria de cálculo", version, lines(r)[:2], blocks(r, True), sheets(r, version))


def press(name: str, kind: str, version: int, facts: list, content: list, drawn: dict | None = None) -> bytes:
    """A PDF with the title block of ANURYX SYSTEMS on its first page."""
    from reportlab.lib import colors, enums, pagesizes, styles  # pylint: disable=import-outside-toplevel
    from reportlab.platypus import BaseDocTemplate, Flowable, Frame, PageTemplate, Paragraph, Spacer, Table  # pylint: disable=import-outside-toplevel
    from xml.sax.saxutils import escape  # pylint: disable=import-outside-toplevel
    face, bold = drawings.face(), drawings.face(True)
    ink, steel, pale, gold, blue = (colors.HexColor(c) for c in (drawings.INK, drawings.STEEL, "#EEF1F6", drawings.GOLD, drawings.CYAN))
    style = lambda name, size, lead, **k: styles.ParagraphStyle(name, fontName=k.pop("font", face), fontSize=size, leading=lead, textColor=k.pop("color", ink), **k)
    S = {"p": style("p", 9.5, 13.5, spaceAfter=6), "note": style("n", 8.5, 12, color=colors.HexColor(drawings.MUTE), spaceAfter=8), "h1": style("h1", 15, 19, font=bold, color=steel, spaceBefore=16, spaceAfter=7, keepWithNext=1),
         "h2": style("h2", 10.5, 14, font=bold, spaceBefore=9, spaceAfter=3, keepWithNext=1), "li": style("li", 9.5, 13.5, leftIndent=12, bulletIndent=2, spaceAfter=3), "td": style("td", 8.2, 10.6), "tr": style("tr", 8.2, 10.6, alignment=enums.TA_RIGHT),
         "th": style("th", 8.2, 10.6, font=bold, color=colors.white), "thr": style("thr", 8.2, 10.6, font=bold, color=colors.white, alignment=enums.TA_RIGHT), "tot": style("tot", 8.4, 10.8, font=bold), "totr": style("totr", 8.4, 10.8, font=bold, alignment=enums.TA_RIGHT)}
    page, width, top = pagesizes.letter, pagesizes.letter[0] - 100, 196

    class Drawing(Flowable):
        def __init__(self, sheet):
            super().__init__()
            self.sheet, self.scale = sheet, width / sheet.w

        def wrap(self, *_):
            return width, self.sheet.h * self.scale + 10

        def draw(self):
            self.sheet.draw(self.canv, 0, 6, self.scale)

    def cover(c, _):
        """The first page opens as a drawing sheet does: whose it is, what it is, of which version and when."""
        c.setTitle(f"{name}: {tr(kind).lower()}")
        c.setAuthor("HORUS IA, ANURYX SYSTEMS")
        up = page[1] - top
        c.setFillColor(steel)
        c.rect(0, page[1] - 92, page[0], 92, stroke=0, fill=1)
        c.drawImage(BANNER, 38, page[1] - 84, 292, 77, mask=None)
        c.setFillColor(gold)
        c.rect(0, page[1] - 95, page[0], 3, stroke=0, fill=1)
        c.setFillColor(ink)
        c.setFont(bold, 19)
        c.drawString(50, page[1] - 128, name[:52])
        c.setFont(face, 10)
        c.setFillColor(blue)
        c.drawString(50, page[1] - 145, tr(kind))
        cells = [(tr("Ubicación y programa"), ". ".join(facts)[:74], 0.62), (tr("Versión"), str(version), 0.14), (tr("Fecha"), i18n.day(dt.date.today()), 0.24)]
        c.setStrokeColor(steel)
        c.setLineWidth(0.8)
        c.rect(50, up, width, 36, stroke=1, fill=0)
        x = 50
        for label, value, share in cells:
            c.setFillColor(colors.HexColor(drawings.MUTE))
            c.setFont(face, 7.5)
            c.drawString(x + 7, up + 24, label)
            c.setFillColor(ink)
            c.setFont(bold, 9)
            c.drawString(x + 7, up + 9, value)
            x += width * share
            if x < 49 + width:
                c.line(x, up, x, up + 36)
        foot(c, _)

    def foot(c, doc):
        c.setStrokeColor(steel)
        c.setLineWidth(0.6)
        c.line(50, 44, page[0] - 50, 44)
        c.setFillColor(colors.HexColor(drawings.MUTE))
        c.setFont(face, 8)
        c.drawString(50, 32, tr(f"{name[:60]}, versión {version}. Anteproyecto: requiere revisión y firma profesional."))
        c.drawRightString(page[0] - 50, 32, tr(f"Página {doc.page}"))
    story = []
    for what, content_, *rest in content:
        if what == "list":
            story += [Paragraph(escape(t), S["li"], bulletText="•") for t in content_]
        elif what == "drawing":
            story.append(Drawing(drawn[content_]))
        elif what == "table":
            right = _right(content_)
            total = len(rest) > 1 and rest[1]
            data = [[Paragraph(escape(str(c)), S[("thr" if right[k] else "th") if not n else ("totr" if right[k] else "tot") if total and n == len(content_) - 1 else "tr" if right[k] else "td"]) for k, c in enumerate(row)] for n, row in enumerate(content_)]
            t = Table(data, [width * w / sum(rest[0]) for w in rest[0]], repeatRows=1)
            t.setStyle([("BACKGROUND", (0, 0), (-1, 0), steel), ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#CBD5DE")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)] + ([("BACKGROUND", (0, -1), (-1, -1), pale)] if total else []))
            story += [t, Spacer(1, 10)]
        else:
            story.append(Paragraph(escape(content_), S[what]))
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=page)
    first = Frame(50, 54, width, page[1] - top - 54 - 14, 0, 0, 0, 0)
    doc.addPageTemplates([PageTemplate("cover", first, onPage=cover, autoNextPageTemplate="rest"), PageTemplate("rest", Frame(50, 54, width, page[1] - 104, 0, 0, 0, 0), onPage=foot)])
    doc.build(story)
    return buf.getvalue()


FIGURE = re.compile(r"^-?[$\d(][\d,.$ ]*(?:%|MXN)?$|^(?:día|day) \d+$|^20\d\d-")


def _right(rows: list) -> list:
    return [k > 0 and all(FIGURE.match(str(c)) for c in cells) and (bool(cells) or k > 1) for k in range(len(rows[0])) for cells in [[row[k] for row in rows[1:] if row[k] != ""]]]


def _docx(r: dict, version: int) -> bytes:
    from amonra.worddoc import Inches, Paper  # pylint: disable=import-outside-toplevel
    paper, drawn = Paper(r["spec"]["name"], f"Expediente técnico, versión {version}", i18n.day(dt.date.today())), sheets(r, version)
    for kind, content, *rest in blocks(r, False):
        if kind in ("h1", "h2"):
            paper.heading(content, 1 if kind == "h1" else 2)
        elif kind == "p":
            paper.text(content)
        elif kind == "note":
            paper.note(content)
        elif kind == "list":
            paper.items(content)
        elif kind == "drawing":
            paper.doc.add_paragraph().add_run().add_picture(io.BytesIO(drawn[content].png(1.7)), width=Inches(6.9))
        else:
            paper.table(content, rest[0], strong=(len(content) - 1,) if len(rest) > 1 else ())
    return paper.bytes()


def _xlsx(r: dict, version: int) -> tuple[bytes, list, list]:
    """Prices → matrices → budget, with live formulas: a new price in the first sheet reaches the total."""
    s, b = r["spec"], r["budget"]
    book = Book("MXN")
    P, M, B = tr("Precios"), tr("Matrices"), tr("Presupuesto")
    book.sheet(B, s["name"], [52, 12, 13, 16, 18, 26], f"Versión {version}. Los importes son fórmulas sobre las hojas Matrices y Precios. Sin IVA.")
    book.sheet(P, "Precios y factores", [46, 16, 16, 14, 14, 52, 16], "Cambia las celdas en color: el presupuesto se recalcula.")
    book.sheet(M, "Matrices de precios unitarios", [48, 14, 14, 14, 16], "Una matriz por concepto. Cantidad por unidad de obra, con desperdicio.")
    row, price_at = 9, {}
    factors = {}
    for key, label, v, st in (("wage", "Factor de salario real", s["wage_factor"], "inum"), ("tools", "Herramienta menor sobre mano de obra", costs.TOOLS / 100, "ipct"), ("ind", "Indirectos de oficina", s["indirect_pct"] / 100, "ipct"), ("fin", "Financiamiento", costs.FINANCING / 100, "ipct"), ("util", "Utilidad", s["profit_pct"] / 100, "ipct")):
        book.put(P, row, 0, label, "text")
        factors[key] = f"{P}!$C${row}"
        book.put(P, row, 2, v, st)
        row += 1
    row += 1
    book.line(P, row, ["Recurso", "Unidad", "Precio", "Mínimo", "Máximo", "Origen", "Fecha"], ["head", "head", "headr", "headr", "headr", "head", "head"])
    for k, p in r["prices"].items():
        row += 1
        price_at[k] = row
        book.line(P, row, [p["name"], p["unit"], p["price"], p["low"], p["high"], p["source"], p["date"]], ["text", "text", "imoney", "money", "money", "text", "text"])
    by_name = {p["name"]: k for k, p in r["prices"].items()}
    table, rows = r["prices"], {x[0]: x for x in costs.catalogue(s, r["design"])}
    at, unit_price = 9, {}
    for i in b["items"]:
        if i["id"] == "campo":
            continue
        req = costs.matrix(rows[i["id"]], s, table)
        book.line(M, at, [i["text"], i["unit"], None, None, None], "group")
        at += 1
        book.line(M, at, ["Recurso", "Unidad", "Cantidad", "Precio", "Importe"], ["head", "head", "headr", "headr", "headr"])
        start = at + 1
        for m in req["materials"]:
            at += 1
            book.line(M, at, [m["description"], m["unit"], Formula(f"={m['quantity']!r}*(1+{m['waste_pct']!r}/100)"), Formula(f"={P}!$C${price_at[by_name[m['description']]]}"), Formula(f"=C{at}*D{at}")], ["text", "text", "qty", "money", "money"])
        first_labor = at + 1
        for m in req["labor"]:
            at += 1
            k = "jornal_oficial" if m["description"] == "Oficial" else "jornal_ayudante"
            book.line(M, at, [m["description"], "jornada", Formula(f"={m['quantity']}/{req['productivity']['value']!r}"), Formula(f"={P}!$C${price_at[k]}*{factors['wage']}"), Formula(f"=C{at}*D{at}")], ["text", "text", "qty", "money", "money"])
        at += 1
        book.line(M, at, ["Herramienta menor", "global", None, None, Formula(f"=SUM(E{first_labor}:E{at - 1})*{factors['tools']}")], ["text", "text", "text", "text", "money"])
        at += 1
        book.line(M, at, ["Costo directo", None, None, None, Formula(f"=SUM(E{start}:E{at - 1})")], "totalm")
        at += 1
        book.line(M, at, ["Precio unitario", None, None, None, Formula(f"=ROUND(E{at - 1}*(1+{factors['ind']})*(1+{factors['fin']})*(1+{factors['util']}),2)")], "grandm")
        unit_price[i["id"]] = f"{M}!$E${at}"
        at += 2
    row = 9
    book.line(B, row, ["Concepto", "Unidad", "Cantidad", "Precio unitario", "Importe", "Capítulo"], ["head", "head", "headr", "headr", "headr", "head"])
    expected, first = [], row + 1
    for i in b["items"]:
        row += 1
        ref = unit_price.get(i["id"]) or f"{P}!$C${price_at['campo_semana']}"
        book.line(B, row, [i["text"], i["unit"], i["quantity"], Formula(f"={ref}"), Formula(f"=ROUND(C{row}*D{row},2)"), i["chapter"]], ["text", "text", "num", "money", "money", "text"])
        expected += [(f"precio de {i['id']}", (B, f"D{row}"), i["price"]), (f"importe de {i['id']}", (B, f"E{row}"), i["amount"])]
    row += 1
    book.line(B, row, ["Total sin IVA", None, None, None, Formula(f"=SUM(E{first}:E{row - 1})"), None], "grandm")
    total_at = (B, f"E{row}")
    expected.append(("total", total_at, b["total"]))
    book.line(B, row + 1, ["Costo por m²", "m2", s["area"], None, Formula(f"=E{row}/C{row + 1}"), None], ["text", "text", "num", "text", "money", "text"])
    I = book.sheet("Insumos", "Explosión de insumos", [46, 16, 16, 16, 18, 16], "Cantidad total de cada material, con desperdicio.")
    book.line(I, 9, ["Material", "Unidad", "Cantidad", "Precio", "Importe", "Origen"], ["head", "head", "headr", "headr", "headr", "head"])
    for n, x in enumerate(r["supplies"], 10):
        book.line(I, n, [x["name"], x["unit"], x["quantity"], Formula(f"={P}!$C${price_at[x['key']]}"), Formula(f"=C{n}*D{n}"), x["basis"]], ["text", "text", "num", "money", "money", "text"])
    G = book.sheet("Programa", "Programa de obra", [44, 12, 14, 14, 12, 12], f"{r['schedule']['days']} días hábiles, seis por semana.")
    book.line(G, 9, ["Actividad", "Días", "Inicia", "Termina", "Holgura", "Crítica"], ["head", "headr", "headr", "headr", "headr", "head"])
    for n, a in enumerate(r["schedule"]["activities"], 10):
        book.line(G, n, [a["name"], a["days"], a.get("date_start") or a["start"] + 1, a.get("date_end") or a["end"], a["slack"], "Sí" if a["critical"] else "No"], "general")
    V = book.sheet("Validación", "Comprobaciones y supuestos", [48, 14, 96, 20], tr(r["disclaimer"])[:240])
    book.line(V, 9, ["Comprobación", "Resultado", "Detalle", "Por"], "head")
    n = 9
    for c in r["checks"]:
        n += 1
        book.line(V, n, [c["title"], STATE[c["state"]], c["detail"], c["by"]], "wrap")
    for text in r["assumptions"]:
        n += 1
        book.line(V, n, ["Supuesto", None, text, None], "wrap")
    expected += _more_sheets(book, r, B, first, row - 1)
    trials = []
    for key, by in (("cemento", 1.2), ("jornal_oficial", 1.1), ("campo_semana", 0.8)):
        v = round(table[key]["price"] * by, 2)
        again = execute({**s, "prices": {**s["prices"], key: v}}, light=True)
        trials.append((f"{table[key]['name']} a {v:g}", {(P, f"C{price_at[key]}"): v}, total_at, again["budget"]["total"]))
    return book.bytes(s["name"]), expected, trials


def _more_sheets(book: Book, r: dict, budget: str, first: int, last: int) -> list:
    """Works take-off, risks, cash flow and the chapters of the budget, with their sums as formulas. Returns what each must give."""
    expected, t, k, flow = [], r["takeoff"], r["risk"], r["cashflow"]
    G = book.sheet("Generadores", "Generadores de obra", [18, 56, 12, 12, 12, 12, 12, 16, 16], t["note"], True)
    n = 9
    for i in t["items"]:
        book.line(G, n, [i["text"], "", "", "", "", "", "", "", i["unit"]], "group")
        book.line(G, n + 1, [*SIZES, "Presupuesto"], ["head", "head", *["headr"] * 7])
        start = n = n + 2
        for x in i["rows"]:
            cells = [c for c, v in zip("CDEFG", x[2:7]) if v is not None]
            book.line(G, n, [x[0], x[1], *x[2:7], Formula("=" + "*".join(f"{c}{n}" for c in cells))], ["text", "text", *["qty"] * 6])
            n += 1
        ref = book.put(G, n, 7, Formula(f"=SUM(H{start}:H{n - 1})"), "totalq")
        book.put(G, n, 0, "Total", "total")
        book.put(G, n, 8, i["quantity"], "totalq")
        for blank in range(1, 7):
            book.put(G, n, blank, "", "total")
        whole = lambda x: math.prod(v for v in x[2:7] if v is not None)
        expected.append((f"generador de {i['id']}", (G, ref), sum(map(whole, i["rows"]))))
        n += 2
    K = book.sheet("Riesgos", "Evaluación de riesgos", [44, 14, 12, 12, 18, 10, 18, 52, 60], k["note"], True)
    book.line(K, 9, ["Riesgo", "Probabilidad", "Efecto", "Puntaje", "Costo si ocurre", "Días", "Costo esperado", "Cómo se calculó", "Qué hacer"], ["head", "headr", "headr", "headr", "headr", "headr", "headr", "head", "head"])
    n = 9
    for x in k["items"]:
        n += 1
        counts = x["cost"] and x["id"] not in ("dinero", "insumo")
        book.line(K, n, [x["title"], k["chance"][str(x["chance"])], x["impact"], x["score"], x["cost"], x["days"], Formula(f"=MAX(0,B{n}*E{n})") if counts else None, x["basis"], x["measure"]], ["wrap", "ipct", "general", "general", "money", "general", "money", "wrap", "wrap"])
    book.line(K, n + 1, ["Reserva sugerida, no incluida en el presupuesto", None, None, None, None, None, Formula(f"=SUM(G10:G{n})")], "grandm")
    expected.append(("reserva", (K, f"G{n + 1}"), sum(k["chance"][str(x["chance"])] * max(0, x["cost"]) for x in k["items"] if x["cost"] and x["id"] not in ("dinero", "insumo"))))
    F = book.sheet("Flujo", "Flujo de efectivo", [12, 12, 12, 20, 20, 14, 80], flow["note"], True)
    book.line(F, 9, ["Semana", "Del día", "Al día", "Gasto", "Acumulado", "Avance", "Actividades"], ["headr"] * 6 + ["head"])
    end = 9 + len(flow["weeks"])
    for n, x in enumerate(flow["weeks"], 10):
        book.line(F, n, [x["n"], x["from_day"], x["to_day"], x["amount"], Formula(f"=SUM(D$10:D{n})"), Formula(f"=E{n}/SUM(D$10:D${end})"), "; ".join(tr(a) for a in x["activities"])], ["general", "general", "general", "money", "money", "pct", "wrap"])
    expected.append(("gasto acumulado", (F, f"E{end}"), r["budget"]["total"]))
    C = book.sheet("Capítulos", "Costo por capítulo", [44, 20, 14, 4, 4, 4])
    book.line(C, 9, ["Capítulo", "Importe", "Parte"], ["head", "headr", "headr"])
    items, stop = r["budget"]["items"], 9 + len(r["budget"]["chapters"])
    for n, x in enumerate(r["budget"]["chapters"], 10):
        rows = [f"{budget}!E{first + p}" for p, i in enumerate(items) if i["chapter"] == x["name"]]
        book.line(C, n, [x["name"], Formula("=" + "+".join(rows)), Formula(f"=B{n}/SUM(B$10:B${stop})")], ["text", "money", "pct"])
        expected.append((f"capítulo {x['name']}", (C, f"B{n}"), x["amount"]))
    book.line(C, stop + 1, ["Total sin IVA", Formula(f"=SUM(B10:B{stop})"), None], "grandm")
    book.charts.append((C, "E9", {"title": "Costo por capítulo, MXN", "number": "#,##0", "floor": 0, "size": (760, 380), "series": [{"name": "Importe", "categories": [C, 9, 0, stop - 1, 0], "values": [C, 9, 1, stop - 1, 1], "color": NAVY}]}))
    book.charts.append((F, "I9", {"title": "Gasto por semana, MXN", "number": "#,##0", "floor": 0, "size": (760, max(330, 17 * len(flow["weeks"]))), "series": [{"name": "Gasto", "categories": [F, 9, 0, end - 1, 0], "values": [F, 9, 3, end - 1, 3], "color": GOLD}]}))
    return expected


def _takeoff_csv(r: dict) -> bytes:
    safe = lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" else v
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([tr(h) for h in ("clave", "concepto", "unidad", "localizacion", "elemento", "piezas", "largo_m", "ancho_m", "alto_m", "factor", "parcial")])
    for i in r["takeoff"]["items"]:
        for x in i["rows"]:
            w.writerow([safe(v) for v in (i["id"], tr(i["text"]), tr(i["unit"]), tr(x[0]), tr(x[1]))] + ["" if v is None else v for v in x[2:]])
    return ("\ufeff" + buf.getvalue()).encode()


def _csv(r: dict) -> bytes:
    """Spreadsheets run a cell that starts with = + - @ as a formula, so text like that is neutralised."""
    safe = lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" else v
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([tr(h) for h in ("capitulo", "clave", "concepto", "unidad", "cantidad", "precio_unitario_mxn", "importe_mxn")])
    for i in r["budget"]["items"]:
        w.writerow([safe(v) for v in (tr(i["chapter"]), i["id"], tr(i["text"]), tr(i["unit"]), i["quantity"], i["price"], i["amount"])])
    w.writerow(["Total", "", tr("Total sin IVA"), "", "", "", r["budget"]["total"]])
    return ("\ufeff" + buf.getvalue()).encode()


def _cash_csv(r: dict) -> bytes:
    buf, dates = io.StringIO(), r["spec"]["start"]
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([tr(h) for h in ("semana", "del_dia", "al_dia", "inicia", "gasto_mxn", "acumulado_mxn", "avance_pct", "actividades")])
    for x in r["cashflow"]["weeks"]:
        begins = schedule.workday(dt.date.fromisoformat(dates), x["from_day"] - 1).isoformat() if dates else ""
        w.writerow([x["n"], x["from_day"], x["to_day"], begins, f"{x['amount']:.2f}", f"{x['cumulative']:.2f}", f"{x['share'] * 100:.2f}", "; ".join(tr(a) for a in x["activities"])])
    return ("\ufeff" + buf.getvalue()).encode()


NOTICE = "ANTEPROYECTO HORUS IA. NO CONSTRUIR SIN REVISION PROFESIONAL"
LAYER = {"muro": ("MURO", 7), "losa": ("LOSA", 8), "ventana": ("VENTANA", 4), "puerta": ("PUERTA", 30), "divisorio": ("MURO_DIVISORIO", 8), "zapata": ("CIMENTACION", 1), "contratrabe": ("CIMENTACION", 1), "enrase": ("CIMENTACION", 1), "firme": ("FIRME", 9)}


def _elevations_dxf(r: dict) -> bytes:
    """The six drawings side by side, at full size and in metres, with the ground floor at y = 0."""
    ents, x = [], 0.0
    word = lambda px, py, size, text: ents.append({"type": "text", "layer": tr("TEXTO"), "insert": [round(px, 4), round(py, 4)], "height": size, "text": drawings_ascii(tr(text))})
    for item in (*r["elevations"]["facades"], *r["elevations"]["sections"]):
        start = item["shapes"][0][1]
        for kind, a, low, b, high in item["shapes"]:
            a, b = a - start + x, b - start + x
            ents.append({"type": "polyline", "layer": tr(LAYER[kind][0]), "points": [[a, low], [b, low], [b, high], [a, high]], "closed": True})
        ents += [{"type": "dimension", "layer": tr("COTA"), "start": [x, 0], "end": [x + item["width"], 0], "offset": -item.get("depth", 0) - 0.8, "text_height": 0.18},
                 {"type": "dimension", "layer": tr("COTA"), "start": [x, 0], "end": [x, item["height"]], "offset": 0.8, "text_height": 0.18}]
        word(x, -item.get("depth", 0) - 1.7, 0.25, item["title"])
        x += item["width"] + 4
    word(0, -4, 0.25, NOTICE)
    layers = {tr(k): {"color": c} for k, c in {**dict(LAYER.values()), "COTA": 4, "TEXTO": 7}.items()}
    return dxfw.write_dxf({"units": "m", "layers": layers, "entities": ents})[0]


def _single_line_dxf(r: dict) -> bytes:
    """The same strokes of the sheet, one unit for each point. A diagram has no scale."""
    sheet, ents = sheets(r, 1)["single_line"], []
    for op in sheet.ops:
        if op[0] == "line":
            ents.append({"type": "line", "layer": tr("DIAGRAMA"), "start": [op[1], sheet.h - op[2]], "end": [op[3], sheet.h - op[4]]})
        elif op[0] == "poly":
            ents.append({"type": "polyline", "layer": tr("DIAGRAMA"), "points": [[a, sheet.h - b] for a, b in op[1]], "closed": True})
        else:
            _, px, py, text, size, _, anchor, *_ = op
            text = drawings_ascii(text)
            px -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * len(text) * size * 0.55  # R12 text starts at its insertion point
            ents.append({"type": "text", "layer": tr("TEXTO"), "insert": [round(px, 3), round(sheet.h - py, 3)], "height": round(size * 0.72, 3), "text": text})
    return dxfw.write_dxf({"units": "mm", "layers": {tr("DIAGRAMA"): {"color": 7}, tr("TEXTO"): {"color": 7}}, "entities": ents})[0]


def _dxf(r: dict) -> bytes:
    plan, ents = r["plan"], []
    half = plan["thickness"] / 2
    by = {m["id"]: m for m in plan["walls"]}
    for level in range(1, plan["levels"] + 1):
        dx = (level - 1) * (plan["width"] + 4)
        for m in plan["walls"]:
            if m["level"] == level:
                flat = m["y1"] == m["y2"]
                a, b, c, d = (m["x1"] - half, m["x2"] + half, m["y1"] - half, m["y1"] + half) if flat else (m["x1"] - half, m["x1"] + half, m["y1"] - half, m["y2"] + half)
                ents.append({"type": "polyline", "layer": tr("MURO_CARGA" if m["bearing"] else "MURO_DIVISORIO"), "points": [[a + dx, c], [b + dx, c], [b + dx, d], [a + dx, d]], "closed": True})
        for o in plan["openings"]:
            if o["level"] == level:
                m = by[o["wall"]]
                flat = m["y1"] == m["y2"]
                at = (m["x1"] if flat else m["y1"]) + o["at"]
                p, q = at - o["w"] / 2, at + o["w"] / 2
                a, b, c, d = (p, q, m["y1"] - half, m["y1"] + half) if flat else (m["x1"] - half, m["x1"] + half, p, q)
                ents.append({"type": "polyline", "layer": tr("VENTANA" if o["kind"] == "ventana" else "PUERTA"), "points": [[a + dx, c], [b + dx, c], [b + dx, d], [a + dx, d]], "closed": True})
        for x in plan["rooms"]:
            if x["level"] == level:
                ents.append({"type": "text", "layer": tr("TEXTO"), "insert": [x["x"] + dx + 0.2, x["y"] + x["d"] / 2], "height": 0.15, "text": drawings_ascii(f"{tr(x['name'])} {x['area']:.2f} m2")})
        ents += [{"type": "dimension", "layer": tr("COTA"), "start": [dx, 0], "end": [dx + plan["width"], 0], "offset": -1.0, "text_height": 0.18},
                 {"type": "dimension", "layer": tr("COTA"), "start": [dx, 0], "end": [dx, plan["depth"]], "offset": 1.0, "text_height": 0.18}]
    ents.append({"type": "text", "layer": tr("TEXTO"), "insert": [0, -2.2], "height": 0.25, "text": tr(NOTICE)})
    return dxfw.write_dxf({"units": "m", "layers": {tr(k): {"color": c} for k, c in (("MURO_CARGA", 7), ("MURO_DIVISORIO", 8), ("PUERTA", 30), ("VENTANA", 4), ("COTA", 4), ("TEXTO", 7))}, "entities": ents})[0]


def drawings_ascii(text: str) -> str:
    """R12 drawings have no agreed encoding for accents."""
    import unicodedata  # pylint: disable=import-outside-toplevel
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def _checks(fmt: str, data: bytes, r: dict) -> list:
    total, by = r["budget"]["total"], "OSIRIS"
    if fmt == "pdf":
        from pypdf import PdfReader  # pylint: disable=import-outside-toplevel
        pages = PdfReader(io.BytesIO(data)).pages
        text = re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in pages))
        amounts = [mxn(i["amount"]) for i in r["budget"]["items"]] + [mxn(total)]
        return [integrity.check("El PDF se abre y tiene texto", by, len(pages) > 3, f"{len(pages)} páginas"), integrity.check("Importes iguales a los del proyecto", by, all(a in text for a in amounts), f"{len(amounts)} importes comparados"),
                integrity.check("Aviso profesional incluido", by, " ".join(tr(r["disclaimer"]).split()) in text, "en la primera página")]
    if fmt == "takeoff":
        from pypdf import PdfReader  # pylint: disable=import-outside-toplevel
        pages = PdfReader(io.BytesIO(data)).pages
        text = re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in pages))
        sums = [f"{i['quantity']:,.2f}" for i in r["takeoff"]["items"]]
        return [integrity.check("El PDF se abre y tiene texto", by, len(pages) > 1, f"{len(pages)} páginas"), integrity.check("Las sumas son las cantidades del presupuesto", by, all(a in text for a in sums), f"{len(sums)} cantidades comparadas")]
    if fmt == "takeoff_csv":
        found: dict = {}
        for x in list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))[1:]:
            found[x[0]] = found.get(x[0], 0.0) + float(x[10])
        return [integrity.check("Las sumas son las cantidades del presupuesto", by, all(abs(found.get(i["id"], 0) - i["quantity"]) <= 0.01 + 3e-4 * i["quantity"] for i in r["takeoff"]["items"]), f"{len(found)} cantidades comparadas")]
    if fmt == "csv":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        return [integrity.check("Las partidas suman el total", by, abs(sum(float(x[6]) for x in rows[1:-1]) - total) < 0.005 and float(rows[-1][6]) == total, f"{len(rows) - 2} partidas")]
    if fmt == "cashflow":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))[1:]
        return [integrity.check("Las semanas suman el presupuesto", by, round(sum(float(x[4]) for x in rows), 2) == total and float(rows[-1][5]) == total, f"{len(rows)} semanas")]
    if fmt in DRAWN:
        root = ElementTree.fromstring(data.decode())  # nosec B314
        words = "".join(root.itertext())
        need = {"svg": lambda: [tr(x["name"]) for x in r["plan"]["rooms"]], "gantt": lambda: [tr(a["name"]) for a in r["schedule"]["activities"]], "facades": lambda: [tr(f["title"]) for f in r["elevations"]["facades"]],
                "sections": lambda: [tr(c["title"]) for c in r["elevations"]["sections"]], "single_line": lambda: [f"C{c['n']}" for c in r["single_line"]["circuits"]], "cash_curve": lambda: [f"${total:,.2f}"], "risk_matrix": lambda: [tr(i["title"]) for i in r["risk"]["items"]]}[fmt]()
        return [integrity.check("El dibujo es XML válido y está completo", by, all(n in words for n in need), f"{len(need)} elementos")]
    if fmt in ("elevations_dxf", "single_line_dxf"):
        found = sum((cad.read_dxf(data).get("entities") or {}).values())
        least = sum(len(x["shapes"]) for x in (*r["elevations"]["facades"], *r["elevations"]["sections"])) if fmt == "elevations_dxf" else 4 * len(r["single_line"]["circuits"])
        return [integrity.check("El plano se abre como DXF", by, found >= least, f"{found} entidades")]
    if fmt == "dxf":
        got = cad.read_dxf(data)
        return [integrity.check("El plano se abre como DXF", by, sum((got.get("entities") or {}).values()) >= len(r["plan"]["walls"]), f"{sum((got.get('entities') or {}).values())} entidades")]
    return [integrity.check("El archivo se lee completo", by, json.loads(data)["budget"]["total"] == total, "total comparado")]


def _file(r: dict, origins: dict, fmt: str, version: int, progress: dict | None) -> tuple[bytes, list, str]:
    """(bytes, checks, name) of one format. Raises RuntimeError if the file does not pass its own checks."""
    if fmt == "zip":
        data, checks = _zip(r, origins, version, progress)
    elif fmt == "xlsx":
        data, expected, trials = _xlsx(r, version)
        checks = integrity.workbook(data, expected, trials, 2)
    elif fmt == "docx":
        data = _docx(r, version)
        checks = integrity.document(data, [("total", mxn(r["budget"]["total"])), *[(i["id"], mxn(i["amount"])) for i in r["budget"]["items"]]], 0)
    else:
        if fmt == "pdf":
            data = _pdf(r, version)
        elif fmt == "takeoff":
            data = press(tr(r["spec"]["name"]), "Generadores de obra", version, lines(r)[:2], takeoff_blocks(r))
        elif fmt == "takeoff_csv":
            data = _takeoff_csv(r)
        elif fmt == "csv":
            data = _csv(r)
        elif fmt == "cashflow":
            data = _cash_csv(r)
        elif fmt == "elevations_dxf":
            data = _elevations_dxf(r)
        elif fmt == "single_line_dxf":
            data = _single_line_dxf(r)
        elif fmt in DRAWN:
            data = sheets(r, version)[DRAWN[fmt][0]].svg(tr(r["spec"]["name"])).encode()
        elif fmt == "dxf":
            data = _dxf(r)
        else:
            data = json.dumps({"format": "horus-project/1", "version": version, "progress": progress or {}, "origins": origins, **i18n.tr_deep({k: v for k, v in r.items() if k != "ms"}, ("spec", "inputs", "outputs"))}, ensure_ascii=False, indent=1).encode()
        checks = _checks(fmt, data, r)
    bad = [c for c in checks if c["status"] != integrity.PASS]
    if bad:
        raise RuntimeError("the file did not pass its own checks: " + "; ".join(f"{c['check']}: {c['detail']}" for c in bad)[:400])
    name = re.sub(r"[^a-z0-9]+", "-", drawings_ascii(tr(r["spec"]["name"])).lower()).strip("-")[:50] or "proyecto"
    kind = f"{WORD[fmt][i18n.lang() == 'en']}-" if fmt in WORD else ""
    return data, checks, f"horus-{name}-{kind}v{version}.{EXT.get(fmt, fmt)}"


def _zip(r: dict, origins: dict, version: int, progress: dict | None) -> tuple[bytes, list]:
    """Every other format of the same run, with a manifest of sizes and SHA-256. Each file passed its own checks first."""
    made = [_file(r, origins, fmt, version, progress) for fmt in FORMATS if fmt != "zip"]
    data, _ = package.build_zip({name: body for body, _, name in made}, meta={"project": r["spec"]["name"], "version": version, "total_mxn": r["budget"]["total"], "notice": tr(r["disclaimer"])})
    with zipfile.ZipFile(io.BytesIO(data)) as z:  # what follows is read from the finished package
        listed = json.loads(z.read("MANIFEST.json"))["files"]
        same = all(hashlib.sha256(z.read(f["path"])).hexdigest() == f["sha256"] for f in listed)
        whole = z.testzip() is None and sorted(z.namelist()) == sorted(["MANIFEST.json", *(n for _, _, n in made)])
    gate = package.check_zip(data)
    return data, [integrity.check("El paquete se abre y está completo", "OSIRIS", whole, f"{len(made)} archivos y su manifiesto"), integrity.check("Huellas SHA-256 iguales al manifiesto", "OSIRIS", same and len(listed) == len(made), f"{len(listed)} huellas comparadas"),
                  integrity.check("Contenido del paquete (puerta 6)", "AEGIS", gate["status"] != "FAIL", "; ".join(gate["findings"])[:200] or "Sin fallas"),
                  integrity.check("Cada archivo pasó sus comprobaciones", "OSIRIS", all(c["status"] == integrity.PASS for _, checks, _ in made for c in checks), f"{sum(len(c) for _, c, _ in made)} comprobaciones")]


def write(spec: dict, origins: dict, fmt: str, version: int, progress: dict | None = None) -> tuple[bytes, dict, str]:
    """(bytes, seal, file name). Raises RuntimeError if the file does not pass its own checks."""
    data, checks, name = _file(execute(spec, origins), origins, fmt, version, progress)
    return data, integrity.seal(data, checks), name
