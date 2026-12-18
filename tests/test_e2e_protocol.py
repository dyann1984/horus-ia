"""End to end over the real WebSocket protocol: a fake evaluator serves exec/read/write/http
requests for harness.solve driven by a scripted model. Loopback only, no real model."""
import asyncio
import base64
import json
import unittest

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

import harness
from fakes import FakeSession, MockMCP, ScriptedModel, mcp_tool, step
from taskbridge import MAX_FRAME, _session


class Evaluator:
    """Answers protocol requests from an in-memory task container (a FakeSession)."""

    def __init__(self, box: FakeSession):
        self.box, self.malformed, self.kinds = box, 0, []

    async def answer(self, msg):
        kind, rid = msg.get("type"), msg.get("id")
        self.kinds.append(kind)
        if not isinstance(rid, str) or not rid:
            self.malformed += 1
            return None
        if kind == "exec":
            res = await self.box.exec(msg["command"], msg.get("timeout_sec"))
            return {"type": "result", "id": rid, **res}
        if kind == "read_file":
            try:
                data = await self.box.read_file(msg["path"])
            except Exception as exc:  # noqa: BLE001
                return {"type": "result", "id": rid, "ok": False, "error": str(exc)}
            return {"type": "result", "id": rid, "ok": True, "content_b64": base64.b64encode(data).decode(),
                    "size": len(data), "truncated": False}
        if kind == "write_file":
            size = await self.box.write_file(msg["path"], base64.b64decode(msg["content_b64"]), msg.get("append"))
            return {"type": "result", "id": rid, "ok": True, "size": size}
        if kind == "http":
            res = await self.box.http(msg["url"], msg.get("method"), msg.get("headers"),
                                      base64.b64decode(msg.get("body_b64") or ""))
            return {"type": "result", "id": rid, "ok": True, "status": res["status"], "headers": res["headers"],
                    "body_b64": base64.b64encode(res["body"]).decode(), "truncated": False}
        self.malformed += 1
        return {"type": "result", "id": rid, "ok": False, "error": "unknown type"}


class TestEndToEnd(unittest.IsolatedAsyncioTestCase):
    async def test_full_task_over_websocket(self):
        tools = [mcp_tool("read_record", "Read a project record", {"id": {"type": "string"}}, ["id"])]
        box = FakeSession(mcp={"apps": MockMCP(tools, handlers={"read_record": lambda a: {
            "content": [{"type": "text", "text": "allowable bearing 150 kPa"}]}})})
        model = ScriptedModel([
            step("Plan: read record R1, write /app/out/memo.md"),
            step(calls=[("apps__read_record", {"id": "R1"})]),
            step(calls=[("write_file", {"path": "/app/out/memo.md", "content": "q_allow = 150 kPa (record R1)"})]),
            step("Wrote /app/out/memo.md with q_allow = 150 kPa."),
            step("PASS"),
        ])
        harness.set_client(model)
        self.addCleanup(harness.set_client, None)
        evaluator = Evaluator(box)
        task = {"type": "task", "protocol": 1, "session": "synthetic-e2e",
                "instruction": "Verify the footing bearing capacity from the project record and write a memo.",
                "workdir": "/app", "limits": {"agent_timeout_sec": 600}, "mcp_servers": box.mcp_servers}

        async def server(ws):
            await _session(ws, harness.solve)

        async with serve(server, "127.0.0.1", 0, max_size=MAX_FRAME) as srv:
            port = srv.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}", max_size=MAX_FRAME) as ws:
                await ws.send(json.dumps(task))
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), 10))
                    if msg["type"] in ("done", "error"):
                        break
                    if msg["type"] in ("log", "usage"):
                        continue
                    reply = await evaluator.answer(msg)
                    if reply:
                        await ws.send(json.dumps(reply))
        self.assertEqual(msg, {"type": "done", "final_message": "Wrote /app/out/memo.md with q_allow = 150 kPa."})
        self.assertEqual(box.fs["/app/out/memo.md"], b"q_allow = 150 kPa (record R1)")
        self.assertEqual(evaluator.malformed, 0)
        self.assertIn("http", evaluator.kinds)
        self.assertEqual(box.mcp["apps"].calls, [("read_record", {"id": "R1"})])

    async def test_cancel_still_sends_done(self):
        box = FakeSession()
        model = ScriptedModel([step("thinking " * 300, delay=0.05)] * 3)
        harness.set_client(model)
        self.addCleanup(harness.set_client, None)
        evaluator = Evaluator(box)

        async def server(ws):
            await _session(ws, harness.solve)

        async with serve(server, "127.0.0.1", 0) as srv:
            port = srv.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "task", "protocol": 1, "session": "c", "instruction": "Check the beam.",
                                          "workdir": "/app", "limits": {"agent_timeout_sec": 600}}))
                sent_cancel = False
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), 15))
                    if msg["type"] in ("done", "error"):
                        break
                    if msg["type"] in ("log", "usage"):
                        if not sent_cancel and msg.get("text", "").startswith("triage"):
                            await asyncio.sleep(0.2)
                            await ws.send(json.dumps({"type": "cancel", "reason": "timeout"}))
                            sent_cancel = True
                        continue
                    reply = await evaluator.answer(msg)
                    if reply:
                        await ws.send(json.dumps(reply))
        self.assertEqual(msg["type"], "done")
        self.assertTrue(msg["final_message"])


if __name__ == "__main__":
    unittest.main()
