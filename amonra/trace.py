"""The trace of one run: what each module really did, when, and what it found. The interface draws nothing else.

A step is emitted when the work happens, with the milliseconds since the run began. A step that starts as "running" is
closed under the same id. Modules that did not take part never appear.
"""
from __future__ import annotations

import time

RUNNING, DONE, WARN, FAILED = "running", "done", "warn", "failed"


class Trace:
    def __init__(self, emit):
        self.emit, self.t0, self.steps, self.open_turn, self.turns = emit, time.perf_counter(), [], None, 0

    def now(self) -> int:
        return round((time.perf_counter() - self.t0) * 1000)

    def step(self, module: str, phase: str, title: str, state: str = DONE, detail: str = "", data=None, ms=None) -> dict:
        s = {"id": len(self.steps) + 1, "module": module, "phase": phase, "title": title, "state": state,
             "detail": detail[:400], "data": data, "at": self.now(), "ms": ms}
        self.steps.append(s)
        self.emit("step", dict(s))
        return s

    def close(self, s: dict, state: str = DONE, **changes) -> None:
        s.update(state=state, ms=self.now() - s["at"], **changes)
        self.emit("step", dict(s))

    def turn(self, model: str | None) -> None:
        self.end_turn()
        self.turns += 1
        self.open_turn = self.step("HORUS CORE", "reason", "Razona el siguiente paso" if self.turns > 1 else "Razona el problema",
                                   RUNNING, model or "")

    def end_turn(self, state: str = DONE) -> None:
        if self.open_turn is not None:
            s, self.open_turn = self.open_turn, None
            self.close(s, state)

    def fail(self, why: str) -> None:
        """Closes whatever was running and records the reason, so a broken run never looks finished."""
        self.end_turn(FAILED)
        for s in self.steps:
            if s["state"] == RUNNING:
                self.close(s, FAILED)
        self.step("HORUS CORE", "answer", "La ejecución no terminó", FAILED, why)
