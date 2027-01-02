"""Test doubles: a scripted streaming model, an in-memory task session, a mock MCP server.

Synthetic only: no network, no real model, no benchmark task content.
"""
from __future__ import annotations

import asyncio
import base64
import copy
import hashlib
import json
import os
import re
import shlex
import time

os.environ.setdefault("MODEL_NAME", "gemini-4-argon")

import openai  # noqa: E402
from openai.types.chat import ChatCompletion, ChatCompletionChunk  # noqa: E402

import taskbridge  # noqa: E402


# ---------------------------------------------------------------- model
class _Stub:
    def __init__(self, status=None):
        self.status_code = status
        self.headers = {}
        self.request = None


def status_error(status: int, message: str = "error"):
    cls = {400: openai.BadRequestError, 429: openai.RateLimitError, 500: openai.InternalServerError}.get(
        status, openai.APIStatusError)
    return cls(message, response=_Stub(status), body=None)


def connection_error():
    return openai.APIConnectionError(message="connection dropped", request=None)


def step(text="", calls=(), finish=None, error=None, extra_content=None, cut_stream=False, delay=0.0, usage=True):
    """One scripted model reply. calls: (name, arguments) with arguments a dict or raw string."""
    return {"text": text, "calls": list(calls), "finish": finish, "error": error, "extra": extra_content,
            "cut": cut_stream, "delay": delay, "usage": usage}


def _chunk(delta=None, finish=None, usage=None):
    data = {"id": "c", "object": "chat.completion.chunk", "created": 0, "model": "fake", "choices": []}
    if delta is not None or finish is not None:
        data["choices"] = [{"index": 0, "delta": delta or {}, "finish_reason": finish}]
    if usage:
        data["usage"] = usage
    return ChatCompletionChunk.model_validate(data)


class _Stream:
    def __init__(self, chunks, delay, fail_after=None):
        self._chunks, self._delay, self._fail = chunks, delay, fail_after

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for i, c in enumerate(self._chunks):
            if self._delay:
                await asyncio.sleep(self._delay)
            if self._fail is not None and i == self._fail:
                raise openai.APIError("upstream reset", request=None, body=None)
            yield c


