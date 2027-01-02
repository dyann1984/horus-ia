"""Deliverable guard (mission 022): what the second PLE pilot lost, it lost by overwriting good files with filler text.

One `Guard` lives inside one task session. It holds no knowledge of any task: every rule follows from file formats and
from the files the task itself names.

- `refuse_write`: text is never written over a binary format, and empty or stub text is never written to a required
  file. The model gets the reason and a working recipe instead.
- `observe`: after a command, required files that changed are opened. A valid one is remembered (in memory, for this
  task); one that replaced a valid version by a broken one is put back; a broken one is reported at once.
- an IFC file that can be read but is not complete is kept the same way until a valid one exists: runs 7 and 8 lost such
  files to later ones that nothing could read.
- `settle`: before any statement about deliverables, valid files that disappeared are put back, and a package the task
  orders is rebuilt from the checked members when it is missing, incomplete or older than them.
- `saw` / `unread`: which of the project's documents were opened. Writing a deliverable before opening any is refused
  a bounded number of times, so it can never block a task.
"""
from __future__ import annotations

import fnmatch
import hashlib
import io
import posixpath
import re
import shlex
import zipfile

import taskbridge
from sphinx import delivery

KEEP_BYTES = 100 << 20  # all remembered files together (the serve container has 4 GB)
FILE_BYTES = 9_500_000  # one read through the protocol is limited to 10 MB
MAX_REFUSALS = 2
WHY_CHARS = 900  # what is wrong with a file, as the model sees it
PACKED = ("xlsx", "xlsm", "docx", "pptx", "zip", "png", "jpg", "jpeg", "dwg")  # never plain text
HEADED = {"dxf": "SECTION", "ifc": "ISO-10303-21"}  # text formats with a mandatory start
SOURCE_EXT = ("pdf", "docx", "xlsx", "xlsm", "csv", "tsv", "txt", "md", "dxf", "dwg", "ifc", "eml", "msg", "json", "xml",
              "html", "htm", "png", "jpg", "jpeg", "tif", "tiff", "inp", "out", "dat", "fds")
NOT_SOURCE = re.compile(r"(?:^|/)(?:templates?|outputs?|out|deliverables?|submissions?|results?|node_modules|\.git)/|"
                        r"(?:^|/)(?:task|instructions?|readme)[^/]*\.(?:md|txt)$", re.I)
LISTING = re.compile(r"^\s*(?:cd\s+\S+\s*(?:&&|;)\s*)?(?:ls|find|stat|tree|du|file|mkdir|cp|mv|zip)\b(?!.*(?:-exec|xargs|\bcat\b|\bpython|"
                     r"pdftotext|\bsed\b|\bgrep\b|\bhead\b.*\.\w{2,4}\b))", re.S)
SWEEP = re.compile(r"os\.walk|rglob|glob\(|-exec|xargs|grep\s+-\w*r|for\s+\w+\s+in\b")
RECIPE = {
    "xlsx": "openpyxl.Workbook() ... wb.save(path)", "xlsm": "openpyxl", "docx": "docx.Document() ... doc.save(path)",
    "pdf": "reportlab (canvas or platypus), or LibreOffice headless", "dxf": "ezdxf.new('R2010') ... doc.saveas(path)",
    "ifc": "import horus_ifc, or ifcopenshell when it is installed", "zip": "zipfile.ZipFile(path, 'w').write(file, name)",
    "png": "matplotlib savefig", "pptx": "pptx.Presentation()"}


