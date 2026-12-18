"""MCP hub against simulated MCP servers: discovery, selection, validation, limits."""
import asyncio
import json
import unittest
from unittest import mock

import horus_mcp
from fakes import FakeSession, MockMCP, mcp_tool
from horus_evidence import Evidence
from horus_mcp import MCPHub, is_read_only, safe_name, validate_args
from horus_tools import ToolBox

DOCS = [
    mcp_tool("read_document", "Read a project document by id", {"doc_id": {"type": "string"}}, ["doc_id"]),
    mcp_tool("update_cell", "Write a value into a spreadsheet cell",
             {"sheet": {"type": "string"}, "cell": {"type": "string"}, "value": {"type": "number"}},
             ["sheet", "cell", "value"], extra_schema={"additionalProperties": False}),
    mcp_tool("send_email", "Send an email reply", {"to": {"type": "string"}, "body": {"type": "string"}},
             ["to", "body"], read_only=False),
    mcp_tool("archive", "Archive the mailbox", read_only=True),
]


def big_catalog(n=300):
    tools = [mcp_tool(f"op_{i:03d}", f"generic operation {i} on records " + "x" * 200,
                      {"id": {"type": "integer"}}) for i in range(n)]
    tools.append(mcp_tool("get_ifc_geometry", "Read IFC geometry of a BIM model element",
                          {"guid": {"type": "string"}}, ["guid"]))
    return tools


class TestHelpers(unittest.TestCase):
    def test_safe_name(self):
        taken = {}
        a = safe_name("9srv", "do.it/now", taken)
        self.assertRegex(a, r"^[A-Za-z_][A-Za-z0-9_-]{0,63}$")
        taken[a] = 1
        self.assertNotEqual(safe_name("9srv", "do.it/now", taken), a)
        self.assertLessEqual(len(safe_name("s" * 80, "t" * 80, {})), 64)

    def test_read_only_classification(self):
        self.assertTrue(is_read_only({"name": "listFiles"}))
        self.assertTrue(is_read_only({"name": "get_sheet"}))
        self.assertFalse(is_read_only({"name": "delete_row"}))
        self.assertTrue(is_read_only({"name": "archive", "annotations": {"readOnlyHint": True}}))
        self.assertFalse(is_read_only({"name": "get_and_purge", "annotations": {"destructiveHint": True}}))

    def test_validate_args(self):
        schema = DOCS[1]["inputSchema"]
        self.assertEqual(validate_args(schema, {"sheet": "A", "cell": "B2", "value": 3.5}), [])
        self.assertTrue(validate_args(schema, {"sheet": "A"}))
        self.assertTrue(validate_args(schema, {"sheet": "A", "cell": "B2", "value": "3"}))
        self.assertTrue(validate_args(schema, {"sheet": "A", "cell": "B2", "value": True}))
        self.assertTrue(validate_args(schema, {"sheet": "A", "cell": "B2", "value": 1, "x": 1}))
        self.assertTrue(validate_args(schema, [1]))
        enum = {"properties": {"m": {"type": "string", "enum": ["a", "b"]}}}
        self.assertTrue(validate_args(enum, {"m": "c"}))


