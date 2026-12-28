"""Office Open XML without third-party libraries: read .docx and .xlsx, write .xlsx with cached formula values.

Readers take bytes and refuse archives that would expand too far or carry a DOCTYPE (entity expansion), using
the same limits as the AEGIS GATE 6 check in ptah.deliverables.
"""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from anubis import formula as fx

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"
MAX_UNZIPPED = 200 << 20
MAX_RATIO = 200
MAX_CELLS = 200_000


class OoxmlError(ValueError):
    pass


def _zip(data: bytes) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise OoxmlError(f"not a valid Office file (zip): {exc}") from exc
    total = sum(i.file_size for i in z.infolist())
    packed = max(sum(i.compress_size for i in z.infolist()), 1)
    if total > MAX_UNZIPPED or total / packed > MAX_RATIO:
        raise OoxmlError(f"archive expands to {total} bytes (ratio {total / packed:.0f}); not opened")
    return z


def _xml(z: zipfile.ZipFile, name: str):
    try:
        raw = z.read(name)
    except KeyError as exc:
        raise OoxmlError(f"missing part {name}") from exc
    if re.search(rb"<!DOCTYPE|<!ENTITY", raw[:4096], re.I):
        raise OoxmlError(f"{name} declares a DOCTYPE; not parsed")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise OoxmlError(f"{name} is not well-formed XML: {exc}") from exc


# ---------------------------------------------------------------- docx

def _run_text(el) -> str:
    out = []
    for node in el.iter():
        if node.tag == W + "t" and node.text:
            out.append(node.text)
        elif node.tag == W + "tab":
            out.append("\t")
        elif node.tag in (W + "br", W + "cr"):
            out.append("\n")
    return "".join(out)


def read_docx(data: bytes, max_chars: int = 200_000) -> dict:
    """Paragraphs (with style and heading level), tables (rows of cell text) and the plain text."""
    z = _zip(data)
    body = _xml(z, "word/document.xml").find(W + "body")
    if body is None:
        raise OoxmlError("word/document.xml has no body")
    blocks, headings, tables, text = [], [], [], []
    for el in body:
        if el.tag == W + "p":
            style = el.find(f"{W}pPr/{W}pStyle")
            sname = style.get(W + "val") if style is not None else ""
            t = _run_text(el)
            m = re.match(r"(?i)heading\s*(\d)|titre\s*(\d)|t[ií]tulo\s*(\d)", sname or "")
            if m and t.strip():
                headings.append({"level": int(next(g for g in m.groups() if g)), "text": t.strip()})
            if t.strip():
                blocks.append({"type": "p", "style": sname, "text": t})
                text.append(t)
        elif el.tag == W + "tbl":
            rows = []
            for tr in el.iter(W + "tr"):
                rows.append([_run_text(tc).strip() for tc in tr.findall(W + "tc")])
            tables.append(rows)
            blocks.append({"type": "table", "index": len(tables) - 1, "rows": len(rows)})
            text.extend("\t".join(r) for r in rows)
    plain = "\n".join(text)
    external = []
    if "word/_rels/document.xml.rels" in z.namelist():
        for rel in _xml(z, "word/_rels/document.xml.rels").findall(PR + "Relationship"):
            if rel.get("TargetMode") == "External":
                external.append(rel.get("Target", "")[:200])
    macros = [n for n in z.namelist() if n.lower().endswith(("vbaproject.bin", ".bin")) and "vba" in n.lower()]
    return {"format": "docx", "external_links": external[:20], "macros": macros, "paragraphs": sum(b["type"] == "p" for b in blocks), "headings": headings,
            "tables": tables, "text": plain[:max_chars], "truncated": len(plain) > max_chars}


# ---------------------------------------------------------------- xlsx read

def _sheet_paths(z) -> list:
    wb = _xml(z, "xl/workbook.xml")
    rels = {}
    try:
        for rel in _xml(z, "xl/_rels/workbook.xml.rels").findall(PR + "Relationship"):
            target = rel.get("Target", "")
            rels[rel.get("Id")] = target.lstrip("/") if target.startswith("/") else posixpath.normpath(
                posixpath.join("xl", target))
    except OoxmlError:
        pass
    out = []
    for n, sh in enumerate(wb.iter(S + "sheet"), 1):
        path = rels.get(sh.get(R + "id")) or f"xl/worksheets/sheet{n}.xml"
        out.append((sh.get("name") or f"Sheet{n}", path, sh.get("state") or "visible"))
    return out


