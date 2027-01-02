"""Delivery gate: a required file is delivered only when it was found on disk, opened and hashed.

`required_files` reads the task text (no model) for the files it asks for. `inspect` looks each one up in the task
container: existence, place, size, format, and for ZIP packages the CRC of every member, the members the task names
and the format of each member. `repair_request` turns the failures into work for the model, and `statement` writes
the final message from the evidence: with a required file missing, the model's own summary is withheld, because it
describes work that is not there.

A file that passes was opened without detectable defects. That is not a judgement of its engineering content, and
the wording never says otherwise.
"""
from __future__ import annotations

import dataclasses
import hashlib
import io
import posixpath
import re
import shlex
import zipfile

import taskbridge
from ptah.aegis import deliverable_integrity
from ptah import ifc
from ptah.deliverables import BINARY_EXT, IFC_MAX_BYTES, binary_integrity

OK, MISSING, MISPLACED, EMPTY, INVALID, UNCHECKED = "OK", "MISSING", "MISPLACED", "EMPTY", "INVALID", "UNCHECKED"
BAD = (MISSING, MISPLACED, EMPTY, INVALID)
TEXT_EXT = ("json", "csv", "tsv", "md", "txt")
EXTS = BINARY_EXT + TEXT_EXT + ("dxf", "py", "png", "svg", "xml", "html", "ply", "step", "stl", "inp", "dwg", "pptx")
MAX_BYTES = 25_000_000
MAX_FILES = 40
PATH = re.compile(r"(?<![\w/.\-*])((?:/|\./)?(?:[\w.\-]+/)*[\w\-][\w.\-]*\.(%s))(?![\w\-/])" % "|".join(EXTS), re.I)
WRITE = re.compile(r"\b(?:writ(?:e|es|ing|ten)|wrote|deliver\w*|creat\w+|produc\w+|generat\w+|sav(?:e|es|ed|ing)|submit\w*|export\w*|"
                   r"output|hand over|provide|containing|contains?|package|escrib\w+|entreg\w+|gener\w+|cre(?:a|ar|e)|"
                   r"guard\w+|contiene|contenga)\b", re.I)
READ = re.compile(r"\b(?:read|see|given|using|use|from|input|template|based on|refer\w*|open|lee|leer|usa\w*|según)\b[^.\n]{0,40}$",
                  re.I)
OUT_DIR = re.compile(r"(?:^|/)(?:out|outputs?|deliver\w*|results?|submissions?|entrega\w*|salida)/", re.I)
STUB = re.compile(r"\b(?:placeholder|dummy|lorem ipsum|to be (?:completed|filled|added|written)|coming soon|stub|sample content|"
                  r"TBD|TODO)\b", re.I)
STUB_CHARS = 200  # a text this short that announces itself as filler is not a deliverable
CERTIFY = re.compile(r"\b(?:certif\w+|guarantee\w*|garantiz\w+)\b", re.I)


@dataclasses.dataclass
class Item:
    name: str  # as the task writes it
    firm: bool  # the task clearly orders this file (otherwise it is only named)
    status: str = UNCHECKED
    path: str = ""
    size: int | None = None
    sha256: str = ""
    findings: list = dataclasses.field(default_factory=list)
    inside: str = ""  # the package it was found in
    folder: bool = False  # a file of an answer folder: the task names the folder, not the file

    @property
    def ext(self) -> str:
        return self.name.rsplit(".", 1)[-1].lower()


FOLDER = re.compile(r"(?:\bunder|\binto|\bin|\bto)\s+(?:the\s+)?(?:folder\s+|directory\s+)?[`'\"]((?:/|\./)?[\w.\-]+(?:/[\w.\-]+)*)/[`'\"]", re.I)
KINDS = ((re.compile(r"\b(?:as|give|deliver|write|prepare|produce|need)\b[^.\n]{0,60}\bWord\b"), "docx"),
         (re.compile(r"\b(?:as|give|deliver|write|prepare|produce|need)\b[^.\n]{0,60}\bExcel\b"), "xlsx"))