class TestHub(unittest.IsolatedAsyncioTestCase):
    async def make(self, tools, **kw):
        server = MockMCP(tools, **kw)
        session = FakeSession(instruction="Update the cost workbook cell and reply by email.", mcp={"apps": server})
        hub = MCPHub(session)
        await hub.connect()
        return session, server, hub

    async def test_discovery_paginated_sse(self):
        session, _, hub = await self.make(DOCS, page=2, sse=True)
        self.assertEqual(sorted(hub.tool_names()), sorted(t["name"] for t in DOCS))
        hub.select(session.instruction)
        self.assertFalse(hub.catalog_mode)
        names = {s["function"]["name"] for s in hub.specs(read_only=False)}
        self.assertIn("apps__update_cell", names)
        ro = {s["function"]["name"] for s in hub.specs(read_only=True)}
        self.assertNotIn("apps__send_email", ro)
        self.assertIn("apps__read_document", ro)

    async def test_unavailable_server_is_skipped(self):
        session, _, hub = await self.make(DOCS, fail_init=True)
        self.assertEqual(hub.tools, {})
        self.assertTrue(any("unavailable" in line for line in session.logs))

    async def test_call_validation_and_permissions(self):
        _, server, hub = await self.make(DOCS)
        hub.select("")
        bad = await hub.call("apps__update_cell", {"sheet": "S"}, read_only=False)
        self.assertIn("missing required argument", bad)
        self.assertEqual(server.calls, [])
        denied = await hub.call("apps__send_email", {"to": "a", "body": "b"}, read_only=True)
        self.assertIn("may change project data", denied)
        ok = await hub.call("apps__update_cell", '{"sheet": "S", "cell": "A1", "value": 2}', read_only=False)
        self.assertEqual(ok, "ok")
        self.assertEqual(server.calls, [("update_cell", {"sheet": "S", "cell": "A1", "value": 2})])
        self.assertIn("no task tool", await hub.call("apps__nope", {}, read_only=False))

    async def test_error_results_and_rpc_errors(self):
        handlers = {"read_document": lambda a: {"isError": True, "content": [{"type": "text", "text": "not found"}]},
                    "archive": lambda a: {"content": [{"type": "image", "mimeType": "image/png", "data": "AA"}],
                                          "structuredContent": None}}
        _, _, hub = await self.make(DOCS, handlers=handlers)
        hub.select("")
        self.assertEqual(await hub.call("apps__read_document", {"doc_id": "1"}, read_only=True), "error: not found")
        self.assertIn("image content", await hub.call("apps__archive", {}, read_only=True))

    async def test_large_result_is_spilled_not_lost(self):
        big = "\n".join(f"row {i}: value {i * 3}" for i in range(20000))
        _, _, hub = await self.make(DOCS, handlers={"read_document": lambda a: {
            "content": [{"type": "text", "text": big}]}})
        hub.select("")
        out = await hub.call("apps__read_document", {"doc_id": "1"}, read_only=True)
        self.assertLessEqual(len(out), horus_mcp.RESULT_CHARS + 200)
        self.assertIn("/tmp/horus_mcp/result_001.txt", out)
        self.assertEqual(hub.session.fs["/tmp/horus_mcp/result_001.txt"].decode(), big)
        self.assertIn("row 19999", out)  # the tail is kept

    async def test_timeout(self):
        _, _, hub = await self.make(DOCS)
        hub.select("")

        class NoAnswer:  # stands in for asyncio inside horus_mcp: every wait times out
            TimeoutError = asyncio.TimeoutError

            @staticmethod
            async def wait_for(coro, timeout):
                coro.close()
                raise asyncio.TimeoutError

        with mock.patch.object(horus_mcp, "asyncio", NoAnswer):
            out = await hub.call("apps__read_document", {"doc_id": "1"}, read_only=True)
        self.assertIn("did not answer", out)

    async def test_large_catalog_dynamic_selection(self):
        session, server, hub = await self.make(big_catalog())
        hub.select("Check the IFC geometry of the BIM model", ("DAEDALUS",))
        self.assertTrue(hub.catalog_mode)
        self.assertLessEqual(len(hub.direct), horus_mcp.TOP_K)
        self.assertEqual(hub.direct[0], "apps__get_ifc_geometry")
        names = [s["function"]["name"] for s in hub.specs(read_only=False)]
        self.assertIn("mcp_find", names)
        self.assertIn("mcp_call", names)
        self.assertLess(len(json.dumps(hub.specs(read_only=False))), horus_mcp.DIRECT_SCHEMA_CHARS + 2000)
        self.assertLessEqual(len(hub.prompt()), horus_mcp.CATALOG_CHARS + 600)
        reader = ToolBox(session, Evidence(), hub, writable=False)
        hidden, _ = await reader.run("mcp_find", json.dumps({"query": "op_007"}))
        self.assertFalse(hidden.startswith("apps__op_007"))  # not read-only: hidden from read-only stages
        found, _ = await reader.run("mcp_find", json.dumps({"query": "get_ifc_geometry"}))
        self.assertTrue(found.startswith("apps__get_ifc_geometry"))
        box = ToolBox(session, Evidence(), hub, writable=True)
        found, _ = await box.run("mcp_find", json.dumps({"query": "op_007"}))
        self.assertTrue(found.startswith("apps__op_007"))
        out, _ = await box.run("mcp_call", json.dumps({"tool": "apps__op_007", "arguments": {"id": 7}}))
        self.assertEqual(out, "ok")
        bad, _ = await box.run("mcp_call", json.dumps({"tool": "apps__op_007", "arguments": {"id": "seven"}}))
        self.assertIn("must be integer", bad)

    async def test_urls_outside_task_servers_are_refused(self):
        session = FakeSession(mcp={"apps": MockMCP(DOCS)})
        with self.assertRaises(Exception):
            await session.http("http://example.com/mcp/", body=b"{}")


if __name__ == "__main__":
    unittest.main()
