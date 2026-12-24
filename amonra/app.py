"""The HTTP API (FastAPI). Every route is under /api; the interactive documentation is at /api/docs."""
from __future__ import annotations

import asyncio
import collections
import hashlib
import json
import logging
import os
import threading
import time
import urllib.parse
from typing import Any, Literal

from fastapi import Cookie, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.exceptions import HTTPException as BaseHTTPException
from pydantic import BaseModel, ConfigDict, Field

from amonra import RELEASE, VERSION, accounts, bench, chat, config, documents, engine, i18n, mathlab, report, spaces
from amonra.project import comparison, brief, director, disciplines, files, scenarios
from amonra.project import run as projects
from amonra.project.layout import LayoutError
from amonra.security import GUEST, OPERATOR, RANK, Limiter, TooMuch, identify, issue, session_key
from amonra.store import Store
from amonra.trace import Trace
from phoenix.guard import SECRET

log = logging.getLogger("horus.ra")
STARTED = time.time()
store = Store(os.path.join(config.DATA_DIR, "runs.sqlite3"))
limiter = Limiter()
cancels: dict = {}  # run id -> function that stops it (this process only)
compute_slots = asyncio.Semaphore(config.COMPUTE_WORKERS)
chat_slots = asyncio.Semaphore(config.CHAT_CONCURRENCY)

app = FastAPI(title=RELEASE, version=VERSION, docs_url=None, redoc_url=None, openapi_url="/api/openapi.json",
              description="API del motor de ingeniería HORUS. Los cálculos son deterministas y pasan por AEGIS. "
                          "Los resultados no son puntuaciones oficiales de PLE.")


