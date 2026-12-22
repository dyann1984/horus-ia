"""The HTTP API (FastAPI). Every route is under /api; the interactive documentation is at /api/docs."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import threading
import time
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.exceptions import HTTPException as BaseHTTPException
from pydantic import BaseModel, ConfigDict, Field

from amonra import RELEASE, VERSION, bench, chat, config, documents, engine, report
from amonra.security import GUEST, OPERATOR, RANK, Limiter, TooMuch, identify, issue, session_key
from amonra.store import Store
from phoenix.guard import SECRET

log = logging.getLogger("horus.ra")
STARTED = time.time()
store = Store(os.path.join(config.DATA_DIR, "runs.sqlite3"))
limiter = Limiter()
cancels: dict = {}  # run id -> function that stops it (this process only)
compute_slots = asyncio.Semaphore(config.COMPUTE_WORKERS)
chat_slots = asyncio.Semaphore(config.CHAT_CONCURRENCY)

app = FastAPI(title=RELEASE, version=VERSION, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
              description="API del motor de ingeniería HORUS. Los cálculos son deterministas y pasan por AEGIS. "
                          "Los resultados no son puntuaciones oficiales de PLE.")


class Shield:
    """Body limit and security headers, as plain ASGI so that streaming is not buffered."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"0")
        if not length.isdigit() or int(length) > config.MAX_BODY:
            return await JSONResponse({"error": "La petición es demasiado grande."}, 413)(scope, receive, send)
        size, docs = 0, scope["path"] == "/api/docs"

        async def limited():
            nonlocal size
            msg = await receive()
            size += len(msg.get("body", b""))
            if size > config.MAX_BODY:
                raise HTTPException(413, "La petición es demasiado grande.")
            return msg

        async def secured(msg):
            if msg["type"] == "http.response.start":
                csp = b"default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' " \
                      b"'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com" \
                      if docs else b"default-src 'none'"
                msg["headers"] = [*msg["headers"], (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
                                  (b"content-security-policy", csp + b"; frame-ancestors 'none'")]
                if not any(k.lower() == b"cache-control" for k, _ in msg["headers"]):
                    msg["headers"].append((b"cache-control", b"no-store"))
            await send(msg)
        return await self.inner(scope, limited, secured)


app.add_middleware(Shield)
if config.ORIGINS:  # by default only the site's own origin can call the API
    app.add_middleware(CORSMiddleware, allow_origins=config.ORIGINS, allow_methods=["GET", "POST"],
                       allow_headers=["authorization", "content-type", "x-horus-session"])


@app.exception_handler(BaseHTTPException)  # also the router's own 404 and 405
async def http_error(_req, exc):
    return JSONResponse({"error": exc.detail}, exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def bad_request(_req, exc):
    where = [{"field": ".".join(str(x) for x in e["loc"][1:]), "problem": e["msg"]} for e in exc.errors()[:8]]
    return JSONResponse({"error": "Los datos enviados no son válidos.", "details": where}, 422)


@app.exception_handler(Exception)
async def crash(_req, exc):
    log.error("unhandled %s", type(exc).__name__)
    return JSONResponse({"error": "Error interno. El motor no devolvió ningún resultado."}, 500)


# ---------------------------------------------------------------- requests
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Document(Strict):
    name: str = Field(max_length=120)
    data: str = Field(description="contenido en base64", max_length=3_500_000)


class Message(Strict):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=config.MAX_PROMPT)


class ChatRequest(Strict):
    messages: list[Message] = Field(min_length=1, max_length=12)
    documents: list[Document] = Field(default_factory=list, max_length=config.MAX_DOCS)


class CalcRequest(Strict):
    calc: str = Field(max_length=60)
    inputs: dict[str, Any]
    claims: dict[str, Any] | None = None
    limits: list[Any] | None = None
    rules: list[Any] | None = None
    claim_tol: float | None = None


class SolveRequest(Strict):
    """Un cálculo (calc + inputs) o un problema en texto (problem)."""
    calc: str | None = Field(None, max_length=60)
    inputs: dict[str, Any] | None = None
    claims: dict[str, Any] | None = None
    limits: list[Any] | None = None
    rules: list[Any] | None = None
    claim_tol: float | None = None
    problem: str | None = Field(None, max_length=config.MAX_PROMPT)
    documents: list[Document] = Field(default_factory=list, max_length=config.MAX_DOCS)


class PlanRequest(Strict):
    problem: str = Field(min_length=1, max_length=config.MAX_PROMPT)


class BenchRequest(Strict):
    set: Literal["pharaoh", "dev", "holdout"] = "pharaoh"
    wait: bool = True


class SearchRequest(Strict):
    documents: list[Document] = Field(min_length=1, max_length=config.MAX_DOCS)
    query: str = Field(min_length=1, max_length=500)
    mode: Literal["search", "locate"] = "search"


class AccessRequest(Strict):
    name: str = Field(min_length=1, max_length=40)
    days: int = Field(7, ge=1, le=90)


# ---------------------------------------------------------------- helpers
def client_of(request: Request) -> str:
    ip = request.client.host if request.client else "?"
    if config.TRUST_PROXY:
        ip = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", ip).split(",")[0].strip()
    return hashlib.sha256(ip.encode()).hexdigest()[:16]


def limit(request: Request, what: str, per_minute: int) -> None:
    ok, wait = limiter.allow(f"{what}:{client_of(request)}", per_minute)
    if not ok:
        raise HTTPException(429, f"Demasiadas peticiones. Espera {wait} s.", headers={"Retry-After": str(wait)})


def role_of(authorization: str | None) -> str:
    return identify(authorization)[0]


def need_operator(request: Request, authorization: str | None) -> None:
    limit(request, "auth", config.AUTH_PER_MIN)
    if role_of(authorization) != OPERATOR:
        raise HTTPException(401, "Esta sección necesita el token de operador.")


def no_secrets(*texts: str) -> None:
    if any(SECRET.search(t) for t in texts):
        raise HTTPException(422, "El texto contiene algo con forma de credencial. Quítalo antes de enviarlo.")


async def compute(fn, *args):
    async with compute_slots:
        return await asyncio.to_thread(fn, *args)


async def calculation(body, session) -> dict:
    title = engine.TITLES[body.calc][0] if body.calc in engine.TITLES else "Cálculo"
    rid = store.start("calc", title, session, {"calc": body.calc, "inputs": body.inputs})
    try:
        out = await compute(engine.calculate, body.calc, body.inputs, body.claims, body.limits, body.rules, body.claim_tol)
    except TooMuch as exc:
        store.finish(rid, "failed", error=str(exc))
        raise HTTPException(413, str(exc)) from exc
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, ZeroDivisionError) as exc:
        msg = str(exc) if isinstance(exc, ValueError) else f"entrada no válida ({type(exc).__name__})"
        store.finish(rid, "failed", error=msg)
        raise HTTPException(422, msg) from exc
    out["run_id"] = rid
    store.finish(rid, "done", result=out, verdict=out["aegis"]["overall"], tools=["ptah_calc"])
    return out


