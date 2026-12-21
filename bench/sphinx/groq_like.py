"""A stand-in for Groq's free tier: counts tokens per request and per minute, and refuses like it does.

No network and no model. Time is virtual, so a simulated hour takes milliseconds. The refusal text is the one
recorded in the pilot of 2026-12-21, with the gateway's 429 in place of the provider's 413.
"""
from __future__ import annotations

import copy
import os
import sys
import types

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tests")]

from fakes import ScriptedModel, status_error  # noqa: E402

LIMIT = 8000


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept = 0.0

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        seconds = max(0.0, seconds)
        self.now += seconds
        self.slept += seconds


class GroqLike(ScriptedModel):
    """Plays `script`, but only for requests the token accounting lets through.

    `count(messages, tools)` gives the prompt tokens. `allowance`: reply tokens charged in advance, at most
    `max_completion_tokens`; None charges all of it (the strictest reading of the refusals on record)."""

    def __init__(self, script, clock, count, allowance=None, limit=LIMIT, reply_tokens=400,
                 headers=None):
        super().__init__(script)
        self.clock, self.count, self.allowance, self.limit = clock, count, allowance, limit
        self.reply_tokens, self.headers = reply_tokens, headers
        self.log = []  # (time, prompt, requested, outcome)
        self.used = []  # (time, tokens)
        self.refused = []

    async def create(self, **request):
        prompt = self.count(request["messages"], request.get("tools"))
        cap = request.get("max_completion_tokens") or 4096
        requested = prompt + (cap if self.allowance is None else min(cap, self.allowance))
        now = self.clock()
        level, last = 0.0, now  # a bucket that refills continuously, as Groq's headers show
        for t, n in self.used:
            level, last = max(0.0, level - max(0.0, t - last) * self.limit / 60) + n, t
        in_minute = int(max(0.0, level - (now - last) * self.limit / 60))
        if requested > self.limit:
            self.log.append((now, prompt, requested, "too large"))
            self.refused.append(copy.deepcopy(request))
            raise status_error(429, "litellm.RateLimitError: GroqException - Request too large for model on tokens per "
                               f"minute (TPM): Limit {self.limit}, Requested {requested}, please reduce your message "
                               "size and try again.")
        if in_minute + requested > self.limit:
            self.log.append((now, prompt, requested, "minute full"))
            raise status_error(429, f"Rate limit reached on tokens per minute (TPM): Limit {self.limit}, Used "
                               f"{in_minute}, Requested {requested}. Please try again in 20s.")
        self.log.append((now, prompt, requested, "ok"))
        self.used.append((now, prompt + min(cap, self.reply_tokens)))
        result = await super().create(**request)
        for chunk in getattr(result, "_chunks", []):  # report the use this double counted
            if getattr(chunk, "usage", None):
                chunk.usage.prompt_tokens, chunk.usage.completion_tokens = prompt, min(cap, self.reply_tokens)
        if self.headers:
            result.response = types.SimpleNamespace(headers=self.headers)
        return result

    def outcomes(self):
        out = {}
        for *_, o in self.log:
            out[o] = out.get(o, 0) + 1
        return out
