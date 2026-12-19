"""THOTH: retrieval of verifiable technical and normative evidence (HORUS V4 PHARAOH).

THOTH indexes only what the task provides (its text files, and PDFs when `pdftotext` exists in the container)
and answers with exact locations: file, line range and a SHA-256 prefix of the passage, so every quotation can
be checked by opening the file. It has no built-in standards library and never produces a clause, value or
reference that is not in the indexed documents: when a reference is not found, it says so.

Retrieval is BM25 over passages of a few lines. `locate` checks a cited reference ("ASCE 7-22 Section 2.3.2",
"IEC 60364-5-52") against the documents: the designation must appear, and a clause number, when given, must
appear in the same or a neighbouring passage.
"""
from __future__ import annotations

import hashlib
import math
import re
import shlex

TEXT_EXT = ("md", "txt", "csv", "tsv", "json", "yaml", "yml", "xml", "html", "htm", "tex", "rst", "ini", "cfg", "py",
            "m", "inp", "dat")
MAX_FILES = 40
MAX_FILE_BYTES = 2_000_000
MAX_TOTAL_BYTES = 8_000_000
PASSAGE_LINES = 8
PASSAGE_STEP = 6
K1, B = 1.4, 0.75

WORD = re.compile(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)*")
STANDARD = re.compile(
    r"\b(ASCE|SEI|ACI|AISC|AASHTO|ASHRAE|ASME|ASTM|API|AWS|AWWA|NFPA|NEC|IEC|IEEE|ISO|EN|BS|DIN|CSA|NOM|NMX|IBC|IPC|"
    r"IMC|UL|ANSI|Eurocode|EUROCODE|CIRSOC|NTC|NSR|CFE)[\s-]*([0-9][0-9A-Za-z.\-/:]*)")  # upper case only: "en 2026" is not EN
CLAUSE = re.compile(r"(?:§|\bsection|\bsec\.|\bclause|\bcl\.|\btable|\bart(?:icle)?\.?|\bchapter)\s*([0-9][0-9A-Za-z.\-]*)",
                    re.I)


def tokens(text: str) -> list:
    return WORD.findall(text.lower())


def norm_designation(org: str, num: str) -> str:
    return f"{org.upper()} {num.rstrip('.:').upper()}"


class Index:
    """BM25 index over passages of the task's documents (in memory, one task)."""

    def __init__(self):
        self.passages: list[dict] = []
        self.df: dict = {}
        self.files: dict = {}

    def add(self, path: str, text: str) -> int:
        lines = text.splitlines()
        self.files[path] = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
        n0 = len(self.passages)
        for start in range(0, max(1, len(lines)), PASSAGE_STEP):
            chunk = lines[start:start + PASSAGE_LINES]
            body = "\n".join(chunk).strip()
            if not body:
                continue
            toks = tokens(body)
            self.passages.append({"path": path, "lines": (start + 1, start + len(chunk)), "text": body,
                                  "sha": hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()[:12],
                                  "tf": _counts(toks), "len": len(toks)})
            for t in set(toks):
                self.df[t] = self.df.get(t, 0) + 1
            if start + PASSAGE_LINES >= len(lines):
                break
        return len(self.passages) - n0

    def search(self, query: str, k: int = 5) -> list:
        q = tokens(query)
        if not q or not self.passages:
            return []
        n = len(self.passages)
        avg = sum(p["len"] for p in self.passages) / n or 1.0
        scored = []
        for i, p in enumerate(self.passages):
            s = 0.0
            for t in set(q):
                f = p["tf"].get(t)
                if not f:
                    continue
                idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                s += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * p["len"] / avg))
            if s > 0:
                scored.append((s, i))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [self._hit(self.passages[i], s) for s, i in scored[:k]]

    @staticmethod
    def _hit(p: dict, score: float) -> dict:
        return {"path": p["path"], "lines": f"{p['lines'][0]}-{p['lines'][1]}", "sha256_12": p["sha"],
                "score": round(score, 3), "text": p["text"][:700]}

    def locate(self, reference: str) -> dict:
        """Where a cited reference appears in the documents, or found=False. Nothing is inferred."""
        ref = str(reference or "")
        std = STANDARD.search(ref)
        clause = CLAUSE.search(ref)
        if not std:
            words = [t for t in tokens(ref) if len(t) > 2]
            if len(words) < 2:
                return {"reference": ref, "found": False, "reason": "not a recognisable reference"}
            hits = [h for h in self.search(ref, 3)
                    if sum(t in tokens(h["text"]) for t in words) >= max(2, int(0.8 * len(words)))]
            return ({"reference": ref, "found": True, "match": "words", "where": hits[0]} if hits else
                    {"reference": ref, "found": False, "reason": "its words do not appear together in the task documents"})
        want = norm_designation(*std.groups())
        sites = []
        for i, p in enumerate(self.passages):
            for m in STANDARD.finditer(p["text"]):
                if norm_designation(*m.groups()) == want or norm_designation(*m.groups()).startswith(want + "-") or \
                        want.startswith(norm_designation(*m.groups()) + "-"):
                    sites.append(i)
                    break
        if not sites:
            return {"reference": ref, "found": False, "designation": want,
                    "reason": "the designation does not appear in the task documents"}
        if clause:
            num = clause.group(1).rstrip(".")
            for i in sites:
                near = [j for j in range(i - 2, i + 3) if 0 <= j < len(self.passages)
                        and self.passages[j]["path"] == self.passages[i]["path"]]
                for j in near:
                    if re.search(rf"(?<![0-9.]){re.escape(num)}(?![0-9])", self.passages[j]["text"]):
                        return {"reference": ref, "found": True, "match": "designation and clause", "designation": want,
                                "clause": num, "where": self._hit(self.passages[j], 0.0)}
            return {"reference": ref, "found": False, "designation": want, "clause": num,
                    "reason": "the designation appears but this clause number does not appear next to it",
                    "designation_at": self._hit(self.passages[sites[0]], 0.0)}
        return {"reference": ref, "found": True, "match": "designation", "designation": want,
                "where": self._hit(self.passages[sites[0]], 0.0)}

    def summary(self) -> dict:
        return {"files": len(self.files), "passages": len(self.passages)}