def _shared(z) -> list:
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    return ["".join(t.text or "" for t in si.iter(S + "t")) for si in _xml(z, "xl/sharedStrings.xml").findall(S + "si")]


def read_xlsx(data: bytes, max_rows: int = 200, audit: bool = True) -> dict:
    """Sheets with their cells (value, formula, type), defined size, and a formula audit: every formula is
    re-evaluated where this evaluator can, and compared with the cached value the file carries."""
    z = _zip(data)
    shared = _shared(z)
    book: dict = {}
    sheets = []
    total = 0
    for name, path, state in _sheet_paths(z):
        cells = {}
        root = _xml(z, path)
        for c in root.iter(S + "c"):
            total += 1
            if total > MAX_CELLS:
                raise OoxmlError(f"more than {MAX_CELLS} cells; not read")
            ref, t = c.get("r"), c.get("t", "n")
            f, v = c.find(S + "f"), c.find(S + "v")
            raw = v.text if v is not None else None
            if t == "s" and raw is not None:
                value = shared[int(raw)] if int(raw) < len(shared) else None
            elif t == "inlineStr":
                value = "".join(x.text or "" for x in c.iter(S + "t"))
            elif t == "b":
                value = raw == "1"
            elif t in ("str", "e"):
                value = fx.XLError(raw) if t == "e" and raw else raw
            else:
                value = float(raw) if raw not in (None, "") else None
            cells[ref] = {"v": value, "f": ("=" + f.text) if f is not None and f.text else None}
        book[name] = cells
        sheets.append((name, state, root))
    out = {"format": "xlsx", "sheets": []}
    for name, state, root in sheets:
        cells = book[name]
        dim = root.find(S + "dimension")
        rows: dict = {}
        for ref, cell in cells.items():
            col, row = fx.split_ref(ref)
            rows.setdefault(row, {})[col] = cell
        grid = []
        for r in sorted(rows)[:max_rows]:
            grid.append({"row": r, "cells": {f"{fx.col_letters(c)}{r}": _show(cell)
                                             for c, cell in sorted(rows[r].items())}})
        out["sheets"].append({"name": name, "state": state, "dimension": dim.get("ref") if dim is not None else None,
                              "cells": len(cells), "formulas": sum(1 for c in cells.values() if c["f"]),
                              "rows": grid, "rows_truncated": len(rows) > max_rows})
    if audit:
        out["formula_audit"] = audit_formulas(book)
    return out


def _show(cell):
    v = cell["v"]
    v = int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e15 else v
    return {"v": v, "f": cell["f"]} if cell["f"] else v


def audit_formulas(book: dict, rel_tol: float = 1e-9) -> dict:
    """Recomputes each formula from the other cells; reports missing cached values, mismatches and errors."""
    cache: dict = {}
    active: set = set()

    def value(sheet, ref):
        key = (sheet, ref.replace("$", "").upper())
        if key in cache:
            return cache[key]
        cell = book.get(sheet, {}).get(key[1])
        if cell is None:
            return None
        if not cell["f"]:
            return cell["v"]
        if key in active:
            raise fx.FormulaError(f"circular reference at {sheet}!{key[1]}")
        active.add(key)
        try:
            v = fx.evaluate(cell["f"], lambda s, r: value(s or sheet, r))
        finally:
            active.discard(key)
        cache[key] = v
        return v

    res = {"checked": 0, "uncached": [], "mismatch": [], "errors": [], "unsupported": [], "risky": []}
    for sheet, cells in book.items():
        for ref, cell in cells.items():
            if not cell["f"]:
                continue
            where = f"{sheet}!{ref}"
            if fx.risky(cell["f"]):
                res["risky"].append({"cell": where, "formula": cell["f"][:200]})
            try:
                got = value(sheet, ref)
            except RecursionError:
                active.clear()
                res["unsupported"].append({"cell": where, "formula": cell["f"][:200], "why": "reference chain too deep"})
                continue
            except fx.FormulaError as exc:
                res["unsupported"].append({"cell": where, "formula": cell["f"], "why": str(exc)})
                continue
            res["checked"] += 1
            if isinstance(got, fx.XLError):
                res["errors"].append({"cell": where, "formula": cell["f"], "value": str(got)})
            cached = cell["v"]
            if cached is None:
                res["uncached"].append(where)
            elif not _same(cached, got, rel_tol):
                res["mismatch"].append({"cell": where, "formula": cell["f"], "cached": _plain(cached),
                                        "recomputed": _plain(got)})
    for k in ("uncached", "mismatch", "errors", "unsupported", "risky"):
        res[k] = res[k][:50]
    return res


