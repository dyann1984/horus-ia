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
                 rpm=30, rpd=1000, priority=10, strip_reasoning=True, max_output_tokens=8192, notes="free tier; limits per model, organisation-wide"),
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


class _Health:
    def __init__(self):
        self.minute: list[float] = []
        self.day: list[float] = []
        self.failures = 0
        self.open_until = 0.0
        self.latency_ms: float | None = None

    def usable(self, p: Provider, now: float) -> bool:
        self.minute = [t for t in self.minute if now - t < 60]
        self.day = [t for t in self.day if now - t < 86400]
        return now >= self.open_until and len(self.minute) < p.rpm and len(self.day) < p.rpd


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
                 clock=time.monotonic):
        self.providers = sorted(providers if providers is not None else default_catalog(), key=lambda p: p.priority)
        self.budget = budget or Budget(max_usd=float(os.environ.get("HORUS_MAX_USD", "0") or 0))
        self.tracer = Tracer(trace_path)
        self.factory = factory or self._openai_client
        self.timeout, self.breaker_after, self.cooldown, self.clock = timeout, breaker_after, cooldown, clock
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
        return [p for p in self.providers if p.key() and self.budget.allows(p) and self.health[p.name].usable(p, now)]

    def status(self) -> list[dict]:
        now = self.clock()
        out = []
        for p in self.providers:
            h = self.health[p.name]
            out.append({"name": p.name, "model": p.model, "free": p.free, "configured": bool(p.key()),
                        "allowed_by_budget": self.budget.allows(p), "usable": h.usable(p, now),
                        "circuit_open": now < h.open_until, "requests_last_minute": len(h.minute),
                        "requests_today": len(h.day), "rpm": p.rpm, "rpd": p.rpd,
                        "latency_ms_ewma": None if h.latency_ms is None else round(h.latency_ms, 1),
                        "notes": p.notes})
        return out

    def _record(self, trace_id, p, req_hash, started, status, usage=None, error=None):
        tin = getattr(usage, "prompt_tokens", 0) or 0 if usage is not None else 0
        tout = getattr(usage, "completion_tokens", 0) or 0 if usage is not None else 0
        cost = p.cost(tin, tout)
        self.budget.tokens += tin + tout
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
        for p in self.eligible():
            if self.budget.tokens >= self.budget.max_tokens:
                raise BudgetExceeded("token budget for this run is used up")
            client = self._clients.get(p.name) or self._clients.setdefault(p.name, self.factory(p))
            h = self.health[p.name]
            now = self.clock()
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
            except asyncio.TimeoutError:
                self._fail(p)
                self._record(trace_id, p, req_hash, started, "timeout")
                tried.append(f"{p.name}: timeout")
                continue
            except Exception as exc:  # pylint: disable=broad-exception-caught
                status = getattr(exc, "status_code", None)
                if status == 400 and generation_glitch(exc):
                    status = 422  # model output glitch, not a bad request: let the harness sample again
                    exc = type("ToolUseFailed", (openai.APIError,), {"status_code": 503})(str(exc)[:300], request=None, body=None)
                retryable = status in RETRYABLE_STATUS or status == 422 or status is None and type(exc).__name__ in (
                    "APIConnectionError", "APITimeoutError", "ConnectionError", "OSError")
                self._record(trace_id, p, req_hash, started, f"error {status or type(exc).__name__}",
                             error=str(exc)[:120])
                if not retryable:
                    raise
                self._fail(p)
                wait = retry_after(exc)
                if status == 429 and wait:
                    h.open_until = max(h.open_until, self.clock() + min(wait, 300))
                tried.append(f"{p.name}: {status or type(exc).__name__}")
                last = exc
                continue
            if request.get("stream"):
                def done(usage, ok, p=p, started=started):
                    if not ok:
                        self._fail(p)
                    self._record(trace_id, p, req_hash, started, "ok" if ok else "stream cut", usage)
                return _StreamWrap(result, done)
            self._record(trace_id, p, req_hash, started, "ok", getattr(result, "usage", None))
            return result
        if last is not None and getattr(last, "status_code", None) is not None:
            raise last  # the harness knows how to wait on the provider's own 429/5xx
        raise NoProvider("no eligible provider" + (f" (tried {', '.join(tried)})" if tried else
                                                   ": none configured within the budget and rate limits"))
