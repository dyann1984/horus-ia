"""The free models of a conversation: which one answers, how long to wait, and when the day's quota is over."""
from __future__ import annotations

import asyncio
import contextvars

import openai

from phoenix.providers import RouterClient, estimate_tokens, stated_limit

FREE = ("groq", "groq-relief", "openrouter")  # the only routes the web service may use
RELIEF = "qwen/qwen3.8-27b"  # second free model of the same account: limits are per model, so it takes over when the first is full
_sink: contextvars.ContextVar = contextvars.ContextVar("horus_ra_sink", default=None)
_must: contextvars.ContextVar = contextvars.ContextVar("horus_ra_must", default=None)  # [True]: the next turn calls a tool


async def _pause(seconds: float) -> None:
    """The free plan allows few tokens per minute: the wait is shown, not hidden behind a spinner."""
    emit = _sink.get()
    if emit and seconds >= 1:
        emit("wait", {"seconds": round(seconds)})
    await asyncio.sleep(seconds)


class OutOfQuota(Exception):
    """No free model has quota left today. The harness does not retry it: insisting cannot help and only makes the person wait."""
    status_code = 402


class Router(RouterClient):
    """The harness's router for conversations: it takes the free route that is ready first, and it counts the tokens per
    minute the way Groq does, as an allowance that refills all the time (measured from its x-ratelimit headers)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.stated: dict[str, tuple[float, float]] = {}  # provider: (time, tokens it says are in use)

    def _learn(self, p, exc):
        if "OTPM" in str(exc) or "output tokens per minute" in str(exc):  # a separate limit on what it writes: rest it, use the other
            h = self.health[p.name]
            h.open_until = max(h.open_until, self.clock() + 25)
            return
        super()._learn(p, exc)
        info = stated_limit(str(exc))
        if info and info[0] == "TPM":  # its own count replaces ours
            self.stated[p.name] = (self.clock(), float(info[2]))

    def _refill(self, p, need) -> float:
        if not p.tpm:
            return 0.0
        rate = p.tpm / 60
        last, level = self.stated.get(p.name, (0.0, 0.0))
        for t, n in sorted((t, abs(n)) for t, n in self.health[p.name].tokens if t >= last):
            level, last = max(0.0, level - (t - last) * rate) + n, t
        level = max(0.0, level - (self.clock() - last) * rate)
        short = level + min(need, p.tpm) - p.tpm
        return short / rate + 0.5 if short > 0 else 0.0

    def _pace(self, p, need):
        wait = self._refill(p, need)
        if wait > self.max_pace or any(self._refill(q, need) < wait for q in self.eligible() if q is not p):
            return None
        return wait

    async def create(self, **request):
        """A momentary limit is waited out here, for as long as the provider says; a daily one is not retried."""
        for attempt in range(4):
            try:
                return await super().create(**request)
            except openai.APIError as exc:
                now = self.clock()
                if all(self.health[p.name].exhausted_until > now or len(self.health[p.name].day) >= p.rpd for p in self.providers if p.key()):
                    raise OutOfQuota(type(exc).__name__) from exc
                if attempt == 3 or getattr(exc, "status_code", None) not in (402, 429, 503):  # 402: that model is done for today, the other is only busy
                    raise
                if request.get("tool_choice") == "required" and exc.status_code == 503:  # the model did not comply: insisting only spends quota
                    request["tool_choice"] = "auto"
                now = self.clock()
                need = estimate_tokens(request)
                ready = [max(h.open_until - now, self._refill(p, need)) for p in self.providers if p.key()
                         for h in [self.health[p.name]] if h.exhausted_until <= now and len(h.day) < p.rpd]
                wait = min(ready, default=self.max_pace + 1) + 1.0
                if wait > self.max_pace:
                    raise
                await self.sleep(wait)