def answer_folder(task: str) -> str:
    """The folder in which the task wants its answer files ('' when it names none)."""
    for m in FOLDER.finditer(task or ""):
        if re.search(r"\b(?:save|write|put|place|store|deliver)\b", task[max(0, m.start() - 160):m.start()], re.I):
            return m.group(1)[2:] if m.group(1).startswith("./") else m.group(1)
    return ""


def answer_kind(task: str) -> str:
    return next((ext for pattern, ext in KINDS if pattern.search(task or "")), "")


async def inspect_folder(session, folder: str, task: str, found) -> list:
    """The files made in the answer folder, each opened; one missing item while the expected kind is not there."""
    root = (folder if folder.startswith("/") else posixpath.join(session.workdir, folder)).rstrip("/") + "/"
    items = []
    for path in sorted(p for p in found if p.startswith(root))[:MAX_FILES]:
        item = Item(path, True, folder=True)
        await _open(session, item, path, found[path] or 0)
        items.append(item)
    kind = answer_kind(task)
    if not any(i.status in (OK, UNCHECKED) and kind in ("", i.ext) for i in items):
        items.append(Item(f"{folder}/ (the answer{', as a .' + kind + ' file' if kind else ''})", True, MISSING, folder=True))
    return items


def is_stub(text: str) -> bool:
    """Empty text, or a short text that says it is filler."""
    text = (text or "").strip()
    return not text or (len(text) < STUB_CHARS and bool(STUB.search(text)))


def _clean(path: str) -> str:
    path = path.rstrip(".")
    return path[2:] if path.startswith("./") else path


def named_files(text: str) -> dict:
    """{path: [positions]} of the file names in a text."""
    out: dict = {}
    for m in PATH.finditer(text or ""):
        path = _clean(m.group(1))
        if re.match(r"^\d+(\.\d+)?\.\w+$", path) or "://" in text[max(0, m.start() - 60):m.start()].rsplit(" ", 1)[-1]:
            continue
        out.setdefault(path, []).append(m.start())
    return out


def required_files(task: str, existing=()) -> list:
    """The files the task asks for: every file it names that was not there at the start.

    `existing`: paths of the initial inventory (inputs, templates). A longer path and its own tail
    (`/a/b/out/x.zip`, `out/x.zip`, `x.zip`) are one file."""
    have = {posixpath.normpath(p).lstrip("./") for p in existing}

    def was_there(name):
        n = name.lstrip("/")
        return any(h == n or h.endswith("/" + n) or n.endswith("/" + h) for h in have)

    names = {p: at for p, at in named_files(task).items() if not was_there(p)}
    items = []
    for name, places in names.items():
        if any(o != name and o.endswith("/" + name.lstrip("/")) for o in names):
            continue
        spots = [s for o, at in names.items() if o == name or name.endswith("/" + o) for s in at] or places
        firm = False
        for s in spots:
            before = task[max(0, s - 160):s]
            line = before.rsplit("\n\n", 1)[-1]
            if (WRITE.search(line) and not READ.search(before[-50:])) or (OUT_DIR.search(name) and WRITE.search(task)):
                firm = True
        items.append(Item(name, firm))
    # names listed under an ordered package ("`x.zip` containing these files: 1. `a.xlsx` ...") are as firm as it
    if any(i.firm and i.ext == "zip" for i in items):
        listed = re.compile(r"(?:^|\n)\s*(?:[-*]|\d+[.)])?\s*\**\s*(?:\d+[.)]\s*)?`?$")
        for i in items:
            if not i.firm and any(listed.search(task[max(0, s - 40):s]) for s in names[i.name]):
                i.firm = True
    return items[:MAX_FILES]


HAND_IN = re.compile(r"(?:^|/)(?:out|outputs?|deliver\w*|submissions?|entrega\w*|salida)/", re.I)


def starting_files(task: str, existing=()) -> list:
    """Files the task wants handed in that are there from the start (an empty template to fill in)."""
    if not WRITE.search(task or ""):
        return []
    have = [posixpath.normpath(p).lstrip("./") for p in existing]
    names = [n for n in named_files(task) if HAND_IN.search(n) and any(h == n or h.endswith("/" + n.lstrip("/")) for h in have)]
    return [Item(n, True) for n in names if not any(o != n and o.endswith("/" + n.lstrip("/")) for o in names)]


