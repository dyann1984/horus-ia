"""AEGIS GATE 6 for binary and model deliverables (docx, xlsx, zip, ifc, pdf), standard library only.

Structural checks a grader's parser would also need to pass. They do not judge engineering content:
a PASS means the file opens and has no detectable defects of the kinds listed, nothing more.

- zip family: valid archive (CRC test), no absolute or '..' member paths, bounded uncompressed size
  (zip-bomb guard), and the parts the format requires.
- docx: well-formed word/document.xml, non-empty text, placeholder text.
- xlsx: well-formed workbook and sheets, error cells (#REF!, #DIV/0!, ...), and formulas without a cached
  value: files written by openpyxl carry none, so any reader using cached values (openpyxl data_only=True,
  pandas) sees those cells as empty. That is reported as UNKNOWN, not FAIL: a reader that recalculates
  is unaffected.
- ifc (STEP physical file): ISO-10303-21 envelope, FILE_SCHEMA, unique entity ids, no references to
  undefined entities, exactly one IFCPROJECT.
- pdf: header and end-of-file marker.
"""
from __future__ import annotations

import io
import re
import zipfile
import zlib
import xml.etree.ElementTree as ET

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
PLACEHOLDER = re.compile(r"\b(?:TODO|TBD|FIXME|lorem ipsum|XXX+|placeholder)\b|\[insert[^\]]*\]", re.I)
MAX_UNZIPPED = 400 << 20
MAX_RATIO = 200
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
XL_ERRORS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!")
BINARY_EXT = ("docx", "xlsx", "xlsm", "zip", "ifc", "pdf")
DTD = re.compile(rb"<!DOCTYPE", re.I)


def _combine(statuses):
    return FAIL if FAIL in statuses else UNKNOWN if UNKNOWN in statuses else PASS


def _open_zip(data: bytes, findings, statuses):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        statuses.append(FAIL)
        findings.append(f"not a valid zip archive: {exc}")
        return None
    infos = z.infolist()
    total = sum(i.file_size for i in infos)
    packed = max(sum(i.compress_size for i in infos), 1)
    if total > MAX_UNZIPPED or total / packed > MAX_RATIO:
        statuses.append(UNKNOWN)
        findings.append(f"archive expands to {total} bytes (ratio {total / packed:.0f}); content not inspected")
        return None
    bad = [i.filename for i in infos if i.filename.startswith(("/", "\\")) or ".." in i.filename.replace("\\", "/").split("/")
           or re.match(r"^[A-Za-z]:", i.filename)]
    if bad:
        statuses.append(FAIL)
        findings.append(f"unsafe member paths: {bad[:5]}")
    try:
        broken = z.testzip()
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError) as exc:
        broken = f"({exc})"
    if broken:
        statuses.append(FAIL)
        findings.append(f"corrupt member: {broken}")
        return None
    return z


def _xml(z, name, findings, statuses):
    try:
        data = z.read(name)
        if DTD.search(data[:4096]) or b"<!ENTITY" in data:
            # OOXML parts never declare a DTD; one here is malformed or an entity-expansion attack
            statuses.append(FAIL)
            findings.append(f"{name} declares a DTD or entities (not allowed in OOXML); not parsed")
            return None
        return ET.fromstring(data)  # nosec B314 - DTDs and entities rejected above; expat resolves no external entities
    except KeyError:
        statuses.append(FAIL)
        findings.append(f"required part missing: {name}")
    except ET.ParseError as exc:
        statuses.append(FAIL)
        findings.append(f"{name} is not well-formed XML: {exc}")
    return None


def _docx(z, findings, statuses):
    root = _xml(z, "word/document.xml", findings, statuses)
    if root is None:
        return
    text = " ".join(t.text or "" for t in root.iter(W + "t"))
    paras = sum(1 for _ in root.iter(W + "p"))
    tables = sum(1 for _ in root.iter(W + "tbl"))
    if not text.strip():
        statuses.append(FAIL)
        findings.append("document has no text")
    else:
        findings.append(f"{len(text.split())} words, {paras} paragraphs, {tables} tables")
    m = PLACEHOLDER.search(text)
    if m:
        statuses.append(UNKNOWN)
        findings.append(f"placeholder text found: '{m.group(0)}'")


def _xlsx(z, findings, statuses):
    wb = _xml(z, "xl/workbook.xml", findings, statuses)
    if wb is None:
        return
    sheets = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
    if not sheets:
        statuses.append(FAIL)
        findings.append("workbook has no worksheets")
        return
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        sst = _xml(z, "xl/sharedStrings.xml", findings, statuses)
        if sst is not None:
            shared = ["".join(t.text or "" for t in si.iter(S + "t")) for si in sst.iter(S + "si")]
    cells = formulas = uncached = 0
    errors, placeholder = [], None
    for name in sheets:
        root = _xml(z, name, findings, statuses)
        if root is None:
            continue
        for c in root.iter(S + "c"):
            cells += 1
            f, v, t = c.find(S + "f"), c.find(S + "v"), c.get("t")
            if f is not None:
                formulas += 1
                if v is None or v.text is None:
                    uncached += 1
            val = v.text if v is not None else None
            if t == "s" and val is not None and val.isdigit() and int(val) < len(shared):
                val = shared[int(val)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(S + "t"))
            if t == "e" or (isinstance(val, str) and val.strip() in XL_ERRORS):
                errors.append(f"{name.rsplit('/', 1)[-1]}!{c.get('r')}={val}")
            if placeholder is None and isinstance(val, str):
                m = PLACEHOLDER.search(val)
                placeholder = m.group(0) if m else None
    findings.append(f"{len(sheets)} sheets, {cells} cells, {formulas} formulas")
    if cells == 0:
        statuses.append(FAIL)
        findings.append("workbook has no cells")
    if errors:
        statuses.append(FAIL)
        findings.append(f"{len(errors)} error cells: {', '.join(errors[:8])}")
    if uncached:
        statuses.append(UNKNOWN)
        findings.append(f"{uncached} of {formulas} formulas have no cached value: readers that use cached values "
                        "see them as empty (recalculate and save, e.g. with LibreOffice headless, or also write values)")
    if placeholder:
        statuses.append(UNKNOWN)
        findings.append(f"placeholder text found: '{placeholder}'")


