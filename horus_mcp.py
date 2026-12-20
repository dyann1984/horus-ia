"""HORUS MCP hub: discovery, dynamic selection, validated calls to the task's MCP servers.

All traffic goes through `taskbridge.MCPClient` -> `Session.http`, i.e. the
evaluator's `http` request inside the task container. No other network path is
used, in line with the competition's egress rules.

Exposure strategy (adapted from Google's Apache-2.0 `custom-openai` sample):
- small catalogs are exposed directly as function tools;
- large catalogs (a task can offer hundreds of tools, ~500 KB of schemas) expose
  the most relevant tools directly plus `mcp_find` / `mcp_call`, and the system
  prompt lists the remaining names.
Read-only roles (planner, verifier) may only call tools that look read-only.
Results longer than `RESULT_CHARS` are clipped in the conversation, and the full
text is saved in the task container under `/tmp/horus_mcp/` so nothing is lost.
"""
from __future__ import annotations

import asyncio
import json
import re

import anubis
import taskbridge
from anubis import mcpx

RESULT_CHARS = 20_000
DIRECT_SCHEMA_CHARS = 40_000
MAX_DIRECT = 48  # tools exposed directly when the catalog is small
TOP_K = 16  # tools exposed directly in catalog mode
CATALOG_CHARS = 15_000
CONNECT_TIMEOUT = 120
CALL_TIMEOUT = 300
SPILL_DIR = "/tmp/horus_mcp"  # nosec B108 - inside the per-task container, not on a shared host
READ_VERBS = re.compile(
    r"^(get|list|read|search|find|query|view|describe|fetch|show|count|lookup|inspect|open|export|download|"
    r"render|preview|summar\w*|extract|check|validate|info|status|stat)(_|$)", re.I)
TYPES = {"string": str, "boolean": bool, "object": dict, "array": list}
STOP = set("the and for with from that this into each your their have will must shall about which when where "
           "than then them they also only more most such these those were been being task file files".split())
ROLE_TOOL_HINTS = {
    "THOTH": ("doc", "document", "pdf", "page", "text", "mail", "email", "message", "inbox", "attachment"),
    "MIDAS": ("sheet", "spreadsheet", "cell", "range", "workbook", "formula", "xlsx"),
    "DAEDALUS": ("cad", "ifc", "bim", "layer", "entity", "geometry", "drawing", "model", "element"),
}


def _words(text: str) -> set:
    return {w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(w) >= 4 and w not in STOP}


def safe_name(server: str, tool: str, taken) -> str:
    """OpenAI/Gemini-compatible unique function name: [A-Za-z_][A-Za-z0-9_-]{0,63}."""
    name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{server}__{tool}")
    if not re.match(r"[A-Za-z_]", name):
        name = "t_" + name
    candidate, n = name[:64], 1
    while candidate in taken:
        n += 1
        candidate = f"{name[:63 - len(str(n))]}_{n}"
    return candidate


def is_read_only(tool: dict) -> bool:
    notes = tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}
    if notes.get("readOnlyHint") is True:
        return True
    if notes.get("destructiveHint") is True or notes.get("readOnlyHint") is False:
        return False
    short = re.sub(r"([a-z])([A-Z])", r"\1_\2", str(tool.get("name", "")))
    return bool(READ_VERBS.match(short))


def validate_args(schema: dict, args) -> list:
    """Top-level JSON-schema checks: object, required keys, declared types, extra keys."""
    if not isinstance(args, dict):
        return ["the arguments must be a JSON object"]
    if not isinstance(schema, dict):
        return []
    problems = []
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    for key in required:
        if key not in args:
            problems.append(f"missing required argument '{key}'")
    if schema.get("additionalProperties") is False:
        extra = sorted(set(args) - set(props))
        if extra:
            problems.append(f"unknown arguments {extra}; allowed: {sorted(props)}")
    for key, value in args.items():
        spec = props.get(key)
        if not isinstance(spec, dict) or value is None:
            continue
        kinds = spec.get("type")
        kinds = kinds if isinstance(kinds, list) else [kinds] if isinstance(kinds, str) else []
        if not kinds:
            continue
        ok = False
        for kind in kinds:
            if kind == "integer":
                ok |= isinstance(value, int) and not isinstance(value, bool)
            elif kind == "number":
                ok |= isinstance(value, (int, float)) and not isinstance(value, bool)
            elif kind == "null":
                ok |= value is None
            elif kind in TYPES:
                ok |= isinstance(value, TYPES[kind])
            else:
                ok = True
        if not ok:
            problems.append(f"argument '{key}' must be {'/'.join(kinds)}, got {type(value).__name__}")
        enum = spec.get("enum")
        if isinstance(enum, list) and enum and value not in enum:
            problems.append(f"argument '{key}' must be one of {enum[:20]}")
    return problems