def chat_permission(role: str) -> str | None:
    """None when the model may be used, or the reason why not."""
    if not chat.model_state()["usable"]:
        return "no_model"
    return None if config.PUBLIC_CHAT or RANK[role] >= RANK[GUEST] else "needs_access"


async def load_documents(docs):
    try:
        return await compute(documents.index, [d.model_dump() for d in docs])
    except documents.DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc


async def converse(messages, idx, role, emit) -> dict:
    why = chat_permission(role)
    if why is None and not limiter.allow("chat-day", config.CHAT_PER_DAY, 86400)[0]:
        why = "no_model"
    if why:
        return chat.guide(messages[-1]["content"], why, idx)
    async with chat_slots:
        return await chat.answer(messages, idx, emit)


# ---------------------------------------------------------------- read
@app.get("/api/health", tags=["sistema"])
def health():
    return {"ok": True, "release": RELEASE, "version": VERSION, "calculators": len(engine.CALCS)}


@app.get("/api/status", tags=["sistema"])
async def status():
    probe, model = await compute(engine.self_check), chat.model_state()
    m = store.metrics()
    return {"release": RELEASE, "version": VERSION, "uptime_s": round(time.time() - STARTED),
            "commit": (os.environ.get("HORUS_COMMIT") or os.environ.get("VERCEL_GIT_COMMIT_SHA") or "local")[:12],
            "engine": {"state": "degraded" if probe["failed"] else "ready", "calculators": len(engine.CALCS),
                       "checks_passed": sum(probe["ok"].values()), "check_ms": probe["ms"], "checked_at": probe["at"]},
            "model": model, "mode": "model" if model["usable"] else "deterministic",
            "history": {"durable": config.DURABLE, "note": "se conserva en el servidor" if config.DURABLE else
                        "temporal: esta instancia puede reiniciarse; el navegador guarda tu copia"},
            "budget": {"max_usd": 0, "spent_usd": 0 if not chat.router().budget.spent_usd else
                       chat.router().budget.spent_usd, "tokens": chat.router().budget.tokens,
                       "tokens_per_day": config.TOKENS_PER_DAY},
            "access": {"operator_configured": identify(f"Bearer {config.ADMIN_TOKEN}")[0] == OPERATOR,
                       "public_chat": config.PUBLIC_CHAT},
            "runs": {"total": m["runs"], "active": m["active"]}, "official_ple_result": False}


