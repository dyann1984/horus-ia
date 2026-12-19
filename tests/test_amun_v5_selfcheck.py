"""V5 AMUN: answer validation, deterministic repair, diagnosis against PTAH, bounded correction, abstention,
per-task cache and adaptive concurrency."""
import asyncio
import json
import unittest

from amun import selfcheck as sc
from amun.cache import TaskCache
from phoenix.providers import AdaptiveLimit

ANS = {"velocity": "m/s", "discharge": "m^3/s"}
TOOL = json.dumps({"calc": "manning", "aegis": "UNKNOWN",
                   "result": {"outputs": {"velocity": "1.53239238 m/s", "discharge": "3.06478476 m^3/s",
                                          "area": "2 m^2", "regime": "subcritical"}}})


class TestValidate(unittest.TestCase):
    def test_clean_answer(self):
        v = sc.validate('{"velocity": 1.532, "discharge": 3.065}', ANS)
        self.assertEqual(v["problems"], [])
        self.assertEqual(v["repairs"], [])

    def test_repairs_without_a_model_call(self):
        v = sc.validate('Result:\n```json\n{"answer": {"Velocity (m/s)": "1532.4 mm/s", "discharge": '
                        '{"value": 3.0648, "unit": "m^3/s"}}}\n```', ANS)
        self.assertEqual(v["problems"], [])
        self.assertAlmostEqual(v["values"]["velocity"], 1.5324, places=9)
        self.assertEqual(len(v["repairs"]), 3)  # unwrapped, key spelling, unit conversion

    def test_problems_are_reported(self):
        self.assertIn("no JSON", sc.validate("about 1.5 m/s", ANS)["problems"][0])
        v = sc.validate('{"velocity": "1.5 m^2", "discharge": "NaN"}', ANS)
        self.assertEqual(len(v["problems"]), 2)
        self.assertIn("missing key", sc.validate('{"velocity": 1.5}', ANS)["problems"][0])
        self.assertIn("none of the requested", sc.validate('{"V": 1.5, "Q": 3}', ANS)["problems"][0])

    def test_last_json_object_wins(self):
        v = sc.validate('draft {"velocity": 9, "discharge": 9} final {"velocity": 1.53, "discharge": 3.06}', ANS)
        self.assertEqual(v["values"], {"velocity": 1.53, "discharge": 3.06})

    def test_temperature_offsets(self):
        v = sc.validate('{"T": "300 K"}', {"T": "degC"})
        self.assertAlmostEqual(v["values"]["T"], 26.85, places=9)


class TestDiagnose(unittest.TestCase):
    def test_supported_contradicted_unsupported(self):
        ev = sc.evidence([TOOL, "error: bad input"])
        d = sc.diagnose({"velocity": 1.5324, "discharge": 3.5}, ANS, ev, 0.005)
        self.assertEqual(d["velocity"]["state"], "supported")
        self.assertEqual(d["discharge"]["state"], "contradicted")
        d2 = sc.diagnose({"velocity": 1.5}, ANS, [], 0.005)
        self.assertEqual(d2["velocity"]["state"], "unsupported")

    def test_status(self):
        ev = sc.evidence([TOOL])
        ok = sc.validate('{"velocity": 1.5324, "discharge": 3.0648}', ANS)
        self.assertEqual(sc.status(ok, sc.diagnose(ok["values"], ANS, ev, 0.005)), sc.CERTIFIED)
        self.assertEqual(sc.status(ok, sc.diagnose(ok["values"], ANS, [], 0.005)), sc.UNVERIFIED)
        failed = json.loads(TOOL)
        failed["aegis"] = "FAIL"
        self.assertEqual(sc.status(ok, sc.diagnose(ok["values"], ANS, sc.evidence([json.dumps(failed)]), 0.005)),
                         sc.UNVERIFIED)  # never certified on a result AEGIS rejected

    def test_normative_fail_alone_does_not_block_certification(self):
        """GATE 4 FAIL (the design misses a limit) is a finding about the design, not about the computed value."""
        ok = sc.validate('{"velocity": 1.5324, "discharge": 3.0648}', ANS)
        doc = json.loads(TOOL)
        doc["aegis"] = "FAIL"
        doc["gates"] = {"G2 formulas and units": "PASS", "G3 physical consistency": "PASS",
                        "G4 normative constraints": {"status": "FAIL", "findings": ["limit: I_b <= I_z"]}}
        d = sc.diagnose(ok["values"], ANS, sc.evidence([json.dumps(doc)]), 0.005)
        self.assertEqual(sc.status(ok, d), sc.CERTIFIED)
        self.assertEqual(d["velocity"]["aegis"], "FAIL")  # the overall verdict is still reported
        for gate in ("G2 formulas and units", "G3 physical consistency"):
            bad = json.loads(json.dumps(doc))
            bad["gates"][gate] = {"status": "FAIL", "findings": ["x"]}
            self.assertEqual(sc.status(ok, sc.diagnose(ok["values"], ANS, sc.evidence([json.dumps(bad)]), 0.005)),
                             sc.UNVERIFIED, gate)


