"""Word reports with the HORUS IA identity: letterhead, numbered pages, tables with aligned amounts and native charts."""
from __future__ import annotations

import io
import os
import re
import zipfile

import xlsxwriter
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Emu, Inches, Pt, RGBColor
from lxml import etree

from amonra.i18n import lang, tr
from amonra.workbook import GREY, LINE, NAVY, bar_chart

BRAND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand")
CHART = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart"
BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
NUMERIC = re.compile(r"^[+\-−]?(?:[$€£]|R\$|S/)?\s?[\d,]+(?:\.\d+)?(?:\s?[^\d\s]{1,8})?$")
WIDTH = 6.9  # inches of text on a letter page
rgb = lambda h: RGBColor.from_string(h.lstrip("#"))
clean = lambda t: BAD.sub("", str(tr(t)))  # every text of a document passes here, so here it gets its language


def _shade(cell, color: str) -> None:
    el = OxmlElement("w:shd")
    for k, v in (("val", "clear"), ("color", "auto"), ("fill", color.lstrip("#"))):
        el.set(qn(f"w:{k}"), v)
    cell._tc.get_or_add_tcPr().append(el)


def _field(paragraph, code: str) -> None:
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, code), ("end", None)):
        el = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            el.set(qn("w:fldCharType"), kind)
        else:
            el.text = text
        run._r.append(el)


def _explicit(xml: bytes) -> bytes:
    """Excel and Word read a chart with omitted options differently; every option that matters is written out."""
    root = parse_xml(xml)
    C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"

    def put(parent, name, value, before=()):
        old = parent.find(C + name)
        if old is None:
            old = parent.makeelement(C + name, {})
            at = next((k for k, el in enumerate(parent) if el.tag in {C + b for b in before}), len(parent))
            parent.insert(at, old)
        old.set("val", value)
    for el in root.iter(C + "title", C + "legend"):
        put(el, "overlay", "0", ("spPr", "txPr"))
    for el in root.iter(C + "catAx", C + "valAx"):
        put(el, "delete", "0", ("axPos",))
    for el in root.iter(C + "ser"):
        put(el, "invertIfNegative", "0", ("pictureOptions", "dPt", "dLbls", "cat", "val"))
    for el in root.iter(C + "dLbls"):
        for name, on in (("showLegendKey", "0"), ("showVal", "1"), ("showCatName", "0"), ("showSerName", "0"), ("showPercent", "0"), ("showBubbleSize", "0")):
            old = el.find(C + name)
            if old is not None:
                el.remove(old)
            put(el, name, on)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