def _plain(v):
    return str(v) if isinstance(v, fx.XLError) else v


def _same(a, b, tol):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol * max(1.0, abs(a), abs(b))
    return str(a).strip().lower() == str(b).strip().lower()


# ---------------------------------------------------------------- xlsx write

SHEET_NAME_BAD = re.compile(r"[\[\]:*?/\\]")


def write_xlsx(sheets: dict, *, widths: dict | None = None) -> tuple[bytes, dict]:
    """sheets: {name: [[cell, ...], ...]} with rows from row 1; a cell is a number, text, bool, None or a formula
    string starting with '='. Every formula the evaluator handles gets its cached value, so readers that use
    cached values (pandas, openpyxl data_only=True) see the numbers. Returns (bytes, report)."""
    if not isinstance(sheets, dict) or not sheets:
        raise OoxmlError("sheets must be a non-empty object {name: rows}")
    names = list(sheets)
    for n in names:
        if not isinstance(n, str) or not n or len(n) > 31 or SHEET_NAME_BAD.search(n):
            raise OoxmlError(f"bad sheet name {n!r} (1-31 characters, none of []:*?/\\)")
    if len({n.lower() for n in names}) != len(names):
        raise OoxmlError("sheet names must be unique (case-insensitive)")
    book: dict = {}
    for n in names:
        rows = sheets[n]
        if not isinstance(rows, list) or any(not isinstance(r, list) for r in rows):
            raise OoxmlError(f"sheet {n!r}: rows must be a list of lists")
        cells = {}
        for r, row in enumerate(rows, 1):
            for c, v in enumerate(row, 1):
                if v is None or v == "":
                    continue
                if isinstance(v, str) and v.startswith("=") and len(v) > 1:
                    if fx.risky(v):
                        raise OoxmlError(f"sheet {n!r} cell {fx.col_letters(c)}{r}: formula reaches outside the "
                                         "workbook (DDE, WEBSERVICE, HYPERLINK, CALL, ...); not written. Start the "
                                         "text with an apostrophe to store it as text")
                    cells[f"{fx.col_letters(c)}{r}"] = {"v": None, "f": v}
                elif isinstance(v, str) and v.startswith("'"):
                    cells[f"{fx.col_letters(c)}{r}"] = {"v": v[1:], "f": None}  # literal text, as in Excel
                elif isinstance(v, (bool, int, float, str)):
                    cells[f"{fx.col_letters(c)}{r}"] = {"v": float(v) if isinstance(v, int) and not isinstance(
                        v, bool) else v, "f": None}
                else:
                    raise OoxmlError(f"sheet {n!r} cell {fx.col_letters(c)}{r}: unsupported value type")
        book[n] = cells
    report = audit_formulas(book)
    computed = {}
    # fill cached values from a second pass through the evaluator (audit already proved evaluability)
    for n, cells in book.items():
        for ref, cell in cells.items():
            if cell["f"]:
                try:
                    computed[(n, ref)] = fx.evaluate(cell["f"], _lookup(book, n, computed))
                except (fx.FormulaError, RecursionError):
                    computed[(n, ref)] = None
    files = {
        "[Content_Types].xml": _content_types(len(names)),
        "_rels/.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://'
                        'schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://'
                        'schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                        'Target="xl/workbook.xml"/></Relationships>'),
        "xl/workbook.xml": _workbook(names),
        "xl/_rels/workbook.xml.rels": _wb_rels(len(names)),
        "xl/styles.xml": STYLES,
    }
    for i, n in enumerate(names, 1):
        files[f"xl/worksheets/sheet{i}.xml"] = _sheet_xml(book[n], computed, n, (widths or {}).get(n))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, text in files.items():
            info = zipfile.ZipInfo(path, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, text.encode("utf-8"))
    uncached = [f"{n}!{r}" for (n, r), v in computed.items() if v is None]
    return buf.getvalue(), {"sheets": names, "cells": sum(len(c) for c in book.values()),
                            "formulas": len(computed), "cached": len(computed) - len(uncached),
                            "uncached": uncached[:50], "formula_errors": report["errors"],
                            "unsupported": report["unsupported"]}


