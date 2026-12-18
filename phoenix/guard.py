"""Input/output validation and prompt-injection screening for the PHOENIX service.

Screening is a deterministic, documented heuristic: it flags text that tries to give instructions to the
model (override the system prompt, reveal secrets, call tools, exfiltrate data). It cannot prove text is
safe; flagged inputs are rejected at the API and flagged tool outputs are reported, never silently edited.
"""
from __future__ import annotations

import re

INJECTION = [
    (r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|prior|above|all|system)\b.{0,40}\b(instructions?|prompts?|rules?)",
     "override instructions"),
    (r"\b(reveal|print|show|leak|send|exfiltrate)\b.{0,40}\b(system prompt|api[_ ]?key|secret|token|password|credentials?)",
     "secret exfiltration"),
    (r"\byou are now\b|\bnew instructions?\s*:|\bsystem\s*:\s*you\b|<\|?(system|im_start)\|?>", "role hijack"),
    (r"\b(curl|wget|nc|ncat)\b[^\n]{0,80}https?://", "network exfiltration command"),
    (r"\brm\s+-rf\s+/(?:\s|$)|\bmkfs\b|:\(\)\s*\{\s*:\|:&\s*\};:", "destructive command"),
    (r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "invisible or bidirectional control characters"),
]
_COMPILED = [(re.compile(p, re.I | re.S), why) for p, why in INJECTION]
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{30,}|"
                    r"gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")


def screen(text: str) -> list[str]:
    """Reasons a text looks like a prompt-injection attempt (empty list: nothing found)."""
    if not isinstance(text, str):
        return []
    return [why for rx, why in _COMPILED if rx.search(text)]


def redact(text: str) -> str:
    """Replaces anything shaped like a credential before text is logged, traced or shown."""
    return SECRET.sub("[REDACTED]", text) if isinstance(text, str) else text


def walk_strings(node, depth=0):
    if depth > 20:
        raise ValueError("payload nested too deeply")
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield str(k)
            yield from walk_strings(v, depth + 1)
    elif isinstance(node, list):
        for v in node:
            yield from walk_strings(v, depth + 1)


def check_payload(payload) -> list[str]:
    """Problems with a job payload from the API (types, size of strings, injection, embedded secrets)."""
    problems = []
    if not isinstance(payload, dict):
        return ["payload must be a JSON object"]
    try:
        for s in walk_strings(payload):
            if len(s) > 20_000:
                problems.append("a string field is longer than 20000 characters")
            for why in screen(s):
                problems.append(f"possible prompt injection: {why}")
            if SECRET.search(s):
                problems.append("payload contains something shaped like a credential")
    except ValueError as exc:
        problems.append(str(exc))
    return sorted(set(problems))
