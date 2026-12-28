"""Text of a PDF: pypdf when it is installed, otherwise a bounded reader of the text-showing operators (Tj, TJ,
', ") in the page content streams (FlateDecode or uncompressed). The fallback handles the simple PDFs that
reports and standards excerpts usually are; text in CID fonts without a ToUnicode map may come out garbled,
and that is reported as low confidence instead of being presented as the document's text.
"""
from __future__ import annotations

import base64
import io
import re
import zlib

MAX_STREAM = 20 << 20
MAX_STREAMS = 2000
STREAM = re.compile(rb"<<(?P<dict>(?:[^<>]|<<(?:[^<>]|<<[^<>]*>>)*>>|<[^<>]*>)*)>>\s*stream\r?\n", re.S)
STRING = re.compile(rb"\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>", re.S)
ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}


def read_pdf(data: bytes, max_chars: int = 200_000) -> dict:
    if not data.startswith(b"%PDF-"):
        raise ValueError("not a PDF (no %PDF- header)")
    try:
        import pypdf  # pylint: disable=import-outside-toplevel
    except ImportError:
        pypdf = None
    if pypdf is not None:
        try:
            reader = pypdf.PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                reader.decrypt("")
            pages = [(p.extract_text() or "") for p in reader.pages]
            text = "\n\f".join(pages)
            return {"format": "pdf", "reader": "pypdf", "pages": len(pages), "text": text[:max_chars],
                    "truncated": len(text) > max_chars, "confidence": "high" if text.strip() else "none"}
        except Exception:  # pylint: disable=broad-exception-caught  # fall back to the built-in reader
            pass
    return _fallback(data, max_chars)


def _unescape(s: bytes) -> bytes:
    out, i = bytearray(), 0
    while i < len(s):
        ch = s[i:i + 1]
        if ch == b"\\" and i + 1 < len(s):
            nxt = s[i + 1:i + 2]
            m = re.match(rb"[0-7]{1,3}", s[i + 1:i + 4])
            if m:
                out.append(int(m.group(), 8) & 0xFF)
                i += 1 + len(m.group())
                continue
            if nxt in (b"\n", b"\r"):
                i += 2
                continue
            out += ESC.get(nxt, nxt)
            i += 2
            continue
        out += ch
        i += 1
    return bytes(out)


def _decode(raw: bytes) -> str:
    if raw.startswith(b"<"):
        hexs = re.sub(rb"\s", b"", raw[1:-1])
        b = bytes.fromhex((hexs + b"0" * (len(hexs) % 2)).decode())
    else:
        b = _unescape(raw[1:-1])
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", "replace")
    if len(b) >= 4 and b[0] == 0 and all(b[k] == 0 for k in range(0, len(b) - 1, 2)):
        return b.decode("utf-16-be", "replace")
    return b.decode("latin-1")


def _fallback(data: bytes, max_chars: int) -> dict:
    texts, pages, n = [], len(re.findall(rb"/Type\s*/Page[^s]", data)), 0
    for m in STREAM.finditer(data):
        n += 1
        if n > MAX_STREAMS:
            break
        head = m.group("dict")
        if re.search(rb"/Subtype\s*/Image|/Type\s*/XObject\s*/Subtype\s*/Image|/FontFile", head):
            continue
        start = m.end()
        lm = re.search(rb"/Length\s+(\d+)(?!\s+\d+\s+R)", head)
        end = start + int(lm.group(1)) if lm else data.find(b"endstream", start)
        if end < start or end - start > MAX_STREAM:
            continue
        body = data[start:end]
        if b"/ASCII85Decode" in head:  # reportlab wraps its streams this way
            try:
                body = base64.a85decode(body.strip().removeprefix(b"<~").removesuffix(b"~>"))
            except ValueError:
                continue
        if b"/FlateDecode" in head:
            try:
                d = zlib.decompressobj()
                body = d.decompress(body, MAX_STREAM)
            except zlib.error:
                continue
        elif re.search(rb"/Filter", head) and b"/ASCII85Decode" not in head:
            continue
        if b"BT" not in body:
            continue
        for bt in re.findall(rb"BT(.*?)ET", body, re.S):
            line = []
            for tok in re.finditer(rb"(\[(?:[^\[\]])*\])\s*TJ|(" + STRING.pattern + rb")\s*(?:Tj|'|\")|(T\*|Td|TD)",
                                   bt, re.S):
                if tok.group(1):
                    parts = STRING.findall(tok.group(1))
                    line.append("".join(_decode(p) for p in parts))
                elif tok.group(2):
                    line.append(_decode(tok.group(2)))
                elif line and not line[-1].endswith("\n"):
                    line.append("\n")
            if line:
                texts.append("".join(line).strip())
    text = "\n".join(t for t in texts if t)
    printable = sum(ch.isprintable() or ch in "\n\t" for ch in text) / max(len(text), 1)
    conf = "none" if not text.strip() else "high" if printable > 0.97 else "low"
    return {"format": "pdf", "reader": "built-in", "pages": pages, "text": text[:max_chars],
            "truncated": len(text) > max_chars, "confidence": conf,
            **({"note": "text looks garbled (fonts without a Unicode map); prefer pdftotext in the container"}
               if conf == "low" else {})}