def _counts(toks):
    c = {}
    for t in toks:
        c[t] = c.get(t, 0) + 1
    return c


def citations(text: str) -> list:
    """Standard designations cited in a text (with a clause when one follows within a few words)."""
    out = []
    for m in STANDARD.finditer(text or ""):
        tail = text[m.end(): m.end() + 40]
        c = CLAUSE.match(tail.strip(" ,;()")) or CLAUSE.search(tail[:25])
        ref = m.group(0) + (f" section {c.group(1)}" if c else "")
        if ref not in out:
            out.append(ref)
    return out[:50]


class Thoth:
    """Per-task THOTH: indexes the task's files on first use, through the serve protocol (read-only)."""

    def __init__(self, session, files):
        self.session = session
        self.candidates = [(s, p) for s, p in files if _indexable(p) and 0 < s <= MAX_FILE_BYTES][:MAX_FILES * 2]
        self.index: Index | None = None
        self.notes: list = []

    @property
    def ready(self) -> bool:
        return self.index is not None

    async def ensure(self) -> Index:
        if self.index is not None:
            return self.index
        import taskbridge
        idx, total = Index(), 0
        for size, path in self.candidates:
            if len(idx.files) >= MAX_FILES or total + size > MAX_TOTAL_BYTES:
                self.notes.append("index limit reached; some files not indexed")
                break
            try:
                if path.lower().endswith(".pdf"):
                    res = await self.session.exec(f"pdftotext -layout {shlex.quote(path)} - 2>/dev/null | head -c 2000000", 60)
                    text = str(res.get("output", "")) if res.get("exit_code") == 0 else ""
                else:
                    text = (await self.session.read_file(path)).decode("utf-8", "replace")
            except taskbridge.Cancelled:
                raise
            except taskbridge.TaskError:
                continue
            if text.strip():
                idx.add(path, text)
                total += size
        self.index = idx
        return idx

    async def search(self, query: str, k: int = 5) -> dict:
        idx = await self.ensure()
        hits = idx.search(query, max(1, min(int(k or 5), 10)))
        return {"query": query, "indexed": idx.summary(), "hits": hits,
                "note": "passages quoted from the task's own files; nothing outside them is known to THOTH"}

    async def locate(self, reference: str) -> dict:
        return (await self.ensure()).locate(reference)


def _indexable(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    if "/.git/" in path or "/node_modules/" in path or name.startswith("."):
        return False
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    return ext in TEXT_EXT or ext == "pdf"
