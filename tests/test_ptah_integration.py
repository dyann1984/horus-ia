"""PTAH inside the HORUS harness: tool exposure, calls, AEGIS GATE 6 record, isolation."""
import json
import unittest
from unittest import mock

import harness
from fakes import FakeSession, ScriptedModel, step

BEAM_CALL = ("ptah_calc", {"calc": "beam", "inputs": {
    "L": "6 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
    "loads": [{"type": "udl", "w": "10 kN/m"}]}, "claims": {"M_max": "45 kN*m"}})


class PtahHarness(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = mock.patch.object(harness, "RETRY_WAITS", (0, 0, 0))
        patcher.start()
        self.addCleanup(patcher.stop)

    async def solve(self, script, instruction="Check the steel beam bending moment and deflection."):
        self.model = ScriptedModel(script)
        harness.set_client(self.model)
        self.addCleanup(harness.set_client, None)
        self.session = FakeSession(instruction=instruction)
        return await harness.solve(self.session)

    def tool_names(self, idx):
        return {t["function"]["name"] for t in self.model.requests[idx].get("tools", [])}

    async def test_ptah_tool_for_active_roles_only(self):
        await self.solve([step("plan"), step("done"), step("PASS")])
        spec = [t for t in self.model.requests[0]["tools"] if t["function"]["name"] == "ptah_calc"][0]
        self.assertIn("beam", spec["function"]["parameters"]["properties"]["calc"]["enum"])
        self.assertNotIn("voltage_drop", spec["function"]["description"])
        self.assertIn("ptah_calc", self.model.requests[0]["messages"][1]["content"])

    async def test_no_engine_without_domain_roles(self):
        await self.solve([step("plan"), step("done"), step("PASS")], instruction="Summarise the attached notes.")
        self.assertNotIn("ptah_calc", self.tool_names(0))

    async def test_worker_call_returns_gates_and_verifier_sees_engine_record(self):
        await self.solve([step("plan"), step(calls=[BEAM_CALL]), step("M = 45 kN*m"), step("PASS")])
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        out = json.loads(tool_msg["content"])
        # compact view (default): gate statuses, outputs as "value unit"
        self.assertEqual(out["gates"]["G2 formulas and units"], "PASS")
        value, unit = out["result"]["outputs"]["M_max"].split(" ", 1)
        self.assertAlmostEqual(float(value), 45, places=5)
        self.assertEqual(unit, "kN*m")
        review = self.model.requests[3]["messages"][1]["content"]
        self.assertIn("PTAH engine: 1 calls", review)

    async def test_full_detail_on_request(self):
        call = ("ptah_calc", {**BEAM_CALL[1], "detail": "full"})
        await self.solve([step("plan"), step(calls=[call]), step("ok"), step("PASS")])
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        out = json.loads(tool_msg["content"])
        self.assertEqual(out["aegis"]["gates"]["GATE 2 formulas and units"]["status"], "PASS")
        self.assertAlmostEqual(out["result"]["outputs"]["M_max"]["value"], 45, places=5)

    async def test_bad_ptah_call_does_not_end_task(self):
        bad = ("ptah_calc", {"calc": "beam", "inputs": {"L": "6 kN"}})
        final = await self.solve([step("plan"), step(calls=[bad]), step("could not compute"), step("PASS")])
        self.assertEqual(final, "could not compute")
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        self.assertTrue(tool_msg["content"].startswith("error:"))

    async def test_string_inputs_are_accepted(self):
        call = ("ptah_calc", {"calc": "beam", "inputs": json.dumps(BEAM_CALL[1]["inputs"])})
        await self.solve([step("plan"), step(calls=[call]), step("ok"), step("PASS")])
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        self.assertIn('"aegis"', tool_msg["content"])

    async def test_gate6_integrity_in_review_record(self):
        write = ("write_file", {"path": "/app/out/results.json", "content": '{"M_max": NaN}'})
        await self.solve([step("plan"), step(calls=[write]), step("done"), step("PASS")])
        review = self.model.requests[3]["messages"][1]["content"]
        self.assertIn("AEGIS GATE 6", review)
        self.assertIn("non-finite numbers in JSON", review)

    async def test_engine_state_is_per_task(self):
        await self.solve([step("plan"), step(calls=[BEAM_CALL]), step("a"), step("PASS")])
        await self.solve([step("plan"), step(calls=[BEAM_CALL]), step("b"), step("PASS")])
        tool_msg = [m for m in self.model.requests[2]["messages"] if m["role"] == "tool"][0]
        body = json.loads(tool_msg["content"])
        self.assertFalse(body.get("oracle", {}).get("cache_hit", False))  # V4 omits oracle fields that are off
        self.assertIn("references", body["result"])  # the per-task traceability block starts fresh


if __name__ == "__main__":
    unittest.main()
