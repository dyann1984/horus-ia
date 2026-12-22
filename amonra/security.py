"""AEGIS PRIME: roles, signed access codes, rate limits and bounds on what a request may ask for.

Roles
  visitor   deterministic calculations, document search and the live engine benchmark
  guest     visitor + model inference (a code signed by the operator, with an expiry date)
  operator  everything (HORUS_ADMIN_TOKEN)

Guest codes are stateless: they carry a name and an expiry and are signed with a key derived from the operator token,
so they work on a serverless host without a user database. Changing the operator token revokes every code.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import hmac
import json
import math
import re
import threading
import time

from amonra import config

VISITOR, GUEST, OPERATOR = "visitor", "guest", "operator"
RANK = {VISITOR: 0, GUEST: 1, OPERATOR: 2}
PREFIX = "ra1"


class TooMuch(ValueError):
    """The request is larger than the public service accepts."""


def _key() -> bytes | None:
    token = config.ADMIN_TOKEN
    if not token or len(token) < config.MIN_ADMIN_TOKEN:
        return None
    return hashlib.sha256(b"horus-ra guest codes\0" + token.encode()).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def issue(name: str, days: int, now: float | None = None) -> dict:
    key = _key()
    if key is None:
        raise PermissionError("operator access is not configured")
    expires = int((now or time.time()) + days * 86400)
    body = _b64(json.dumps({"n": name[:40], "e": expires}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(key, body.encode(), hashlib.sha256).digest())
    return {"code": f"{PREFIX}.{body}.{sig}", "name": name[:40], "expires": expires}


def identify(header: str | None, now: float | None = None) -> tuple[str, str]:
    """(role, name) of an Authorization header. An invalid credential is a visitor, never an error."""
    if not header or not header.startswith("Bearer ") or len(header) > 600:
        return VISITOR, ""
    token, key = header[7:].strip(), _key()
    if key is None:
        return VISITOR, ""
    if hmac.compare_digest(token.encode(), config.ADMIN_TOKEN.encode()):
        return OPERATOR, "operator"
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        return VISITOR, ""
    want = _b64(hmac.new(key, parts[1].encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(parts[2].encode(), want.encode()):
        return VISITOR, ""
    try:
        data = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        if int(data["e"]) < (now or time.time()):
            return VISITOR, ""
        return GUEST, str(data["n"])
    except (ValueError, KeyError, TypeError):
        return VISITOR, ""


class Limiter:
    """Sliding-window counters in memory (per instance), bounded in size."""

    def __init__(self, clock=time.monotonic, max_keys: int = 5000):
        self.clock, self.max_keys = clock, max_keys
        self.hits: collections.OrderedDict = collections.OrderedDict()
        self.lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> tuple[bool, int]:
        """(allowed, seconds to wait)."""
        now = self.clock()
        with self.lock:
            q = self.hits.setdefault(key, collections.deque())
            self.hits.move_to_end(key)
            while q and now - q[0] >= window:
                q.popleft()
            while len(self.hits) > self.max_keys:
                self.hits.popitem(last=False)
            if len(q) >= limit:
                return False, max(1, math.ceil(window - (now - q[0]))) if q else int(window)
            q.append(now)
            return True, 0

    def used(self, key: str, window: float) -> int:
        now = self.clock()
        with self.lock:
            return sum(1 for t in self.hits.get(key, ()) if now - t < window)


def bound(node, depth: int = 0) -> None:
    """Refuses inputs whose size could make one calculation expensive (dense solves grow with the cube)."""
    if depth > 8:
        raise TooMuch("the input is nested too deeply")
    if isinstance(node, (dict, list)):
        if len(node) > config.MAX_ITEMS:
            raise TooMuch(f"a list or object has {len(node)} entries; this service accepts up to {config.MAX_ITEMS}")
        for v in (node.values() if isinstance(node, dict) else node):
            bound(v, depth + 1)
    elif isinstance(node, str) and len(node) > 500:
        raise TooMuch("a text value is longer than 500 characters")


SESSION = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def session_key(raw: str | None) -> str | None:
    """Stored form of the browser's random session id: a hash, so the database holds no usable id."""
    return hashlib.sha256(raw.encode()).hexdigest()[:32] if raw and SESSION.match(raw) else None