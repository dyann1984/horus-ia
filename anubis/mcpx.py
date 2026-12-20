"""Advanced MCP interaction (used by horus_mcp when HORUS_ANUBIS=1).

- validate: JSON-schema checks at every depth (type, enum, const, required, properties, additionalProperties,
  items, length and range limits, pattern, anyOf/oneOf, local $ref), so a bad call is fixed by the model
  before it reaches the server instead of failing there.
- save_blobs: image, audio and binary resource results are written to files in the task container instead of
  being dropped, and the model gets their paths (the drawing and document tools can then open them).
- call_with_retry: one retry for read-only tools on transient failures (timeouts, HTTP 5xx, 429), and one
  re-initialisation when the server has dropped the MCP session (HTTP 404 with a session id).
- resources: resources/list and resources/read for servers that declare the resources capability.
"""
from __future__ import annotations

import asyncio
import base64
import json
import re

import taskbridge

MAX_DEPTH = 12
BLOB_DIR = "/tmp/horus_mcp"  # nosec B108 - inside the per-task container
MAX_BLOB = 20 << 20
MIME_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/svg+xml": "svg", "image/webp": "webp",
            "application/pdf": "pdf", "audio/wav": "wav", "audio/mpeg": "mp3", "application/zip": "zip",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx", "text/csv": "csv",
            "application/json": "json", "text/plain": "txt"}
TRANSIENT = re.compile(r"HTTP (?:429|5\d\d)|timed? ?out|temporar|unavailable|connection", re.I)
SESSION_LOST = re.compile(r"HTTP 404|session", re.I)


def _type_ok(kind, v) -> bool:
    if kind == "integer":
        return (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer())
    if kind == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return {"string": isinstance(v, str), "boolean": isinstance(v, bool), "object": isinstance(v, dict),
            "array": isinstance(v, list), "null": v is None}.get(kind, True)


def _resolve(schema, root):
    seen = 0
    while isinstance(schema, dict) and isinstance(schema.get("$ref"), str) and seen < 10:
        ref = schema["$ref"]
        if not ref.startswith("#/"):
            return {}
        node = root
        for part in ref[2:].split("/"):
            node = node.get(part.replace("~1", "/").replace("~0", "~"), {}) if isinstance(node, dict) else {}
        schema, seen = node, seen + 1
    return schema if isinstance(schema, dict) else {}


