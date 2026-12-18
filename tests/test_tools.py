"""ToolBox: no malformed call may end the task; read-only stages stay read-only."""
import json
import unittest

import taskbridge
from fakes import FakeSession
from horus_evidence import Evidence
from horus_tools import ToolBox

ITEMS = [{"description": "a", "unit": "kg", "quantity": "2", "unit_price": "3"}]


class TestToolBox(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = FakeSession(files={"/app/in.txt": b"hello world"})
        self.ev = Evidence()
        self.rw = ToolBox(self.session, self.ev, writable=True)
        self.ro = ToolBox(self.session, self.ev, writable=False)

    async def test_apu_accepts_list_and_string(self):
        for items in (ITEMS, json.dumps(ITEMS)):
            out, _ = await self.rw.run("calculate_apu", json.dumps({"items_json": items, "indirect_pct": "10"}))
            self.assertIn('"unit_price_before_tax": "6.6"', out)

    async def test_apu_bad_calls_return_errors(self):
        cases = [
            {"items_json": {"a": 1}}, {"items_json": "[1,"}, {"items_json": ITEMS, "indirect_pct": None},
            {}, {"items_json": ITEMS, "profit_pct": [1]}, {"items_json": ITEMS, "decimals": "x"},
            {"items_json": [{"description": "a", "unit": "kg", "unit_price": "3"}]},
        ]
        for args in cases:
            with self.subTest(args=args):
                out, _ = await self.rw.run("calculate_apu", json.dumps(args))
                if args.get("indirect_pct", "set") is None:
                    self.assertFalse(out.startswith("error"))  # None means 0
                else:
                    self.assertTrue(out.startswith("error:"), out)

    async def test_items_alias(self):
        out, _ = await self.rw.run("calculate_apu", json.dumps({"items": ITEMS}))
        self.assertIn("unit_price_before_tax", out)

    async def test_malformed_arguments(self):
        for raw in ("{", "[1,2]", "null", "NaN", '"text"'):
            out, canonical = await self.rw.run("bash", raw)
            self.assertTrue(out.startswith("error:"))
            self.assertEqual(canonical, "{}")

    async def test_unknown_tool_and_bad_types(self):
        self.assertTrue((await self.rw.run("rm_rf", "{}"))[0].startswith("error"))
        self.assertTrue((await self.rw.run("bash", '{"command": 5}'))[0].startswith("error"))
        self.assertTrue((await self.rw.run("read_file", '{"path": ""}'))[0].startswith("error"))
        self.assertTrue((await self.rw.run("write_file", '{"path": "/x", "content": 3}'))[0].startswith("error"))

    async def test_read_only_stage_cannot_write(self):
        out, _ = await self.ro.run("write_file", json.dumps({"path": "/app/o.txt", "content": "x"}))
        self.assertIn("read-only", out)
        self.assertNotIn("/app/o.txt", self.session.fs)
        names = [t["function"]["name"] for t in self.ro.specs()]
        self.assertNotIn("write_file", names)
        self.assertNotIn("edit_file", names)

    async def test_write_edit_read_and_evidence(self):
        await self.rw.run("write_file", json.dumps({"path": "out/r.md", "content": "a=1"}))
        await self.rw.run("edit_file", json.dumps({"path": "out/r.md", "old_text": "1", "new_text": "2"}))
        out, _ = await self.rw.run("read_file", json.dumps({"path": "/app/out/r.md"}))
        self.assertEqual(out, "a=2")
        self.assertEqual(self.ev.files_written, {"/app/out/r.md": 3})
        dup, _ = await self.rw.run("edit_file", json.dumps({"path": "/app/in.txt", "old_text": "o", "new_text": "0"}))
        self.assertIn("occurs 2 times", dup)

    async def test_internal_failure_is_contained(self):
        async def broken(*a, **k):
            raise RuntimeError("bug")
        self.session.exec = broken
        out, _ = await self.rw.run("bash", '{"command": "ls"}')
        self.assertTrue(out.startswith("error: internal tool failure"))

    async def test_cancel_propagates(self):
        async def cancelled(*a, **k):
            raise taskbridge.Cancelled()
        self.session.exec = cancelled
        with self.assertRaises(taskbridge.Cancelled):
            await self.rw.run("bash", '{"command": "ls"}')

    async def test_bash_timeout_is_capped_by_deadline(self):
        session = FakeSession(timeout=400)
        box = ToolBox(session, Evidence(), writable=True)
        box.reserve = 200
        await box.run("bash", json.dumps({"command": "sleep 1", "timeout_sec": 600}))
        self.assertLessEqual(session.execs[-1][1], 140)
        await box.run("bash", json.dumps({"command": "x", "timeout_sec": "soon"}))
        self.assertLessEqual(session.execs[-1][1], 120)

    async def test_logs_hold_no_arguments(self):
        await self.rw.run("bash", json.dumps({"command": "cat secret_design.txt"}))
        self.assertTrue(all("secret" not in line for line in self.session.logs))
        self.assertIn("tool: bash", self.session.logs)


if __name__ == "__main__":
    unittest.main()