# STEP comments are /* ... */; quoted strings can contain semicolons, hashes and escaped apostrophes.
STEP_LEX = re.compile(r"/\*.*?\*/|'(?:[^']|'')*'|\"[0-9A-Fa-f]+\"", re.S)
ENTITY = re.compile(r"\s*#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*)\)\s*", re.I | re.S)
REF = re.compile(r"#(\d+)")


def _step_args(body: str) -> int | None:
    """Count top-level attributes, rejecting unbalanced or empty arguments."""
    depth, count, start = 0, 1, 0
    if not body.strip():
        return 0
    for i, ch in enumerate(body):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return None
        elif ch == "," and depth == 0:
            if not body[start:i].strip():
                return None
            count += 1
            start = i + 1
    return count if depth == 0 and body[start:].strip() else None


def _ifc(data: bytes, findings, statuses):
    text = data.decode("latin-1").strip()

    def fail(message):
        statuses.append(FAIL)
        findings.append(message)

    # Keep strings intact for FILE_SCHEMA, but remove legal comments without interpreting their contents.
    text = STEP_LEX.sub(lambda m: " " if m.group().startswith("/*") else m.group(), text)
    masked = STEP_LEX.sub("''", text)
    envelope = re.fullmatch(
        r"ISO-10303-21;\s*HEADER\s*;(.*?)ENDSEC\s*;\s*DATA\s*;(.*?)ENDSEC\s*;\s*END-ISO-10303-21;",
        masked, re.I | re.S)
    if not envelope:
        fail("invalid STEP envelope (expected HEADER, DATA, ENDSEC and END-ISO-10303-21)")
        return
    schema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", text, re.I)
    if not schema or not re.fullmatch(r"IFC[0-9A-Z_]+", schema.group(1), re.I):
        fail("missing or invalid IFC FILE_SCHEMA")
    data_part = envelope.group(2)
    records = data_part.split(";")
    if records[-1].strip():
        fail("unterminated STEP entity record")
    ids, types = [], {}
    for record in records[:-1]:
        if not record.strip():
            continue
        m = ENTITY.fullmatch(record)
        if not m:
            fail("invalid STEP entity record: " + record.strip()[:70])
            continue
        number, kind, body = int(m.group(1)), m.group(2).upper(), m.group(3)
        argc = _step_args(body)
        if argc is None:
            fail(f"#{number}: unbalanced or empty STEP attributes")
        elif kind == "IFCPROJECT" and argc != 9:
            fail(f"#{number}: IFCPROJECT requires 9 attributes, found {argc}")
        ids.append(number)
        types[kind] = types.get(kind, 0) + 1
    dup = len(ids) - len(set(ids))
    defined = set(ids)
    dangling = sorted({int(r) for r in REF.findall(data_part)} - defined)
    findings.append(f"schema {schema.group(1) if schema else '?'}, {len(ids)} entities, "
                    f"{types.get('IFCPROJECT', 0)} IFCPROJECT")
    if not ids:
        fail("no entities in DATA section")
    if dup:
        fail(f"{dup} duplicate entity ids")
    if dangling:
        fail(f"{len(dangling)} references to undefined entities, e.g. #{dangling[0]}")
    if types.get("IFCPROJECT", 0) != 1:
        fail("an IFC file needs exactly one IFCPROJECT")


def binary_integrity(path: str, size, data) -> dict:
    """GATE 6 for one deliverable of a BINARY_EXT type; data are its bytes (None: not inspected)."""
    if size is None:
        return {"path": path, "status": FAIL, "findings": ["file is missing"]}
    if size == 0:
        return {"path": path, "status": FAIL, "findings": ["file is empty"]}
    if data is None:
        return {"path": path, "status": PASS, "findings": [f"exists, {size} bytes (content not inspected)"]}
    ext = path.rsplit(".", 1)[-1].lower()
    findings, statuses = [], [PASS]
    if ext in ("docx", "xlsx", "xlsm", "zip"):
        z = _open_zip(data, findings, statuses)
        if z is not None:
            names = z.namelist()
            if ext == "zip":
                findings.append(f"{len(names)} members")
                if not names:
                    statuses.append(FAIL)
                    findings.append("archive is empty")
            else:
                if "[Content_Types].xml" not in names:
                    statuses.append(FAIL)
                    findings.append("not an Office Open XML package ([Content_Types].xml missing)")
                elif ext == "docx":
                    _docx(z, findings, statuses)
                else:
                    _xlsx(z, findings, statuses)
    elif ext == "ifc":
        _ifc(data, findings, statuses)
    elif ext == "pdf":
        if not data.startswith(b"%PDF-"):
            statuses.append(FAIL)
            findings.append("missing %PDF- header")
        elif b"%%EOF" not in data[-2048:]:
            statuses.append(FAIL)
            findings.append("missing %%EOF marker (truncated file?)")
        else:
            findings.append(f"PDF {data[5:8].decode('latin-1')}, {data.count(b'/Type /Page') + data.count(b'/Type/Page')} page objects (approx.)")
    return {"path": path, "status": _combine(statuses), "findings": findings}
