"""Persistent job queue for HORUS PHOENIX (standard library only: sqlite3 + asyncio).

- Jobs survive restarts: state lives in one SQLite file (WAL mode).
- Crash recovery: a running job holds a lease renewed by a heartbeat; a lease older than `lease_s`
  (process killed, machine restarted) puts the job back in the queue, up to `max_attempts`.
- Concurrency: at most `concurrency` jobs run at once (asyncio semaphore).
- Idempotency and cache: a job's key is the hash of (kind, payload); submitting the same work again
  returns the finished result instead of recomputing it (deterministic kinds only).
- Validation: payloads must be JSON objects under `MAX_PAYLOAD` bytes and kinds must be registered.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import functools
import sqlite3
import threading
import time
import traceback
import uuid

MAX_PAYLOAD = 64_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL, payload TEXT NOT NULL,
  state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL,
  created REAL NOT NULL, started REAL, finished REAL, heartbeat REAL,
  result TEXT, error TEXT, cacheable INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state, created);
CREATE INDEX IF NOT EXISTS jobs_key ON jobs(key, state);
"""


class JobError(ValueError):
    pass


def _locked(method):
    @functools.wraps(method)
    def wrapper(self, *a, **k):
        with self.lock:
            return method(self, *a, **k)
    return wrapper


def job_key(kind: str, payload: dict) -> str:
    return hashlib.sha256(json.dumps([kind, payload], sort_keys=True, default=str).encode()).hexdigest()


class JobStore:
    def __init__(self, path: str, lease_s: float = 120, clock=time.time):
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        if path != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.lease_s, self.clock = lease_s, clock
        self.lock = threading.RLock()  # one connection shared by the API threads and the runner

    @_locked
    def submit(self, kind: str, payload, *, max_attempts: int = 3, cacheable: bool = True) -> dict:
        if not isinstance(payload, dict):
            raise JobError("payload must be a JSON object")
        raw = json.dumps(payload, sort_keys=True, allow_nan=False)
        if len(raw) > MAX_PAYLOAD:
            raise JobError(f"payload larger than {MAX_PAYLOAD} bytes")
        key = job_key(kind, payload)
        if cacheable:
            row = self.db.execute("SELECT * FROM jobs WHERE key=? AND state IN ('done','queued','running') "
                                  "ORDER BY created DESC LIMIT 1", (key,)).fetchone()
            if row is not None:
                return {**self.as_dict(row), "deduplicated": True}
        jid = uuid.uuid4().hex[:16]
        self.db.execute("INSERT INTO jobs(id,kind,key,payload,state,max_attempts,created,cacheable) "
                        "VALUES(?,?,?,?,'queued',?,?,?)", (jid, kind, key, raw, max_attempts, self.clock(),
                                                           int(cacheable)))
        return self.get(jid)

    @_locked
    def get(self, jid: str) -> dict | None:
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        return self.as_dict(row) if row else None

    @staticmethod
    def as_dict(row) -> dict:
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        d["result"] = json.loads(d["result"]) if d["result"] else None
        d["cacheable"] = bool(d["cacheable"])
        return d

    @_locked
    def recover(self) -> int:
        """Re-queues jobs whose lease expired (their worker died); fails those out of attempts."""
        cutoff = self.clock() - self.lease_s
        stale = self.db.execute("SELECT id, attempts, max_attempts FROM jobs WHERE state='running' AND "
                                "COALESCE(heartbeat, started) < ?", (cutoff,)).fetchall()
        for r in stale:
            if r["attempts"] >= r["max_attempts"]:
                self.db.execute("UPDATE jobs SET state='failed', finished=?, error=? WHERE id=?",
                                (self.clock(), "lease expired after the last attempt", r["id"]))
            else:
                self.db.execute("UPDATE jobs SET state='queued' WHERE id=?", (r["id"],))
        return len(stale)

    @_locked
    def claim(self) -> dict | None:
        """Atomically takes the oldest queued job."""
        now = self.clock()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT id FROM jobs WHERE state='queued' ORDER BY created LIMIT 1").fetchone()
            if row is None:
                self.db.execute("COMMIT")
                return None
            self.db.execute("UPDATE jobs SET state='running', attempts=attempts+1, started=?, heartbeat=? "
                            "WHERE id=?", (now, now, row["id"]))
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return self.get(row["id"])

    @_locked
    def beat(self, jid: str) -> None:
        self.db.execute("UPDATE jobs SET heartbeat=? WHERE id=? AND state='running'", (self.clock(), jid))

    @_locked
    def finish(self, jid: str, result) -> None:
        self.db.execute("UPDATE jobs SET state='done', finished=?, result=?, error=NULL WHERE id=?",
                        (self.clock(), json.dumps(result, allow_nan=False, default=str), jid))

    @_locked
    def fail(self, jid: str, error: str) -> None:
        row = self.db.execute("SELECT attempts, max_attempts FROM jobs WHERE id=?", (jid,)).fetchone()
        state = "queued" if row and row["attempts"] < row["max_attempts"] else "failed"
        self.db.execute("UPDATE jobs SET state=?, finished=?, error=? WHERE id=?",
                        (state, self.clock() if state == "failed" else None, error[:2000], jid))

    @_locked
    def counts(self) -> dict:
        return {r["state"]: r["n"] for r in self.db.execute("SELECT state, COUNT(*) n FROM jobs GROUP BY state")}

    @_locked
    def recent(self, limit: int = 50) -> list[dict]:
        rows = self.db.execute("SELECT id,kind,state,attempts,created,started,finished,error FROM jobs "
                               "ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


class Runner:
    """Executes queued jobs with registered async handlers."""

    def __init__(self, store: JobStore, handlers: dict, concurrency: int = 2, beat_s: float = 10):
        self.store, self.handlers = store, handlers
        self.sem = asyncio.Semaphore(concurrency)
        self.beat_s = beat_s
        self.running: set = set()

    async def _run(self, job):
        async def heartbeat():
            while True:
                await asyncio.sleep(self.beat_s)
                self.store.beat(job["id"])
        hb = asyncio.create_task(heartbeat())
        try:
            handler = self.handlers.get(job["kind"])
            if handler is None:
                self.store.fail(job["id"], f"unknown job kind {job['kind']!r}")
                return
            result = await handler(job["payload"])
            self.store.finish(job["id"], result)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pylint: disable=broad-exception-caught  # recorded, never crashes the runner
            self.store.fail(job["id"], f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}")
        finally:
            hb.cancel()
            self.sem.release()

    async def drain(self) -> int:
        """Runs until the queue is empty; returns the number of jobs started."""
        self.store.recover()
        started = 0
        tasks = []
        while True:
            await self.sem.acquire()
            job = self.store.claim()
            if job is None:
                self.sem.release()
                break
            started += 1
            tasks.append(asyncio.create_task(self._run(job)))
        await asyncio.gather(*tasks)
        return started

    async def serve(self, poll_s: float = 1.0, stop: asyncio.Event | None = None):
        while stop is None or not stop.is_set():
            self.store.recover()
            await self.sem.acquire()
            job = self.store.claim()
            if job is None:
                self.sem.release()
                await asyncio.sleep(poll_s)
                continue
            t = asyncio.create_task(self._run(job))
            self.running.add(t)
            t.add_done_callback(self.running.discard)