class TestController(unittest.TestCase):
    def test_bounded_correction_then_abstain(self):
        c = sc.Controller(ANS, 0.005, max_rounds=2)
        for _ in range(2):
            msg, final = c.review('{"velocity": 9.9, "discharge": 3.0648}', [TOOL], 1000)
            self.assertIsNone(final)
            self.assertIn("disagrees with PTAH", msg)
        msg, final = c.review('{"velocity": 9.9, "discharge": 3.0648}', [TOOL], 1000)
        self.assertIsNone(msg)
        self.assertEqual(final["status"], sc.ABSTAIN)
        self.assertEqual(final["values"], {})  # no answer is given when abstaining

    def test_token_budget_stops_corrections(self):
        c = sc.Controller(ANS, 0.005, max_rounds=2, token_budget=500)
        msg, final = c.review("no json", [], 600)
        self.assertIsNone(msg)
        self.assertEqual(final["abstain_reason"], "token budget reached")

    def test_good_answer_needs_no_round(self):
        msg, final = sc.Controller(ANS, 0.005).review('{"velocity": 1.5324, "discharge": 3.0648}', [TOOL], 10)
        self.assertIsNone(msg)
        self.assertEqual((final["status"], final["rounds"]), (sc.CERTIFIED, 0))


class TestCacheAndConcurrency(unittest.TestCase):
    def test_identical_request_is_served_once(self):
        calls = []

        async def create(**req):
            calls.append(req)
            return {"n": len(calls)}
        c = TaskCache(create)

        async def go():
            a = await c.create(model="m", messages=[{"role": "user", "content": "x"}])
            b = await c.create(model="m", messages=[{"role": "user", "content": "x"}])
            d = await c.create(model="m", messages=[{"role": "user", "content": "y"}])
            return a, b, d
        a, b, d = asyncio.run(go())
        self.assertIs(a, b)
        self.assertEqual((len(calls), c.hits, c.misses), (2, 1, 2))
        self.assertNotEqual(a, d)

    def test_aimd(self):
        lim = AdaptiveLimit(4, grow_after=2)
        lim.on_throttle()
        self.assertEqual(lim.limit, 2)
        lim.on_throttle()
        lim.on_throttle()
        self.assertEqual(lim.limit, 1)
        for _ in range(4):
            lim.on_ok()
        self.assertEqual(lim.limit, 3)
        for _ in range(10):
            lim.on_ok()
        self.assertEqual(lim.limit, 4)

    def test_limit_blocks_and_releases(self):
        async def go():
            lim = AdaptiveLimit(1)
            await lim.acquire()
            waiter = asyncio.create_task(lim.acquire())
            await asyncio.sleep(0.01)
            self.assertFalse(waiter.done())
            lim.release()
            await asyncio.wait_for(waiter, 1)
            self.assertEqual(lim.active, 1)
        asyncio.run(go())


class TestLiveLoop(unittest.TestCase):
    """The benchmark's live loop with a scripted model: tool call, wrong answer, correction, right answer."""

    def _runner(self):
        import importlib.util
        import os
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location("pharaoh_run", os.path.join(here, "bench", "pharaoh", "run.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, here

    def test_wrong_then_corrected(self):
        from types import SimpleNamespace as NS
        mod, root = self._runner()
        p = {"id": "x", "discipline": "hydraulic", "family": "manning_rect", "tol": 0.005,
             "statement": "channel", "answers": ANS, "expected": {"velocity": 1.53239238, "discharge": 3.06478476},
             "ptah": {"calc": "manning", "inputs": {}}}
        args = json.dumps({"calc": "manning", "inputs": {"section": "rectangular", "b": "2 m", "y": "1 m", "n": 0.013,
                                                         "S": 0.001}})
        script = [NS(content="", tool_calls=[NS(id="t1", function=NS(name="ptah_calc", arguments=args))]),
                  NS(content='{"V": 1.5324, "Q": 3.0648}', tool_calls=None),
                  NS(content='{"velocity": 1.5324, "discharge": 3.0648}', tool_calls=None)]
        sent = []

        async def create(**req):
            sent.append(req["messages"][-1])
            return NS(choices=[NS(message=script[len(sent) - 1])], usage=NS(prompt_tokens=100, completion_tokens=10))
        router = NS(chat=NS(completions=NS(create=create)))
        tr = []
        row = asyncio.run(mod.live_problem(p, router, "m", [], "low", root, tr))
        self.assertTrue(row["pass"])
        self.assertEqual(row["amun"]["status"], sc.CERTIFIED)
        self.assertEqual(row["amun"]["rounds"], 1)
        self.assertIn("none of the requested keys", sent[-1]["content"])
        self.assertTrue(any("correction" in t for t in tr) and any("tool_result" in t for t in tr))


if __name__ == "__main__":
    unittest.main()
