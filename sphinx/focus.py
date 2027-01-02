"""Savings taken from OSIRIS (missions 012-013) that need neither its cycle nor the ANUBIS writers.

- `nearest`: the PTAH calculations closest to the task, named first in the short schema (all stay callable).
- `needs_apu`: `calculate_apu` is offered under a limit only when the task speaks of costs.
- `salvage_calls`: a tool call the provider could not parse is recovered from its copy of the reply when the
  arguments are readable, instead of paying for another sample.
- `PLAN_LIMIT`: a short plan, because the plan travels with every later request.
- `clip_result`: a long tool result is saved in the container and shown by its head and tail.
- `Pages`: a long document is shown in parts, the next one each time it is opened again.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets

import taskbridge

PLAN_LIMIT = "\n\nKeep the plan short: at most 12 numbered steps, no restated task text."
SCRIPT_LIMIT = ("\n\nTo run a script do not call a tool: reply with exactly one fenced ```python or ```bash block and nothing else. "
                "HORUS runs it and returns its output. At most 90 lines a block: build a long document in parts, and save after "
                "each part. The budget is small, so write a complete first version of the deliverable early, then improve it.")
CATALOG_DETAIL = 3
SPILL_DIR = "/tmp/horus_sphinx"  # nosec B108 - inside the per-task container, not on a shared host
COST_WORDS = re.compile(r"\bAPU\b|unit[- ]price|\bcost|\bprice|budget|precio|costo|presupuesto|\$|\bUSD\b|\bEUR\b", re.I)
WORD = re.compile(r"[a-z]{4,}")

GENERATION_FAILED = re.compile(r"failed to parse tool call|tool_use_failed|tool call validation failed|"
                               r"output_parse_failed|failed to call a function|"
                               r"model called \S+ tool which was not enabled|attempted to call tool", re.I)
WRONG_TOOL = re.compile(r"was not enabled|attempted to call tool", re.I)  # readable, but not a tool offered here
GENERATION_HINT = ("Your last tool call was rejected by the model provider: the tool does not exist or its arguments were not valid JSON. Send "
                   "the call again as one JSON object: escape quotes and newlines inside strings, and keep long file "
                   "contents short or write them in parts. Call only the tools offered here; run Python with python or bash.")
# Mission 022: 17 of the 22 lost calls of the second pilot were scripts whose JSON quoting broke. From the second failure
# in a row the model is asked for a plain code block, which needs no quoting, and HORUS runs it.
FENCE_HINT = ("Your tool calls keep arriving as invalid JSON. For this step do not call a tool: reply with exactly one fenced "
              "code block, ```python or ```bash, and nothing after it. HORUS runs it in the task container and gives you the "
              "output. Keep it under 80 lines.")
FENCE = re.compile(r"```(python|py|bash|sh)[ \t]*\r?\n(.*?)(?:\r?\n```|\Z)", re.S | re.I)
HARMONY_CALL = re.compile(r"to=(?:functions\.)?([\w\-]+)[^\n<]*?(?:<\|constrain\|>\s*\w+)?\s*<\|message\|>(.*?)"
                          r"(?:<\|call\|>|<\|end\|>|<\|return\|>|$)", re.S)


def nearest(engine, task: str) -> list:
    """Names of the calculations whose description shares most words with the task, best first."""
    if engine is None:
        return []
    words = set(WORD.findall((task or "").lower()))
    scored = [(len(words & set(WORD.findall(line.lower().replace("_", " ")))), -n, line[2:].split(":", 1)[0])
              for n, line in enumerate(engine.catalog().splitlines())]
    return [name for score, _, name in sorted(scored, reverse=True)[:CATALOG_DETAIL] if score > 0]


def needs_apu(task: str) -> bool:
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


def plain_name(name) -> str:
    """gpt-oss sometimes calls `functions/bash` or `functions.bash`."""
    return re.sub(r"^functions[./]", "", name or "")


def fenced_call(text: str, names) -> dict:
    """The first code block of a reply as a tool call, in Reply.calls form; {} without one."""
    m = FENCE.search(text or "")
    if not m or not m.group(2).strip():
        return {}
    name, key = ("python", "code") if m.group(1).lower().startswith("py") else ("bash", "command")
    if name not in names:
        return {}
    return {0: {"id": f"call_0_{secrets.token_hex(4)}", "name": name, "arguments": json.dumps({key: m.group(2)}, ensure_ascii=False),
                "extra": {}, "function_extra": {}}}


OPEN_FENCE = re.compile(r"```(python|py|bash|sh)[ \t]*\r?\n((?:(?!\r?\n```).)*)\Z", re.S | re.I)
CONTINUE_CODE = ("Your code block reached the length limit of one reply and was NOT run. Continue it exactly where it stopped, in one "
                 "code block of the same kind. Do not repeat what you already wrote and do not start again; HORUS joins the parts.")


def open_block(text: str) -> str:
    """The code block a reply ends in without closing it (with its opening line), or ''."""
    m = OPEN_FENCE.search(text or "")
    return m.group(0) if m and m.group(2).strip() else ""


def join_block(begun: str, more: str) -> str:
    """A code block cut by the length limit and the reply that continues it, as one block; '' when that reply is something else."""
    m = FENCE.search(more or "")
    body = m.group(2) if m else ""
    if not body.strip():
        return ""
    head, code = begun.split("\n", 1)
    first = [x for x in code.splitlines() if x.strip()][:2]
    if len(first) == 2 and [x for x in body.splitlines() if x.strip()][:2] == first:
        code = ""  # it started again: the new version counts
    for n in range(min(len(body), len(code), 400), 3, -1):  # the line it was cut in, or the last ones, written once more
        if code.endswith(body[:n]):
            body = body[n:]
            break
    return head + "\n" + code + body + ("" if open_block(more) else "\n```")


def bare_block(text: str) -> bool:
    """The reply is a code block to run, not an answer that quotes code."""
    m = FENCE.search(text or "")
    return bool(m) and len((text or "").strip()) - len(m.group(0)) < 400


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
    found = [(name, lenient_object(body) or ({"code": body} if name == "python" and body.strip() else None))
             for name, body in HARMONY_CALL.findall(text or "")]  # gpt-oss writes python calls as bare code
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


class Pages:
    """Long results in parts: asking again for the same text shows its next unseen part, not the same start.

    Mission 023: in the first official run one 14.5 kB report was opened five times under a small token limit. Each
    time the model got the same head and tail, never the middle, and the daily quota ended before any deliverable.
    """

    def __init__(self):
        self.next: dict = {}  # hash of the text -> where the unseen part starts

    async def show(self, session, text: str, limit: int, number: int, document: bool = False) -> str:
        if len(text) <= limit:
            return text
        size = limit * 3 // 2
        key = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
        start = self.next.get(key)
        if start is None and not document:
            self.next[key] = limit * 2 // 3  # the head that clip_result shows
            return await clip_result(session, text, limit, number)
        start = start or 0
        if start >= len(text):
            start = 0
        end = min(len(text), start + size)
        if end < len(text):  # end at a line break when one is near
            line = text.rfind("\n", start + size * 3 // 4, end)
            end = line + 1 if line > 0 else end
        self.next[key] = end
        more = ("make the same call again for the next part" if end < len(text) else "this was the last part")
        return f"[characters {start + 1}-{end} of {len(text)}; {more}]\n{text[start:end]}"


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
