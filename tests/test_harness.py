"""Integration: the whole HORUS solve() loop with a scripted model and an in-memory task."""
import json
import unittest
from unittest import mock

import harness
from fakes import FakeSession, MockMCP, ScriptedModel, mcp_tool, status_error, connection_error, step
from horus_evidence import Evidence

OUT = "/app/out/calc.md"
WRITE = ("write_file", {"path": OUT, "content": "Governing moment M = 10 kN*m"})


class HarnessCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = mock.patch.object(harness, "RETRY_WAITS", (0, 0, 0))
        patcher.start()
        self.addCleanup(patcher.stop)
        dropped = mock.patch.object(harness, "DROPPED", set())
        dropped.start()
        self.addCleanup(dropped.stop)

    async def solve(self, script, session=None, **kw):
        self.model = ScriptedModel(script)
        harness.set_client(self.model)
        self.addCleanup(harness.set_client, None)
        self.session = session or FakeSession(instruction="Check the steel beam.", **kw)
        return await harness.solve(self.session)


class TestFlow(HarnessCase):
    async def test_pass_path_final_message_is_the_result(self):
        final = await self.solve([step("Plan: compute M, write " + OUT), step(calls=[WRITE]),
                                  step("Wrote " + OUT + ": M = 10 kN*m"), step("PASS")])
        self.assertEqual(final, "Wrote " + OUT + ": M = 10 kN*m")
        self.assertNotIn("PASS", final)
        self.assertNotIn("not confirmed", final)
        self.assertIn(OUT, self.session.fs)
        self.assertTrue(self.session.usages)
        self.assertEqual(self.session.final_message, final)

    async def test_gaps_fixed_are_not_reported_open(self):
        final = await self.solve([step("plan"), step(calls=[WRITE]), step("v1"), step("1. Units table missing."),
                                  step("v2 with units table")])
        self.assertEqual(final, "v2 with units table")

    async def test_gaps_left_unfixed_are_reported(self):
        final = await self.solve([step("plan"), step(calls=[WRITE]), step("v1"), step("1. Units table missing."),
                                  step(error=status_error(400, "bad request"))])
        self.assertTrue(final.startswith("v1"))
        self.assertIn("Open items noted in the final review:\n1. Units table missing.", final)

    async def test_verifier_sees_osiris_record(self):
        await self.solve([step("plan"), step(calls=[WRITE]), step("done"), step("PASS")])
        review = self.model.requests[3]["messages"][1]["content"]
        self.assertIn(f"{OUT} (28 B)", review)
        self.assertIn("missing: none", review)

    async def test_read_only_stages_get_no_write_tools(self):
        await self.solve([step("plan"), step("done"), step("PASS")])
        for idx in (0, 2):
            names = {t["function"]["name"] for t in self.model.requests[idx]["tools"]}
            self.assertNotIn("write_file", names)
        self.assertIn("write_file", {t["function"]["name"] for t in self.model.requests[1]["tools"]})

    async def test_only_active_roles_are_briefed(self):
        await self.solve([step("plan"), step("done"), step("PASS")])
        prompt = self.model.requests[0]["messages"][1]["content"]
        self.assertIn("ATLAS:", prompt)
        self.assertNotIn("TESLA:", prompt)
        self.assertNotIn("calculate_apu", {t["function"]["name"] for t in self.model.requests[0]["tools"]})