class Paper:
    def __init__(self, title: str, subtitle: str, stamp: str):
        d = self.doc = Document()
        self.charts = 0
        core = d.core_properties
        core.title, core.author, core.language, core.comments, core.subject = clean(title)[:250], "HORUS IA", "en-US" if lang() == "en" else "es-MX", clean("Generado y verificado por HORUS IA, de ANURYX SYSTEMS"), clean(subtitle)
        s = d.sections[0]
        s.page_width, s.page_height = Inches(8.5), Inches(11)
        s.left_margin = s.right_margin = Inches(0.8)
        s.top_margin, s.bottom_margin, s.header_distance, s.different_first_page_header_footer = Inches(0.95), Inches(0.8), Inches(0.35), True
        for name, size, color, before, after in (("Normal", 10.5, "#222B38", 0, 6), ("Title", 22, NAVY, 14, 2), ("Heading 1", 15, NAVY, 16, 6), ("Heading 2", 12.5, NAVY, 12, 4), ("Heading 3", 11, NAVY, 8, 3)):
            st = d.styles[name]
            st.font.name, st.font.size, st.font.color.rgb = "Calibri", Pt(size), rgb(color)
            st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(before), Pt(after)
            fonts = st.element.get_or_add_rPr().get_or_add_rFonts()
            for k in list(fonts.attrib):
                del fonts.attrib[k]
            for k in ("ascii", "hAnsi", "cs", "eastAsia"):
                fonts.set(qn(f"w:{k}"), "Calibri")
            if name != "Normal":
                st.font.bold, st.paragraph_format.keep_with_next = True, True
        tongue = OxmlElement("w:lang")
        tongue.set(qn("w:val"), core.language)
        d.styles["Normal"].element.get_or_add_rPr().append(tongue)
        for border in d.styles["Title"].element.iter(qn("w:pBdr")):
            border.getparent().remove(border)
            break
        head = s.header.paragraphs[0]
        head.add_run().add_picture(os.path.join(BRAND, "banner.png"), width=Inches(1.9))
        for foot in (s.footer, s.first_page_footer):
            p = foot.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run("HORUS IA · ANURYX SYSTEMS · " + ("Page " if lang() == "en" else "Página "))
            _field(p, "PAGE")
            p.add_run(" of " if lang() == "en" else " de ")
            _field(p, "NUMPAGES")
            for r in p.runs:
                r.font.size, r.font.color.rgb = Pt(8.5), rgb(GREY)
        cover = d.add_paragraph()
        cover.add_run().add_picture(os.path.join(BRAND, "cover.png"), width=Inches(WIDTH))
        d.add_heading(clean(title), 0)
        self.note(f"{tr(subtitle)}. {stamp}. {tr('Elaborado por HORUS IA, de ANURYX SYSTEMS.')}")
        for pic in d.element.body.iter(qn("wp:docPr")):
            pic.set("descr", "HORUS IA, ANURYX SYSTEMS")

    def heading(self, text: str, level: int = 1) -> None:
        self.doc.add_heading(clean(text), level)

    def text(self, text: str, bold: bool = False) -> None:
        self.doc.add_paragraph().add_run(clean(text)).bold = bold

    def note(self, text: str) -> None:
        r = self.doc.add_paragraph().add_run(clean(text))
        r.font.size, r.font.color.rgb = Pt(9.5), rgb(GREY)

    def items(self, items: list, ordered: bool = False) -> None:
        for n, t in enumerate(items, 1):
            p = self.doc.add_paragraph(f"{n}. {clean(t)}" if ordered else clean(t), style=None if ordered else "List Bullet")
            p.paragraph_format.space_after = Pt(2)
            if ordered:
                p.paragraph_format.left_indent = Inches(0.25)

    def table(self, rows: list, widths: list | None = None, strong=(), group=()) -> None:
        """Amounts to the right, a repeated header and rows that do not split. strong: totals; group: titles of a block."""
        cols = max(len(r) for r in rows)
        rows = [[clean(c) for c in r] + [""] * (cols - len(r)) for r in rows]
        share = widths or [1] * cols
        inches = [WIDTH * w / sum(share) for w in share]
        t = self.doc.add_table(len(rows), cols)
        t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
        right = [bool(col) and sum(bool(NUMERIC.match(c)) for c in col) * 2 > len(col) for col in ([r[c] for r in rows[1:] if r[c]] for c in range(cols))]
        borders = parse_xml('<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' + "".join(
            f'<w:{k} w:val="single" w:sz="4" w:space="0" w:color="{LINE[1:]}"/>' for k in ("top", "bottom", "insideH")) + "</w:tblBorders>")
        t._tbl.tblPr.append(borders)
        for c, w in enumerate(inches):
            t.columns[c].width = Inches(w)
        for n, (row, cells) in enumerate(zip(rows, t.rows)):
            pr = cells._tr.get_or_add_trPr()
            pr.append(OxmlElement("w:cantSplit"))
            if not n:
                pr.append(OxmlElement("w:tblHeader"))
            for c, (text, cell) in enumerate(zip(row, cells.cells)):
                cell.width = Inches(inches[c])
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(2.5)
                p.paragraph_format.keep_with_next = n < len(rows) - 1 and (len(rows) <= 14 or n == 0 or n in group or n >= len(rows) - 2)
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if right[c] else WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run(text)
                r.font.size, r.bold = Pt(9.5), n == 0 or n in strong or n in group
                if n == 0:
                    r.font.color.rgb = rgb("#FFFFFF")
                    _shade(cell, NAVY)
                elif n in group or n in strong:
                    r.font.color.rgb = rgb(NAVY)
                    _shade(cell, "#EEF1F6")
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def chart(self, title: str, names: list, series: list, number: str, height: float = 2.9) -> None:
        """A native chart, drawn by Word itself. series: [(name, values, colour)]. The figures are also in a table."""
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet("Datos")
        ws.write_column(1, 0, [clean(n)[:48] for n in names])
        rows = len(names)
        spec = []
        for c, (name, values, color) in enumerate(series, 1):
            ws.write_string(0, c, clean(name))
            ws.write_column(1, c, values)
            spec.append({"name": ["Datos", 0, c], "categories": ["Datos", 1, 0, rows, 0], "values": ["Datos", 1, c, rows, c], "color": color})
        ws.insert_chart("H2", bar_chart(wb, title, spec, number, legend=len(series) > 1))
        wb.close()
        with zipfile.ZipFile(buf) as z:
            xml = _explicit(z.read("xl/charts/chart1.xml"))
        self.charts += 1
        part = Part(PackURI(f"/word/charts/chart{self.charts}.xml"), "application/vnd.openxmlformats-officedocument.drawingml.chart+xml", xml, self.doc.part.package)
        rid = self.doc.part.relate_to(part, CHART)
        size = f'cx="{Emu(Inches(WIDTH))}" cy="{Emu(Inches(height))}"'
        drawing = parse_xml(
            '<w:drawing xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent {size}/><wp:docPr id="{900 + self.charts}" name="Gráfica {self.charts}"/>'
            '<wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
            f'<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="{rid}"/></a:graphicData></a:graphic></wp:inline></w:drawing>')
        drawing.find(".//" + qn("wp:docPr")).set("descr", clean(title))
        self.doc.add_paragraph().add_run()._r.append(drawing)

    def bytes(self) -> bytes:
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()