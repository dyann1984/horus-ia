"""Model calls for HORUS: streamed Chat Completions with faithful message reconstruction.

Why streaming: the egress proxy closes a connection that transfers no bytes for
30 minutes, and reasoning models can think silently for a long time; a stream
keeps bytes flowing. All eleven sponsored models support tool calling with
streaming (docs/models.md). `HORUS_STREAM=0` falls back to one non-streamed call.

Provider-specific fields are preserved (Gemini thought signatures arrive in a
tool call's extra fields, Claude signed thinking blocks in `thinking_blocks`),
because Gemini refuses a tool call sent back without its signature.
Stream accumulation is adapted from Google's Apache-2.0 `custom-openai` sample.
"""
from __future__ import annotations

import os
import re
import secrets

CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length|exceed[^.]{0,40}(token|context)", re.I)
STREAM = os.environ.get("HORUS_STREAM", "1") != "0"
CALL_FIELDS = {"index", "id", "type", "function"}
FUNCTION_FIELDS = {"name", "arguments"}
DELTA_FIELDS = {"role", "content", "tool_calls", "function_call", "refusal", "audio", "annotations",
                "reasoning_content", "reasoning"}
# Message-level fields sent back to the model. Others that a gateway adds to a reply (LiteLLM's gpt-oss `channel`,
# `provider_specific_fields`, ...) are rejected as input by strict providers (HTTP 400, found in `kit check`'s MCP
# task); Gemini thought signatures live inside tool calls and are kept there.
ECHO_FIELDS = {"role", "content", "tool_calls", "reasoning_content", "thinking_blocks", "name", "refusal"}


class StreamCut(Exception):
    """The stream ended without a finish reason or reported a transient error: retry."""

    status_code = None


class StreamBadRequest(Exception):
    """The stream reported an invalid request (e.g. context overflow): do not retry unchanged."""

    status_code = 400
    body = None


def extra_fields(part, known) -> dict:
    fields = getattr(part, "model_extra", None) or {}
    return {k: v for k, v in fields.items() if k not in known and v is not None}


def merged(old, new, key: str = ""):
    if key == "thinking_blocks" and isinstance(new, list):
        return thinking_blocks(old if isinstance(old, list) else [], new)
    if isinstance(old, dict) and isinstance(new, dict):
        return {**old, **{k: merged(old.get(k), v, k) for k, v in new.items()}}
    if isinstance(old, list) and isinstance(new, list):
        return old + new
    return new


def thinking_blocks(blocks, new):
    out = [dict(b) for b in blocks]
    for b in new:
        if not isinstance(b, dict):
            continue
        last = out[-1] if out else None
        if (last is None or last.get("signature") or last.get("data") or b.get("data")
                or last.get("type") != b.get("type")):
            out.append(dict(b))
            continue
        last["thinking"] = (last.get("thinking") or "") + (b.get("thinking") or "")
        if b.get("signature"):
            last["signature"] = b["signature"]
    return out


def _signed(block) -> bool:
    return isinstance(block, dict) and bool(block.get("signature") or block.get("data"))


def visible(text: str) -> str:
    """Strips inline <think> blocks that some open models put in their content."""
    return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.S).strip()


