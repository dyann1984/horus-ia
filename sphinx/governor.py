"""Token governor: measures each request before it is sent and rebuilds it until it fits the per-minute limit.

Accounting. Groq refuses a request when `Requested` exceeds the tokens-per-minute limit. In the recorded runs
`Requested` was the prompt plus an allowance for the reply that never exceeded `max_completion_tokens` (826 prompt
tokens + 4096 = 4922 in one recorded request; varying figures for unchanged content in the pilot of 2026-12-21).
Groq does not document the rule, so the governor charges the upper bound: prompt + the whole
`max_completion_tokens`. The prompt counts the messages, the arguments of earlier tool calls and the tool
specifications.

The estimate has no tokenizer (the serve container has no internet access): it counts word pieces, digit groups
and symbols, and is corrected upwards with the prompt sizes the provider reports; it never goes below the plain estimate.

Rebuilding never edits the conversation: `fit` returns a reduced copy. In order: old tool results and written file
contents are cut, old turns become a record of what was run and written, role notes and then optional tools are left
out, and only then the task text is reduced to its requirement lines, with the full text kept in a file.
"""
from __future__ import annotations

import collections
import copy
import dataclasses
import hashlib
import json
import math
import os
import re
import time

WINDOW_SEC = 60.0
MARGIN = 0.10  # share of the limit never used
OUT_TARGET = 2000  # reply allowance the first reductions try to keep
OUT_FLOOR = 1000  # below this a reply (reasoning included) is not useful: the request is not sent
OUT_AMPLE = 4000  # reply allowance that is enough not to wait for a larger one
MIN_SCALE = 0.4
REQUEST_BASE = 90  # the provider's own system preamble (gpt-oss harmony format)
PER_MESSAGE = 8
PER_TOOL = 12
TOOL_SHARE = 0.75  # providers render tool schemas more compactly than their JSON (measured, see tests)

TOO_LARGE = re.compile(r"request too large|reduce your message size|request entity too large", re.I)
STATED = re.compile(r"\((\w+)\): Limit (\d+)(?:, Used (\d+))?, Requested (\d+)")
RETRY_IN = re.compile(r"try again in (?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?")
DAILY = re.compile(r"per day|\((?:TPD|RPD)\)", re.I)
PIECE = re.compile(r"[^\W\d_]+|\d+|\s+|[^\w\s]+|_+")
REQUIREMENT = re.compile(r"\d|`|\*\*|^\s*#|\b(?:must|shall|should|exactly|only|never|not|required?|deliver\w*|write|include|"
                         r"format|units?|columns?|sheets?|debe\w*|requisit\w*|entreg\w*|formato|unidad\w*)\b", re.I)


class RequestTooLarge(Exception):
    """The request cannot be reduced under the limit; it was not sent."""

    status_code = None


def estimate_text(text: str) -> int:
    """Conservative token count of a text (upper side of what BPE tokenizers give for prose, code and tables)."""
    n = 0
    for piece in PIECE.findall(text or ""):
        c = piece[0]
        size = len(piece)
        if c.isdigit():
            n += math.ceil(size / 3)
        elif c.isalpha():
            n += math.ceil(size / 6) if piece.isascii() else math.ceil(len(piece.encode("utf-8")) / 3)
        elif c.isspace():
            n += 0 if piece == " " else 1 + size // 16
        elif piece.isascii():
            n += math.ceil(size * 0.75) if size < 12 else 9 + size // 12
        else:
            n += len(piece.encode("utf-8")) // 2 + 1
    return n


def _content(value) -> str:
    return value if isinstance(value, str) else "" if value is None else json.dumps(value, ensure_ascii=False)


def estimate_message(message: dict, count=estimate_text) -> int:
    n = PER_MESSAGE + count(_content(message.get("content"))) + count(_content(message.get("reasoning_content")))
    for call in message.get("tool_calls") or []:
        fn = call.get("function") or {}
        n += PER_MESSAGE + count(fn.get("name") or "") + count(_content(fn.get("arguments")))
    return n


