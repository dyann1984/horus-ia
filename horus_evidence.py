"""Per-task working memory shared by the HORUS roles.

One `Evidence` object lives inside one `solve()` call and is dropped with it:
nothing is written to disk, logged, or kept in module state, so no task content
outlives its session (fair-play rule: never store test-task prompts or files).
"""
from __future__ import annotations

import dataclasses

MAX_ERRORS = 40
MAX_NOTES = 40


@dataclasses.dataclass
class Evidence:
    files_written: dict = dataclasses.field(default_factory=dict)  # path -> last size
    files_read: set = dataclasses.field(default_factory=set)
    tool_calls: dict = dataclasses.field(default_factory=dict)  # tool name -> count
    errors: list = dataclasses.field(default_factory=list)  # (tool, short reason)
    notes: list = dataclasses.field(default_factory=list)  # deterministic findings (OSIRIS, triage)
    deliverable_check: dict = dataclasses.field(default_factory=dict)  # path -> size or None (missing)
    integrity: dict = dataclasses.field(default_factory=dict)  # path -> AEGIS GATE 6 {"status", "findings"}

    def call(self, name: str) -> None:
        self.tool_calls[name] = self.tool_calls.get(name, 0) + 1

    def error(self, name: str, reason: str) -> None:
        if len(self.errors) < MAX_ERRORS:
            self.errors.append((name, reason[:200]))

    def note(self, text: str) -> None:
        if len(self.notes) < MAX_NOTES:
            self.notes.append(text[:300])

    def digest(self, limit: int = 3000) -> str:
        """Compact, factual summary for the next role (no file contents)."""
        lines = []
        if self.files_written:
            lines.append("Files written in this session (tool records): " + ", ".join(
                f"{p} ({s} B)" for p, s in list(self.files_written.items())[:60]))
        if self.deliverable_check:
            missing = [p for p, s in self.deliverable_check.items() if s is None]
            empty = [p for p, s in self.deliverable_check.items() if s == 0]
            lines.append(f"Deliverable check: {len(self.deliverable_check)} checked, "
                         f"missing: {missing or 'none'}, empty: {empty or 'none'}")
        if self.integrity:
            flagged = [f"{p}: {v['status']} ({'; '.join(v['findings'])[:200]})" for p, v in self.integrity.items()
                       if v["status"] != "PASS"]
            lines.append(f"AEGIS GATE 6 (file integrity): {len(self.integrity)} files checked; "
                         + ("issues: " + " | ".join(flagged[:10]) if flagged else "no issues found"))
        if self.tool_calls:
            lines.append("Tool use: " + ", ".join(f"{k}x{v}" for k, v in sorted(self.tool_calls.items())))
        if self.errors:
            lines.append("Recent tool errors: " + "; ".join(f"{n}: {r}" for n, r in self.errors[-8:]))
        lines += self.notes[-10:]
        text = "\n".join(lines)
        return text if len(text) <= limit else text[: limit - 20] + "\n[... digest cut]"