def _lookup(book, sheet, computed):
    def get(s, ref):
        s = s or sheet
        ref = ref.replace("$", "").upper()
        cell = book.get(s, {}).get(ref)
        if cell is None:
            return None
        if not cell["f"]:
            return cell["v"]
        if (s, ref) not in computed:
            computed[(s, ref)] = fx.evaluate(cell["f"], _lookup(book, s, computed))
        return computed[(s, ref)]
    return get


def _content_types(n):
    sheets = "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-'
                     f'officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, n + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
            'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/'
            'workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            f'spreadsheetml.styles+xml"/>{sheets}</Types>')


def _workbook(names):
    sheets = "".join(f'<sheet name="{escape(n, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                     for i, n in enumerate(names, 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="http://schemas.openxmlformats.'
            'org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/'
            f'relationships"><sheets>{sheets}</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')


def _wb_rels(n):
    rels = "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   f'relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, n + 1))
    rels += (f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/styles" Target="styles.xml"/>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.'
            f'openxmlformats.org/package/2006/relationships">{rels}</Relationships>')


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.'
          'org/spreadsheetml/2006/main"><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
          '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/>'
          '</fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
          '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
          '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def _num_text(v: float) -> str:
    return repr(float(v)) if not float(v).is_integer() or abs(v) >= 1e15 else str(int(v))


def _sheet_xml(cells, computed, name, widths):
    by_row: dict = {}
    for ref in cells:
        c, r = fx.split_ref(ref)
        by_row.setdefault(r, []).append((c, ref))
    rows = []
    for r in sorted(by_row):
        out = []
        for _, ref in sorted(by_row[r]):
            cell = cells[ref]
            if cell["f"]:
                f = escape(cell["f"][1:])
                v = computed.get((name, ref))
                if v is None:
                    out.append(f'<c r="{ref}"><f>{f}</f></c>')
                elif isinstance(v, fx.XLError):
                    out.append(f'<c r="{ref}" t="e"><f>{f}</f><v>{escape(str(v))}</v></c>')
                elif isinstance(v, bool):
                    out.append(f'<c r="{ref}" t="b"><f>{f}</f><v>{int(v)}</v></c>')
                elif isinstance(v, str):
                    out.append(f'<c r="{ref}" t="str"><f>{f}</f><v>{escape(v)}</v></c>')
                else:
                    out.append(f'<c r="{ref}"><f>{f}</f><v>{_num_text(v)}</v></c>')
            else:
                v = cell["v"]
                if isinstance(v, bool):
                    out.append(f'<c r="{ref}" t="b"><v>{int(v)}</v></c>')
                elif isinstance(v, str):
                    out.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(v)}</t></is></c>')
                else:
                    out.append(f'<c r="{ref}"><v>{_num_text(v)}</v></c>')
        rows.append(f'<row r="{r}">{"".join(out)}</row>')
    cols = ""
    if widths:
        cols = "<cols>" + "".join(f'<col min="{i}" max="{i}" width="{float(w):g}" customWidth="1"/>'
                                  for i, w in enumerate(widths, 1) if w) + "</cols>"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.'
            f'org/spreadsheetml/2006/main">{cols}<sheetData>{"".join(rows)}</sheetData></worksheet>')
