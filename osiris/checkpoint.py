"""Checkpoints of the OSIRIS cycle, kept inside the task's own container.

Fair-play: the harness keeps no task content of its own. The checkpoint is a JSON file written through the
session (the task container), so it lives and dies with the task; a run that is interrupted and started again
on the same container resumes from the last completed phase and model turn instead of starting over.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

import taskbridge

PATH = os.environ.get("HORUS_CHECKPOINT_PATH", "/tmp/horus_osiris/checkpoint.json")  # nosec B108 - task container
MAX_TOOL_CHARS = 4000
VERSION = 1


def task_id(task: str) -> str:
    return hashlib.sha256((task or "").encode("utf-8")).hexdigest()[:16]


def _slim(messages):
    """The conversation with long tool outputs cut (they can be re-run); model turns stay whole."""
    out = []
    for m in messages:
        c = m.get("content")
        if m.get("role") == "tool" and isinstance(c, str) and len(c) > MAX_TOOL_CHARS:
            m = {**m, "content": c[:MAX_TOOL_CHARS // 2] + "\n[... cut in checkpoint ...]\n" + c[-MAX_TOOL_CHARS // 4:]}
        elif m.get("role") == "user" and isinstance(c, list):  # images are not kept
            m = {**m, "content": " ".join(p.get("text", "") for p in c if p.get("type") == "text")}
        out.append(m)
    return out


class Checkpoint:
    def __init__(self, session, task: str, path: str | None = None):
        self.session, self.path = session, path or PATH
        self.state = {"version": VERSION, "task": task_id(task), "phase": "start", "saves": 0, "resumed": 0}
        self.failures = 0

    async def load(self) -> bool:
        """True when a checkpoint of this same task was found (and is now the state)."""
        try:
            data = await self.session.read_file(self.path)
            st = json.loads(data.decode("utf-8"))
        except taskbridge.Cancelled:
            raise
        except (taskbridge.TaskError, ValueError, UnicodeDecodeError, AttributeError):
            return False
        if not isinstance(st, dict) or st.get("version") != VERSION or st.get("task") != self.state["task"]:
            return False
        st["resumed"] = st.get("resumed", 0) + 1
        self.state = st
        return True

    async def save(self, phase: str | None = None, **fields) -> bool:
        if phase:
            self.state["phase"] = phase
        for k, v in fields.items():
            self.state[k] = _slim(v) if k == "work" else v
        self.state["saves"] = self.state.get("saves", 0) + 1
        self.state["saved_at"] = time.time()
        try:
            await self.session.write_file(self.path, json.dumps(self.state, ensure_ascii=False, default=str))
            return True
        except taskbridge.Cancelled:
            raise
        except (taskbridge.TaskError, OSError, TypeError):
            self.failures += 1  # a checkpoint is a help, never a reason to stop the task
            return False

    def get(self, key, default=None):
        return self.state.get(key, default)
