"""HORUS PHOENIX control service: job API, status for the ANURYX dashboard, audit log. Standard library only.

    python -m phoenix.server            (binds 127.0.0.1:8080; set HORUS_BIND=0.0.0.0 inside a container)

Security:
- Read endpoints (/healthz, /api/status, dashboard) expose no secrets and no job payloads.
- Write endpoints need `Authorization: Bearer <HORUS_ADMIN_TOKEN>` (constant-time compare). Without that
  variable set, writes are disabled entirely (the service is read-only).
- Request bodies are capped, payloads validated and screened (phoenix.guard), clients rate-limited.
- Every write and every rejected request is appended to the audit log (no payload text, no tokens).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import os
import platform
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from phoenix import guard, handlers
from phoenix.jobs import JobError, JobStore, Runner
from phoenix.providers import RouterClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("HORUS_DATA", os.path.join(ROOT, "local-runs", "phoenix"))
MAX_BODY = 128_000
WRITES_PER_MINUTE = 30
STARTED = time.time()


class Audit:
    def __init__(self, path):
        self.path, self.lock, self.tail = path, threading.Lock(), []
        if os.path.exists(path):  # the panel shows the history from before a restart
            with open(path, encoding="utf-8") as f:
                for line in f.readlines()[-200:]:
                    try:
                        self.tail.append(json.loads(line))
                    except ValueError:
                        continue

    def write(self, **event):
        event = {"ts": round(time.time(), 3), **{k: guard.redact(v) if isinstance(v, str) else v
                                                 for k, v in event.items()}}
        with self.lock:
            self.tail = (self.tail + [event])[-200:]
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")


class App:
    def __init__(self, data_dir=DATA, router=None, concurrency=2):
        os.makedirs(data_dir, exist_ok=True)
        self.data_dir = data_dir
        self.store = JobStore(os.path.join(data_dir, "jobs.sqlite3"))
        self.router = router if router is not None else RouterClient(trace_path=os.path.join(data_dir, "trace.jsonl"))
        self.handlers = handlers.registry(self.router)
        self.runner = Runner(self.store, self.handlers, concurrency=concurrency)
        self.audit = Audit(os.path.join(data_dir, "audit.jsonl"))
        self.token = os.environ.get("HORUS_ADMIN_TOKEN") or None
        self.hits: dict = {}
        self.stop = None

    def allowed_write(self, client: str) -> bool:
        now = time.time()
        recent = [t for t in self.hits.get(client, []) if now - t < 60]
        self.hits[client] = recent + [now]
        return len(recent) < WRITES_PER_MINUTE

    def authorised(self, header: str | None) -> bool:
        if not self.token or not header or not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[7:].encode(), self.token.encode())

    def summary(self, jid):
        """One short line of a finished job's result for the panel (no payloads)."""
        job = self.store.get(jid)
        r = (job or {}).get("result") or {}
        if not isinstance(r, dict):
            return None
        if "passed" in r and "total" in r:
            return f"{r['passed']}/{r['total']} live checks, {r.get('model')}"
        if "summary" in r:
            return r["summary"]
        if "aegis" in r:
            return r["aegis"]
        if "reply" in r:
            return str(r["reply"])[:80]
        return None

    def status(self) -> dict:
        from ptah import CALCS
        disk = shutil.disk_usage(self.data_dir)
        traces = self.router.tracer.records
        ok = [r for r in traces if r["status"] == "ok"]
        alerts = []
        if not any(p["configured"] for p in self.router.status()):
            alerts.append({"level": "warning", "text": "no model provider configured (set GROQ_API_KEY or "
                                                       "OPENROUTER_API_KEY); model jobs are disabled"})
        if not self.token:
            alerts.append({"level": "info", "text": "HORUS_ADMIN_TOKEN not set: the API is read-only"})
        failed = self.store.counts().get("failed", 0)
        if failed:
            alerts.append({"level": "warning", "text": f"{failed} failed jobs"})
        alerts.append({"level": "info", "text": "official PLE evaluation not available here: requires eval/run.py, "
                                                "Docker task images and a billed google-cloud model"})
        return {
            "service": "HORUS PHOENIX CLOUD V1", "owner": "ANURYX SYSTEMS", "uptime_s": round(time.time() - STARTED),
            "engines": {"PTAH": {"state": "ready", "calculators": len(CALCS)}, "AEGIS": {"state": "ready", "gates": 6},
                        "ORACLE": {"state": "ready"}, "harness": {"state": "ready (PLE protocol, serve.py)"}},
            "providers": self.router.status(),
            "budget": {"max_usd": self.router.budget.max_usd, "spent_usd": round(self.router.budget.spent_usd, 6),
                       "tokens": self.router.budget.tokens, "max_tokens": self.router.budget.max_tokens},
            "resources": {"python": platform.python_version(), "platform": platform.platform(terse=True),
                          "cpus": os.cpu_count(), "disk_free_gb": round(disk.free / 1e9, 1)},
            "jobs": {"counts": self.store.counts(), "recent": [dict(j, result_summary=self.summary(j["id"]))
                                                               for j in self.store.recent(25)]},
            "inference": {"calls": len(traces), "ok": len(ok),
                          "latency_ms_median": sorted(r["latency_ms"] for r in ok)[len(ok) // 2] if ok else None,
                          "tokens_in": sum(r["tokens_in"] for r in traces), "tokens_out": sum(r["tokens_out"] for r in traces),
                          "cost_usd": round(sum(r["cost_usd"] or 0 for r in traces), 6), "recent": traces[-20:]},
            "alerts": alerts, "audit": self.audit.tail[-50:],
        }


def make_handler(app: App):
    dashboard = os.path.join(ROOT, "dashboard", "index.html")

    class Handler(BaseHTTPRequestHandler):
        server_version = "HORUS-PHOENIX"
        sys_version = ""

        def log_message(self, *args):  # access log goes to the audit file for writes only
            pass

        def send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                        "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                return self.send(200, {"ok": True})
            if path == "/api/status":
                return self.send(200, app.status())
            if path.startswith("/api/jobs/"):
                job = app.store.get(path.rsplit("/", 1)[-1])
                if job is None:
                    return self.send(404, {"error": "no such job"})
                if not app.authorised(self.headers.get("Authorization")):
                    job.pop("payload", None)  # payloads only for the operator
                return self.send(200, job)
            if path in ("/", "/index.html") and os.path.exists(dashboard):
                with open(dashboard, "rb") as f:
                    return self.send(200, f.read(), "text/html; charset=utf-8")
            return self.send(404, {"error": "not found"})

        def do_POST(self):
            client = self.client_address[0]
            path = self.path.split("?", 1)[0]
            if not app.token:
                app.audit.write(event="write_rejected", reason="read-only service", path=path, client=client)
                return self.send(403, {"error": "this service is read-only (HORUS_ADMIN_TOKEN not set)"})
            if not app.authorised(self.headers.get("Authorization")):
                app.audit.write(event="write_rejected", reason="bad or missing token", path=path, client=client)
                return self.send(401, {"error": "unauthorised"})
            if not app.allowed_write(client):
                app.audit.write(event="write_rejected", reason="rate limit", path=path, client=client)
                return self.send(429, {"error": "too many requests"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                app.audit.write(event="write_rejected", reason="body size", path=path, client=client)
                return self.send(413, {"error": f"body must be 0..{MAX_BODY} bytes"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self.send(400, {"error": "body is not JSON"})
            if path != "/api/jobs":
                return self.send(404, {"error": "not found"})
            kind, payload = body.get("kind"), body.get("payload", {})
            if kind not in app.handlers:
                app.audit.write(event="job_rejected", reason="unknown kind", kind=str(kind)[:40], client=client)
                return self.send(400, {"error": f"kind must be one of {sorted(app.handlers)}"})
            problems = guard.check_payload(payload)
            if problems:
                app.audit.write(event="job_rejected", reason="; ".join(problems)[:300], kind=kind, client=client)
                return self.send(422, {"error": "payload rejected", "problems": problems})
            try:
                job = app.store.submit(kind, payload, cacheable=kind in handlers.DETERMINISTIC)
            except JobError as exc:
                return self.send(400, {"error": str(exc)})
            app.audit.write(event="job_submitted", job=job["id"], kind=kind, client=client,
                            deduplicated=bool(job.get("deduplicated")))
            return self.send(202, {"id": job["id"], "state": job["state"], "deduplicated": bool(job.get("deduplicated"))})

    return Handler


def run_runner(app: App):
    loop = asyncio.new_event_loop()
    app.stop = asyncio.Event()
    loop.run_until_complete(app.runner.serve(poll_s=0.5, stop=app.stop))


def main():
    app = App()
    threading.Thread(target=run_runner, args=(app,), daemon=True).start()
    host = os.environ.get("HORUS_BIND", "127.0.0.1")
    port = int(os.environ.get("PORT", "8080"))
    app.audit.write(event="service_started", host=host, port=port, writes_enabled=bool(app.token))
    ThreadingHTTPServer((host, port), make_handler(app)).serve_forever()


if __name__ == "__main__":
    main()