def validate(schema: dict, value, path: str = "arguments", root: dict | None = None, depth: int = 0) -> list:
    root = schema if root is None else root
    schema = _resolve(schema, root)
    if not schema or depth > MAX_DEPTH:
        return []
    problems = []
    kinds = schema.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds] if isinstance(kinds, str) else []
    if kinds and not any(_type_ok(k, value) for k in kinds):
        return [f"{path} must be {'/'.join(kinds)}, got {type(value).__name__}"]
    if "const" in schema and value != schema["const"]:
        problems.append(f"{path} must be {schema['const']!r}")
    enum = schema.get("enum")
    if isinstance(enum, list) and enum and value not in enum:
        problems.append(f"{path} must be one of {enum[:20]}")
    for key in ("anyOf", "oneOf"):
        options = schema.get(key)
        if isinstance(options, list) and options:
            fits = [not validate(o, value, path, root, depth + 1) for o in options]
            if key == "anyOf" and not any(fits):
                problems.append(f"{path} matches none of the allowed forms")
            if key == "oneOf" and sum(fits) != 1:
                problems.append(f"{path} must match exactly one allowed form ({sum(fits)} match)")
    if isinstance(value, dict):
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for key in schema.get("required") or []:
            if isinstance(key, str) and key not in value:
                problems.append(f"{path}: missing required '{key}'")
        extra = schema.get("additionalProperties")
        for key, v in value.items():
            if key in props:
                problems += validate(props[key], v, f"{path}.{key}", root, depth + 1)
            elif extra is False:
                problems.append(f"{path}: unknown key '{key}' (allowed: {sorted(props)[:30]})")
            elif isinstance(extra, dict):
                problems += validate(extra, v, f"{path}.{key}", root, depth + 1)
    if isinstance(value, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for i, v in enumerate(value[:500]):
                problems += validate(items, v, f"{path}[{i}]", root, depth + 1)
        for key, op, msg in (("minItems", lambda a, b: a < b, "at least"), ("maxItems", lambda a, b: a > b, "at most")):
            lim = schema.get(key)
            if isinstance(lim, int) and op(len(value), lim):
                problems.append(f"{path} needs {msg} {lim} items")
    if isinstance(value, str):
        for key, op, msg in (("minLength", lambda a, b: a < b, "at least"), ("maxLength", lambda a, b: a > b, "at most")):
            lim = schema.get(key)
            if isinstance(lim, int) and op(len(value), lim):
                problems.append(f"{path} needs {msg} {lim} characters")
        pat = schema.get("pattern")
        if isinstance(pat, str) and len(pat) < 500:
            try:
                if not re.search(pat, value):
                    problems.append(f"{path} does not match pattern {pat!r}")
            except re.error:
                pass
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        for key, bad in (("minimum", lambda v, l: v < l), ("maximum", lambda v, l: v > l),
                         ("exclusiveMinimum", lambda v, l: v <= l), ("exclusiveMaximum", lambda v, l: v >= l)):
            lim = schema.get(key)
            if isinstance(lim, (int, float)) and not isinstance(lim, bool) and bad(value, lim):
                problems.append(f"{path} violates {key} {lim}")
    return problems[:30]


async def save_blobs(session, result: dict, counter: list) -> dict:
    """Writes base64 content items to files; returns a copy of the result with text notes in their place."""
    content = result.get("content") if isinstance(result.get("content"), list) else []
    out = []
    for item in content:
        if not isinstance(item, dict):
            out.append(item)
            continue
        kind = item.get("type")
        blob, mime = None, item.get("mimeType")
        if kind in ("image", "audio") and isinstance(item.get("data"), str):
            blob = item["data"]
        elif kind == "resource" and isinstance(item.get("resource"), dict) and isinstance(item["resource"].get("blob"),
                                                                                         str):
            blob, mime = item["resource"]["blob"], item["resource"].get("mimeType") or mime
        if blob is None:
            out.append(item)
            continue
        try:
            data = base64.b64decode(blob, validate=False)
        except (ValueError, TypeError):
            out.append({"type": "text", "text": f"[{kind} content with invalid base64 not saved]"})
            continue
        if len(data) > MAX_BLOB:
            out.append({"type": "text", "text": f"[{kind} content of {len(data)} bytes not saved (over limit)]"})
            continue
        counter[0] += 1
        path = f"{BLOB_DIR}/blob_{counter[0]:03d}.{MIME_EXT.get(str(mime), 'bin')}"
        try:
            await session.write_file(path, data)
            note = f"[{kind} content ({mime or 'unknown type'}, {len(data)} bytes) saved to {path}]"
        except taskbridge.Cancelled:
            raise
        except (taskbridge.TaskError, ValueError, OSError):
            note = f"[{kind} content ({mime or 'unknown type'}) could not be saved]"
        out.append({"type": "text", "text": note})
    return {**result, "content": out}


async def call_with_retry(client, name: str, args: dict, *, read_only: bool, timeout: float):
    """tools/call with one retry where it is safe. Re-raises the last error."""
    renewed, retried = False, False
    while True:
        try:
            return await asyncio.wait_for(client.call_tool(name, args), timeout)
        except taskbridge.Cancelled:
            raise
        except (taskbridge.TaskError, RuntimeError, asyncio.TimeoutError) as exc:
            text = f"{type(exc).__name__}: {exc}"
            if (not renewed and not isinstance(exc, asyncio.TimeoutError) and "Mcp-Session-Id" in client.headers
                    and SESSION_LOST.search(text)):
                renewed = True  # the server dropped the session, so the call never ran: renew and send it again
                client.headers.pop("Mcp-Session-Id", None)
                await asyncio.wait_for(client.initialize(), timeout)
                continue
            if read_only and not retried and (isinstance(exc, asyncio.TimeoutError) or TRANSIENT.search(text)):
                retried = True
                await asyncio.sleep(1.5)
                continue
            raise


async def list_resources(client, max_pages: int = 20) -> list:
    out, cursor = [], None
    for _ in range(max_pages):
        page = await client.rpc("resources/list", {"cursor": cursor} if cursor else {})
        out += [r for r in page.get("resources") or [] if isinstance(r, dict) and r.get("uri")]
        cursor = page.get("nextCursor")
        if not cursor:
            break
    return out


async def read_resource(session, client, uri: str, counter: list) -> str:
    res = await client.rpc("resources/read", {"uri": uri})
    parts = []
    for c in res.get("contents") or []:
        if not isinstance(c, dict):
            continue
        if isinstance(c.get("text"), str):
            parts.append(c["text"])
        elif isinstance(c.get("blob"), str):
            saved = await save_blobs(session, {"content": [{"type": "resource", "resource": c}]}, counter)
            parts.append(saved["content"][0]["text"])
    return "\n".join(parts) or "(empty resource)"


def describe(resources: list, limit: int = 60) -> str:
    rows = [f"{r.get('uri')} — {r.get('name') or ''} {('(' + r['mimeType'] + ')') if r.get('mimeType') else ''}".strip()
            for r in resources[:limit]]
    more = f"\n[... {len(resources) - limit} more]" if len(resources) > limit else ""
    return json.dumps(rows, ensure_ascii=False) + more
