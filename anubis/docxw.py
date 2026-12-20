"""Word (.docx) writer, standard library only.

`write_docx(spec)` takes {title?, author?, blocks: [...]} where a block is one of
  {"type": "heading", "level": 1-3, "text": ...}
  {"type": "paragraph", "text": ..., "bold"?: bool, "italic"?: bool}
  {"type": "list", "items": [...], "ordered"?: bool}
  {"type": "table", "rows": [[cell, ...], ...], "header"?: bool (default true)}
  {"type": "page_break"}
and returns (bytes, report). Text is escaped and stripped of characters XML 1.0 forbids; the report lists
placeholder text (TODO, TBD, [insert ...]) so a draft is not handed in by mistake. Same input, same bytes.
"""
from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape

PLACEHOLDER = re.compile(r"\b(?:TODO|TBD|FIXME|lorem ipsum|XXX+|placeholder)\b|\[insert[^\]]*\]", re.I)
BAD_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
STAMP = (2026, 1, 1, 0, 0, 0)
MAX_BLOCKS = 20_000
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


class DocxError(ValueError):
    pass


def _t(text) -> str:
    return escape(BAD_XML.sub("", str(text)))


def _runs(text, bold=False, italic=False) -> str:
    props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "")
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    out = []
    for n, line in enumerate(str(text).split("\n")):
        if n:
            out.append(f"<w:r>{rpr}<w:br/></w:r>")
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{_t(line)}</w:t></w:r>')
    return "".join(out)


def _p(text, style=None, bold=False, italic=False) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{_runs(text, bold, italic)}</w:p>"


def _table(rows, header=True) -> str:
    if not isinstance(rows, list) or not rows or any(not isinstance(r, list) for r in rows):
        raise DocxError("a table needs rows: a non-empty list of lists")
    ncol = max(len(r) for r in rows)
    width = 9000 // max(ncol, 1)
    grid = "".join(f'<w:gridCol w:w="{width}"/>' for _ in range(ncol))
    trs = []
    for i, row in enumerate(rows):
        cells = list(row) + [""] * (ncol - len(row))
        tcs = "".join(f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
                      f'{_p("" if c is None else c, bold=header and i == 0)}</w:tc>' for c in cells)
        trh = "<w:trPr><w:tblHeader/></w:trPr>" if header and i == 0 else ""
        trs.append(f"<w:tr>{trh}{tcs}</w:tr>")
    return ('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/></w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>{''.join(trs)}</w:tbl>")


def write_docx(spec: dict) -> tuple[bytes, dict]:
    if not isinstance(spec, dict):
        raise DocxError("spec must be an object")
    blocks = spec.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise DocxError("give blocks: a non-empty list")
    if len(blocks) > MAX_BLOCKS:
        raise DocxError(f"more than {MAX_BLOCKS} blocks")
    body, texts, counts = [], [], {}
    if spec.get("title"):
        body.append(_p(spec["title"], "Title"))
        texts.append(str(spec["title"]))
    for n, b in enumerate(blocks, 1):
        if not isinstance(b, dict):
            raise DocxError(f"block {n} must be an object")
        kind = b.get("type")
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "heading":
            level = b.get("level", 1)
            if level not in (1, 2, 3):
                raise DocxError(f"block {n}: heading level must be 1, 2 or 3")
            body.append(_p(b.get("text", ""), f"Heading{level}"))
            texts.append(str(b.get("text", "")))
        elif kind == "paragraph":
            body.append(_p(b.get("text", ""), None, bool(b.get("bold")), bool(b.get("italic"))))
            texts.append(str(b.get("text", "")))
        elif kind == "list":
            items = b.get("items")
            if not isinstance(items, list) or not items:
                raise DocxError(f"block {n}: a list needs items")
            for k, item in enumerate(items, 1):
                mark = f"{k}." if b.get("ordered") else "\u2022"
                body.append(_p(f"{mark}\t{item}", "ListParagraph"))
                texts.append(str(item))
        elif kind == "table":
            body.append(_table(b.get("rows"), b.get("header", True) is not False))
            texts += [str(c) for r in b["rows"] for c in r if c is not None]
        elif kind == "page_break":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        else:
            raise DocxError(f"block {n}: type must be heading, paragraph, list, table or page_break")
    if not any(t.strip() for t in texts):
        raise DocxError("the document has no text")
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {NS}><w:body>{"".join(body)}'
           '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" '
           'w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>')
    title, author = _t(spec.get("title") or ""), _t(spec.get("author") or "HORUS")
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
            'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/'
            'document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"'
            '/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.styles+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.'
            'openxmlformats-package.core-properties+xml"/></Types>'),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.'
            'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats'
            '.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" '
            'Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
            'Target="docProps/core.xml"/></Relationships>'),
        "word/_rels/document.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.'
            'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats'
            '.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'),
        "word/document.xml": doc,
        "word/styles.xml": STYLES,
        "docProps/core.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp="http://schemas.'
            'openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{title}</dc:title><dc:creator>{author}</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">'
            '2026-01-01T00:00:00Z</dcterms:created></cp:coreProperties>'),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for path, text in files.items():
            info = zipfile.ZipInfo(path, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, text.encode("utf-8"))
    placeholders = sorted({m.group(0) for t in texts for m in PLACEHOLDER.finditer(t)})
    return buf.getvalue(), {"blocks": counts, "characters": sum(len(t) for t in texts),
                            "placeholders": placeholders}


def _style(sid, name, size, bold=True, based="Normal", outline=None):
    ol = f'<w:outlineLvl w:val="{outline}"/>' if outline is not None else ""
    return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="{based}"/>'
            f'<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/>{ol}'
            f'</w:pPr><w:rPr>{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/></w:rPr></w:style>')


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
          '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
          '<w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr>'
          '</w:pPrDefault></w:docDefaults>'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
          + _style("Title", "Title", 36) + _style("Heading1", "heading 1", 32, outline=0)
          + _style("Heading2", "heading 2", 26, outline=1) + _style("Heading3", "heading 3", 24, outline=2)
          + '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/>'
          '<w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:style>'
          '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:tblPr><w:tblBorders>'
          '<w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:left w:val="single" w:sz="4" w:space="0" '
          'w:color="000000"/><w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/><w:right w:val="single" '
          'w:sz="4" w:space="0" w:color="000000"/><w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
          '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/></w:tblBorders></w:tblPr></w:style>'
          '</w:styles>')