def format_result(result: dict) -> str:
    parts = []
    content = result.get("content") if isinstance(result.get("content"), list) else []
    for item in content:
        kind = item.get("type") if isinstance(item, dict) else None
        if kind == "text":
            parts.append(str(item.get("text", "")))
        elif kind in ("resource", "resource_link"):
            parts.append(json.dumps(item.get("resource", item), ensure_ascii=False))
        elif kind in ("image", "audio"):
            parts.append(f"[{kind} content, {item.get('mimeType', 'unknown type')}, not shown]")
        else:
            parts.append(f"[{kind or 'unknown'} content not shown]")
    if result.get("structuredContent") is not None and not any(parts):
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False))
    text = "\n".join(parts) or "(no content)"
    return f"error: {text}" if result.get("isError") else text


class MCPHub:
    """All MCP servers of one task session. Holds no data beyond that session."""

    def __init__(self, session):
        self.session = session
        self.tools: dict = {}  # function name -> (client, server name, tool dict)
        self.servers: dict = {}  # server name -> tool count
        self.direct: list = []  # function names exposed directly
        self.catalog_mode = False
        self._spills = 0
        self._blobs = [0]
        self.resource_servers: dict = {}  # server name -> client, for servers declaring resources

    async def connect(self) -> None:
        for spec in self.session.mcp_servers:
            name = str(spec.get("name") or "mcp")
            if not spec.get("url"):
                continue
            client = taskbridge.MCPClient(self.session, spec["url"], client="horus", timeout_sec=CONNECT_TIMEOUT)
            try:
                init = await asyncio.wait_for(client.initialize(), CONNECT_TIMEOUT)
                found = await asyncio.wait_for(client.list_tools(), CONNECT_TIMEOUT)
            except taskbridge.Cancelled:
                raise
            except (taskbridge.TaskError, RuntimeError, ValueError, KeyError, TypeError,
                    asyncio.TimeoutError) as exc:
                await self.session.log(f"MCP server {name} unavailable ({type(exc).__name__})")
                continue
            for tool in found:
                self.tools[safe_name(name, tool["name"], self.tools)] = (client, name, tool)
            self.servers[name] = len(found)
            if anubis.enabled() and isinstance(init, dict) and (init.get("capabilities") or {}).get("resources") is not None:
                self.resource_servers[name] = client
            await self.session.log(f"MCP server {name}: {len(found)} tools")

    def tool_names(self) -> list:
        return [t["name"] for _, _, t in self.tools.values()]

    def _function(self, fname: str) -> dict:
        _, _, tool = self.tools[fname]
        params = {k: v for k, v in (tool.get("inputSchema") or {}).items() if k != "$schema"}
        return {"type": "function", "function": {
            "name": fname, "description": (tool.get("description") or tool["name"])[:1024],
            "parameters": params or {"type": "object", "properties": {}}}}

    def relevance(self, instruction: str, roles=()) -> dict:
        words = _words(instruction)
        hints = {h for r in roles for h in ROLE_TOOL_HINTS.get(r, ())}
        scores = {}
        for fname, (_, _, tool) in self.tools.items():
            text = f"{tool['name']} {tool.get('description') or ''}".lower()
            tw = _words(text)
            scores[fname] = len(words & tw) * 2 + sum(h in text for h in hints) + (0.5 if is_read_only(tool) else 0)
        return scores

    def select(self, instruction: str, roles=()) -> None:
        """Chooses direct vs catalog exposure, ranking tools by relevance to the task."""
        if not self.tools:
            return
        functions = [self._function(n) for n in self.tools]
        if len(functions) <= MAX_DIRECT and len(json.dumps(functions)) <= DIRECT_SCHEMA_CHARS:
            self.direct, self.catalog_mode = list(self.tools), False
            return
        scores = self.relevance(instruction, roles)
        ranked = sorted(self.tools, key=lambda n: (-scores[n], n))
        self.direct, self.catalog_mode = [], True
        size = 0
        for n in ranked[:TOP_K]:
            size += len(json.dumps(self._function(n)))
            if size > DIRECT_SCHEMA_CHARS:
                break
            self.direct.append(n)

    def specs(self, read_only: bool) -> list:
        out = [self._function(n) for n in self.direct if not read_only or is_read_only(self.tools[n][2])]
        if self.catalog_mode:
            out += [
                {"type": "function", "function": {
                    "name": "mcp_find", "description": "Show description and parameters of the task's own tools "
                    "matching a query (a tool name or words describing the need).",
                    "parameters": {"type": "object", "properties": {"query": {"type": "string"}},
                                   "required": ["query"]}}},
                {"type": "function", "function": {
                    "name": "mcp_call", "description": "Run one of the task's own tools by its listed name.",
                    "parameters": {"type": "object", "properties": {
                        "tool": {"type": "string"}, "arguments": {"type": "object"}},
                        "required": ["tool", "arguments"]}}},
            ]
        return out

    def prompt(self) -> str:
        if not self.tools:
            return ""
        if not self.catalog_mode:
            return ("\n\nThe task also offers its own application tools (functions named <server>__<tool>): use them "
                    "to read and change the project's documents, spreadsheets, email or CAD where the task needs it.")
        by_server: dict = {}
        for fname, (_, server, _) in self.tools.items():
            by_server.setdefault(server, []).append(fname)
        listing = "\n".join(f"{s}: {', '.join(names)}" for s, names in by_server.items())
        if len(listing) > CATALOG_CHARS:
            listing = listing[:CATALOG_CHARS] + "\n[... more tools: search them with mcp_find]"
        return ("\n\nThe task also offers its own application tools. The most relevant are callable directly; for "
                "the others call mcp_find to see parameters, then mcp_call.\n" + listing)

    def find(self, query: str, read_only: bool) -> str:
        words = [w for w in re.split(r"[^a-z0-9]+", (query or "").lower()) if w]

        def score(item):
            fname, (_, _, tool) = item
            text = f"{fname} {tool.get('description') or ''}".lower()
            exact = query in (fname, tool.get("name"))
            return exact * 100 + sum(w in fname.lower() for w in words) * 3 + sum(w in text for w in words)

        best = [it for it in sorted(self.tools.items(), key=score, reverse=True)[:8] if score(it) > 0
                and (not read_only or is_read_only(it[1][2]))]
        if not best:
            return f"no tool matches {query!r}; the names are listed in the system prompt"
        found = [f"{n}: {(t.get('description') or '')[:400]}\nparameters: {json.dumps(t.get('inputSchema') or {})}"
                 for n, (_, _, t) in best]
        while len(found) > 1 and len("\n\n".join(found)) > RESULT_CHARS:
            found.pop()
        return "\n\n".join(found)[:RESULT_CHARS]

    async def call(self, fname: str, args, read_only: bool) -> str:
        """Validated tool call. Never raises except `taskbridge.Cancelled`."""
        if fname not in self.tools:
            return f"error: no task tool named {fname!r}" + ("; use mcp_find" if self.catalog_mode else "")
        client, _, tool = self.tools[fname]
        if read_only and not is_read_only(tool):
            return f"error: {fname} may change project data; only the engineer stage may call it"
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except ValueError:
                return "error: arguments must be a JSON object"
        advanced = anubis.enabled()
        problems = (mcpx.validate(tool.get("inputSchema") or {}, args) if advanced and isinstance(args, dict)
                    else validate_args(tool.get("inputSchema") or {}, args))
        if problems:
            return "error: " + "; ".join(problems)
        left = self.session.time_left()
        client.timeout_sec = int(max(10, min(CALL_TIMEOUT, (left - 30) if left is not None else CALL_TIMEOUT)))
        try:
            if advanced:
                result = await mcpx.call_with_retry(client, tool["name"], args, read_only=is_read_only(tool),
                                                    timeout=client.timeout_sec + 15)
                result = await mcpx.save_blobs(self.session, result, self._blobs)
            else:
                result = await asyncio.wait_for(client.call_tool(tool["name"], args), client.timeout_sec + 15)
        except taskbridge.Cancelled:
            raise
        except asyncio.TimeoutError:
            return f"error: {fname} did not answer within {client.timeout_sec} s"
        except (taskbridge.TaskError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            return f"error: {type(exc).__name__}: {str(exc)[:500]}"
        return await self.fit(format_result(result))

    async def resources(self, server: str = "", uri: str = "") -> str:
        """Lists the resources of servers that declare them, or reads one resource (ANUBIS)."""
        if not self.resource_servers:
            return "error: no MCP server of this task offers resources"
        try:
            if uri:
                names = [server] if server in self.resource_servers else list(self.resource_servers)
                last = ""
                for name in names:
                    try:
                        return await self.fit(await mcpx.read_resource(self.session, self.resource_servers[name], uri,
                                                                       self._blobs))
                    except (taskbridge.TaskError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                        last = f"{type(exc).__name__}: {str(exc)[:300]}"
                return f"error: resource {uri!r} could not be read ({last})"
            out = []
            for name, client in self.resource_servers.items():
                if server and name != server:
                    continue
                out.append(f"{name}: {mcpx.describe(await mcpx.list_resources(client))}")
            return await self.fit("\n".join(out) or f"error: no server named {server!r} offers resources")
        except taskbridge.Cancelled:
            raise
        except (taskbridge.TaskError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            return f"error: {type(exc).__name__}: {str(exc)[:300]}"

    async def fit(self, text: str) -> str:
        """Clips long results for the conversation, saving the full text in the task container."""
        if len(text) <= RESULT_CHARS:
            return text
        self._spills += 1
        path = f"{SPILL_DIR}/result_{self._spills:03d}.txt"
        saved = ""
        try:
            await self.session.write_file(path, text)
            saved = f" The full result ({len(text)} characters) is saved at {path}: search it with bash (grep, sed)."
        except taskbridge.Cancelled:
            raise
        except (taskbridge.TaskError, ValueError, OSError):
            saved = " (The full result could not be saved; narrow the query.)"
        half = (RESULT_CHARS - 400) // 2
        return f"{text[:half]}\n[... {len(text) - 2 * half} characters cut.{saved} ...]\n{text[-half:]}"