class Traffic:
    """What this instance served: counts and latency per route. No addresses, no bodies."""

    def __init__(self):
        self.routes: dict = {}
        self.recent: collections.deque = collections.deque(maxlen=60)

    def add(self, method: str, route: str, status: int, ms: float) -> None:
        r = self.routes.setdefault(f"{method} {route}", {"n": 0, "errors": 0, "ms": collections.deque(maxlen=200)})
        r["n"] += 1
        r["errors"] += status >= 500
        r["ms"].append(ms)
        self.recent.append({"at": time.time(), "method": method, "route": route, "status": status, "ms": round(ms, 1)})

    def summary(self) -> list:
        out = []
        for name, r in sorted(self.routes.items(), key=lambda kv: -kv[1]["n"]):
            ms = sorted(r["ms"])
            out.append({"route": name, "requests": r["n"], "errors": r["errors"], "median_ms": round(ms[len(ms) // 2], 1),
                        "p95_ms": round(ms[int(0.95 * (len(ms) - 1))], 1)})
        return out[:20]


traffic = Traffic()


class Shield:
    """Body limit and security headers, as plain ASGI so that streaming is not buffered."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        headers = dict(scope["headers"])
        length = headers.get(b"content-length", b"0")
        asked = headers.get(b"x-horus-lang") or next((v for k, v in urllib.parse.parse_qsl(scope["query_string"]) if k == b"lang"), b"")
        i18n.use(i18n.pick(asked.decode("latin-1")))  # the context of this request only
        if not length.isdigit() or int(length) > config.MAX_BODY:
            return await JSONResponse({"error": "La petición es demasiado grande."}, 413)(scope, receive, send)
        size, docs, t0 = 0, scope["path"] == "/api/docs", time.perf_counter()

        async def limited():
            nonlocal size
            msg = await receive()
            size += len(msg.get("body", b""))
            if size > config.MAX_BODY:
                raise HTTPException(413, "La petición es demasiado grande.")
            return msg

        async def secured(msg):
            if msg["type"] == "http.response.start":
                route = getattr(scope.get("route"), "path", None)
                if route:  # an unknown path is not recorded, so nobody can fill the table with invented ones
                    traffic.add(scope["method"], route, msg["status"], (time.perf_counter() - t0) * 1000)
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
    app.add_middleware(CORSMiddleware, allow_origins=config.ORIGINS, allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["authorization", "content-type", "x-horus-session", "x-horus-lang"])


@app.exception_handler(BaseHTTPException)  # also the router's own 404 and 405
async def http_error(_req, exc):
    return JSONResponse({"error": i18n.tr(exc.detail)}, exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def bad_request(_req, exc):
    where = [{"field": ".".join(str(x) for x in e["loc"][1:]), "problem": e["msg"]} for e in exc.errors()[:8]]
    return JSONResponse({"error": i18n.tr("Los datos enviados no son válidos."), "details": where}, 422)


@app.exception_handler(Exception)
async def crash(req, exc):
    log.error("unhandled %s", type(exc).__name__)
    lang = i18n.pick(req.headers.get("x-horus-lang") or req.query_params.get("lang") or "")  # outside the middleware that sets it
    return JSONResponse({"error": i18n.tr("Error interno. El motor no devolvió ningún resultado.", lang)}, 500)


# ---------------------------------------------------------------- documentation of the API
@app.get("/api/docs", include_in_schema=False)
def documentation():
    lang = i18n.lang()
    return get_swagger_ui_html(openapi_url=f"/api/openapi.json?lang={lang}", title=RELEASE)


written = app.openapi


def translated() -> dict:
    return i18n.tr_deep(written(), ("operationId", "$ref", "pattern", "schemas")) if i18n.lang() == "en" else written()


app.openapi = translated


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
    space: str = Field("general", max_length=30)
    specialists: list[str] = Field(default_factory=list, max_length=9)


class CurveRequest(Strict):
    expression: str = Field(min_length=1, max_length=200)
    a: float = -10
    b: float = 10


class Credentials(Strict):
    email: str = Field(max_length=250)
    password: str = Field(max_length=200)


class Stored(Strict):
    title: str = Field(min_length=1, max_length=160)
    space: str = Field("general", max_length=30)
    updated: int = Field(ge=0, le=10 ** 14)
    body: dict[str, Any]


class CalcRequest(Strict):
    calc: str = Field(max_length=60)
    inputs: dict[str, Any]
    claims: dict[str, Any] | None = None
    limits: list[Any] | None = None
    rules: list[Any] | None = None
    claim_tol: float | None = None


class SheetStep(Strict):
    name: str = Field(max_length=31)
    expr: str = Field(max_length=240)
    unit: str = Field(default="", max_length=40)


class SheetRequest(Strict):
    values: dict[str, str | float] = Field(max_length=40)
    steps: list[SheetStep] = Field(min_length=1, max_length=40)
    assumed: list[str] = Field(default_factory=list, max_length=40)
    earlier: list[str] = Field(default_factory=list, max_length=40)


class ReportJob(Strict):
    """Lo que la consulta dice de la obra además del precio. Lo que no dice queda vacío."""
    quantity: float | None = Field(None, gt=0, le=1e12)
    currency: str | None = Field(None, pattern="^[A-Z]{3}$")
    wage_factor: float | None = Field(None, ge=1, le=3)
    vat_pct: float | None = Field(None, ge=0, le=100)


class ReportCalc(CalcRequest):
    assumed: list[str] = Field(default_factory=list, max_length=80)
    job: ReportJob | None = None


class SingleReport(ReportCalc):
    format: Literal["docx", "xlsx"] = "docx"


class ReportMessage(Strict):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=20_000)
    calcs: list[ReportCalc] = Field(default_factory=list, max_length=12)
    sheets: list[SheetRequest] = Field(default_factory=list, max_length=6)


class ReportRequest(Strict):
    title: str = Field(min_length=1, max_length=160)
    format: Literal["docx", "xlsx"] = "docx"
    messages: list[ReportMessage] = Field(min_length=1, max_length=60)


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


class BriefRequest(Strict):
    text: str = Field(min_length=1, max_length=config.MAX_PROMPT)


Number = float | None


class ProjectSpec(Strict):
    """La especificación de una vivienda. Lo que falte toma el valor de partida de HORUS."""
    name: str = Field("Vivienda", max_length=120)
    place: str = Field("", max_length=80)
    start: str | None = Field(None, max_length=10)
    area: Number = None
    levels: Number = None
    bedrooms: Number = None
    bathrooms: Number = None
    lot_width: Number = None
    lot_depth: Number = None
    height: Number = None
    soil_kpa: Number = None
    crews: Number = None
    budget: Number = None
    indirect_pct: Number = None
    profit_pct: Number = None
    wage_factor: Number = None
    wall: str | None = Field(None, max_length=20)
    roof: str | None = Field(None, max_length=20)
    finish: str | None = Field(None, max_length=20)
    prices: dict[str, float] = Field(default_factory=dict, max_length=60)


Origins = dict[str, Literal["texto", "tuyo", "supuesto"]]


class ProjectRequest(Strict):
    spec: ProjectSpec
    origins: Origins = Field(default_factory=dict, max_length=40)
    version: int = Field(1, ge=1, le=9999)


class Variant(Strict):
    name: str = Field(min_length=1, max_length=60)
    change: dict[str, str | float] = Field(max_length=12)


class CompareRequest(Strict):
    spec: ProjectSpec
    variants: list[Variant] = Field(max_length=scenarios.MAX_VARIANTS)


class CompareFile(CompareRequest):
    format: Literal["pdf", "xlsx"]


class SearchAlternatives(Strict):
    spec: ProjectSpec


class ProjectFile(ProjectRequest):
    format: Literal["pdf", "docx", "xlsx", "csv", "svg", "gantt", "dxf", "json", "facades", "sections", "elevations_dxf", "single_line", "single_line_dxf", "cashflow", "cash_curve", "takeoff", "takeoff_csv", "risk_matrix", "zip"]
    progress: dict[str, float] = Field(default_factory=dict, max_length=40)


class DirectorRequest(Strict):
    """Una petición a AMON sobre un proyecto. Los documentos solo se consultan: nunca pueden cambiarlo."""
    spec: ProjectSpec
    messages: list[Message] = Field(min_length=1, max_length=8)
    documents: list[Document] = Field(default_factory=list, max_length=config.MAX_DOCS)


class KeptVersion(Strict):
    n: int = Field(ge=1, le=9999)
    at: int = Field(ge=0, le=10 ** 14)
    note: str = Field("", max_length=160)
    spec: ProjectSpec
    origins: Origins = Field(default_factory=dict, max_length=40)


class KeptProject(Strict):
    """Un proyecto para la cuenta. Sin resultados: se vuelven a calcular al abrirlo."""
    base: int = Field(ge=0, description="revisión que este dispositivo había visto; 0 si es nuevo")
    version: int = Field(ge=1, le=9999)
    created: int = Field(ge=0, le=10 ** 14)
    updated: int = Field(ge=0, le=10 ** 14)
    text: str = Field("", max_length=config.MAX_PROMPT)
    spec: ProjectSpec
    origins: Origins = Field(default_factory=dict, max_length=40)
    progress: dict[str, float] = Field(default_factory=dict, max_length=40)
    versions: list[KeptVersion] = Field(min_length=1, max_length=40)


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


def chat_permission(role: str, member: bool = False) -> str | None:
    """None when the model may be used, or the reason why not."""
    if not chat.model_state()["usable"]:
        return "no_model"
    allowed = config.PUBLIC_CHAT or RANK[role] >= RANK[GUEST] or (member and config.MEMBER_CHAT_PER_DAY > 0)
    return None if allowed else "needs_access"


async def load_documents(docs):
    try:
        return await compute(documents.index, [d.model_dump() for d in docs])
    except documents.DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc


async def model_refused(role, member) -> str | None:
    """None when this person may use the model now; otherwise why not. Counts one message of a member's allowance."""
    why = chat_permission(role, bool(member))
    if why is None and member and not config.PUBLIC_CHAT and RANK[role] < RANK[GUEST]:
        try:
            why = None if await accounts.take_message(member) else "allowance"
        except accounts.AccountError:
            why = "no_model"  # the allowance could not be counted, so the quota is not spent
    if why is None and not limiter.allow("chat-day", config.CHAT_PER_DAY, 86400)[0]:
        why = "no_model"
    return why


async def converse(messages, idx, docs, role, trace, space=None, chosen=(), member=None) -> dict:
    """member: the access token of a signed-in person, already validated, or None."""
    why = await model_refused(role, member)
    if why:
        return await compute(chat.solve_local, messages, why, idx, docs, trace, chosen)
    async with chat_slots:
        try:
            return await chat.answer(messages, idx, docs, trace, space, chosen)
        except chat.PROVIDER_ERRORS as exc:  # HORUS still has its engine: it solves what it reads exactly and says that no model took part
            log.warning("model unavailable: %s", type(exc).__name__)
            trace.end_turn()
            return await compute(chat.solve_local, messages, "quota" if isinstance(exc, chat.OutOfQuota) else "busy", idx, docs, trace, chosen)


def specialists(names) -> tuple:
    bad = [n for n in names if n not in chat.SPECIALISTS]
    if bad:
        raise HTTPException(422, f"Especialista desconocido: {bad[0][:40]}.")
    return tuple(dict.fromkeys(names))


async def member_of(token: str | None) -> str | None:
    """The access token when Supabase confirms it belongs to somebody; None otherwise."""
    if not token or not accounts.configured() or accounts.expired(token):
        return None
    try:
        return token if await accounts.user(token) else None
    except accounts.AccountError:
        return None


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
            "accounts": accounts.configured(), "member_chat_per_day": config.MEMBER_CHAT_PER_DAY,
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


@app.get("/api/spaces", tags=["motor"])
def workspaces():
    """Los módulos de trabajo y lo que cada uno puede hacer hoy."""
    return {"spaces": spaces.catalog(chat.model_state()["usable"]), "specialists": list(chat.SPECIALISTS)}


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


def usage() -> dict:
    """What this process has used. Memory is only known where the system reports it."""
    try:
        import resource  # pylint: disable=import-outside-toplevel  # not on Windows
        memory = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except ImportError:
        memory = None
    return {"cpu_s": round(time.process_time(), 1), "peak_memory_mb": memory, "threads": threading.active_count()}


@app.get("/api/metrics", tags=["sistema"])
def metrics():
    traces = chat.router().tracer.records
    ok = sorted(r["latency_ms"] for r in traces if r["status"] == "ok")
    return {"since": STARTED, "scope": "esta instancia", **store.metrics(), "traffic": traffic.summary(), "process": usage(),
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
    idx, docs = await load_documents(body.documents)
    rid = store.start("solve", body.problem, session)
    try:
        out = await converse([{"role": "user", "content": body.problem}], idx, docs, role_of(authorization), Trace(lambda *_: None))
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
                      authorization: str | None = Header(None), horus_at: str | None = Cookie(None)):
    """Eventos SSE: run, step, plan, turn, token, tool, final, error. Cada step es trabajo que ya ocurrió o está en curso."""
    limit(request, "chat", config.CHAT_PER_MIN)
    messages = [m.model_dump() for m in body.messages]
    if messages[-1]["role"] != "user":
        raise HTTPException(422, "El último mensaje debe ser del usuario.")
    no_secrets(*(m["content"] for m in messages))
    chosen, space = specialists(body.specialists), body.space if body.space in spaces.SPACES else None
    idx, docs = await load_documents(body.documents)
    member = await member_of(horus_at if isinstance(horus_at, str) else None)
    rid = store.start("chat", messages[-1]["content"], session_key(x_horus_session))
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event, data):
        if threading.get_ident() == here:
            queue.put_nowait((event, data))
        else:  # the deterministic path runs in a worker thread
            loop.call_soon_threadsafe(queue.put_nowait, (event, data))
    here, loop = threading.get_ident(), asyncio.get_running_loop()
    trace = Trace(emit)

    async def work():
        try:
            out = await converse(messages, idx, docs, role_of(authorization), trace, space, chosen, member)
            store.finish(rid, "done", result=out, verdict=out["verdict"], tools=out["tools"], tokens=out["tokens"])
            emit("final", {**out, "run_id": rid, "documents": docs})
        except asyncio.CancelledError:
            store.finish(rid, "cancelled")
            trace.fail("Ejecución cancelada.")
            emit("error", {"error": "Ejecución cancelada.", "cancelled": True})
        except chat.PROVIDER_ERRORS as exc:
            store.finish(rid, "failed", error=type(exc).__name__)
            trace.fail(chat.public_error(exc))
            emit("error", {"error": chat.public_error(exc)})
        except Exception as exc:  # pylint: disable=broad-exception-caught  # the stream must close with a reason
            log.error("chat failed: %s", type(exc).__name__)
            store.finish(rid, "failed", error=type(exc).__name__)
            trace.fail("Error interno.")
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


def office_file(data: bytes, seal: dict, name: str, fmt: str) -> Response:
    """The file and, in a header, what OSIRIS and AEGIS checked on exactly those bytes, with their SHA-256."""
    kind = "wordprocessingml.document" if fmt == "docx" else "spreadsheetml.sheet"
    return Response(data, media_type=f"application/vnd.openxmlformats-officedocument.{kind}",
                    headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"', "X-Horus-Integrity": json.dumps(seal, separators=(",", ":"))})


@app.post("/api/report", tags=["motor"], response_class=Response)
async def word_report(body: SingleReport, request: Request):
    """Recalcula y devuelve la memoria en Word o Excel."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    try:
        data, seal = await compute(report.single, body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(413 if isinstance(exc, TooMuch) else 422, str(exc)) from exc
    return office_file(data, seal, f"horus-{body.calc}", body.format)


@app.post("/api/report/conversation", tags=["motor"], response_class=Response)
async def conversation_report(body: ReportRequest, request: Request):
    """Informe de una conversación en Word o Excel. Los cálculos se repiten aquí: no se confía en cifras enviadas."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    if sum(len(m.calcs) for m in body.messages) > 40:
        raise HTTPException(413, "La conversación tiene más de 40 cálculos. Divídela en dos informes.")
    try:
        data, seal = await compute(report.checked, body.title, [m.model_dump(exclude_none=True) for m in body.messages], body.format)
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(413 if isinstance(exc, TooMuch) else 422, str(exc)[:300] or "No se pudo crear el informe.") from exc
    return office_file(data, seal, "horus-report" if i18n.lang() == "en" else "horus-informe", body.format)


@app.post("/api/math", tags=["motor"])
async def curve_study(body: CurveRequest, request: Request):
    """Estudio numérico de una función de x: curva, raíces, extremos e integral."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    try:
        return await compute(mathlab.study, body.expression, body.a, body.b)
    except mathlab.MathError as exc:
        raise HTTPException(422, f"{str(exc)[:1].upper()}{str(exc)[1:]}.") from exc


# ---------------------------------------------------------------- projects (deterministic; no model takes part)
@app.exception_handler(brief.BriefError)
@app.exception_handler(LayoutError)
async def project_error(_req, exc):
    return JSONResponse({"error": i18n.tr(str(exc))}, 422)


@app.get("/api/disciplines", tags=["proyectos"])
def areas():
    """Las doce áreas de trabajo y lo que cada una hace hoy."""
    return {"areas": disciplines.catalog(chat.model_state()["usable"], engine.TITLES)}


@app.get("/api/project/options", tags=["proyectos"])
def project_options():
    """Los datos de un proyecto, sus límites y los precios de partida con su fuente."""
    return {"fields": {k: dict(zip(("label", "unit", "default", "min", "max", "question"), v), whole=k in brief.WHOLE) for k, v in brief.FIELDS.items()},
            "choices": {k: {"label": n, "options": o, "default": d} for k, (n, o, d) in brief.CHOICES.items()}, "prices": projects.prices.table(),
            "formats": {k: v[0] for k, v in files.FORMATS.items()}, "scenario_changes": list(scenarios.CHANGES),
            "tasks": [{"id": k, "agent": a, "title": t, "after": after, "tools": tools} for k, (a, t, after, tools) in projects.TASKS.items()]}


@app.post("/api/project/brief", tags=["proyectos"])
async def project_brief(body: BriefRequest, request: Request):
    """Lee un encargo en español o inglés: qué dice, qué se supone y qué conviene preguntar. No guarda el texto."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    no_secrets(body.text)
    return await compute(brief.analyse, body.text)


def page_drawings(out: dict, version: int) -> dict:
    """Always in Spanish: the page keeps them with the project and translates their texts when it shows them."""
    token = i18n.use("es")
    try:
        return {k: v.svg(out["spec"]["name"]) for k, v in files.sheets(out, version).items()}
    finally:
        i18n.reset(token)


@app.post("/api/project/run", tags=["proyectos"], response_class=StreamingResponse)
async def project_run(body: ProjectRequest, request: Request, x_horus_session: str | None = Header(None)):
    """Ejecuta el proyecto. Eventos SSE: task y handoff cuando ocurren, y final o error."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    spec = body.spec.model_dump()
    brief.normal(spec)  # a wrong datum answers 422 before the stream opens
    rid, queue, loop = store.start("project", spec["name"], session_key(x_horus_session)), asyncio.Queue(), asyncio.get_running_loop()
    emit = lambda event, data: loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    async def work():
        try:
            out = await compute(projects.execute, spec, body.origins, emit)
            s = out["summary"]
            store.finish(rid, "done", result=s, verdict=f"{s['passed']}/{s['checks']}", tools=sorted({c["calc"] for c in out["calcs"]}))
            emit("final", {**out, "run_id": rid, "drawings": page_drawings(out, body.version)})
        except LayoutError as exc:
            store.finish(rid, "failed", error=str(exc))
            emit("error", {"error": str(exc)})
        except Exception as exc:  # pylint: disable=broad-exception-caught  # the stream must close with a reason
            log.error("project failed: %s", type(exc).__name__)
            store.finish(rid, "failed", error=type(exc).__name__)
            emit("error", {"error": "Error interno. El proyecto no se calculó."})
        finally:
            emit(None, None)

    async def events():
        task = asyncio.create_task(work())
        background.add(task)
        task.add_done_callback(background.discard)
        while True:
            try:
                event, data = await asyncio.wait_for(queue.get(), 10)
            except asyncio.TimeoutError:
                yield ": sigue en curso\n\n"  # the page takes silence for a dead connection
                continue
            if event is None:
                break
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@app.post("/api/project/compare", tags=["proyectos"])
async def project_compare(body: CompareRequest, request: Request):
    """El proyecto y hasta cinco alternativas, cada una calculada completa."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    return {"alternatives": await compute(scenarios.compare, body.spec.model_dump(), [v.model_dump() for v in body.variants])}


@app.post("/api/project/compare/file", tags=["proyectos"], response_class=Response)
async def project_compare_file(body: CompareFile, request: Request):
    """La comparación en PDF o Excel. Las alternativas se calculan de nuevo aquí y el archivo se comprueba antes de entregarlo."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    data, seal, name = await compute(comparison.write, body.spec.model_dump(), [v.model_dump() for v in body.variants], body.format)
    return Response(data, media_type=comparison.FORMATS[body.format], headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Horus-Integrity": json.dumps(seal, separators=(",", ":"))})


@app.post("/api/project/search", tags=["proyectos"])
async def project_search(body: SearchAlternatives, request: Request):
    """Recorre las 36 combinaciones de muro, losa, niveles y cuadrillas, y señala las mejores."""
    limit(request, "bench", config.BENCH_PER_MIN)
    return await compute(scenarios.search, body.spec.model_dump())


async def amon(spec: dict, messages: list, idx, role, member, trace) -> dict:
    """First without a model. The model is asked only for what the words alone do not settle, and only if this person may use it."""
    text = messages[-1]["content"]
    out = await compute(director.local, spec, text, trace, None, None, idx)
    if out is not None:
        return out
    why = await model_refused(role, member)
    if why is None:
        async with chat_slots:
            try:
                return await director.direct(spec, messages, documents.Library(idx), trace)
            except chat.PROVIDER_ERRORS as exc:
                log.warning("model unavailable: %s", type(exc).__name__)
                trace.end_turn()
                why = "quota" if isinstance(exc, chat.OutOfQuota) else "busy"
    return await compute(director.local, spec, text, trace, why, None, idx)


@app.post("/api/project/director", tags=["proyectos"], response_class=StreamingResponse)
async def project_director(body: DirectorRequest, request: Request, authorization: str | None = Header(None), horus_at: str | None = Cookie(None)):
    """AMON lee la petición, propone un cambio y lo calcula completo. No guarda nada. Eventos SSE: step, final, error."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    messages, spec = [m.model_dump() for m in body.messages], body.spec.model_dump()
    if messages[-1]["role"] != "user":
        raise HTTPException(422, "El último mensaje debe ser del usuario.")
    no_secrets(*(m["content"] for m in messages))
    spec = brief.normal(spec)
    idx, _ = await load_documents(body.documents)
    member = await member_of(horus_at if isinstance(horus_at, str) else None)
    queue, loop = asyncio.Queue(), asyncio.get_running_loop()
    emit = lambda event, data: loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    async def work():
        try:
            emit("final", await amon(spec, messages, idx, role_of(authorization), member, Trace(emit)))
        except LayoutError as exc:
            emit("error", {"error": str(exc)})
        except Exception as exc:  # pylint: disable=broad-exception-caught  # the stream must close with a reason
            log.error("director failed: %s", type(exc).__name__)
            emit("error", {"error": "Error interno. No hay respuesta válida."})
        finally:
            emit(None, None)

    async def events():
        task = asyncio.create_task(work())
        try:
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
            task.cancel()  # the person left: no more quota is spent
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@app.post("/api/project/file", tags=["proyectos"], response_class=Response)
async def project_file(body: ProjectFile, request: Request):
    """Repite el proyecto, escribe el archivo, lo vuelve a abrir y lo entrega solo si coincide."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    data, seal, name = await compute(files.write, body.spec.model_dump(), body.origins, body.format, body.version, body.progress)
    return Response(data, media_type=files.FORMATS[body.format][1], headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Horus-Integrity": json.dumps(seal, separators=(",", ":"))})


# ---------------------------------------------------------------- accounts (Supabase; inactive without its variables)
@app.exception_handler(accounts.AccountError)
async def account_error(_req, exc):
    return JSONResponse({"error": i18n.tr(str(exc))}, exc.status)


def set_session(response: Response, request: Request, session: dict | None) -> Response:
    secure = config.SERVERLESS or request.url.scheme == "https"
    for name, key, age in ((accounts.ACCESS, "access", 3600), (accounts.REFRESH, "refresh", 30 * 86400)):
        if session:
            response.set_cookie(name, session[key], max_age=age, path="/api", httponly=True, secure=secure, samesite="lax")
        else:
            response.delete_cookie(name, path="/api", httponly=True, secure=secure, samesite="lax")
    return response


@app.get("/api/account", tags=["cuentas"])
async def account(request: Request, horus_at: str | None = Cookie(None), horus_rt: str | None = Cookie(None)):
    """Quién ha entrado. También renueva la sesión cuando está por caducar."""
    if not accounts.configured():
        return {"configured": False, "user": None}
    limit(request, "compute", config.COMPUTE_PER_MIN)
    session = None
    if (not horus_at or accounts.expired(horus_at)) and horus_rt:
        session = await accounts.refresh(horus_rt)
        horus_at = session["access"] if session else None
    who = await accounts.user(horus_at) if horus_at else None
    out = JSONResponse({"configured": True, "user": {"email": who["email"]} if who else None})
    return set_session(out, request, session) if session or not who else out


@app.post("/api/account/{action}", tags=["cuentas"])
async def account_enter(action: Literal["login", "signup"], body: Credentials, request: Request):
    limit(request, "auth", config.AUTH_PER_MIN)
    got = await accounts.enter(action, body.email.strip(), body.password, request.headers.get("origin"))
    if got.get("confirm"):
        return {"confirm": True, "user": None}
    return set_session(JSONResponse({"confirm": False, "user": {"email": got["email"]}}), request, got)


@app.delete("/api/account", tags=["cuentas"])
async def account_leave(request: Request, horus_at: str | None = Cookie(None)):
    if horus_at and accounts.configured():
        await accounts.logout(horus_at)
    return set_session(JSONResponse({"user": None}), request, None)


def signed(token: str | None) -> str:
    if not token or accounts.expired(token):
        raise HTTPException(401, "Entra en tu cuenta para usar el historial guardado.")
    return token


@app.get("/api/conversations", tags=["cuentas"])
async def conversations(horus_at: str | None = Cookie(None)):
    return {"conversations": await accounts.listing(signed(horus_at))}


@app.get("/api/conversations/{cid}", tags=["cuentas"])
async def conversation(cid: str, horus_at: str | None = Cookie(None)):
    found = await accounts.load(signed(horus_at), cid)
    if not found:
        raise HTTPException(404, "No existe esa conversación en tu cuenta.")
    return found


@app.put("/api/conversations/{cid}", tags=["cuentas"])
async def conversation_save(cid: str, body: Stored, request: Request, horus_at: str | None = Cookie(None)):
    limit(request, "compute", config.COMPUTE_PER_MIN)
    await accounts.save(signed(horus_at), cid, body.title, body.space, body.updated, body.body)
    return {"saved": True}


@app.delete("/api/conversations/{cid}", tags=["cuentas"])
async def conversation_delete(cid: str, horus_at: str | None = Cookie(None)):
    await accounts.remove(signed(horus_at), cid)
    return {"deleted": True}


# ---------------------------------------------------------------- projects in the account
def kept_versions(versions: list[KeptVersion], known: set[int]) -> list:
    """The versions the account does not have yet, each with the summary the engine gives now: a figure that came from a browser is never kept."""
    out = []
    for v in versions:
        if v.n not in known:
            spec = v.spec.model_dump()
            out.append({"n": v.n, "at": v.at, "note": v.note, "body": {"spec": spec, "origins": v.origins, "summary": projects.execute(spec, v.origins, light=True)["summary"]}})
    return out


@app.get("/api/account/projects", tags=["cuentas"])
async def account_projects(horus_at: str | None = Cookie(None)):
    return {"projects": await accounts.projects(signed(horus_at))}


@app.get("/api/account/projects/{pid}", tags=["cuentas"])
async def account_project(pid: str, horus_at: str | None = Cookie(None)):
    found = await accounts.project(signed(horus_at), pid)
    if not found:
        raise HTTPException(404, "No existe ese proyecto en tu cuenta.")
    return found


@app.put("/api/account/projects/{pid}", tags=["cuentas"])
async def account_project_save(pid: str, body: KeptProject, request: Request, horus_at: str | None = Cookie(None)):
    """Guarda si nadie guardó otro cambio desde la revisión «base». Si lo hubo, no escribe nada y responde saved: false."""
    limit(request, "compute", config.COMPUTE_PER_MIN)
    token = signed(horus_at)
    no_secrets(body.text)
    spec = body.spec.model_dump()
    brief.normal(spec)
    known = await accounts.project_known(token, pid) if body.base else set()
    new = await compute(kept_versions, body.versions, known)
    keep = {"created": body.created, "text": body.text, "spec": spec, "origins": body.origins, "progress": body.progress}
    rev = await accounts.project_save(token, pid, body.base, spec["name"].strip() or "Vivienda", body.version, body.updated, keep, new)
    return {"saved": rev > 0, "rev": rev}


@app.delete("/api/account/projects/{pid}", tags=["cuentas"])
async def account_project_delete(pid: str, horus_at: str | None = Cookie(None)):
    await accounts.project_remove(signed(horus_at), pid)
    return {"deleted": True}


# ---------------------------------------------------------------- operator
@app.get("/api/me", tags=["acceso"])
async def me(request: Request, authorization: str | None = Header(None), horus_at: str | None = Cookie(None)):
    if authorization:  # guesses are limited; a visitor without a token is not guessing
        limit(request, "auth", config.AUTH_PER_MIN)
    role, name = identify(authorization)
    why = chat_permission(role, bool(await member_of(horus_at)))
    return {"role": role, "name": name, "can_chat": why is None, "reason": why}


@app.get("/api/admin/overview", tags=["acceso"])
def overview(request: Request, authorization: str | None = Header(None)):
    need_operator(request, authorization)
    return {"limits": {"compute_per_min": config.COMPUTE_PER_MIN, "chat_per_min": config.CHAT_PER_MIN,
                       "chat_per_day": config.CHAT_PER_DAY, "chat_used_today": limiter.used("chat-day", 86400),
                       "tokens_per_day": config.TOKENS_PER_DAY, "chat_seconds": config.CHAT_SECONDS},
            "providers": chat.router().status(), "errors": store.errors(), "requests": list(traffic.recent)[::-1],
            "model_calls": [{k: r.get(k) for k in ("provider", "model", "status", "latency_ms", "tokens_in", "tokens_out")}
                            for r in chat.router().tracer.records[-30:]][::-1], "runs": store.history(None, True, 50),
            "infrastructure": {"serverless": config.SERVERLESS, "durable_history": config.DURABLE,
                               "allowed_origins": config.ORIGINS or ["mismo origen"]}}


@app.post("/api/admin/access", tags=["acceso"])
def access(body: AccessRequest, request: Request, authorization: str | None = Header(None)):
    """Firma un código de invitado con caducidad. Cambiar el token de operador los revoca todos."""
    need_operator(request, authorization)
    return issue(body.name, body.days)