@app.get("/api/agents", tags=["motor"])
async def agents():
    return {"agents": await compute(engine.agents, chat.model_state()["usable"])}


@app.get("/api/tools", tags=["motor"])
def tools():
    return {"calculators": engine.catalog(), "documents": {"types": documents.TYPES, "max_files": config.MAX_DOCS,
                                                             "max_bytes": config.MAX_DOC_BYTES},
            "model_tools": ["ptah_calc", "calculate_apu", "thoth_search"]}


@app.get("/api/evidence", tags=["benchmark"])
def evidence():
    return bench.evidence()


@app.get("/api/history", tags=["ejecuciones"])
def history(x_horus_session: str | None = Header(None), authorization: str | None = Header(None), all: bool = False):
    everyone = all and role_of(authorization) == OPERATOR
    session = session_key(x_horus_session)
    return {"runs": store.history(session, everyone) if everyone or session else [], "durable": config.DURABLE}


@app.get("/api/jobs/{run_id}", tags=["ejecuciones"])
def job(run_id: str, x_horus_session: str | None = Header(None), authorization: str | None = Header(None)):
    run = store.get(run_id)
    mine = run and run["session"] and run["session"] == session_key(x_horus_session)
    if not run or not (mine or role_of(authorization) == OPERATOR):
        raise HTTPException(404, "No existe esa ejecución en esta sesión.")
    run.pop("session")
    return run