def estimate_prompt(messages, tools=None, count=estimate_text) -> int:
    n = REQUEST_BASE + sum(estimate_message(m, count) for m in messages)
    for spec in tools or []:
        n += PER_TOOL + math.ceil(TOOL_SHARE * count(json.dumps(spec, ensure_ascii=False)))
    return n


@dataclasses.dataclass
class Fitted:
    messages: list
    tools: list
    max_output: int
    prompt: int  # estimated, correction included
    steps: list

    @property
    def total(self) -> int:
        return self.prompt + self.max_output


def fingerprint(messages, tools, max_output) -> str:
    body = json.dumps([messages, tools, max_output], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()


# ------------------------------------------------------------------ reductions (all work on a private copy)
def _cut(text: str, head: int, tail: int) -> str:
    if len(text) <= head + tail + 80:
        return text
    return f"{text[:head]}\n[... {len(text) - head - tail} characters left out to fit the token limit ...]\n{text[-tail:] if tail else ''}"


def _groups(messages) -> list:
    """Index ranges of the turns after the system and task messages: an assistant turn with its tool results."""
    out, n = [], 2
    while n < len(messages):
        end = n + 1
        if messages[n].get("role") == "assistant":
            while end < len(messages) and messages[end].get("role") == "tool":
                end += 1
        out.append((n, end))
        n = end
    return out


def _shrink_arguments(call: dict, keep: int) -> None:
    fn = call.get("function") or {}
    raw = fn.get("arguments")
    if not isinstance(raw, str) or len(raw) <= keep:
        return
    try:
        args = json.loads(raw)
    except ValueError:
        args = {}
    if not isinstance(args, dict):
        args = {}
    share = max(60, keep // max(1, len(args)))
    fn["arguments"] = json.dumps({k: _cut(v, share, 0) if isinstance(v, str) else
                                  v if len(json.dumps(v, default=str)) <= share else "[left out]"
                                  for k, v in args.items()}, ensure_ascii=False)


def _shrink_old(messages, whole: int, head: int, tail: int) -> None:
    """Cuts results and call arguments of all but the newest `whole` turns."""
    groups = _groups(messages)
    for start, end in groups[:-whole] if whole else groups:
        for m in messages[start:end]:
            if m.get("role") == "tool":
                m["content"] = _cut(_content(m.get("content")), head, tail)
            elif m.get("role") == "assistant":
                m.pop("reasoning_content", None)
                for call in m.get("tool_calls") or []:
                    _shrink_arguments(call, head)


def _record_line(turn) -> list:
    lines = []
    results = {m.get("tool_call_id"): _content(m.get("content")) for m in turn if m.get("role") == "tool"}
    for m in turn:
        if m.get("role") != "assistant":
            continue
        for call in m.get("tool_calls") or []:
            fn = call.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                args = {}
            what = ""
            if isinstance(args, dict):
                what = str(args.get("path") or args.get("command") or args.get("calc") or args.get("query") or "")
            result = " ".join(results.get(call.get("id"), "").split())
            lines.append(f"- {fn.get('name')}: {' '.join(what.split())[:150]} -> {result[:220]}")
        if not m.get("tool_calls") and m.get("content"):
            lines.append("- note: " + " ".join(_content(m["content"]).split())[:200])
    return lines


RECORD_HEAD = "\n\n## Work already done in this session (shortened; run a command again to see its output)\n"


def _newest(messages, count: int) -> list:
    """The two first messages and about the last `count` others; the cut never separates a tool result from its call."""
    at = max(2, len(messages) - count)
    while at > 2 and messages[at].get("role") == "tool":
        at -= 1
    if at <= 2:
        return messages
    return messages[:2] + [{"role": "user", "content": f"[{at - 2} earlier messages were taken out to fit the token limit; the files "
                            "written so far are on disk]"}] + messages[at:]


def _fold_old(messages, whole: int, limit: int) -> list:
    """Replaces all but the newest `whole` tool turns by a record appended to the task message."""
    groups = _groups(messages)
    turns = [g for g in groups if messages[g[0]].get("role") == "assistant"]
    fold = set(turns[:-whole] if whole else turns)
    if not fold:
        return messages
    lines, kept = [], messages[:2]
    for g in groups:
        if g in fold:
            lines += _record_line(messages[g[0]:g[1]])
        else:
            kept += messages[g[0]:g[1]]
    if lines:
        # file writes first to survive: what exists on disk matters more than what was looked at
        size, chosen = 0, set()
        order = sorted(range(len(lines)), key=lambda n: (not re.match(r"- (?:write|edit)_file", lines[n]), -n))
        for n in order:
            if size + len(lines[n]) > limit:
                continue
            chosen.add(n)
            size += len(lines[n]) + 1
        left_out = len(lines) - len(chosen)
        text = RECORD_HEAD + "\n".join(lines[n] for n in sorted(chosen))
        if left_out:
            text += f"\n- ({left_out} earlier steps not listed)"
        kept[1] = {**kept[1], "content": _content(kept[1].get("content")) + text}
    return kept


def requirement_digest(task: str, limit_chars: int, path: str = "") -> str:
    """The task reduced to the lines that state requirements (numbers, names, formats, obligations), verbatim."""
    lines = task.splitlines()
    keep = [bool(REQUIREMENT.search(line)) for line in lines]
    out, skipped = [], 0
    for line, k in zip(lines, keep):
        if k:
            out.append(line)
        elif line.strip():
            skipped += 1
    text = "\n".join(out)
    where = f" The full task text is in {path}: read it there." if path else ""
    note = f"[Task text shortened to its requirement lines; {skipped} other lines left out.{where}]\n"
    if len(text) > limit_chars:
        cut = text[:limit_chars].rsplit("\n", 1)[0]
        rest = text[len(cut):].count("\n")
        text = cut + f"\n[... {rest} more requirement lines not shown: read them in {path or 'the task text'} before you deliver ...]"
    return note + text


# ------------------------------------------------------------------ the governor
WINDOW: collections.deque = collections.deque()  # (time, tokens) of this process: the limit is per account


FIRST_LIMIT = 8000  # assumed for the first request only, while the provider's limit is unknown
AMPLE = 200_000  # a stated limit from here up does not constrain single requests: the harness runs unrestricted
KNOWN: dict = {}  # {"limit": n} once this process has seen what the provider allows (0: no limit stated)


class Governor:
    """Token control for one task session.

    `limit` n: that many tokens per minute. 0: off until the provider states a limit in a refusal. None: taken from
    HORUS_TPM_LIMIT, where "auto" means that the provider decides: the first request is kept small, and its response
    headers tell the limit. A provider that states none, or an ample one, leaves the harness unrestricted.
    """

    def __init__(self, limit: int | None = None, margin: float = MARGIN, window=None, clock=time.monotonic):
        self.probing = False
        if limit is None:
            value = (os.environ.get("HORUS_TPM_LIMIT") or "0").strip().lower()
            if value == "auto":
                self.probing = "limit" not in KNOWN
                limit = KNOWN.get("limit", FIRST_LIMIT)
            else:
                limit = int(value)
        self.limit, self.margin, self.clock = max(0, limit), margin, clock
        self.window = WINDOW if window is None else window
        self.scale, self.correction = 1.0, 1.0
        self.ratios: collections.deque = collections.deque(maxlen=3)  # reported / estimated prompt tokens
        self.task, self.task_file = "", ""
        self.optional_text: list = []  # passages of the prompts that may be left out (role notes, plan)
        self.optional_tools = ("calculate_apu", "thoth_search", "ptah_calc")
        self.refused: set = set()
        self.hold_until = 0.0
        self._sizes: dict = {}  # text -> tokens, for this task only
        self.spent, self.budget = 0, 0  # tokens charged to this task, and what it may spend under a small limit
        self.waited = 0.0  # seconds spent waiting for a daily quota
        self.stats = {"requests": 0, "reduced": 0, "refusals": 0, "peak_total": 0, "paced_sec": 0.0}

    @property
    def on(self) -> bool:
        return self.limit > 0

    def learn(self, limits: dict) -> str:
        """The first answer of the provider settles the limit. Returns a line for the log, or ''."""
        if not self.probing:
            return ""
        self.probing = False
        stated = int(limits.get("limit-tokens") or 0)
        self.limit = stated if 0 < stated < AMPLE else 0
        KNOWN["limit"] = self.limit
        return (f"the provider allows {stated} tokens per minute: requests are fitted to it" if self.limit else
                f"the provider states {'an ample token limit' if stated else 'no token limit'}: full capability")

    @property
    def ceiling(self) -> int:
        """Most tokens (prompt + reply allowance) one request may ask for."""
        return int(self.limit * (1 - self.margin) * self.scale)

    def prompt_tokens(self, messages, tools) -> int:
        return math.ceil(estimate_prompt(messages, tools, self._count) * self.correction)

    def _count(self, text: str) -> int:
        n = self._sizes.get(text)
        if n is None:
            n = self._sizes[text] = estimate_text(text)
        return n

    def charge(self, usage=None, lost: int = 0) -> None:
        """Counts what a call cost. Cached prompt tokens are not charged by the provider's limits; lost calls are."""
        if usage is not None:
            details = getattr(usage, "prompt_tokens_details", None)
            lost = (getattr(usage, "prompt_tokens", 0) or 0) + (getattr(usage, "completion_tokens", 0) or 0)
            cached = getattr(details, "cached_tokens", 0)
            lost -= cached if isinstance(cached, int) else 0
        self.spent += max(0, lost)

    def share(self) -> float:
        """How much of the task's budget is spent (0 without a small limit)."""
        return self.spent / self.budget if self.on and self.budget else 0.0

    # -------------------------------------------------------------- building
    def fit(self, messages, tools, max_output: int) -> Fitted:
        """A copy of the request that fits, or RequestTooLarge. A refused request is never returned again."""
        while True:
            try:
                fitted = self._fit(messages, tools, max_output)
            except RequestTooLarge:
                if not self.probing:
                    raise
                # the limit is only assumed so far: ask the provider with the whole request
                fitted = Fitted(messages, list(tools or []), max_output, self.prompt_tokens(messages, tools), [])
            if fingerprint(fitted.messages, fitted.tools, fitted.max_output) not in self.refused:
                self.stats["requests"] += 1
                self.stats["reduced"] += bool(fitted.steps)
                self.stats["peak_total"] = max(self.stats["peak_total"], fitted.total)
                return fitted
            self._tighten(0.85)

    def _fit(self, messages, tools, max_output) -> Fitted:
        tools = list(tools or [])
        if not self.on:
            return Fitted(messages, tools, max_output, self.prompt_tokens(messages, tools), [])
        steps: list = []
        work = messages

        def done(allowance):
            prompt = self.prompt_tokens(work, tools)
            room = self.ceiling - prompt
            if room < min(allowance, max_output):
                return None
            return Fitted(work, tools, min(max_output, room), prompt, steps)

        target = int(OUT_TARGET * min(1.0, self.scale))
        result = done(target)
        if result:
            return result
        source = copy.deepcopy(messages)

        def rebuild(whole, head, tail, fold, newest):
            m = copy.deepcopy(source)
            if fold is not None:
                m = _fold_old(m, whole, fold)
            _shrink_old(m, whole, head, tail)
            if newest:  # the newest results too
                for x in m[2:]:
                    if x.get("role") == "tool":
                        x["content"] = _cut(_content(x.get("content")), newest, newest // 3)
                    for call in x.get("tool_calls") or []:
                        _shrink_arguments(call, newest)
            return m

        for name, args in (("old results cut", (3, 500, 200, None, 0)),
                           ("older results cut", (1, 300, 100, None, 0)),
                           ("old turns recorded", (3, 500, 200, 1600, 2400)),
                           ("older turns recorded", (1, 300, 100, 1400, 2400))):
            work = rebuild(*args)
            steps = [name]
            result = done(target)
            if result:
                return result
        for passage in self.optional_text:
            changed = False
            for x in work[:2]:
                if passage and isinstance(x.get("content"), str) and passage in x["content"]:
                    x["content"] = x["content"].replace(passage, "[left out to fit the token limit]")
                    changed = True
            if changed:
                steps = steps + ["role notes left out"]
                result = done(target)
                if result:
                    return result
        for x in work[2:]:  # the full result is in a file of the container; the tools have no substitute
            if x.get("role") == "tool":
                x["content"] = _cut(_content(x.get("content")), 1200, 300)
        steps = steps + ["newest results shortened"]
        result = done(target) or done(OUT_FLOOR)
        if result:  # a shorter reply is better than a request without its specialist tools
            return result
        for tool in self.optional_tools:
            rest = [t for t in tools if (t.get("function") or {}).get("name") != tool]
            if len(rest) < len(tools):
                tools = rest
                steps = steps + [f"tool {tool} left out"]
                result = done(target)
                if result:
                    return result
        result = done(OUT_FLOOR)
        if result:
            return result
        # Last: the newest results cut hard, long user notes cut, and the task reduced to its requirement lines.
        for name, newest, share in (("newest results cut", 1200, None), ("task reduced to requirements", 900, 0.75),
                                    ("task reduced to requirements", 600, 0.5), ("task reduced to requirements", 400, 0.3)):
            trimmed = copy.deepcopy(work)
            for x in trimmed[2:]:
                if x.get("role") == "tool":
                    x["content"] = _cut(_content(x.get("content")), newest, newest // 4)
                elif x.get("role") == "user" and isinstance(x.get("content"), str):
                    x["content"] = _cut(x["content"], newest, newest // 4)
                elif isinstance(x.get("content"), str):
                    x["content"] = _cut(x["content"], newest, newest // 4)
                for call in x.get("tool_calls") or []:
                    _shrink_arguments(call, newest)
            if share and self.task and isinstance(trimmed[1].get("content"), str) and self.task in trimmed[1]["content"]:
                brief = requirement_digest(self.task, int(self.ceiling * share * 2.5), self.task_file)
                if len(brief) < len(self.task):
                    trimmed[1]["content"] = trimmed[1]["content"].replace(self.task, brief)
            keep, work = work, trimmed
            result = done(OUT_FLOOR)
            if result:
                result.steps = steps + [name]
                return result
            work = keep
        # Mission 025: one turn cut to 400 characters still counts, and there can be forty. First the older messages go, then the
        # middle of the first message (the facts; the documents are still in the container). Better than ending the work.
        # Never while the limit is only assumed: then the provider is asked with the whole request first.
        whole = trimmed
        for count in () if self.probing else (12, 6, 2):
            work = _newest(whole, count)
            result = done(OUT_FLOOR)
            if result:
                result.steps = steps + [f"only the newest {count} messages kept"]
                return result
        first = _content(work[1].get("content")) if len(work) > 1 else ""
        for size in () if self.probing else (9000, 6500, 4500, 3000):
            if size < 0.25 * len(first):
                break  # what is left would not be the task any more
            work = work[:1] + [{**work[1], "content": _cut(first, size // 2, size // 2)}] + work[2:] if first else work
            result = done(OUT_FLOOR)
            if result:
                result.steps = steps + ["only the newest messages kept", "the first message cut in its middle"]
                return result
        raise RequestTooLarge(f"the request needs {self.prompt_tokens(work, tools)} prompt tokens (estimate) and at most "
                              f"{self.ceiling} are allowed per request; it was not sent")

    # -------------------------------------------------------------- pacing
    def used(self) -> int:
        """Tokens still charged against the limit. Groq refills it continuously, limit/60 per second: its headers of
        2026-12-21 gave 0.659 s for 88 tokens, 2.512 s for 335 and 12.502 s for 1667."""
        now, rate = self.clock(), self.limit / WINDOW_SEC
        while self.window and self.window[0][0] <= now - 10 * WINDOW_SEC:
            self.window.popleft()
        level, last = 0.0, self.window[0][0] if self.window else now
        for at, n in self.window:
            level = max(0.0, level - (at - last) * rate) + n
            last = at
        return math.ceil(max(0.0, level - (now - last) * rate))

    def wait_for(self, total: int) -> float:
        """Seconds until `total` more tokens fit under the limit."""
        if not self.on:
            return 0.0
        held = max(0.0, self.hold_until - self.clock())
        used = self.used()
        over = used + total - int(self.limit * (1 - self.margin / 2))
        if over <= 0 or not used:
            return held
        return max(held, min(over, used) * WINDOW_SEC / self.limit + 0.25)

    def hurry(self, fitted: Fitted) -> None:
        """Asks for a shorter reply when that lets the request go now and still leaves room for a long one."""
        if self.on and self.hold_until <= self.clock():
            room = int(self.limit * (1 - self.margin / 2)) - self.used() - fitted.prompt
            if OUT_AMPLE <= room < fitted.max_output:
                fitted.max_output = room

    def reserve(self, total: int):
        """Books the request's full allowance; `settle` replaces it by what was used."""
        entry = [self.clock(), total]
        if self.on:
            self.window.append(entry)
        return entry

    def settle(self, entry, usage=None, estimated_prompt: int = 0) -> None:
        if usage is None:
            return  # unknown use (cut stream, timeout): the reservation stands
        prompt = getattr(usage, "prompt_tokens", 0) or 0
        entry[1] = prompt + (getattr(usage, "completion_tokens", 0) or 0)
        if prompt and estimated_prompt:
            # the highest of the last counts: one odd figure (Groq once reported twice the tokens) does not stay
            self.ratios.append(prompt * self.correction / estimated_prompt)
            top = max(self.ratios)
            self.correction = min(2.0, top * 1.03) if top > 1 else 1.0

    def release(self, entry) -> None:
        entry[1] = 0  # refused before running: nothing was used

    # -------------------------------------------------------------- refusals
    def _tighten(self, factor: float) -> None:
        self.scale *= factor
        if self.scale < MIN_SCALE:
            raise RequestTooLarge("the provider keeps refusing the reduced request; it is not sent again")

    def refusal(self, fitted: Fitted, error: str) -> bool:
        """Records a refusal for size. True: build a smaller request; False: no smaller useful one exists."""
        self.stats["refusals"] += 1
        self.refused.add(fingerprint(fitted.messages, fitted.tools, fitted.max_output))
        m = STATED.search(error or "")
        limit, requested = (int(m.group(2)), int(m.group(4))) if m else (0, 0)
        self.probing = False
        if limit and m.group(1).upper() == "TPM":
            self.limit = min(self.limit, limit) if self.on else limit
        elif not self.on:
            self.limit = max(1, int(fitted.total * 0.9))
        KNOWN["limit"] = self.limit
        factor = 0.85
        if limit and requested > limit:
            factor = max(0.6, min(0.9, 0.95 * limit / requested))
        try:
            self._tighten(factor)
        except RequestTooLarge:
            return False
        return True

    def note_wait(self, error: str) -> float:
        """Seconds a rate-limit reply asks to wait (0: not stated)."""
        m = RETRY_IN.search(error or "")
        if not m or not any(m.groups()):
            return 0.0
        wait = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + float((m.group(3) or "0").rstrip(".") or 0)
        self.hold_until = max(self.hold_until, self.clock() + wait)
        return wait
