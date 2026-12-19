"""Provider abstraction for HORUS outside the competition protocol (PHOENIX CLOUD V1).

`RouterClient` looks like `openai.AsyncOpenAI` to the harness (it has `.chat.completions.create`),
so HORUS runs on any OpenAI-compatible provider without changing its core: `harness.set_client(RouterClient(...))`.

It is NEVER used for official PLE runs: there the evaluator supplies the model endpoint and the
entry must use the declared google-cloud model (docs/rules.md). `serve.py` does not import this module.

Guarantees:
- Spending: a provider with a non-zero price is used only if the budget allows it; the default budget is
  0 USD, so only providers marked free are eligible. Unknown prices count as paid.
- Secrets: API keys are read from environment variables at call time, never stored, logged or traced.
- Limits: per-provider requests-per-minute and per-day counters, per-job token cap, call timeout.
- V4 PHARAOH: proactive token-per-minute pacing (waits for room instead of collecting 429s), limits learned
  from 429 bodies, daily quota detected and reported at once (not retried), per-provider concurrency cap.
- Recovery: on 429 / 5xx / timeout / connection errors the next eligible provider is tried; a provider that
  fails repeatedly is skipped for a cool-down (circuit breaker).
- Traceability: one JSON line per attempt (trace id, provider, model, latency, tokens, cost, status, a hash of
  the request), never the prompt or the reply.
"""
from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import os
import re
import time
import uuid

import openai

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}


@dataclasses.dataclass
class Provider:
    name: str
    base_url: str
    key_env: str  # environment variable holding the API key ("" = no key needed)
    model: str
    usd_in_per_mtok: float | None = 0.0  # None = unknown, treated as paid
    usd_out_per_mtok: float | None = 0.0
    rpm: int = 20
    rpd: int = 50
    priority: int = 100  # lower first
    notes: str = ""
    strip_reasoning: bool = False  # drop provider-specific reasoning fields from replayed assistant turns
    max_output_tokens: int | None = None  # cap on max_completion_tokens (free tiers count it against TPM)
    tpm: int | None = None  # tokens per minute (None = not paced); replaced by the limit a 429 body states
    tpd: int | None = None  # tokens per day
    max_concurrency: int = 2
    requires_env: str = ""  # an extra switch that must be "1" (paid routes)

    @property
    def free(self) -> bool:
        return self.usd_in_per_mtok == 0 and self.usd_out_per_mtok == 0

    def key(self) -> str | None:
        return os.environ.get(self.key_env) if self.key_env else "none"

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        if not self.free and (self.usd_in_per_mtok is None or self.usd_out_per_mtok is None):
            return float("inf")
        return (tokens_in * (self.usd_in_per_mtok or 0) + tokens_out * (self.usd_out_per_mtok or 0)) / 1e6


def default_catalog() -> list[Provider]:
    """Free routes checked on 2026-12-18 (limits vary by model and change; see HORUS_CLOUD_ARCHITECTURE.md).

    Models are placeholders to be confirmed in each console: override with HORUS_<NAME>_MODEL.
    """
    cat = [
        Provider("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b",
                 rpm=30, rpd=1000, tpm=8000, tpd=200000, priority=10, strip_reasoning=True, max_output_tokens=8192,
                 notes="free tier; limits per model, organisation-wide (TPM/TPD from the console table, corrected "
                       "at run time by the limits stated in 429 replies)"),
        Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "openai/gpt-oss-120b:free",
                 rpm=20, rpd=50, priority=20, strip_reasoning=True, max_output_tokens=8192, notes=":free models only; 50 requests/day without purchased credits"),
        Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY",
                 "gemini-flash-latest", rpm=10, rpd=250, priority=30,
                 notes="AI Studio free tier (no billing); free-tier prompts may be used to improve Google "
                       "products: internal tests only, never hidden-task data; not the PLE google-cloud route"),
        Provider("hf","https://router.huggingface.co/v1", "HF_TOKEN", "openai/gpt-oss-120b",
                 usd_in_per_mtok=None, usd_out_per_mtok=None, rpm=10, rpd=100, priority=90,
                 notes="free monthly credit under 0.10 USD; per-token price varies: treated as paid"),
        Provider("local", os.environ.get("HORUS_LOCAL_BASE_URL", "http://127.0.0.1:11434/v1"), "HORUS_LOCAL_BASE_URL",
                 "qwen3:8b", rpm=60, rpd=100000, priority=50,
                 notes="self-hosted OpenAI-compatible server; enabled only when HORUS_LOCAL_BASE_URL is set"),
        Provider("vertex", os.environ.get("MODEL_PROXY_URL", ""), "MODEL_PROXY_KEY", "google-cloud/gemini-4-argon",
                 usd_in_per_mtok=None, usd_out_per_mtok=None, rpm=30, rpd=5000, priority=60,
                 requires_env="HORUS_ENABLE_VERTEX",
                 notes="PLE kit model proxy on a billed Google Cloud project (Vertex AI); prepared, not active: "
                       "price unknown here, so it counts as paid and a 0 USD budget blocks it; it also needs "
                       "HORUS_ENABLE_VERTEX=1"),
    ]
    for p in cat:
        p.model = os.environ.get(f"HORUS_{p.name.upper()}_MODEL", p.model)
    enabled = os.environ.get("HORUS_PROVIDERS")
    if enabled:
        names = [n.strip() for n in enabled.split(",") if n.strip()]
        cat = [p for p in cat if p.name in names]
    return cat