def unchanged(items, at_start: dict) -> list:
    """A template that is still as the task gave it is not a deliverable."""
    for i in items:
        if i.sha256 and at_start.get(i.name) == i.sha256:
            i.status, i.findings = MISSING, ["it is still the starting file of the task: nothing was handed in"]
    return items


# ------------------------------------------------------------------ format checks
def _dxf(data: bytes) -> list:
    if data.startswith(b"AutoCAD Binary DXF"):
        return []
    text = data.decode("latin-1")
    pairs = [x.strip() for x in text.splitlines()]
    out = []
    if "SECTION" not in pairs[:40]:
        out.append("not a DXF file (no SECTION at the start)")
    elif "EOF" not in pairs[-4:]:
        out.append("the DXF file has no EOF marker (truncated?)")
    elif "ENTITIES" not in pairs:
        out.append("the DXF file has no ENTITIES section")
    return out


def _signature(ext: str, data: bytes) -> list:
    if ext == "png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ["not a PNG file"]
    if ext == "py":
        try:
            compile(data.decode("utf-8"), "<deliverable>", "exec")
        except (SyntaxError, UnicodeDecodeError, ValueError) as exc:
            return [f"the script does not compile: {type(exc).__name__}"]
    if ext == "pptx" and not data.startswith(b"PK"):
        return ["not an Office file"]
    return []


def check_bytes(name: str, data: bytes) -> tuple[str, list]:
    """(status, findings) of one file's contents. Findings of an OK file are informative."""
    ext = name.rsplit(".", 1)[-1].lower()
    if not data:
        return EMPTY, ["the file is empty"]
    try:
        return _check(name, ext, data)
    except Exception as exc:  # pylint: disable=broad-exception-caught  # an unreadable file is a finding, not a crash
        return INVALID, [f"cannot be opened as .{ext}: {type(exc).__name__}"]


def _check(name: str, ext: str, data: bytes) -> tuple[str, list]:
    if ext in BINARY_EXT:
        verdict = binary_integrity(name, len(data), data)
        if verdict["status"] == "FAIL":
            return INVALID, verdict["findings"]
        doubts = [f for f in verdict["findings"] if re.search(r"placeholder|no cached value|not inspected", f)]
        return (UNCHECKED if any("not inspected" in f for f in doubts) else OK), doubts
    if ext in TEXT_EXT:
        if is_stub(data.decode("utf-8", "replace")):
            return INVALID, ["the file only holds filler text"]
        verdict = deliverable_integrity(name, len(data), data.decode("utf-8", "replace"))
        if verdict["status"] == "FAIL":
            return INVALID, verdict["findings"]
        return OK, [f for f in verdict["findings"] if "placeholder" in f]
    bad = _dxf(data) if ext == "dxf" else _signature(ext, data)
    return (INVALID, bad) if bad else (OK, [])


def substance(name: str, data: bytes) -> int:
    """How much a file that fails its check still holds: 0 when nothing can read it (only known for IFC)."""
    if not name.lower().endswith(".ifc") or len(data) > IFC_MAX_BYTES:
        return 0
    try:
        return ifc.solids(data)
    except Exception:  # pylint: disable=broad-exception-caught  # an unreadable file holds nothing
        return 0


