"""Deterministic reading of what a task asks to be delivered: file paths with their formats, and answer keys.

It only reads the task text (no model, no answers): the result is a checklist the cycle verifies before it
lets the run finish.
"""
from __future__ import annotations

import re

KINDS = {"xlsx": "spreadsheet", "xlsm": "spreadsheet", "docx": "document", "dxf": "drawing", "ifc": "model",
         "py": "python", "zip": "package", "csv": "table", "json": "data", "md": "text", "txt": "text",
         "pdf": "document", "png": "image", "svg": "drawing"}
PATH = re.compile(r"(?<![\w/.-])((?:/|\./)?(?:[\w.-]+/)*[\w-][\w.-]*\.(%s))(?![\w-])" % "|".join(KINDS), re.I)
KEYS = re.compile(r"(?:keys?|fields?)\s*[:(]?\s*((?:`?[A-Za-z_][\w]*`?(?:\s*\([^)]{0,30}\))?\s*(?:,|and|y)?\s*){1,30})")


def deliverables(task: str) -> dict:
    """{path: kind} for every file path with a deliverable extension the task names (order kept)."""
    out = {}
    for m in PATH.finditer(task or ""):
        path = m.group(1).rstrip(".")
        if path.startswith("./"):
            path = path[2:]
        if re.match(r"^\d+(\.\d+)?\.\w+$", path) or "://" in task[max(0, m.start() - 8):m.start()]:
            continue  # "3.5.md"-like numbers and URLs are not files
        out.setdefault(path, KINDS[m.group(2).lower()])
    # a bare name that is the last part of a fuller path already listed ("a zip containing beam.xlsx") is
    # that same file, not another deliverable
    return {p: k for p, k in out.items() if "/" in p or not any(q.endswith("/" + p) for q in out if q != p)}


def answer_keys(task: str) -> list:
    """Snake-case identifiers the task asks to report (in `backticks`), e.g. `M_max_kNm`."""
    keys = []
    for k in re.findall(r"`([A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)`", task or ""):
        if k not in keys and "." not in k:
            keys.append(k)
    return keys


def checklist(task: str) -> str:
    files = deliverables(task)
    keys = answer_keys(task)
    lines = []
    if files:
        lines.append("Deliverables the task names (each must exist, open cleanly and hold what the task asks):")
        lines += [f"- {p} ({k})" for p, k in files.items()]
    if keys:
        lines.append("Results the task asks for by name: " + ", ".join(keys))
    return "\n".join(lines)
