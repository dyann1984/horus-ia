"""AMUN deterministic per-task cache of model calls.

Within one task, a request identical to an earlier one (same model, messages, tools and parameters, compared
by the SHA-256 of their canonical JSON) returns the stored response instead of calling the model again. The
cache lives only as long as the task: nothing carries over between tasks or benchmark runs, so measurements
are never replayed. Hits and misses are counted.
"""
from __future__ import annotations

import hashlib
import json


def key(request: dict) -> str:
    return hashlib.sha256(json.dumps(request, sort_keys=True, default=str).encode()).hexdigest()


class TaskCache:
    def __init__(self, create):
        self._create, self._store = create, {}
        self.hits = self.misses = 0

    async def create(self, **request):
        if request.get("stream"):
            return await self._create(**request)
        k = key(request)
        if k in self._store:
            self.hits += 1
            return self._store[k]
        self.misses += 1
        res = await self._create(**request)
        self._store[k] = res
        return res