def _members(data: bytes) -> dict:
    """{member path: bytes} of a package that already passed the archive checks."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist()[:200]:
            if not info.is_dir():
                out[info.filename] = z.read(info) if info.file_size <= MAX_BYTES else None
    return out


def good_members(data: bytes) -> dict:
    """{member: bytes} of the members of a package that open; {} when the archive itself is unusable."""
    try:
        if binary_integrity("x.zip", len(data), data)["status"] == "FAIL":
            return {}
        return {m: c for m, c in _members(data).items() if c and check_bytes(m, c)[0] == OK}
    except Exception:  # pylint: disable=broad-exception-caught  # an unreadable archive has no good members
        return {}


# ------------------------------------------------------------------ inspection of the container
async def _sizes(session, paths) -> dict | None:
    """{path: size or None (absent)}; None when the container could not be asked."""
    if not paths:
        return {}
    command = "for f in " + " ".join(shlex.quote(p) for p in paths) + \
              "; do if [ -f \"$f\" ]; then printf '%s\\t%s\\n' \"$(stat -c %s -- \"$f\")\" \"$f\"; " \
              "else printf 'MISSING\\t%s\\n' \"$f\"; fi; done"
    try:
        result = await session.exec(command, 60)
    except taskbridge.Cancelled:
        raise
    except taskbridge.TaskError:
        return None
    out = {}
    for line in str(result.get("output", "")).splitlines():
        size, _, path = line.partition("\t")
        if path:
            out[path] = int(size) if size.isdigit() else None
    return out


async def _open(session, item: Item, path: str, size) -> bytes | None:
    item.path, item.size = path, size
    if size == 0:
        item.status, item.findings = EMPTY, ["the file is empty"]
        return None
    if size > MAX_BYTES:
        item.status, item.findings = UNCHECKED, [f"exists ({size} bytes); too large to be opened here"]
        return None
    try:
        data = await session.read_file(path)
    except taskbridge.Cancelled:
        raise
    except taskbridge.TaskError:
        item.status, item.findings = UNCHECKED, ["exists, but could not be read back"]
        return None
    item.size, item.sha256 = len(data), hashlib.sha256(data).hexdigest()
    item.status, item.findings = check_bytes(path, data)
    return data


async def inspect(session, items: list, written=(), task: str = "") -> list:
    """Looks up every item in the container and returns fresh items with their status."""
    items = [Item(i.name, i.firm) for i in items]
    if not items:
        return items
    written = [p for p in written if p.startswith("/")]
    wanted = {i.name: i.name if i.name.startswith("/") else posixpath.join(session.workdir, i.name) for i in items}
    sizes = await _sizes(session, list(dict.fromkeys(list(wanted.values()) + written)))
    if sizes is None:
        for i in items:
            i.findings = ["the task container did not answer the file check"]
        return items
    packages: dict = {}  # path -> {member: bytes}
    for i in items:
        path = wanted[i.name]
        elsewhere = [p for p in written if sizes.get(p) is not None and posixpath.basename(p) == posixpath.basename(i.name)]
        if sizes.get(path) is None:
            tail = [p for p in elsewhere if not i.name.startswith("/") and p.endswith("/" + i.name)]
            if tail:  # a relative name: the task's own folder may lie below the work directory
                path = tail[0]
            else:
                i.status = MISSING
                if elsewhere:
                    i.status, i.path = MISPLACED, elsewhere[0]
                    i.findings = [f"found at {elsewhere[0]}, but the task asks for {i.name}"]
                continue
        data = await _open(session, i, path, sizes[path])
        if data is not None and i.ext == "zip" and i.status == OK:
            packages[path] = _members(data)
    for i in items:  # a bare name may be a member of a package the task orders
        if i.status not in (MISSING, MISPLACED) or "/" in i.name:
            continue
        for path, members in packages.items():
            hit = next((m for m in members if posixpath.basename(m) == i.name), None)
            if hit is not None:
                i.inside, i.path, i.findings = path, hit, []
                content = members[hit]
                i.size = None if content is None else len(content)
                if content is None:
                    i.status = UNCHECKED
                else:
                    i.sha256 = hashlib.sha256(content).hexdigest()
                    i.status, i.findings = check_bytes(hit, content)
                break
        else:
            if i.status == MISSING:
                i.findings = ["not in the package " + ", ".join(packages) + " and not on disk"] if packages else []
    # A package whose members are listed: each listed file must be inside it, and every member must open.
    listed = [i for i in items if "/" not in i.name and i.firm]
    for i in items:
        members = packages.get(i.path) if i.ext == "zip" and not i.inside else None
        if members is None:
            continue
        for m, content in members.items():
            status, why = check_bytes(m, content) if content else (EMPTY, ["empty"])
            if status in (EMPTY, INVALID) and m.rsplit(".", 1)[-1].lower() in EXTS:
                i.status = INVALID
                i.findings.append(f"member {m}: {'; '.join(why)[:160]}")
        names = {posixpath.basename(m) for m in members}
        if lists_members(task, i.name):
            absent = [x.name for x in listed if x.name != i.name and x.name not in names]
            if absent:
                i.status = INVALID
                i.findings.append("listed in the task but not in the package: " + ", ".join(absent))
            extra = sorted(names - {x.name for x in listed})
            if extra and absent == [] and re.search(r"\bexactly\b", task, re.I):
                i.findings.append("members the task does not list: " + ", ".join(extra[:5]))
    return items


def lists_members(task: str, package: str) -> bool:
    base = re.escape(posixpath.basename(package))
    return bool(re.search(base + r"`?\**\s*(?:,\s*)?(?:\w+\s+){0,3}(?:containing|contains|with|contiene|con)\b", task or "", re.I))


# ------------------------------------------------------------------ what follows from the evidence
def failures(items) -> list:
    return [i for i in items if i.firm and i.status in BAD]


def absent(items) -> list:
    return [i for i in items if i.firm and i.status in (MISSING, MISPLACED, EMPTY)]


def _describe(i: Item) -> str:
    why = "; ".join(i.findings) or {MISSING: "it does not exist", EMPTY: "the file is empty"}.get(i.status, "")
    return f"{i.name}: {i.status}" + (f" ({why[:900]})" if why else "")


REPAIR = """HORUS looked for the deliverables on disk and these are not there or do not open:
{failures}

