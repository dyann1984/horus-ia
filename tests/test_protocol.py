"""Synthetic WebSocket protocol test. No network beyond loopback, no model."""
import asyncio
import base64
import json
import unittest
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from taskbridge import _session

class TestProtocol(unittest.IsolatedAsyncioTestCase):
    async def test_write_done(self):
        async def solve(session):
            await session.write_file("result.txt", "synthetic")
            return "synthetic complete"
        async def server(ws):
            await _session(ws, solve)
        async with serve(server, "127.0.0.1", 0) as srv:
            port = srv.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type":"task","protocol":1,"session":"synthetic",
                     "instruction":"Synthetic test only", "workdir":"/app","limits":{"agent_timeout_sec":30}}))
                req=json.loads(await asyncio.wait_for(ws.recv(),2))
                self.assertEqual(req["type"],"write_file")
                self.assertEqual(base64.b64decode(req["content_b64"]),b"synthetic")
                await ws.send(json.dumps({"type":"result","id":req["id"],"ok":True,"size":9}))
                done=json.loads(await asyncio.wait_for(ws.recv(),2))
                self.assertEqual(done,{"type":"done","final_message":"synthetic complete"})