class TestRobustness(HarnessCase):
    async def test_apu_list_call_does_not_end_task(self):
        call = ("calculate_apu", {"items_json": [{"description": "a", "unit": "kg", "quantity": "2",
                                                  "unit_price": "3"}], "indirect_pct": "10"})
        final = await self.solve([step("plan"), step(calls=[call]), step("APU = 6.6"), step("PASS")],
                                 session=FakeSession(instruction="Estimate the unit price (APU) of the cost item."))
        self.assertEqual(final, "APU = 6.6")
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        self.assertIn('"unit_price_before_tax": "6.6"', tool_msg["content"])

    async def test_rate_limit_and_dropped_stream_are_retried(self):
        final = await self.solve([step(error=status_error(429)), step("pl", cut_stream=True), step(error=connection_error()),
                                  step("plan"), step("done"), step("PASS")])
        self.assertEqual(final, "done")
        self.assertTrue(any("again in" in line for line in self.session.logs))

    async def test_planner_failure_degrades(self):
        final = await self.solve([step(error=status_error(400, "invalid tool schema")), step("done"), step("PASS")])
        self.assertEqual(final, "done")
        self.assertIn("(no plan", self.model.requests[1]["messages"][1]["content"])

    async def test_verifier_failure_keeps_result(self):
        final = await self.solve([step("plan"), step("done"), step(error=status_error(400, "nope"))])
        self.assertEqual(final, "done")

    async def test_context_overflow_shortens_tool_results(self):
        session = FakeSession(instruction="Check the steel beam.", files={"/app/big.txt": b"x" * 9000})
        final = await self.solve([step(calls=[("read_file", {"path": "/app/big.txt"})]),
                                  step(error=status_error(400, "maximum context length exceeded")),
                                  step("plan"), step("done"), step("PASS")], session=session)
        self.assertEqual(final, "done")
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        self.assertLess(len(tool_msg["content"]), 1200)

    async def test_refused_reply_field_is_dropped_and_retried(self):
        """Groq via LiteLLM: 400 "property 'reasoning_content' is unsupported" (found by kit check's MCP task)."""
        # As the openai SDK words it for a LiteLLM gateway: the provider's body nested in a Python repr.
        refused = status_error(400, str({"error": {"message": "litellm.BadRequestError: GroqException - "
                                     "{\"error\":{\"message\":\"'messages.2' : for 'role:assistant' the following must "
                                     "be satisfied[('messages.2' : property 'reasoning_content' is unsupported)]\"}}"}}))
        self.assertIn("\\'reasoning_content\\'", str(refused))
        final = await self.solve([step("plan"), step(calls=[WRITE]), step(error=refused), step("done"), step("PASS")])
        self.assertEqual(final, "done")
        self.assertIn("reasoning_content", harness.DROPPED)
        self.assertTrue(any("refused the field 'reasoning_content'" in line for line in self.session.logs))
        for req in self.model.requests[3:]:
            self.assertFalse(any("reasoning_content" in m for m in req["messages"] if m["role"] == "assistant"))

    async def test_refusal_of_an_essential_field_is_not_retried_forever(self):
        refused = status_error(400, "property 'tool_calls' is unsupported")
        with self.assertRaises(Exception):
            await self.solve([step("plan"), step(error=refused)])

    async def test_worker_failure_with_nothing_produced_raises(self):
        with self.assertRaises(Exception):
            await self.solve([step("plan"), step(error=status_error(400, "bad"))])

    async def test_worker_failure_after_writing_delivers_record(self):
        final = await self.solve([step("plan"), step(calls=[WRITE]), step(error=status_error(400, "bad"))])
        self.assertEqual(final, "Deliverables written in this session: " + OUT)

    async def test_signature_round_trips_to_next_call(self):
        sig = {"google": {"thought_signature": "c2ln"}}
        await self.solve([step("plan"), step(calls=[WRITE], extra_content=sig), step("done"), step("PASS")])
        assistant = [m for m in self.model.requests[2]["messages"] if m.get("tool_calls")][0]
        self.assertEqual(assistant["tool_calls"][0]["extra_content"], sig)

    async def test_wrap_up_on_deadline(self):
        self.model = ScriptedModel([step("x" * 400, delay=0.01), step("final answer")])
        harness.set_client(self.model)
        self.addCleanup(harness.set_client, None)
        session = FakeSession(timeout=60)
        box = harness.ToolBox(session, Evidence(), writable=True)
        messages = harness.conversation(harness.WORKER, session, "task")
        out = await harness.agent(session, messages, box, until=59.9, final=True)
        self.assertEqual(out, "final answer")
        self.assertIn(harness.WRAP_UP, messages)
        self.assertEqual(self.model.requests[-1]["tool_choice"], "none")


class TestMCPAndIsolation(HarnessCase):
    async def test_worker_uses_mcp_tool(self):
        server = MockMCP([mcp_tool("update_cell", "Write a spreadsheet cell",
                                   {"cell": {"type": "string"}, "value": {"type": "number"}}, ["cell", "value"])])
        session = FakeSession(instruction="Update the cost workbook.", mcp={"apps": server})
        final = await self.solve([step("plan"), step(calls=[("apps__update_cell", {"cell": "B2", "value": 42})]),
                                  step("B2 updated to 42"), step("PASS")], session=session)
        self.assertEqual(final, "B2 updated to 42")
        self.assertEqual(server.calls, [("update_cell", {"cell": "B2", "value": 42})])
        self.assertIn("application tools", self.model.requests[0]["messages"][0]["content"])

    async def test_sessions_share_no_memory(self):
        await self.solve([step("plan"), step(calls=[WRITE]), step("done"), step("PASS")])
        other = FakeSession(instruction="Check the steel beam.")
        await self.solve([step("plan"), step("done 2"), step("PASS")], session=other)
        transcript = json.dumps(self.model.requests)
        self.assertNotIn(OUT, transcript)

    def test_compose_final(self):
        ev = Evidence()
        self.assertEqual(harness.compose_final("", "", ev), "No deliverable was completed in this session.")
        ev.files_written["/a"] = 3
        self.assertEqual(harness.compose_final(" ", "", ev), "Deliverables written in this session: /a")
        long = harness.compose_final("r", "g" * 5000, ev)
        self.assertLess(len(long), harness.MAX_GAPS_CHARS + 100)


if __name__ == "__main__":
    unittest.main()
