"""Documents sent with a request: decoded, read by the ANUBIS readers and indexed by THOTH, all in memory."""
from __future__ import annotations

import base64
import binascii
import json

from amonra import config
from anubis import drawings, ifc, ooxml, pdf
from thoth import TEXT_EXT, Index, conflicts

TYPES = tuple(sorted({"pdf", "docx", "xlsx", "dxf", "svg", "ifc", *TEXT_EXT}))


class DocumentError(ValueError):
    pass


def _name(raw) -> str:
    name = str(raw or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or len(name) > 120 or any(ord(c) < 32 for c in name):
        raise DocumentError("Cada documento necesita un nombre de archivo de hasta 120 caracteres.")
    return name


def text_of(name: str, data: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in TYPES:
        raise DocumentError(f"{name}: HORUS no lee ese tipo de archivo. Admite {', '.join(TYPES)}.")
    kind = drawings.sniff(name, data)
    if ext in ("pdf", "docx", "xlsx") and kind != ext:
        raise DocumentError(f"{name}: el contenido no es un archivo {ext}.")
    try:
        if ext == "pdf":
            return pdf.read_pdf(data)["text"]
        if ext == "docx":
            doc = ooxml.read_docx(data)
            return doc["text"] if isinstance(doc.get("text"), str) else json.dumps(doc, ensure_ascii=False, indent=0)
        if ext in ("xlsx", "dxf", "svg", "ifc"):
            out = ooxml.read_xlsx(data, max_rows=500) if ext == "xlsx" else drawings.read_dxf(data) if ext == "dxf" \
                else drawings.read_svg(data) if ext == "svg" else ifc.validate_ifc(data)
            return json.dumps(out, ensure_ascii=False, indent=1, default=str)
    except DocumentError:
        raise
    except Exception as exc:  # a hostile or damaged file must not fail the service
        raise DocumentError(f"{name}: no se pudo leer; puede estar dañado.") from exc
    if b"\0" in data[:4096]:
        raise DocumentError(f"{name}: el contenido no es texto.")
    return data.decode("utf-8", "replace")


def index(documents) -> tuple[Index, list[dict]]:
    if len(documents) > config.MAX_DOCS:
        raise DocumentError(f"Se admiten hasta {config.MAX_DOCS} documentos por consulta.")
    idx, seen = Index(), []
    for doc in documents:
        name = _name(doc["name"])
        if name in idx.files:
            raise DocumentError(f"{name}: lo enviaste dos veces.")
        try:
            data = base64.b64decode(doc["data"], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise DocumentError(f"{name}: el contenido llegó mal codificado.") from exc
        if not 0 < len(data) <= config.MAX_DOC_BYTES:
            raise DocumentError(f"{name}: debe pesar entre 1 byte y {config.MAX_DOC_BYTES / 1e6:g} MB.")
        text = text_of(name, data)[:400_000]
        passages = idx.add(name, text) if text.strip() else 0
        seen.append({"name": name, "bytes": len(data), "characters": len(text), "passages": passages,
                     "sha256_16": idx.files.get(name)})
    return idx, seen


def search(idx: Index, query: str, k: int = 5) -> dict:
    hits = idx.search(query, k)
    return {"query": query, "hits": hits, "conflicts": conflicts(hits), "indexed": idx.summary()}


class Library:
    """The part of thoth.Thoth the harness's tools use, over an index that is already in memory."""

    def __init__(self, idx: Index):
        self.idx = idx
        self.candidates = list(idx.files)

    async def ensure(self) -> Index:
        return self.idx

    async def search(self, query: str, k: int = 5) -> dict:
        return search(self.idx, query, max(1, min(int(k or 5), 10)))

    async def verify(self, path, lines, sha=None, quote=None) -> dict:
        return self.idx.verify(path, lines, sha, quote)

    async def locate(self, reference: str) -> dict:
        return self.idx.locate(reference)