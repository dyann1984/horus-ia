"""Run history (SQLite). Each run belongs to a browser session; only that session or the operator can read it."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, session TEXT, kind TEXT NOT NULL, title TEXT NOT NULL, state TEXT NOT NULL,
  created REAL NOT NULL, finished REAL, ms REAL, verdict TEXT, tokens INTEGER NOT NULL DEFAULT 0,
  tools TEXT NOT NULL DEFAULT '[]', request TEXT, result TEXT, error TEXT);
CREATE INDEX IF NOT EXISTS runs_session ON runs(session, created);
"""
KEEP = 2000
LIVE = ("queued", "running")


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.db.executescript(SCHEMA)
            # a run left open by a process that died can never finish
            self.db.execute("UPDATE runs SET state='failed', finished=?, error='the service restarted' "
                            "WHERE state IN ('queued','running')", (time.time(),))

    def start(self, kind: str, title: str, session: str | None, request=None) -> str:
        rid = uuid.uuid4().hex
        with self.lock:
            self.db.execute("INSERT INTO runs(id,session,kind,title,state,created,request) VALUES(?,?,?,?,'running',?,?)",
                            (rid, session, kind, title[:160], time.time(),
                             json.dumps(request, default=str) if request is not None else None))
            self.db.execute("DELETE FROM runs WHERE id IN (SELECT id FROM runs WHERE state NOT IN ('queued','running') "
                            "ORDER BY created DESC LIMIT -1 OFFSET ?)", (KEEP,))
        return rid

    def finish(self, rid: str, state: str, *, result=None, error: str | None = None, verdict: str | None = None,
               tools=(), tokens: int = 0) -> None:
        """Closes a run once: a cancelled run is not reopened by work that ends later."""
        now = time.time()
        with self.lock:
            self.db.execute("UPDATE runs SET state=?, finished=?, ms=(?-created)*1000, result=?, error=?, verdict=?, "
                            "tools=?, tokens=? WHERE id=? AND state IN ('queued','running')",
                            (state, now, now, json.dumps(result, default=str) if result is not None else None,
                             error[:500] if error else None, verdict, json.dumps(list(tools)), int(tokens), rid))

    def get(self, rid: str) -> dict | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
        return self._full(row) if row else None

    @staticmethod
    def _full(row) -> dict:
        d = dict(row)
        for k in ("tools", "request", "result"):
            d[k] = json.loads(d[k]) if d[k] else ([] if k == "tools" else None)
        return d

    def history(self, session: str | None, everyone: bool, limit: int = 50) -> list[dict]:
        cols = "id,kind,title,state,created,finished,ms,verdict,tokens,tools,error"
        with self.lock:
            rows = self.db.execute(f"SELECT {cols} FROM runs ORDER BY created DESC LIMIT ?", (limit,)).fetchall() \
                if everyone else self.db.execute(
                    f"SELECT {cols} FROM runs WHERE session=? ORDER BY created DESC LIMIT ?", (session, limit)).fetchall()
        return [{**dict(r), "tools": json.loads(r["tools"])} for r in rows]

    def metrics(self) -> dict:
        with self.lock:
            rows = self.db.execute("SELECT kind, state, COUNT(*) n, AVG(ms) ms, SUM(tokens) tokens FROM runs "
                                   "GROUP BY kind, state").fetchall()
        kinds: dict = {}
        for r in rows:
            k = kinds.setdefault(r["kind"], {"total": 0, "states": {}, "mean_ms": None, "tokens": 0})
            k["total"] += r["n"]
            k["states"][r["state"]] = r["n"]
            k["tokens"] += r["tokens"] or 0
            if r["state"] == "done":
                k["mean_ms"] = round(r["ms"] or 0, 1)
        return {"runs": sum(k["total"] for k in kinds.values()), "by_kind": kinds,
                "active": sum(k["states"].get(s, 0) for k in kinds.values() for s in LIVE)}

    def errors(self, limit: int = 30) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(
                "SELECT id,kind,title,created,error FROM runs WHERE state='failed' ORDER BY created DESC LIMIT ?", (limit,))]