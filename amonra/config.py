"""Settings, read from the environment once. Secrets are never returned by the API or logged."""
from __future__ import annotations

import os
import tempfile


def _int(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


SERVERLESS = bool(os.environ.get("VERCEL"))
DATA_DIR = os.environ.get("HORUS_RA_DATA") or os.path.join(tempfile.gettempdir(), "horus-ra")
# On a serverless host every instance has its own temporary disk: history kept there is not durable.
DURABLE = bool(os.environ.get("HORUS_RA_DATA")) and not SERVERLESS
TRUST_PROXY = SERVERLESS or os.environ.get("HORUS_TRUST_PROXY") == "1"
ORIGINS = [o.strip() for o in os.environ.get("HORUS_ALLOWED_ORIGINS", "").split(",") if o.strip() and o.strip() != "*"]

ADMIN_TOKEN = os.environ.get("HORUS_ADMIN_TOKEN") or None
MIN_ADMIN_TOKEN = 24  # a shorter operator token is refused at start-up
PUBLIC_CHAT = os.environ.get("HORUS_PUBLIC_CHAT") == "1"

MAX_BODY = _int("HORUS_MAX_BODY", 4_000_000)
MAX_CALC_BYTES = 32_000
MAX_ITEMS = 60  # entries in any list or object of a calculation: bounds the work one request can ask for
MAX_DOCS = 6
MAX_DOC_BYTES = 2_500_000
MAX_PROMPT = 6_000

COMPUTE_PER_MIN = _int("HORUS_COMPUTE_PER_MIN", 60)
CHAT_PER_MIN = _int("HORUS_CHAT_PER_MIN", 6)
BENCH_PER_MIN = _int("HORUS_BENCH_PER_MIN", 4)
AUTH_PER_MIN = 10
MEMBER_CHAT_PER_DAY = _int("HORUS_MEMBER_CHAT_PER_DAY", 15)  # model messages per signed-in person; counted in Supabase
CHAT_PER_DAY = _int("HORUS_CHAT_PER_DAY", 80)       # per instance, all visitors together
TOKENS_PER_DAY = _int("HORUS_TOKENS_PER_DAY", 100_000)  # per instance; below the provider's own free quota
CHAT_SECONDS = _int("HORUS_CHAT_SECONDS", 110)
CHAT_CONCURRENCY = 2
COMPUTE_WORKERS = 4