class Reply:
    """One model reply, filled incrementally (so a timeout keeps the partial text)."""

    def __init__(self):
        self.text, self.reasoning, self.usage, self.finish = "", "", None, None
        self.extra: dict = {}
        self.calls: dict = {}
        self._by_index: dict = {}
        self._by_id: dict = {}
        self.whole = None  # a non-streamed message dict, kept as returned
        self.limits: dict = {}  # rate-limit headers of the response

    def add_call(self, part) -> None:
        index, call_id = getattr(part, "index", None), getattr(part, "id", None) or ""
        function = getattr(part, "function", None)
        key = self._by_index.get(index) if index is not None else None
        if key is not None and call_id and self.calls[key]["id"] not in ("", call_id):
            key = None
        if key is None and call_id:
            key = self._by_id.get(call_id)
        if key is None:
            key = len(self.calls)
            self.calls[key] = {"id": "", "name": "", "arguments": "", "extra": {}, "function_extra": {}}
        if index is not None:
            self._by_index[index] = key
        if call_id:
            self._by_id[call_id] = key
        call = self.calls[key]
        call["id"] = call["id"] or call_id
        call["name"] = call["name"] or ((getattr(function, "name", None) or "") if function else "")
        call["arguments"] += (getattr(function, "arguments", None) or "") if function else ""
        call["extra"] = merged(call["extra"], extra_fields(part, CALL_FIELDS))
        if function:
            call["function_extra"] = merged(call["function_extra"], extra_fields(function, FUNCTION_FIELDS))

    def message(self) -> dict:
        """The assistant turn to append to the conversation, provider fields included."""
        if self.whole is not None:
            return {k: v for k, v in self.whole.items() if k in ECHO_FIELDS}
        message = {**{k: v for k, v in self.extra.items() if k in ECHO_FIELDS},
                   "role": "assistant", "content": self.text or None}
        if self.calls:
            message["tool_calls"] = [
                {**c["extra"], "id": c["id"], "type": "function",
                 "function": {**c["function_extra"], "name": c["name"], "arguments": c["arguments"]}}
                for c in self.calls.values()]
        if self.reasoning:
            message["reasoning_content"] = self.reasoning
        if isinstance(message.get("thinking_blocks"), list):
            message["thinking_blocks"] = [b for b in message["thinking_blocks"] if _signed(b)]
        return message

    @property
    def tool_calls(self) -> list:
        return self.message().get("tool_calls") or []


def rate_limits(response) -> dict:
    """The provider's token limit and what is left of it, from the response headers ({} when it states none).

    LiteLLM gateways repeat the provider's headers with the prefix `llm_provider-`.
    """
    headers = getattr(response, "headers", None)
    out = {}
    for key in ("limit-tokens", "remaining-tokens", "remaining-requests"):
        for prefix in ("llm_provider-", ""):
            value = headers.get(f"{prefix}x-ratelimit-{key}") if headers is not None else None
            if value is not None and str(value).strip().isdigit():
                out[key] = int(value)
                break
    return out


async def complete(client, reply: Reply, *, stream: bool = STREAM, **request) -> Reply:
    """Runs one model call into `reply`. Raises StreamCut / StreamBadRequest / openai errors."""
    import openai  # imported here so pure modules and tests do not need the SDK

    if not stream:
        result = await client.chat.completions.create(**request)
        choice = result.choices[0]
        reply.usage, reply.finish = result.usage, choice.finish_reason
        reply.whole = choice.message.model_dump(exclude_none=True)
        reply.text = choice.message.content or ""
        return reply
    try:
        chunks = await client.chat.completions.create(stream=True, stream_options={"include_usage": True}, **request)
        reply.limits = rate_limits(getattr(chunks, "response", None))
        async for chunk in chunks:
            reply.usage = getattr(chunk, "usage", None) or reply.usage
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            delta = choice.delta
            reply.finish = choice.finish_reason or reply.finish
            if delta is None:
                continue
            reply.text += delta.content or ""
            reply.reasoning += getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None) or ""
            reply.extra = merged(reply.extra, extra_fields(delta, DELTA_FIELDS))
            for part in delta.tool_calls or []:
                reply.add_call(part)
    except openai.APIStatusError:
        raise
    except openai.APIError as exc:  # an error event inside the stream
        message = getattr(exc, "message", None) or str(exc)
        kind = {getattr(exc, "type", None), getattr(exc, "code", None)}
        if kind & {"invalid_request_error", "context_length_exceeded", "invalid_value"} or CONTEXT_FULL.search(message):
            error = StreamBadRequest(message)
            error.body = getattr(exc, "body", None)  # e.g. Groq's `failed_generation` for a malformed tool call
            raise error from exc
        raise StreamCut(f"stream error: {message[:200]}") from exc
    if reply.finish is None:
        raise StreamCut("the stream ended without a finish reason")
    for n, call in reply.calls.items():
        call["id"] = call["id"] or f"call_{n}_{secrets.token_hex(4)}"
        call["name"] = call["name"].split("<|")[0].strip()
    return reply
