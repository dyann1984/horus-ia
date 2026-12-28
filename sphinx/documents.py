"""Project documents as text: read_file on a PDF, Word, Excel or DXF file gives its content, not its raw bytes.

In the second PLE pilot the model opened an Excel template with read_file and got 16 kB of compressed bytes. The readers
are the ANUBIS ones (standard library only); PDFs go first through the container's own `pdftotext`, which handles more fonts.
"""
from __future__ import annotations

import json
import shlex

import taskbridge
from anubis import drawings, ooxml, pdf

OFFICE = ("xlsx", "xlsm", "docx")
IMAGES = ("png", "jpg", "jpeg", "tif", "tiff", "gif", "bmp")
MAX_ROWS = 400


def _cell(value) -> str:
    if isinstance(value, dict):
        shown = value.get("v")
        return f"{'' if shown is None else shown} [{value.get('f')}]"
    return "" if value is None else f"{value:.10g}" if isinstance(value, float) else str(value)


def workbook_text(data: bytes) -> str:
    book = ooxml.read_xlsx(data, max_rows=MAX_ROWS, audit=False)
    out = []
    for sheet in book["sheets"]:
        hidden = f", {sheet['state']}" if sheet["state"] != "visible" else ""
        out.append(f"## Sheet '{sheet['name']}' ({sheet['cells']} cells{hidden})")
        for row in sheet["rows"]:
            cells = [f"{ref}={_cell(v)}" for ref, v in row["cells"].items() if _cell(v)]
            if cells:
                out.append(" | ".join(cells))
        if sheet["rows_truncated"]:
            out.append(f"[only the first {MAX_ROWS} rows are shown]")
    return "\n".join(out)


def _dxf_text(data: bytes) -> str:
    return json.dumps(drawings.read_dxf(data), ensure_ascii=False)


async def read(session, path: str, data: bytes) -> str:
    """The text of a file for the model. Raises nothing but taskbridge.Cancelled."""
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    try:
        if ext in ("xlsx", "xlsm"):
            return workbook_text(data)
        if ext == "docx":
            return ooxml.read_docx(data)["text"]
        if ext == "dxf":
            return _dxf_text(data)
        if ext == "pdf":
            result = await session.exec(f"pdftotext -layout {shlex.quote(path)} - 2>/dev/null | head -c 2000000", 60)
            text = str(result.get("output", "")) if result.get("exit_code") == 0 else ""
            if len(text.strip()) > 20:
                return text
            found = pdf.read_pdf(data)
            if found["text"].strip() and found["confidence"] != "low":
                return found["text"]
            return (f"[{path}: PDF with {found['pages']} page(s) and no readable text layer. It is probably a drawing or a scan: "
                    "render it with `pdftoppm -r 150 -png` in bash and look at crops, or extract its vectors with PyMuPDF.]")
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # pylint: disable=broad-exception-caught  # an unreadable file is an answer, not a crash
        return f"[{path} could not be read as .{ext}: {type(exc).__name__}: {str(exc)[:160]}; {len(data)} bytes]"
    if ext in IMAGES or b"\0" in data[:4096]:
        return f"[{path} is a binary file of {len(data)} bytes; open it with a suitable program in bash]"
    return data.decode("utf-8", "replace")