@app.get("/api/metrics", tags=["sistema"])
def metrics():
    traces = chat.router().tracer.records
    ok = sorted(r["latency_ms"] for r in traces if r["status"] == "ok")
    return {"since": STARTED, "scope": "esta instancia", **store.metrics(),
            "model_calls": {"total": len(traces), "ok": len(ok), "median_ms": ok[len(ok) // 2] if ok else None,
                            "tokens_in": sum(r["tokens_in"] for r in traces), "tokens_out": sum(r["tokens_out"] for r in traces)},
            "providers": [{k: p[k] for k in ("name", "model", "free", "configured", "usable", "requests_today", "tokens_today",
                                             "tpd", "quota_exhausted")} for p in chat.router().status()]}


# ---------------------------------------------------------------- work
@app.post("/api/solve", tags=["motor"])
async def solve(body: SolveRequest, request: Request, x_horus_session: str | None = Header(None),
                authorization: str | None = Header(None)):
    session = session_key(x_horus_session)
    if (body.calc is None) == (body.problem is None):
        raise HTTPException(422, "Envía un cálculo (calc e inputs) o un problema (problem), no ambos.")
    if body.calc is not None:
        limit(request, "compute", config.COMPUTE_PER_MIN)
        if body.inputs is None:
            raise HTTPException(422, "Faltan los datos de entrada (inputs).")
        return await calculation(body, session)
    limit(request, "chat", config.CHAT_PER_MIN)
    no_secrets(body.problem)
    idx, _ = await load_documents(body.documents)
    rid = store.start("solve", body.problem, session)
    try:
        out = await converse([{"role": "user", "content": body.problem}], idx, role_of(authorization), lambda *_: None)
    except chat.PROVIDER_ERRORS as exc:
        store.finish(rid, "failed", error=f"{type(exc).__name__}")
        raise HTTPException(503, chat.public_error(exc)) from exc
    except BaseException:
        store.finish(rid, "failed", error="interrumpida")
        raise
    store.finish(rid, "done", result=out, verdict=out["verdict"], tools=out["tools"], tokens=out["tokens"])
    return {**out, "run_id": rid}


@app.post("/api/plan", tags=["motor"])
async def plan(body: PlanRequest, request: Request):
    """Qué agentes y calculadoras atenderían un problema. Determinista: no usa modelo ni guarda el texto."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    return await compute(chat.plan, body.problem)


@app.post("/api/chat", tags=["motor"], response_class=StreamingResponse)
async def chat_stream(body: ChatRequest, request: Request, x_horus_session: str | None = Header(None),
                      authorization: str | None = Header(None)):
    """Eventos SSE: run, plan, turn, token, tool, final, error."""
    limit(request, "chat", config.CHAT_PER_MIN)
    messages = [m.model_dump() for m in body.messages]
    if messages[-1]["role"] != "user":
        raise HTTPException(422, "El último mensaje debe ser del usuario.")
    no_secrets(*(m["content"] for m in messages))
    idx, docs = await load_documents(body.documents)
    rid = store.start("chat", messages[-1]["content"], session_key(x_horus_session))
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event, data):
        queue.put_nowait((event, data))

    async def work():
        try:
            out = await converse(messages, idx, role_of(authorization), emit)
            store.finish(rid, "done", result=out, verdict=out["verdict"], tools=out["tools"], tokens=out["tokens"])
            emit("final", {**out, "run_id": rid, "documents": docs})
        except asyncio.CancelledError:
            store.finish(rid, "cancelled")
            emit("error", {"error": "Ejecución cancelada.", "cancelled": True})
        except chat.PROVIDER_ERRORS as exc:
            store.finish(rid, "failed", error=type(exc).__name__)
            emit("error", {"error": chat.public_error(exc)})
        except Exception as exc:  # pylint: disable=broad-exception-caught  # the stream must close with a reason
            log.error("chat failed: %s", type(exc).__name__)
            store.finish(rid, "failed", error=type(exc).__name__)
            emit("error", {"error": "Error interno. No hay respuesta válida."})
        finally:
            cancels.pop(rid, None)
            emit(None, None)

    async def events():
        task = asyncio.create_task(work())
        cancels[rid] = task.cancel
        try:
            yield f"event: run\ndata: {json.dumps({'run_id': rid})}\n\n"
            while True:
                try:
                    event, data = await asyncio.wait_for(queue.get(), 10)
                except asyncio.TimeoutError:
                    yield ": sigue en curso\n\n"
                    continue
                if event is None:
                    break
                yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
        finally:
            if not task.done():  # the visitor left: stop spending quota
                task.cancel()
                store.finish(rid, "cancelled")
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@app.post("/api/benchmark", tags=["benchmark"])
async def benchmark(body: BenchRequest, request: Request, x_horus_session: str | None = Header(None)):
    """Mide el motor determinista ahora mismo contra referencias de forma cerrada. No usa modelo."""
    limit(request, "bench", config.BENCH_PER_MIN)
    rid, stop = store.start("benchmark", f"Benchmark {body.set}", session_key(x_horus_session)), threading.Event()

    async def work():
        try:
            out = await compute(bench.run, body.set, stop)
            store.finish(rid, "done", result=out, verdict=f"{out['exact']}/{out['problems']}", tools=["ptah", "aegis"])
        except bench.Cancelled:
            store.finish(rid, "cancelled")
        except Exception as exc:  # pylint: disable=broad-exception-caught  # recorded in the run
            store.finish(rid, "failed", error=f"{type(exc).__name__}: {exc}")
        finally:
            cancels.pop(rid, None)
    cancels[rid] = stop.set
    task = asyncio.create_task(work())
    background.add(task)
    task.add_done_callback(background.discard)
    if body.wait or config.SERVERLESS:  # a serverless instance may be frozen once it has answered
        await asyncio.shield(task)
        run = store.get(rid)
        run.pop("session")
        return run
    return JSONResponse({"id": rid, "state": "running"}, 202)


background: set = set()


@app.post("/api/jobs/{run_id}/cancel", tags=["ejecuciones"])
def cancel(run_id: str, x_horus_session: str | None = Header(None), authorization: str | None = Header(None)):
    run = job(run_id, x_horus_session, authorization)
    stop = cancels.get(run_id)
    if run["state"] != "running" or stop is None:
        return {"id": run_id, "state": run["state"], "cancelled": False}
    loop = getattr(app.state, "loop", None)
    if loop is not None:
        loop.call_soon_threadsafe(stop)
    else:
        stop()
    return {"id": run_id, "state": "cancelling", "cancelled": True}


@app.middleware("http")
async def remember_loop(request, call_next):
    app.state.loop = asyncio.get_running_loop()
    return await call_next(request)


@app.post("/api/documents/search", tags=["documentos"])
async def search_documents(body: SearchRequest, request: Request, x_horus_session: str | None = Header(None)):
    """THOTH sobre los archivos enviados. Los archivos no se guardan."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    idx, docs = await load_documents(body.documents)
    rid = store.start("documents", body.query, session_key(x_horus_session))
    out = idx.locate(body.query) if body.mode == "locate" else documents.search(idx, body.query, 6)
    found = bool(out.get("found") or out.get("hits"))
    store.finish(rid, "done", verdict="FOUND" if found else "NOT FOUND", tools=["thoth_search"])
    return {"run_id": rid, "documents": docs, "mode": body.mode, "result": out}


@app.post("/api/report", tags=["motor"], response_class=Response)
async def word_report(body: CalcRequest, request: Request):
    """Recalcula y devuelve la memoria en Word."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    try:
        out = await compute(engine.calculate, body.calc, body.inputs, body.claims, body.limits, body.rules, body.claim_tol)
        data = await compute(report.docx, out)
    except ValueError as exc:
        raise HTTPException(413 if isinstance(exc, TooMuch) else 422, str(exc)) from exc
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="horus-{out["calc"]}.docx"'})


# ---------------------------------------------------------------- operator
@app.get("/api/me", tags=["acceso"])
def me(request: Request, authorization: str | None = Header(None)):
    if authorization:  # guesses are limited; a visitor without a token is not guessing
        limit(request, "auth", config.AUTH_PER_MIN)
    role, name = identify(authorization)
    return {"role": role, "name": name, "can_chat": chat_permission(role) is None}


@app.get("/api/admin/overview", tags=["acceso"])
def overview(request: Request, authorization: str | None = Header(None)):
    need_operator(request, authorization)
    return {"limits": {"compute_per_min": config.COMPUTE_PER_MIN, "chat_per_min": config.CHAT_PER_MIN,
                       "chat_per_day": config.CHAT_PER_DAY, "chat_used_today": limiter.used("chat-day", 86400),
                       "tokens_per_day": config.TOKENS_PER_DAY, "chat_seconds": config.CHAT_SECONDS},
            "providers": chat.router().status(), "errors": store.errors(), "runs": store.history(None, True, 50),
            "infrastructure": {"serverless": config.SERVERLESS, "durable_history": config.DURABLE,
                               "allowed_origins": config.ORIGINS or ["mismo origen"]}}


@app.post("/api/admin/access", tags=["acceso"])
def access(body: AccessRequest, request: Request, authorization: str | None = Header(None)):
    """Firma un código de invitado con caducidad. Cambiar el token de operador los revoca todos."""
    need_operator(request, authorization)
    return issue(body.name, body.days)