class BudgetExceeded(openai.APIError):
    """Spending or token cap reached: not retried (the harness delivers what exists)."""
    status_code = 402

    def __init__(self, message):
        super().__init__(message, request=None, body=None)


class NoProvider(openai.APIError):
    """No provider can take the call right now (limits, circuit open): the harness retries after a wait."""
    status_code = 503

    def __init__(self, message):
        super().__init__(message, request=None, body=None)


MESSAGE_KEYS = {"role", "content", "tool_calls", "tool_call_id", "name"}


def sanitize(messages: list, strip: bool) -> list:
    """Messages without provider-specific extras (e.g. reasoning_content, thinking blocks) another API rejects."""
    if not strip:
        return messages
    out = []
    for m in messages:
        m2 = {k: v for k, v in m.items() if k in MESSAGE_KEYS}
        if isinstance(m2.get("content"), list):  # cache_control blocks -> plain text
            m2["content"] = "".join(b.get("text", "") for b in m2["content"] if isinstance(b, dict))
        if m2.get("tool_calls"):
            m2["tool_calls"] = [{"id": c.get("id"), "type": "function",
                                 "function": {"name": c["function"].get("name"),
                                              "arguments": c["function"].get("arguments") or "{}"}}
                                for c in m2["tool_calls"]]
        out.append(m2)
    return out


class QuotaExhausted(openai.APIError):
    """The provider's daily quota is used up: retrying within the task cannot help, so it is not retried."""
    status_code = 402

    def __init__(self, message):
        super().__init__(message, request=None, body=None)


LIMIT_TEXT = re.compile(r"on (tokens|requests) per (minute|day) \((\w+)\): Limit (\d+), Used (\d+), Requested (\d+)")
TRY_AGAIN = re.compile(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?")


def stated_limit(text: str):
    """(kind, limit, used, requested, wait_seconds) from a 429 body such as Groq's, or None."""
    m = LIMIT_TEXT.search(text or "")
    if not m:
        return None
    w = TRY_AGAIN.search(text)
    wait = None
    if w and any(w.groups()):
        wait = int(w.group(1) or 0) * 3600 + int(w.group(2) or 0) * 60 + float(w.group(3) or 0)
    return m.group(3).upper(), int(m.group(4)), int(m.group(5)), int(m.group(6)), wait


def error_text(exc) -> str:
    """Short, redacted error for the trace that keeps the limit statement of a 429."""
    text = str(exc)
    m = LIMIT_TEXT.search(text)
    head = text[:120]
    if m and m.group(0) not in head:
        head = f"{head} ... {m.group(0)}"
    return ORG_ID.sub("org_[redacted]", head)


def estimate_tokens(request: dict) -> int:
    """Rough prompt size (4 characters per token) plus the output allowance the provider counts."""
    body = json.dumps({"m": request.get("messages"), "t": request.get("tools")}, default=str)
    out = request.get("max_completion_tokens") or request.get("max_tokens") or 1024
    return len(body) // 4 + min(int(out), 2048)


GLITCH = re.compile(r"tool_use_failed|failed to parse tool call|failed to call a function", re.I)
ORG_ID = re.compile(r"\borg_[A-Za-z0-9]+")


def generation_glitch(exc) -> bool:
    """A malformed tool call produced by the model (Groq: tool_use_failed): sampling again usually fixes it."""
    return bool(GLITCH.search(f"{getattr(exc, 'code', '')} {getattr(exc, 'message', '')} {exc}"))


def retry_after(exc) -> float | None:
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) or {}
    try:
        return float(headers.get("retry-after"))
    except (TypeError, ValueError):
        return None