def _ext(path: str) -> str:
    base = path.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Guard:
    def __init__(self, session, required=(), inventory=(), task: str = "", changed=None, folder: str = ""):
        """`changed`: async callable giving {path: size} of the files modified during the task."""
        self.session, self.task, self.changed = session, task, changed
        self.items = [i for i in required if i.firm]
        self.folder = folder  # absolute, with a final slash; every file in it is a deliverable
        self.names = {posixpath.basename(i.name) for i in self.items}
        self.sources = [self._norm(p) for p in inventory if _ext(p) in SOURCE_EXT and not NOT_SOURCE.search(p)]
        self.opened: set = set()
        self.best: dict = {}  # path -> last valid contents
        self.rough: dict = {}  # path -> (contents, findings) of the best version that can be read but is not complete
        self.state: dict = {}  # path -> sha256 last seen
        self.order: dict = {}  # path -> tick of its last change
        self.tick = 0
        self.refusals = {"unread": 0, "text": 0, "stub": 0}
        self.stats = {"restored": 0, "rebuilt": 0, "refused": 0}
        self.warned = False
        self.kept = ""  # folder of the container where `horus_ifc` leaves a copy of each model it saves
        self.news: list = []  # what was put back since the last `settle`, for the log

    @staticmethod
    def _norm(path: str) -> str:
        return path[2:] if path.startswith("./") else path

    def is_deliverable(self, path: str) -> bool:
        return posixpath.basename(path) in self.names or bool(self.folder) and path.startswith(self.folder)

    # ------------------------------------------------------------ project documents
    def saw(self, text: str, command: bool = False) -> None:
        """Marks the project documents that a command or path opens."""
        text = text or ""
        if not self.sources or (command and LISTING.search(text)):
            return
        words = re.findall(r"[^\s'\"`;|&<>()=,]+", text)
        globs = [w.lstrip("./") for w in words if "*" in w]
        folders = [w.strip("/").rsplit("/", 1)[-1] for w in words if "/" in w or "." not in w] if SWEEP.search(text) else []
        for src in self.sources:
            if src in self.opened:
                continue
            base = posixpath.basename(src)
            if base in text or any(fnmatch.fnmatch(src, "*" + g) for g in globs) or \
                    any(f and f in src.split("/")[:-1] for f in folders):
                self.opened.add(src)

    def unread(self) -> list:
        return [s for s in self.sources if s not in self.opened]

    def coverage(self) -> str:
        """One factual line for the reviewer, or ''."""
        if not self.sources:
            return ""
        left = self.unread()
        return (f"Project documents opened: {len(self.sources) - len(left)} of {len(self.sources)}."
                + (" Not opened: " + ", ".join(left[:12]) + (" ..." if len(left) > 12 else "") if left else ""))

    def reading_request(self) -> str:
        return ("No document of the project was opened in this session, so nothing written so far can rest on it. Open the "
                "documents that govern the task (read_file reads PDF, Word, Excel and DXF as text), correct the "
                "deliverables with their values, and reply with your updated summary. Documents:\n"
                + "\n".join("- " + s for s in self.unread()[:25]))

    # ------------------------------------------------------------ before a write
    def refuse_write(self, path: str, content: str, append: bool = False) -> str:
        """The reason a text write must not happen, or ''."""
        ext, reason = _ext(path), ""
        kept = " The valid file already there was kept." if path in self.best else ""
        if ext in PACKED:
            reason = f"a .{ext} file is binary and cannot be written as text"
        elif ext == "pdf" and not append and delivery.check_bytes(path, content.encode("utf-8", "replace"))[0] != delivery.OK:
            reason = "this text is not a PDF file"
        elif ext in HEADED and not append and HEADED[ext] not in content[:2000]:
            reason = f"this text is not a .{ext} file"
        if reason:
            self.refusals["text"] += 1
            self.stats["refused"] += 1
            return (f"error: {reason}. Nothing was written.{kept} Create it with Python ({RECIPE.get(ext, 'a suitable library')}), "
                    "with the real computed content, then open it again to check it.")
        if self.is_deliverable(path) and not append and delivery.is_stub(content):
            self.refusals["stub"] += 1
            self.stats["refused"] += 1
            return (f"error: {posixpath.basename(path)} is a required deliverable and this content is empty or filler. Nothing "
                    f"was written.{kept} Write the real content; if a value cannot be determined, say so and why.")
        if self.is_deliverable(path) and self.sources and not self.opened and self.refusals["unread"] < MAX_REFUSALS:
            self.refusals["unread"] += 1
            self.stats["refused"] += 1
            return ("error: no document of the project has been opened yet, so this deliverable cannot rest on it. Nothing was "
                    "written. Open the governing documents first, for example: " + ", ".join(self.sources[:8]))
        return ""

    # ------------------------------------------------------------ after a command
    async def _read(self, path: str):
        try:
            return await self.session.read_file(path)
        except taskbridge.Cancelled:
            raise
        except taskbridge.TaskError:
            return None

    async def _write(self, path: str, data: bytes) -> bool:
        try:
            await self.session.write_file(path, data)
        except taskbridge.Cancelled:
            raise
        except taskbridge.TaskError:
            return False
        self.state[path] = _sha(data)
        return True

    def _remember(self, path: str, data: bytes) -> None:
        if len(data) + sum(len(v) for p, v in self.best.items() if p != path) <= KEEP_BYTES:
            self.best[path] = data

    async def _unlisted(self, listed) -> tuple:
        """([removed], {changed: size}) among the remembered files that the list of recent files does not show: `mv` and
        `cp -p` keep the old date of a file, and a removed one is in no list."""
        paths = [p for p in {**self.rough, **self.best} if p not in listed]
        if not paths:
            return [], {}
        command = "for f in " + " ".join(shlex.quote(p) for p in paths) + \
                  "; do if [ -f \"$f\" ]; then sha256sum -- \"$f\"; stat -c %s -- \"$f\"; else printf 'GONE\\n-\\n'; fi; done"
        try:
            lines = str((await self.session.exec(command, 60)).get("output", "")).splitlines()
        except taskbridge.Cancelled:
            raise
        except taskbridge.TaskError:
            return [], {}
        lost, silent = [], {}
        if len(lines) < 2 * len(paths):
            return [], {}  # no usable answer: `settle` looks again
        for path, mark, size in zip(paths, lines[::2], lines[1::2]):
            if mark == "GONE":
                lost.append(path)
            elif size.isdigit() and re.match(r"\\?[0-9a-f]{64}\b", mark) and mark.lstrip("\\")[:64] != self.state.get(path):
                silent[path] = int(size)
        return lost, silent

    async def _put_back(self, path: str) -> bool:
        data = self.best[path] if path in self.best else self.rough[path][0]
        if not await self._write(path, data):  # its folder is gone, or something else now has its name: that is moved aside
            name = shlex.quote(path)
            try:
                await self.session.exec(f"mkdir -p -- {shlex.quote(posixpath.dirname(path) or '.')}; "
                                        f"if [ -e {name} ] || [ -L {name} ]; then mv -- {name} {name}.moved; fi", 60)
            except taskbridge.Cancelled:
                raise
            except taskbridge.TaskError:
                return False
            if not await self._write(path, data):
                return False
        self.stats["restored"] += 1
        self.news.append(f"{posixpath.basename(path)} had disappeared: the last {'valid' if path in self.best else 'readable'} "
                         "version was put back")
        return True

    async def _from_copy(self, path: str) -> None:
        """Remembers the copy `horus_ifc` keeps of its last model, when it can be read."""
        data = await self._read(f"{self.kept}/{posixpath.basename(path)}") if self.kept and path.lower().endswith(".ifc") else None
        if data and delivery.substance(path, data):
            status, findings = delivery.check_bytes(path, data)
            if status == delivery.OK:
                self._remember(path, data)
            self.rough[path] = data, "; ".join(findings)[:WHY_CHARS]

    async def observe(self) -> str:
        """Opens the required files that changed. Returns a note for the model, or ''."""
        if not (self.items or self.folder) or self.changed is None:
            return ""
        notes = []
        self.tick += 1
        listed = await self.changed()
        lost, silent = await self._unlisted(listed)
        for path in lost:
            if await self._put_back(path):
                notes.append(f"{path} was removed; HORUS put the last {'valid' if path in self.best else 'readable'} version back. "
                             "Overwrite it with a better one; do not delete it first")
        for path, size in {**listed, **silent}.items():
            if not self.is_deliverable(path) or size > FILE_BYTES:
                continue
            data = b"" if size == 0 else await self._read(path)
            if data is None:
                continue
            mark = _sha(data)
            if self.state.get(path) == mark:
                continue
            self.state[path], self.order[path] = mark, self.tick
            status, findings = delivery.check_bytes(path, data)
            earlier = self.best.get(path) or self.rough.get(path, (b"",))[0]
            if status == delivery.OK and earlier and delivery.substance(path, earlier) and not delivery.substance(path, data):
                if await self._put_back(path):  # an empty model (the template, say) is valid, and still a loss
                    notes.append(f"{path} was replaced by a model without any object; HORUS put the last version with objects back")
                continue
            if status == delivery.OK:
                self._remember(path, data)
                continue
            if status == delivery.UNCHECKED:
                continue
            why = "; ".join(findings)[:WHY_CHARS]
            if path in self.best and await self._write(path, self.best[path]):
                self.stats["restored"] += 1
                notes.append(f"{path} was replaced by an unusable file ({why}); HORUS put the last valid version back "
                             f"({len(self.best[path])} bytes)")
                continue
            holds = delivery.substance(path, data)
            if not holds and path not in self.rough:
                await self._from_copy(path)
            if holds:
                if path not in self.rough or holds >= delivery.substance(path, self.rough[path][0]):
                    self.rough[path] = data, why
                notes.append(f"{path} can be read but is not complete: {why}")
            elif path in self.rough and await self._write(path, self.rough[path][0]):
                self.stats["restored"] += 1
                notes.append(f"{path} was replaced by a file that cannot be read ({why[:300]}); HORUS put the last readable version "
                             f"back. Work on from the script that made it. It still has to be corrected: {self.rough[path][1]}")
            else:
                notes.append(f"{path} does not open: {why}")
        if self.names and self.sources and not self.opened and self.state and not self.warned:
            self.warned = True
            notes.append("deliverables are being written although no project document was opened: read the governing documents")
        return "\n[HORUS file check: " + " | ".join(notes) + "]" if notes else ""

    # ------------------------------------------------------------ before a statement
    async def settle(self) -> list:
        """Puts lost valid files back and rebuilds ordered packages. Returns lines for the log."""
        if not (self.items or self.folder):
            return []
        await self.observe()
        log = []
        for item in self.items:  # made and lost inside one command: only the writer's own copy is left
            path = item.name if item.name.startswith("/") else posixpath.join(self.session.workdir, item.name)
            if self.kept and item.ext == "ifc" and path not in self.best and path not in self.rough and await self._read(path) is None:
                await self._from_copy(path)
        for path in {**self.rough, **self.best}:
            if await self._read(path) is None:
                await self._put_back(path)
        for path, (data, why) in self.rough.items():  # an incomplete model that lost most of its objects on the way
            if path not in self.best and delivery.substance(path, await self._read(path) or b"") < delivery.substance(path, data):
                if await self._write(path, data):
                    self.stats["restored"] += 1
                    self.news.append(f"{posixpath.basename(path)}: the readable version with most objects was put back")
        log, self.news = log + self.news, []
        for item in self.items:
            if item.ext == "zip" and delivery.lists_members(self.task, item.name):
                line = await self._pack(item)
                if line:
                    log.append(line)
        return log

    async def _pack(self, item) -> str:
        """Rebuilds one package from the checked loose files when that adds or updates valid members."""
        wanted = [i.name for i in self.items if "/" not in i.name and i.name != item.name]
        if not wanted:
            return ""
        target = item.name if item.name.startswith("/") else posixpath.join(self.session.workdir, item.name)
        same = [p for p in self.state if p.endswith("/" + item.name.lstrip("/"))]
        if target not in self.state and same:
            target = same[0]  # a relative name: the task's own folder may lie below the work directory
        folder = posixpath.dirname(target)
        current: dict = {}
        raw = await self._read(target)
        if raw:
            current = delivery.good_members(raw)
        inside = {posixpath.basename(m): d for m, d in current.items()}
        loose: dict = {}
        for name in wanted:
            found = [p for p in self.best if posixpath.basename(p) == name]
            if found:
                near = [p for p in found if posixpath.dirname(p) == folder]
                loose[name] = max(near or found, key=lambda p: self.order.get(p, 0))
        packed_at = self.order.get(target, 0)
        members, news = {}, []
        for name in wanted:
            path = loose.get(name)
            if path and (name not in inside or (self.order.get(path, 0) > packed_at and self.best[path] != inside[name])):
                members[name] = self.best[path]
                news.append(name)
            elif name in inside:
                members[name] = inside[name]
        if not news:
            return ""
        extra = {m: d for m, d in current.items() if posixpath.basename(m) not in members}  # nothing valid is dropped
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in {**members, **extra}.items():
                z.writestr(name, data)
        data = out.getvalue()
        if not await self._write(target, data):
            return ""
        self.tick += 1
        self.order[target] = self.tick
        self.stats["rebuilt"] += 1
        if len(members) == len(wanted):
            self._remember(target, data)
        return f"{posixpath.basename(target)} rebuilt from {len(members)} of {len(wanted)} checked files (updated: {', '.join(news)})"
