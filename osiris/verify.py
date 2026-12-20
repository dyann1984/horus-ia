"""Deterministic verification of deliverables before a run may finish (no model).

Each required or written file is read back from the task container and opened with the ANUBIS readers:
spreadsheets (formulas recomputed against cached values, cells reachable without recalculation, risky
formulas), Word (opens, has text, no placeholder text), DXF (parses, has entities), IFC (schema-level checks),
ZIP (CRC, member names, manifest hashes) and Python (compiles, runs in the task container and exits 0).
The findings are concrete enough to be sent back to the worker as a repair list.
"""
from __future__ import annotations

import json
import re
import shlex

import taskbridge
from anubis import drawings, ifc, ooxml, package

MAX_BYTES = 25_000_000
PLACEHOLDER = re.compile(r"\bTBD\b|\bTODO\b|\[insert[^\]]*\]|\bXXX\b|lorem ipsum", re.I)


def _xlsx(data):
    book = ooxml.read_xlsx(data, max_rows=0)
    audit = book.get("formula_audit") or {}
    out = []
    if audit.get("uncached"):
        out.append(f"{len(audit['uncached'])} formula cell(s) have no stored value, so a reader that does not "
                   f"recalculate sees them empty (e.g. {', '.join(audit['uncached'][:4])}): write the workbook with "
                   "write_xlsx, which stores computed values")
    if audit.get("mismatch"):
        out.append("stored values disagree with their formulas: " + "; ".join(
            f"{m.get('cell')} stored {m.get('cached')} vs {m.get('computed')}" for m in audit["mismatch"][:4]))
    if audit.get("errors"):
        out.append("formula errors: " + "; ".join(f"{e.get('cell')} {e.get('error')}" for e in audit["errors"][:4]))
    if audit.get("risky"):
        out.append("formulas that reach outside the workbook: " + ", ".join(r["cell"] for r in audit["risky"][:4]))
    if not any(s.get("cells") for s in book.get("sheets", [])) and not any(s.get("rows") for s in book["sheets"]):
        out.append("the workbook has no cells")
    return out


def _docx(data):
    doc = ooxml.read_docx(data)
    out = []
    if not doc.get("text", "").strip():
        out.append("the document has no text")
    ph = sorted(set(m.group(0) for m in PLACEHOLDER.finditer(doc.get("text", ""))))
    if ph:
        out.append("placeholder text left in the document: " + ", ".join(ph[:5]))
    if doc.get("macros"):
        out.append("the document carries macros")
    return out


def _dxf(data):
    d = drawings.read_dxf(data)
    return [] if sum((d.get("entities") or {}).values()) else ["the drawing has no entities"]


def _ifc(data):
    rep = ifc.validate_ifc(data)
    return [] if rep.get("status") == "PASS" else ["IFC check " + rep.get("status", "?") + ": "
                                                   + "; ".join(rep.get("findings", [])[:5])]


def _zip(data):
    rep = package.check_zip(data)
    return [] if rep.get("status") == "PASS" else ["ZIP check " + rep.get("status", "?") + ": "
                                                   + "; ".join(str(f) for f in rep.get("findings", [])[:5])]


def _py(data):
    try:
        compile(data.decode("utf-8"), "<deliverable>", "exec")
    except (SyntaxError, UnicodeDecodeError, ValueError) as exc:
        return [f"the script does not compile: {type(exc).__name__}: {str(exc)[:160]}"]
    return []


READERS = {"xlsx": _xlsx, "xlsm": _xlsx, "docx": _docx, "dxf": _dxf, "ifc": _ifc, "zip": _zip, "py": _py}


async def verify(session, required: dict, written=(), run_python: bool = True, ignore=()) -> dict:
    """{path: [findings]} for every required and written deliverable; an empty list means it passed."""
    paths = list(required) + [p for p in written if p not in required]
    results = {}
    for path in paths[:40]:
        if path in ignore:
            continue
        ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
        try:
            data = await session.read_file(path)
        except taskbridge.Cancelled:
            raise
        except taskbridge.TaskError:
            results[path] = ["missing: the task asks for this file and it does not exist"] if path in required \
                else ["missing: it was written earlier and is gone"]
            continue
        if not data:
            results[path] = ["the file is empty"]
            continue
        if len(data) > MAX_BYTES:
            results[path] = []
            continue
        reader = READERS.get(ext)
        try:
            findings = reader(data) if reader else []
        except Exception as exc:  # pylint: disable=broad-exception-caught  # an unreadable file is a finding
            findings = [f"cannot be opened as .{ext}: {type(exc).__name__}: {str(exc)[:160]}"]
        if ext == "json" and not findings:
            try:
                json.loads(data.decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                findings = [f"not valid JSON: {str(exc)[:120]}"]
        if ext == "py" and not findings and run_python:
            try:
                res = await session.exec(f"python3 {shlex.quote(path)}", 120)
                if res.get("timed_out"):
                    findings.append("the script did not finish within 120 s")
                elif res.get("exit_code") not in (0, None):
                    findings.append(f"the script exits with code {res.get('exit_code')}: "
                                    + str(res.get("output", ""))[-300:])
            except taskbridge.Cancelled:
                raise
            except taskbridge.TaskError as exc:
                findings.append(f"the script could not be run: {str(exc)[:120]}")
        results[path] = findings
    return results


def report(results: dict) -> str:
    bad = {p: f for p, f in results.items() if f}
    if not bad:
        return ""
    return "\n".join(f"{n}. {p}: " + " | ".join(f) for n, (p, f) in enumerate(bad.items(), 1))