No tool call in this session created them, whatever an earlier reply says. Create them now with your tools (write a \
script and run it), at exactly these paths, with real content computed from the task's files. Then list each file \
with `ls -l` and open it again before you reply."""


def repair_request(items) -> str:
    return REPAIR.format(failures="\n".join("- " + _describe(i) for i in failures(items)))


def false_claims(text: str, items, known=()) -> list:
    """File names the text mentions that were neither found by the check nor known to exist."""
    found = {posixpath.basename(i.path or i.name) for i in items if i.status in (OK, UNCHECKED)}
    found |= {posixpath.basename(i.name) for i in items if i.status in (OK, UNCHECKED)}
    found |= {posixpath.basename(p) for p in known}
    return [p for p in named_files(text) if posixpath.basename(p) not in found]


def _evidence(i: Item) -> str:
    where = f"{i.path} in {posixpath.basename(i.inside)}" if i.inside else i.path
    text = f"- {where}: {i.size} bytes"
    if i.sha256:
        text += f", sha256 {i.sha256[:12]}"
    text += ", opened without errors" if i.status == OK else f", {i.status.lower()}"
    return text + (f" ({'; '.join(i.findings)[:200]})" if i.findings else "")


def statement(summary: str, items, known=()) -> str:
    """The final message the evidence supports."""
    summary = (summary or "").strip()
    firm = [i for i in items if i.firm]
    if not firm:
        gone = false_claims(summary, items, known) if summary else []
        gone = [g for g in gone if WRITE.search(summary)]
        if gone:
            summary += "\n\nFile check: these files named above were not found: " + ", ".join(gone[:10])
        return summary
    good = [i for i in items if i.status in (OK, UNCHECKED) and i.path]
    shown = "\n".join(_evidence(i) for i in good)
    bad = failures(items)
    if bad:  # missing or unusable: the model's text describes files that are not there as it says (both pilots)
        text = ("INCOMPLETE. Required deliverables that were not delivered:\n" if absent(items) else
                "INCOMPLETE. Deliverables that do not pass the file check:\n") + "\n".join("- " + _describe(i) for i in bad)
        if shown:
            text += "\n\nFiles that do exist:\n" + shown
        if summary and all(i.folder for i in firm):  # the reply itself is part of such an answer
            return f"{summary}\n\n{text}"
        return text + ("\n\nThe engineer's own summary is withheld because it describes files that do not exist or do not open."
                       if summary else "")
    if any(i.status == UNCHECKED and not i.path for i in firm):
        summary += "\n\nThe files could not be checked on disk; nothing here is confirmed."
    if shown:
        summary += "\n\nFile check (existence, size and format only; not a review of the engineering):\n" + shown
    if CERTIFY.search(summary):
        summary += "\nNo certification was issued in this session."
    return summary
