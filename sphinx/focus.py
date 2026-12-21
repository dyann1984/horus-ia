"""Savings taken from OSIRIS (missions 012-013) that need neither its cycle nor the ANUBIS writers.

- `focus`: the PTAH catalogue describes the calculations closest to the task and names the others (all stay
  callable); `calculate_apu` is offered only when the task speaks of costs.
- `salvage_calls`: a tool call the provider could not parse is recovered from its copy of the reply when the
  arguments are readable, instead of paying for another sample.
- `PLAN_LIMIT`: a short plan, because the plan travels with every later request.
- `clip_result`: a long tool result is saved in the container and shown by its head and tail.
"""
from __future__ import annotations

import json
import re
import secrets

import taskbridge

PLAN_LIMIT = "\n\nKeep the plan short: at most 12 numbered steps, no restated task text."
CATALOG_DETAIL = 3
SPILL_DIR = "/tmp/horus_sphinx"  # nosec B108 - inside the per-task container, not on a shared host
COST_WORDS = re.compile(r"\bAPU\b|unit[- ]price|\bcost|\bprice|budget|precio|costo|presupuesto|\$|\bUSD\b|\bEUR\b", re.I)
WORD = re.compile(r"[a-z]{4,}")

GENERATION_FAILED = re.compile(r"failed to parse tool call|tool_use_failed|tool call validation failed|"
                               r"output_parse_failed|failed to call a function", re.I)
GENERATION_HINT = ("Your last tool call was rejected by the model provider: its arguments were not valid JSON. Send "
                   "the call again as one JSON object: escape quotes and newlines inside strings, and keep long file "
                   "contents short or write them in parts.")
HARMONY_CALL = re.compile(r"to=(?:functions\.)?([\w\-]+)[^\n<]*?(?:<\|constrain\|>\s*\w+)?\s*<\|message\|>(.*?)"
                          r"(?:<\|call\|>|<\|end\|>|<\|return\|>|$)", re.S)


def focus(engine, task: str) -> bool:
    """Shortens the catalogue of the task's PTAH engine; returns whether calculate_apu is worth offering."""
    if engine is not None:
        lines = engine.catalog().splitlines()
        if len(lines) > CATALOG_DETAIL:
            words = set(WORD.findall((task or "").lower()))
            scored = sorted(((len(words & set(WORD.findall(line.lower().replace("_", " ")))), -n)
                             for n, line in enumerate(lines)), reverse=True)
            keep = {-n for score, n in scored[:CATALOG_DETAIL] if score > 0}
            names = [line[2:].split(":", 1)[0] for n, line in enumerate(lines) if n not in keep]
            text = "\n".join(line for n, line in enumerate(lines) if n in keep)
            text += ("\n" if text else "") + "- also available (inputs on request): " + ", ".join(names)
            engine.catalog = lambda: text
    return bool(COST_WORDS.search(task or ""))


def failed_generation(exc) -> str:
    """The provider's copy of a reply it could not parse (Groq: error.failed_generation), or ''."""
    for err in (exc, getattr(exc, "__cause__", None)):
        body = getattr(err, "body", None)
        if isinstance(body, dict):
            body = body.get("error", body) if isinstance(body.get("error"), dict) else body
            text = body.get("failed_generation")
            if isinstance(text, str) and text:
                return text
    return ""


def lenient_object(text: str):
    """A JSON object from model text: raw newlines in strings allowed, fences and trailing text ignored."""
    text = re.sub(r"^```(?:json)?\s*|\s*```\s*$", "", (text or "").strip())
    start = text.find("{")
    if start < 0:
        return None
    try:
        value, _ = json.JSONDecoder(strict=False).raw_decode(text[start:])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def salvage_calls(text: str, names) -> dict:
    """Tool calls recoverable from an unparsed reply, as Reply.calls; {} unless every one of them is readable."""
    found = [(name, lenient_object(body)) for name, body in HARMONY_CALL.findall(text or "")]
    if not found:
        whole = lenient_object(text)
        items = whole.get("tool_calls") if isinstance(whole, dict) and isinstance(whole.get("tool_calls"), list) \
            else [whole] if whole else []
        for item in items:
            if isinstance(item, dict):
                fn = item.get("function") if isinstance(item.get("function"), dict) else item
                args = fn.get("arguments", fn.get("parameters"))
                found.append((fn.get("name"), lenient_object(args) if isinstance(args, str) else args))
    calls: dict = {}
    for name, args in found:
        if name not in names or not isinstance(args, dict):
            return {}
        calls[len(calls)] = {"id": f"call_{len(calls)}_{secrets.token_hex(4)}", "name": name,
                             "arguments": json.dumps(args, ensure_ascii=False), "extra": {}, "function_extra": {}}
    return calls


async def clip_result(session, text: str, limit: int, number: int) -> str:
    """A long tool result cut to its head and tail, with the full text saved in the container."""
    if len(text) <= limit:
        return text
    path = f"{SPILL_DIR}/result_{number:03d}.txt"
    try:
        await session.write_file(path, text)
        note = f"full output in {path}: use grep or sed on it"
    except taskbridge.Cancelled:
        raise
    except (taskbridge.TaskError, ValueError, OSError):
        note = "run a narrower command to see the rest"
    head, tail = limit * 2 // 3, limit // 3
    return f"{text[:head]}\n[... {len(text) - head - tail} characters cut; {note} ...]\n{text[-tail:]}"