@dataclasses.dataclass
class Budget:
    max_usd: float = 0.0
    max_tokens: int = 2_000_000
    spent_usd: float = 0.0
    tokens: int = 0

    def allows(self, provider: Provider) -> bool:
        if self.tokens >= self.max_tokens:
            return False
        return provider.free or (provider.usd_in_per_mtok is not None and self.spent_usd < self.max_usd)


class Tracer:
    def __init__(self, path: str | None):
        self.path = path
        self.records: list[dict] = []

    def write(self, record: dict) -> None:
        self.records.append(record)
        self.records = self.records[-500:]
        if self.path:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")


def request_hash(request: dict) -> str:
    body = json.dumps({k: v for k, v in request.items() if k != "model"}, sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()[:16]


class AdaptiveLimit:
    """V5 AMUN: concurrency limit that adapts to the provider's quota (additive increase, multiplicative decrease).

    A 429 halves the number of calls allowed in flight (never below 1); every `grow_after` successes in a row
    allow one more, up to the provider's max_concurrency. acquire()/release() work like a semaphore's.
    """

    def __init__(self, cap: int, grow_after: int = 5):
        self.cap, self.limit, self.active, self.grow_after = max(1, cap), max(1, cap), 0, grow_after
        self.streak, self.decreases, self.increases = 0, 0, 0
        self._cond: asyncio.Condition | None = None

    def _c(self) -> asyncio.Condition:
        if self._cond is None:
            self._cond = asyncio.Condition()
        return self._cond

    async def acquire(self) -> None:
        async with self._c():
            await self._c().wait_for(lambda: self.active < self.limit)
            self.active += 1

    def release(self) -> None:
        self.active = max(0, self.active - 1)
        cond = self._cond
        if cond is not None:
            async def _notify():
                async with cond:
                    cond.notify_all()
            try:
                asyncio.get_running_loop().create_task(_notify())
            except RuntimeError:
                pass

    def on_ok(self) -> None:
        self.streak += 1
        if self.streak >= self.grow_after and self.limit < self.cap:
            self.limit, self.streak = self.limit + 1, 0
            self.increases += 1

    def on_throttle(self) -> None:
        self.streak = 0
        if self.limit > 1:
            self.limit = max(1, self.limit // 2)
            self.decreases += 1


class _Health:
    def __init__(self):
        self.minute: list[float] = []
        self.day: list[float] = []
        self.failures = 0
        self.open_until = 0.0
        self.latency_ms: float | None = None
        self.tokens: list[tuple[float, int]] = []  # (time, tokens) of recent calls, for TPM/TPD pacing
        self.exhausted_until = 0.0  # daily quota used up
        self.sem: AdaptiveLimit | None = None
        self.paced_s = 0.0

    def tokens_in(self, now: float, window: float) -> int:
        return sum(n for t, n in self.tokens if now - t < window and n > 0)

    def usable(self, p: Provider, now: float) -> bool:
        self.minute = [t for t in self.minute if now - t < 60]
        self.day = [t for t in self.day if now - t < 86400]
        self.tokens = [(t, n) for t, n in self.tokens if now - t < 86400]
        if p.tpd and self.tokens_in(now, 86400) >= p.tpd:
            return False
        return now >= max(self.open_until, self.exhausted_until) and len(self.minute) < p.rpm and len(self.day) < p.rpd


class _StreamWrap:
    """Passes the provider's stream through, recording usage and outcome when it ends."""

    def __init__(self, inner, done):
        self.inner, self.done, self.usage = inner, done, None

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        ok = False
        try:
            async for chunk in self.inner:
                self.usage = getattr(chunk, "usage", None) or self.usage
                yield chunk
            ok = True
        except openai.APIError as exc:
            if generation_glitch(exc):
                from horus_llm import StreamCut  # retried by the harness with the same request
                raise StreamCut(f"provider could not parse the model's tool call: {str(exc)[:120]}") from exc
            raise
        finally:
            self.done(self.usage, ok)


class RouterClient:
    """Drop-in for `openai.AsyncOpenAI` in the harness, routing over a provider catalogue."""

    def __init__(self, providers=None, budget: Budget | None = None, trace_path: str | None = None,
                 factory=None, timeout: float = 600, breaker_after: int = 3, cooldown: float = 120,
                 clock=time.monotonic, sleep=asyncio.sleep, max_pace: float = 65.0):
        self.providers = sorted(providers if providers is not None else default_catalog(), key=lambda p: p.priority)
        self.budget = budget or Budget(max_usd=float(os.environ.get("HORUS_MAX_USD", "0") or 0))
        self.tracer = Tracer(trace_path)
        self.factory = factory or self._openai_client
        self.timeout, self.breaker_after, self.cooldown, self.clock = timeout, breaker_after, cooldown, clock
        self.sleep, self.max_pace = sleep, max_pace
        self.health = {p.name: _Health() for p in self.providers}
        self._clients: dict = {}
        self.chat = type("Chat", (), {})()
        self.chat.completions = type("Completions", (), {})()
        self.chat.completions.create = self.create

    def _openai_client(self, provider: Provider):
        import openai  # optional dependency here; tests inject a factory
        return openai.AsyncOpenAI(base_url=provider.base_url, api_key=provider.key(), max_retries=0,
                                  timeout=self.timeout)

    def eligible(self) -> list[Provider]:
        now = self.clock()
        return [p for p in self.providers if p.key() and (not p.requires_env or os.environ.get(p.requires_env) == "1")
                and self.budget.allows(p) and self.health[p.name].usable(p, now)]

    def _pace(self, p: Provider, need: int) -> float | None:
        """Seconds to wait until the provider's TPM window has room for `need` tokens (None: not within max_pace)."""
        if not p.tpm:
            return 0.0
        h, now = self.health[p.name], self.clock()
        need = min(need, p.tpm)  # one oversized call: wait for an empty window, then let the provider decide
        recent = sorted((t, abs(n)) for t, n in h.tokens if now - t < 60)
        used = sum(n for _, n in recent)
        if used + need <= p.tpm:
            return 0.0
        for t, n in recent:  # the window frees up as old calls age out
            used -= n
            if used + need <= p.tpm:
                wait = 60 - (now - t) + 0.5
                return wait if wait <= self.max_pace else None
        return None

    def _learn(self, p: Provider, exc) -> None:
        """Adopts the limit a 429 body states; a daily limit closes the provider until it resets."""
        info = stated_limit(str(exc))
        if not info:
            return
        kind, limit, _used, _requested, wait = info
        h, now = self.health[p.name], self.clock()
        if kind == "TPM":
            p.tpm = limit
        elif kind == "RPM":
            p.rpm = limit
        elif kind in ("TPD", "RPD"):
            if kind == "TPD":
                p.tpd = limit
            else:
                p.rpd = limit
            h.exhausted_until = now + (wait if wait else 3600)

    def status(self) -> list[dict]:
        now = self.clock()
        out = []
        for p in self.providers:
            h = self.health[p.name]
            out.append({"name": p.name, "model": p.model, "free": p.free, "configured": bool(p.key()),
                        "allowed_by_budget": self.budget.allows(p), "usable": h.usable(p, now),
                        "circuit_open": now < h.open_until, "requests_last_minute": len(h.minute),
                        "requests_today": len(h.day), "rpm": p.rpm, "rpd": p.rpd, "tpm": p.tpm, "tpd": p.tpd,
                        "tokens_last_minute": h.tokens_in(now, 60), "tokens_today": h.tokens_in(now, 86400),
                        "quota_exhausted": now < h.exhausted_until, "paced_seconds": round(h.paced_s, 1),
                        "concurrency_limit": h.sem.limit if h.sem else p.max_concurrency,
                        "concurrency_changes": {"down": h.sem.decreases, "up": h.sem.increases} if h.sem else None,
                        "latency_ms_ewma": None if h.latency_ms is None else round(h.latency_ms, 1),
                        "notes": p.notes})
        return out

    def _record(self, trace_id, p, req_hash, started, status, usage=None, error=None):
        tin = getattr(usage, "prompt_tokens", 0) or 0 if usage is not None else 0
        tout = getattr(usage, "completion_tokens", 0) or 0 if usage is not None else 0
        cost = p.cost(tin, tout)
        self.budget.tokens += tin + tout
        h0 = self.health[p.name]
        res = [k for k, (_, n) in enumerate(h0.tokens) if n < 0]
        if res:  # replace this call's reservation with the real count (none if the call failed)
            k = res[0]
            if tin + tout or status == "ok":
                h0.tokens[k] = (h0.tokens[k][0], tin + tout)
            else:
                h0.tokens.pop(k)
        elif tin + tout:
            h0.tokens.append((self.clock(), tin + tout))
        if cost != float("inf"):
            self.budget.spent_usd += cost
        latency = (self.clock() - started) * 1000
        h = self.health[p.name]
        if status == "ok":
            h.failures = 0
            h.latency_ms = latency if h.latency_ms is None else 0.7 * h.latency_ms + 0.3 * latency
        self.tracer.write({"ts": time.time(), "trace_id": trace_id, "provider": p.name, "model": p.model,
                           "status": status, "latency_ms": round(latency, 1), "tokens_in": tin, "tokens_out": tout,
                           "cost_usd": None if cost == float("inf") else round(cost, 6), "request": req_hash,
                           "error": ORG_ID.sub("org_[redacted]", error) if error else error})

    def _fail(self, p):
        h = self.health[p.name]
        h.failures += 1
        if h.failures >= self.breaker_after:
            h.open_until = self.clock() + self.cooldown

    async def create(self, **request):
        trace_id = uuid.uuid4().hex[:12]
        req_hash = request_hash(request)
        tried, last = [], None
        est = estimate_tokens(request)
        for p in self.eligible():
            if self.budget.tokens >= self.budget.max_tokens:
                raise BudgetExceeded("token budget for this run is used up")
            client = self._clients.get(p.name) or self._clients.setdefault(p.name, self.factory(p))
            h = self.health[p.name]
            wait = self._pace(p, est)
            if wait is None:
                tried.append(f"{p.name}: token-per-minute window full")
                continue
            if wait > 0:
                h.paced_s += wait
                await self.sleep(wait)
            if h.sem is None:
                h.sem = AdaptiveLimit(p.max_concurrency)
            await h.sem.acquire()
            now = self.clock()
            h.tokens.append((now, -est))  # reservation, replaced by the real count in _record
            h.minute.append(now)
            h.day.append(now)
            started = now
            req = {**request, "model": p.model, "messages": sanitize(request.get("messages", []), p.strip_reasoning)}
            if p.max_output_tokens:
                for k in ("max_completion_tokens", "max_tokens"):
                    if k in req:
                        req[k] = min(req[k], p.max_output_tokens)
            try:
                result = await asyncio.wait_for(client.chat.completions.create(**req), self.timeout)
            except asyncio.CancelledError:
                h.sem.release()  # the harness gave up on this call (its own deadline)
                raise
            except asyncio.TimeoutError:
                h.sem.release()
                self._fail(p)
                self._record(trace_id, p, req_hash, started, "timeout")
                tried.append(f"{p.name}: timeout")
                continue
            except Exception as exc:  # pylint: disable=broad-exception-caught
                h.sem.release()
                status = getattr(exc, "status_code", None)
                if status == 400 and generation_glitch(exc):
                    status = 422  # model output glitch, not a bad request: let the harness sample again
                    exc = type("ToolUseFailed", (openai.APIError,), {"status_code": 503})(str(exc)[:300], request=None, body=None)
                retryable = status in RETRYABLE_STATUS or status == 422 or status is None and type(exc).__name__ in (
                    "APIConnectionError", "APITimeoutError", "ConnectionError", "OSError")
                self._record(trace_id, p, req_hash, started, f"error {status or type(exc).__name__}",
                             error=error_text(exc))
                if not retryable:
                    raise
                self._fail(p)
                wait = retry_after(exc)
                if status == 429:
                    h.sem.on_throttle()
                    self._learn(p, exc)
                    if h.exhausted_until > self.clock():
                        tried.append(f"{p.name}: daily quota used up")
                        last = QuotaExhausted(f"{p.name}: daily quota used up ({error_text(exc)})")
                        continue
                if status == 429 and wait:
                    h.open_until = max(h.open_until, self.clock() + min(wait, 300))
                tried.append(f"{p.name}: {status or type(exc).__name__}")
                last = exc
                continue
            if request.get("stream"):
                def done(usage, ok, p=p, started=started, h=h):
                    h.sem.release()
                    if not ok:
                        self._fail(p)
                    self._record(trace_id, p, req_hash, started, "ok" if ok else "stream cut", usage)
                return _StreamWrap(result, done)
            h.sem.release()
            h.sem.on_ok()
            self._record(trace_id, p, req_hash, started, "ok", getattr(result, "usage", None))
            return result
        if last is not None and getattr(last, "status_code", None) is not None:
            raise last  # the harness knows how to wait on the provider's own 429/5xx
        raise NoProvider("no eligible provider" + (f" (tried {', '.join(tried)})" if tried else
                                                   ": none configured within the budget and rate limits"))