class ScriptedModel:
    """Plays `script` in order. An entry may be a step dict or a callable(request) -> step dict."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.chat = self
        self.completions = self

    async def create(self, **request):
        self.requests.append(copy.deepcopy(request))  # a snapshot: the harness keeps mutating its lists
        if not self.script:
            raise AssertionError("the model script is exhausted")
        spec = self.script.pop(0)
        if callable(spec):
            spec = spec(request)
        if spec.get("error") is not None:
            raise spec["error"]
        finish = spec["finish"] or ("tool_calls" if spec["calls"] else "stop")
        if not request.get("stream"):
            message = {"role": "assistant", "content": spec["text"] or None}
            if spec["calls"]:
                message["tool_calls"] = [{"id": f"t{i}", "type": "function", "function": {
                    "name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}}
                    for i, (n, a) in enumerate(spec["calls"])]
            return ChatCompletion.model_validate({
                "id": "x", "object": "chat.completion", "created": 0, "model": "fake",
                "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})
        chunks = [_chunk({"role": "assistant"})]
        text = spec["text"]
        for i in range(0, len(text), 7):  # fragment the text like a real stream
            chunks.append(_chunk({"content": text[i:i + 7]}))
        for i, (name, args) in enumerate(spec["calls"]):
            raw = args if isinstance(args, str) else json.dumps(args)
            head = {"index": i, "id": f"call{len(self.requests)}_{i}", "type": "function",
                    "function": {"name": name, "arguments": raw[: len(raw) // 2]}}
            if spec["extra"] is not None:
                head["extra_content"] = spec["extra"]
            chunks.append(_chunk({"tool_calls": [head]}))
            chunks.append(_chunk({"tool_calls": [{"index": i, "function": {"arguments": raw[len(raw) // 2:]}}]}))
        if not spec["cut"]:
            chunks.append(_chunk({}, finish))
        if spec["usage"]:
            chunks.append(_chunk(usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
                                        "prompt_tokens_details": {"cached_tokens": 40}}))
        return _Stream(chunks, spec["delay"])


# ---------------------------------------------------------------- MCP server
class MockMCP:
    """Streamable-HTTP MCP server double answering the JSON-RPC the harness sends."""

    def __init__(self, tools, handlers=None, page=50, sse=False, fail_init=False, slow=0.0):
        self.tools, self.handlers = tools, handlers or {}
        self.page, self.sse, self.fail_init, self.slow = page, sse, fail_init, slow
        self.calls = []

    async def handle(self, headers, body: bytes):
        msg = json.loads(body)
        method, mid = msg.get("method"), msg.get("id")
        if method == "initialize" and self.fail_init:
            return 500, {}, b"boom"
        if mid is None:
            return 202, {}, b""
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "mock", "version": "1"}}
        elif method == "tools/list":
            start = int((msg.get("params") or {}).get("cursor") or 0)
            result = {"tools": self.tools[start:start + self.page]}
            if start + self.page < len(self.tools):
                result["nextCursor"] = str(start + self.page)
        elif method == "tools/call":
            params = msg["params"]
            self.calls.append((params["name"], params["arguments"]))
            if self.slow:
                await asyncio.sleep(self.slow)
            handler = self.handlers.get(params["name"])
            result = handler(params["arguments"]) if handler else {"content": [{"type": "text", "text": "ok"}]}
        else:
            return 200, {"content-type": "application/json"}, json.dumps(
                {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "no method"}}).encode()
        payload = json.dumps({"jsonrpc": "2.0", "id": mid, "result": result})
        if self.sse:
            return 200, {"content-type": "text/event-stream", "mcp-session-id": "s1"}, \
                f"event: message\ndata: {payload}\n\n".encode()
        return 200, {"content-type": "application/json", "mcp-session-id": "s1"}, payload.encode()


def mcp_tool(name, description="", props=None, required=(), read_only=None, extra_schema=None):
    schema = {"type": "object", "properties": props or {}, "required": list(required)}
    schema.update(extra_schema or {})
    tool = {"name": name, "description": description, "inputSchema": schema}
    if read_only is not None:
        tool["annotations"] = {"readOnlyHint": read_only}
    return tool


# ---------------------------------------------------------------- session
class FakeSession:
    """In-memory stand-in for taskbridge.Session, with the same method signatures."""

    def __init__(self, instruction="Synthetic task.", files=None, mcp=None, timeout=None, workdir="/app"):
        self.instruction, self.workdir = instruction, workdir
        self.fs = dict(files or {})
        self.mcp = mcp or {}
        self.mcp_servers = [{"name": n, "url": f"http://127.0.0.1:8000/{n}/", "transport": "streamable-http"}
                            for n in self.mcp]
        self.deadline = None if timeout is None else time.monotonic() + timeout
        self.final_message = ""
        self.logs, self.usages, self.execs = [], [], []
        self.exec_hook = None
        self.modified = set()  # paths changed during the task (for the deliverable discovery find)

    def time_left(self):
        return None if self.deadline is None else self.deadline - time.monotonic()

    async def log(self, text):
        self.logs.append(text)

    async def usage(self, model, input_tokens=0, output_tokens=0, cache_read_tokens=0):
        self.usages.append((model, input_tokens, output_tokens, cache_read_tokens))

    def _abs(self, path):
        return path if path.startswith("/") else f"{self.workdir.rstrip('/')}/{path}"

    async def exec(self, command, timeout_sec=120):
        self.execs.append((command, timeout_sec))
        if self.exec_hook:
            hooked = self.exec_hook(command, timeout_sec)
            if hooked is not None:
                return hooked
        if command.startswith("find ."):
            out = "\n".join(f"{len(v)}\t./{k[len(self.workdir) + 1:]}" for k, v in self.fs.items()
                            if k.startswith(self.workdir + "/"))
            return {"exit_code": 0, "output": out, "truncated": False, "timed_out": False}
        if command.startswith("find / "):
            exts = tuple("." + e for e in re.findall(r"-iname \"\*\.(\w+)\"", command))
            out = "\n".join(f"{len(self.fs[p])}\t{p}" for p in sorted(self.modified)
                            if p in self.fs and p.lower().endswith(exts))
            return {"exit_code": 0, "output": out, "truncated": False, "timed_out": False}
        if command.startswith("for f in "):
            body = command[len("for f in "):].split("; do", 1)[0]
            if "sha256sum" in command:
                lines = [f"{hashlib.sha256(self.fs[p]).hexdigest()}  {p}\n{len(self.fs[p])}" if p in self.fs else "GONE\n-"
                         for p in shlex.split(body)]
                return {"exit_code": 0, "output": "\n".join(lines), "truncated": False, "timed_out": False}
            lines = [f"{len(self.fs[p])}\t{p}" if p in self.fs else f"MISSING\t{p}" for p in shlex.split(body)]
            return {"exit_code": 0, "output": "\n".join(lines), "truncated": False, "timed_out": False}
        return {"exit_code": 0, "output": "ok", "truncated": False, "timed_out": False}

    async def read_file(self, path):
        path = self._abs(path)
        if path not in self.fs:
            raise taskbridge.TaskError(f"no such file: {path}")
        return self.fs[path]

    async def write_file(self, path, data, append=False):
        path = self._abs(path)
        data = data.encode() if isinstance(data, str) else bytes(data)
        self.fs[path] = (self.fs.get(path, b"") if append else b"") + data
        self.modified.add(path)
        return len(self.fs[path])

    async def http(self, url, method="POST", headers=None, body=b"", timeout_sec=120):
        if not taskbridge.mcp_allows(url, self.mcp_servers):
            raise taskbridge.TaskError(f"http: {url} is not one of the task's MCP servers")
        name = next(s["name"] for s in self.mcp_servers if url.startswith(s["url"]))
        status, hdrs, payload = await self.mcp[name].handle(headers or {}, body)
        return {"status": status, "headers": hdrs, "body": payload, "truncated": False}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()
