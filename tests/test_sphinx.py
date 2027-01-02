"""SPHINX (mission 019): the defects of the first PLE pilot, reproduced without its content, and the gates that stop them."""
import json
import os
import random
import re
import sys
import unittest
from unittest import mock

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bench", "sphinx")]

import harness
import horus_tools
from fakes import FakeSession, ScriptedModel, status_error, step
from groq_like import LIMIT, Clock, GroqLike
from make_package import DXF, package
from sphinx import delivery, focus, governor
from sphinx.governor import Governor, RequestTooLarge, estimate_prompt, estimate_text, fingerprint
from task_shape import BRIEF, FALSE_SUMMARY, INPUTS, MEMBERS, PACKAGE

def tool_turn(n, result, name="bash", args=None):
    call = {"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args or {"command": f"cat f{n}"})}}
    return [{"role": "assistant", "content": None, "tool_calls": [call]},
            {"role": "tool", "tool_call_id": f"c{n}", "content": result}]


class Estimate(unittest.TestCase):
    # Prompt sizes Groq reported for requests of the AMUN campaign, rebuilt here from the same code and problems
    # (matched by request hash). (prompt tokens, set, problem id)
    RECORDED = ((901, "H-mech-carnot-1"), (882, "H-mech-sensible_heat-1"), (876, "H-mech-ideal_gas-1"),
                (849, "H-stru-cantilever_point-1"), (786, "H-elec-three_phase_power-1"),
                (787, "H-elec-voltage_divider-1"), (773, "H-elec-single_phase_power-1"))

    def test_never_below_the_counts_groq_reported(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bench", "pharaoh"))
        import run as pharaoh
        import ptah
        from horus_tools import ptah_spec
        from ptah.oracle import Engine
        problems = {p["id"]: p for p in pharaoh.load_problems("holdout")}
        for real, pid in self.RECORDED:
            p = problems[pid]
            role = pharaoh.ROLE.get(p["ptah"]["calc"]) or ptah.CALCS[p["ptah"]["calc"]].role
            keys = ", ".join(f"{k} ({u})" for k, u in p["answers"].items())
            est = estimate_prompt([{"role": "system", "content": pharaoh.SYSTEM},
                                   {"role": "user", "content": f"{p['statement']}\n\nAnswer keys and units: {keys}"}],
                                  [ptah_spec(Engine([role]))])
            self.assertGreaterEqual(est, real * 1.05, pid)
            self.assertLessEqual(est, real * 1.45, pid)

    def test_counts_every_part_of_a_request(self):
        base = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
        n = estimate_prompt(base)
        self.assertGreater(estimate_prompt(base + tool_turn(1, "x " * 500)), n + 400)
        big = tool_turn(1, "ok", "write_file", {"path": "/a", "content": "word " * 500})
        self.assertGreater(estimate_prompt(base + big), n + 400)
        self.assertGreater(estimate_prompt(base, [{"function": {"description": "word " * 500}}]), n + 300)

    def test_dense_data_is_not_underestimated(self):
        # digits are counted in groups of three at most, every separator on its own
        self.assertGreaterEqual(estimate_text("0.123,4.567\n" * 100), 100 * 7)
        self.assertGreaterEqual(estimate_text("\u4e2d\u6587" * 50), 100)

    def test_correction_only_goes_up(self):
        g = Governor(LIMIT, window=[])
        usage = mock.Mock(prompt_tokens=1300, completion_tokens=10)
        g.settle(g.reserve(2000), usage, 1000)
        self.assertGreater(g.correction, 1.3)
        up = g.correction
        g.settle(g.reserve(2000), mock.Mock(prompt_tokens=100, completion_tokens=10), 1000)
        self.assertEqual(g.correction, up)


class Fit(unittest.TestCase):
    def governor(self, task=BRIEF):
        g = Governor(LIMIT, window=governor.collections.deque())
        g.task, g.task_file = task, "/tmp/horus_sphinx/task.txt"
        return g

    def tools(self, writable=True):
        return harness.ToolBox(FakeSession(), harness.Evidence(), writable=writable).specs()

    def check(self, g, fitted):
        self.assertLessEqual(fitted.total, g.ceiling)
        self.assertLess(g.ceiling, LIMIT)
        self.assertLessEqual(g.prompt_tokens(fitted.messages, fitted.tools) + fitted.max_output, g.ceiling)
        # every tool result still answers a call of the assistant turn before it
        asked = set()
        for m in fitted.messages:
            if m["role"] == "assistant":
                asked = {c["id"] for c in m.get("tool_calls") or []}
                for c in m.get("tool_calls") or []:
                    json.loads(c["function"]["arguments"])
            elif m["role"] == "tool":
                self.assertIn(m["tool_call_id"], asked)
            else:
                asked = set()

    def test_small_request_is_left_alone(self):
        g, m = self.governor(), [{"role": "system", "content": "s"}, {"role": "user", "content": "short task"}]
        fitted = g.fit(m, self.tools(), 8000)
        self.assertIs(fitted.messages, m)
        self.assertEqual(fitted.steps, [])
        self.assertLess(fitted.max_output, 8000)
        self.check(g, fitted)

    def test_off_without_a_limit(self):
        fitted = Governor(0).fit([{"role": "user", "content": "x " * 90000}], [], 32000)
        self.assertEqual((fitted.max_output, fitted.steps), (32000, []))

    def test_long_history_fits_and_keeps_every_requirement(self):
        g = self.governor()
        m = [{"role": "system", "content": harness.WORKER}, {"role": "user", "content": BRIEF + "\n\n## Plan\n1. read"}]
        for n in range(30):
            m += tool_turn(n, f"value {n}.5 mm, " * 300)
        m += tool_turn(99, "wrote 512 bytes to /x/calc.py", "write_file", {"path": "/x/calc.py", "content": "a = 1\n" * 900})
        m += tool_turn(100, "exit code 0\nhead 33.72 m")
        before = json.dumps(m)
        fitted = g.fit(m, self.tools(), 8000)
        self.check(g, fitted)
        self.assertEqual(json.dumps(m), before)  # the conversation itself is untouched
        self.assertIn(BRIEF, fitted.messages[1]["content"])  # the whole task is still there, word for word
        text = json.dumps(fitted.messages)
        self.assertIn("33.72", text)
        self.assertIn("/x/calc.py", text)

    def test_task_too_long_keeps_requirement_lines_and_points_to_the_file(self):
        filler = "\n".join("The owner has long cared about this place and its people" for _ in range(700))
        task = BRIEF + "\n" + filler + "\n- The final weld must be 6 mm and `weld_map.csv` lists it."
        g = self.governor(task)
        fitted = g.fit([{"role": "system", "content": harness.WORKER}, {"role": "user", "content": task}], self.tools(), 8000)
        self.check(g, fitted)
        sent = fitted.messages[1]["content"]
        self.assertIn("/tmp/horus_sphinx/task.txt", sent)
        for line in BRIEF.splitlines():
            if governor.REQUIREMENT.search(line):
                self.assertIn(line, sent)
        self.assertIn("The final weld must be 6 mm and `weld_map.csv` lists it.", sent)
        self.assertNotIn("cared about this place", sent)

    def test_impossible_request_is_not_sent(self):
        g = self.governor("")
        with self.assertRaises(RequestTooLarge):
            g.fit([{"role": "system", "content": "x " * 30000}, {"role": "user", "content": "t"}], [], 8000)

    def test_random_conversations_always_fit(self):
        rng = random.Random(19)
        kinds = (lambda k: "word " * k, lambda k: "0.123,4.5;" * k, lambda k: "/a_b/c-d.x\t\n" * k, lambda k: "\u00e1rbol \u4e2d " * k)
        for case in range(150):
            g = self.governor()
            m = [{"role": "system", "content": harness.WORKER}, {"role": "user", "content": BRIEF}]
            for n in range(rng.randrange(0, 25)):
                if rng.random() < 0.15:
                    m.append({"role": "user", "content": rng.choice(kinds)(rng.randrange(1, 200))})
                body = rng.choice(kinds)(rng.randrange(1, 900))
                m += tool_turn(n, body) if rng.random() < 0.6 else tool_turn(
                    n, "wrote 9 bytes to /x", "write_file", {"path": f"/x{n}", "content": body})
            with self.subTest(case=case):
                self.check(g, g.fit(m, self.tools(), 8000))

    def test_refused_request_is_rebuilt_never_repeated(self):
        g = self.governor()
        m = [{"role": "system", "content": harness.WORKER}, {"role": "user", "content": BRIEF}] + tool_turn(1, "word " * 3000)
        seen, totals = set(), []
        for _ in range(20):
            try:
                fitted = g.fit(m, self.tools(), 8000)
            except RequestTooLarge:
                break
            mark = fingerprint(fitted.messages, fitted.tools, fitted.max_output)
            self.assertNotIn(mark, seen)
            seen.add(mark)
            totals.append(fitted.total)
            if not g.refusal(fitted, "Request too large (TPM): Limit 8000, Requested 9388, please reduce"):
                break
        self.assertGreaterEqual(len(totals), 2)
        self.assertEqual(totals, sorted(totals, reverse=True))
        self.assertLess(len(totals), 10)

    def test_limit_is_learned_from_a_refusal(self):
        g = Governor(0, window=governor.collections.deque())
        fitted = g.fit([{"role": "user", "content": "x " * 9000}], [], 8000)
        self.assertTrue(g.refusal(fitted, "Request too large (TPM): Limit 8000, Requested 17000"))
        self.assertEqual(g.limit, 8000)

    def test_minute_window(self):
        clock = Clock()
        g = Governor(LIMIT, window=governor.collections.deque(), clock=clock)
        g.reserve(7000)
        wait = g.wait_for(5000)
        self.assertAlmostEqual(wait, 33.25, delta=0.5)  # 4400 tokens over, refilled at 8000 per minute
        clock.now += wait
        self.assertEqual(g.wait_for(5000), 0)


class LongWork(unittest.TestCase):
    """Run 8 ended with RequestTooLarge: many turns, long facts, and a prompt the provider counts higher than estimated."""

    def test_work_on_a_file_always_fits(self):
        head = [{"role": "system", "content": "s " * 300}, {"role": "user", "content": "Facts 12.5 m, 7200 m2. " * 560}]
        script, said = "m.add('B', [(30.0, 30.0), (120.0, 30.0)])\n" * 90, "#1: IFCPERSON requires 8 attributes, found 7; " * 20
        for form in ("call", "text"):
            for correction in (1.0, 1.3, 1.6):
                for turns in (0, 2, 8, 24):
                    messages = list(head)
                    for n in range(turns):
                        messages += [{"role": "assistant", "content": None, "tool_calls": [{"id": f"c{n}", "type": "function", "function": {
                            "name": "bash", "arguments": json.dumps({"command": script})}}]},
                            {"role": "tool", "tool_call_id": f"c{n}", "content": said}] if form == "call" else [
                            {"role": "assistant", "content": script}, {"role": "user", "content": said}]
                    messages.append({"role": "user", "content": "Repair: " + said})
                    g = Governor(LIMIT, window=governor.collections.deque())
                    g.correction = correction
                    with self.subTest(form=form, correction=correction, turns=turns):
                        fitted = g.fit(messages, [], 8000)
                        self.assertLessEqual(fitted.total, g.ceiling)
                        self.assertIn("Repair:", fitted.messages[-1]["content"])
                        known = {c["id"] for m in fitted.messages for c in m.get("tool_calls") or []}
                        self.assertTrue(all(m["tool_call_id"] in known for m in fitted.messages if m["role"] == "tool"))


class Delivery(unittest.IsolatedAsyncioTestCase):
    def items(self, task=BRIEF):
        return delivery.required_files(task, [f"./{p[len('/filesystem/'):]}" for p in INPUTS])

    async def look(self, fs, task=BRIEF):
        s = FakeSession(files={**INPUTS, **fs}, workdir="/filesystem")
        return await delivery.inspect(s, self.items(task), list(fs), task)

    def test_required_files_of_the_brief(self):
        items = self.items()
        self.assertEqual({i.name for i in items if i.firm}, {PACKAGE, *MEMBERS})
        self.assertNotIn("task.md", {i.name for i in items})

    def test_inputs_and_mentions_are_not_required(self):
        items = delivery.required_files("Read data/loads.csv and compare it with report.pdf. Reply with the governing moment.",
                                        ["./data/loads.csv"])
        self.assertEqual([i for i in items if i.firm], [])
        self.assertEqual(delivery.required_files("Compute the moment in 3.5 m span; see https://a.b/c.pdf", []), [])

    def test_spanish_brief(self):
        items = delivery.required_files("Escribe el informe en `salida/informe.docx` y entrega tambi\u00e9n `tabla.csv`.", [])
        self.assertEqual({i.name for i in items if i.firm}, {"salida/informe.docx", "tabla.csv"})

    async def test_nothing_on_disk(self):
        items = await self.look({})
        self.assertEqual({i.status for i in items}, {delivery.MISSING})
        text = delivery.statement(FALSE_SUMMARY, items)
        self.assertTrue(text.startswith("INCOMPLETE"))
        for claim in ("1,234,567", "verified", "certified"):
            self.assertNotIn(claim, text)

    async def test_complete_package(self):
        items = await self.look({PACKAGE: package()})
        self.assertEqual([i.name for i in delivery.failures(items)], [])
        text = delivery.statement("Package written. It is certified.", items)
        self.assertIn("sha256", text)
        self.assertIn("No certification was issued", text)
        self.assertIn("not a review of the engineering", text)

    async def test_damaged_packages(self):
        whole = package()
        broken = bytearray(whole)
        at = whole.find(b"# Notes") if b"# Notes" in whole else 60
        broken[at] ^= 0xFF
        cases = {"truncated": whole[: len(whole) // 2], "not a zip": b"PK nothing", "bit flip": bytes(broken),
                 "member missing": package(skip=(MEMBERS[3],)), "empty member": package(design_notes__md=b""),
                 "fake member": package(calculations__pdf=b"plain text, not a pdf"),
                 "cut drawing": package(pipe_layout__dxf=DXF[:30])}
        for name, data in cases.items():
            with self.subTest(name):
                items = await self.look({PACKAGE: data})
                self.assertTrue(delivery.failures(items), name)
                self.assertTrue(delivery.statement("All done.", items).startswith("INCOMPLETE"))

    async def test_member_the_task_does_not_name_must_open_too(self):
        task = f"Write the results package to `{PACKAGE}`."
        self.assertEqual(delivery.failures(await self.look({PACKAGE: package()}, task)), [])
        items = await self.look({PACKAGE: package(calculations__pdf=b"plain text, not a pdf")}, task)
        self.assertIn("member calculations.pdf", delivery.repair_request(items))

    async def test_empty_and_misplaced(self):
        items = await self.look({PACKAGE: b""})
        self.assertEqual(next(i for i in items if i.name == PACKAGE).status, delivery.EMPTY)
        items = await self.look({"/filesystem/output/submission.zip": package()})
        top = next(i for i in items if i.name == PACKAGE)
        self.assertEqual(top.status, delivery.MISPLACED)
        self.assertIn("/filesystem/output/submission.zip", delivery.repair_request(items))

    async def test_unanswered_check_confirms_nothing(self):
        s = FakeSession(workdir="/filesystem")

        async def fail(*_a, **_k):
            raise harness.taskbridge.TaskError("no container")
        s.exec = fail
        items = await delivery.inspect(s, self.items(), [], BRIEF)
        self.assertIn("nothing here is confirmed", delivery.statement("Done.", items))

    async def test_file_named_but_absent_in_a_message_task(self):
        text = delivery.statement("I wrote the results to /app/extra.xlsx.", [], [])
        self.assertIn("not found: /app/extra.xlsx", text)
        self.assertEqual(delivery.statement("M = 10 kN*m", [], []), "M = 10 kN*m")


MAKE = "make package CRITERIA=project/criteria_rev2.pdf"  # the scripted engineer builds from a project document
BREAK = "make broken CRITERIA=project/criteria_rev2.pdf"


class PilotReplay(unittest.IsolatedAsyncioTestCase):
    """The whole harness against the simulated free tier."""

    def setUp(self):
        off = mock.patch.object(harness, "DOSSIER", False)  # these replays cover the planner; test_dossier.py the dossier
        off.start()
        self.addCleanup(off.stop)
        self.clock = Clock()
        window = governor.collections.deque()
        for p in (mock.patch.object(harness, "Governor", lambda: Governor(LIMIT, window=window, clock=self.clock)),
                  mock.patch.object(harness.asyncio, "sleep", self.clock.sleep),
                  mock.patch.object(harness, "MAX_OUTPUT_TOKENS", 8000),
                  mock.patch.object(harness, "DROPPED", set())):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(harness.set_client, None)

    def session(self):
        s = FakeSession(instruction=BRIEF, files=dict(INPUTS), workdir="/filesystem")

        def run(command, _timeout):
            if command == MAKE:
                s.fs[PACKAGE] = package()
                s.modified.add(PACKAGE)
                return {"exit_code": 0, "output": "built"}
            if command == BREAK:
                s.fs[PACKAGE] = package(skip=(MEMBERS[0],))
                s.modified.add(PACKAGE)
                return {"exit_code": 0, "output": "built"}
            if command.startswith("cat"):
                return {"exit_code": 0, "output": "station,level\n" + "12.50,101.337\n" * 2500}
            return None
        s.exec_hook = run
        return s

    async def solve(self, script, allowance=None, count=estimate_prompt):
        self.model = GroqLike(script, self.clock, count, allowance)
        harness.set_client(self.model)
        self.s = self.session()
        return await harness.solve(self.s)

    async def test_false_delivery_triggers_recovery(self):
        final = await self.solve([step("1. read 2. compute"), step(FALSE_SUMMARY), step(FALSE_SUMMARY),
                                  step(calls=[("bash", {"command": MAKE})]), step("Package built."), step("PASS")])
        asked = [m["content"] for r in self.model.requests for m in r["messages"] if m["role"] == "user"]
        self.assertTrue(any("HORUS looked for the deliverables on disk" in a and PACKAGE in a for a in asked))
        self.assertIn("Package built.", final)
        self.assertIn("sha256", final)
        self.assertNotIn("INCOMPLETE", final)
        self.assertEqual(self.model.refused, [])

    async def test_false_delivery_that_persists_is_reported_incomplete(self):
        final = await self.solve([step("plan")] + [step(FALSE_SUMMARY)] * 5 + [step("PASS")] + [step(FALSE_SUMMARY)] * 3)
        self.assertTrue(final.startswith("INCOMPLETE"))
        self.assertNotIn("1,234,567", final)
        self.assertNotIn("certified", final)
        self.assertTrue(self.s.final_message.startswith("INCOMPLETE"))  # also what a timeout would deliver

    async def test_broken_package_is_repaired(self):
        final = await self.solve([step("plan"), step(calls=[("bash", {"command": BREAK})]), step("Done."),
                                  step(calls=[("bash", {"command": MAKE})]), step("Rebuilt."), step("PASS")])
        self.assertIn("Rebuilt.", final)
        self.assertNotIn("INCOMPLETE", final)

    async def test_long_run_stays_inside_the_limit(self):
        budget = mock.patch.object(harness, "RUN_TOKENS", 10 ** 6)  # only the limit per minute is measured here
        budget.start()
        self.addCleanup(budget.stop)
        reads = [step(calls=[("bash", {"command": f"cat survey{n}.csv"})]) for n in range(25)]
        final = await self.solve([step(calls=[("bash", {"command": "cat a"})]), step("plan")] + reads
                                 + [step(calls=[("bash", {"command": MAKE})]), step("Built."), step("PASS")])
        self.assertIn("Built.", final)
        self.assertEqual(self.model.outcomes(), {"ok": 30})
        for *_, requested, _o in self.model.log:
            self.assertLessEqual(requested, LIMIT)

    async def test_refusals_are_answered_with_smaller_requests(self):
        # a provider that counts 60 % more than the estimate: refusals happen, and each retry is a new, smaller request
        final = await self.solve([step("plan"), step(calls=[("bash", {"command": "cat a"})]),
                                  step(calls=[("bash", {"command": MAKE})]), step("Built."), step("PASS")],
                                 count=lambda m, t=None: int(1.6 * estimate_prompt(m, t)))
        self.assertIn("Built.", final)
        self.assertTrue(self.model.refused)
        marks = [fingerprint(r["messages"], r.get("tools"), r["max_completion_tokens"]) for r in self.model.refused]
        self.assertEqual(len(marks), len(set(marks)))

    async def test_real_413_status(self):
        self.model = ScriptedModel([step(error=status_error(413, "Request Entity Too Large")), step("plan"),
                                    step(calls=[("bash", {"command": MAKE})]), step("Built."), step("PASS")])
        harness.set_client(self.model)
        self.s = self.session()
        self.assertIn("Built.", await harness.solve(self.s))
        first, second = self.model.requests[:2]
        self.assertLess(estimate_prompt(second["messages"], second["tools"]) + second["max_completion_tokens"],
                        estimate_prompt(first["messages"], first["tools"]) + first["max_completion_tokens"])

    async def test_daily_quota_is_not_hammered(self):
        daily = status_error(429, "Rate limit reached on tokens per day (TPD): Limit 200000, Used 199000, Requested 6000. "
                                  "Please try again in 5h38m24s.")
        with self.assertRaises(Exception):
            await self.solve([step(error=daily), step(error=daily)])
        self.assertEqual(len(self.model.requests), 2)  # one for the planner, one for the worker, no repeats

    async def test_call_to_a_tool_that_does_not_exist_is_asked_again(self):
        # recorded live on 2026-12-21: Groq answers 400 and the stage ended
        bad = status_error(400, "Model called python tool which was not enabled for this request")
        final = await self.solve([step("plan"), step(error=bad), step(calls=[("bash", {"command": MAKE})]),
                                  step("Built."), step("PASS")])
        self.assertIn("Built.", final)
        self.assertIn("run Python with python or bash", self.model.requests[2]["messages"][-1]["content"])
        self.assertNotIn("run Python with python or bash", json.dumps(self.model.requests[3]["messages"]))

    async def test_nothing_produced_and_no_model_raises(self):
        bad = status_error(400, "bad request")
        with self.assertRaises(Exception):
            await self.solve([step("plan"), step(error=bad)])


class Profile(PilotReplay):
    """HORUS_TPM_LIMIT=auto: the limit comes from the provider, never from the submission."""

    def setUp(self):
        super().setUp()
        self.window = governor.collections.deque()
        for p in (mock.patch.dict(os.environ, {"HORUS_TPM_LIMIT": "auto"}), mock.patch.dict(governor.KNOWN, clear=True),
                  mock.patch.object(harness, "Governor", lambda: Governor(window=self.window, clock=self.clock)),
                  mock.patch.object(harness, "MAX_OUTPUT_TOKENS", 32000), mock.patch.object(harness, "EFFORT", "high")):
            p.start()
            self.addCleanup(p.stop)

    async def solve(self, script, allowance=None, count=estimate_prompt, limit=LIMIT, headers=True):
        self.model = GroqLike(script, self.clock, count, allowance, limit,
                              headers={"llm_provider-x-ratelimit-limit-tokens": str(limit)} if headers else None)
        harness.set_client(self.model)
        self.s = self.session()
        return await harness.solve(self.s)

    SCRIPT = [("bash", {"command": "cat a"})], [("bash", {"command": "cat b"})], [("bash", {"command": MAKE})]

    def script(self):
        a, b, c = self.SCRIPT
        return [step(calls=a), step("plan"), step(calls=b), step(calls=c), step("Built."), step("PASS")]

    def tools(self, request):
        return {t["function"]["name"]: t for t in request.get("tools") or []}

    async def test_free_tier_is_detected_without_a_refusal(self):
        self.assertIn("Built.", await self.solve(self.script()))
        self.assertEqual(self.model.outcomes(), {"ok": 6})
        self.assertEqual(governor.KNOWN["limit"], LIMIT)
        for r in self.model.requests:
            self.assertEqual(r["reasoning_effort"], "low")
            self.assertIn("ptah_calc", self.tools(r))

    async def test_small_limit_broken_json_leads_to_a_code_block_at_once(self):
        bad = status_error(400, "Failed to parse tool call arguments as JSON")
        final = await self.solve([step("plan"), step(error=bad), step(f"```bash\n{MAKE}\n```"), step("Built."), step("PASS")])
        self.assertIn("Built.", final)
        self.assertNotIn("tools", self.model.requests[2])

    async def test_missing_deliverables_are_named_while_quota_remains(self):
        reads = [step(calls=[("bash", {"command": f"cat part{n}"})]) for n in range(harness.DRAFT_AFTER[0])]
        await self.solve([step("plan")] + reads + [step(calls=[("bash", {"command": MAKE})]), step("Built."), step("PASS")])
        sent = ["first complete version now" in json.dumps(r["messages"]) for r in self.model.requests]
        self.assertEqual(sent.index(True), harness.DRAFT_AFTER[0] + 1)

    async def test_provider_without_a_limit_gets_everything(self):
        for headers, limit in ((False, 10 ** 9), (True, 4_000_000)):
            governor.KNOWN.clear()
            self.assertIn("Built.", await self.solve(self.script(), headers=headers, limit=limit))
            first, *rest = self.model.requests
            self.assertLessEqual(estimate_prompt(first["messages"], first["tools"]) + first["max_completion_tokens"], LIMIT)
            for r in rest:
                self.assertEqual((r["max_completion_tokens"], r["reasoning_effort"]), (32000, "high"))
                self.assertIn(BRIEF, r["messages"][1]["content"])
                self.assertNotIn("characters left out", json.dumps(r["messages"]))
                self.assertIn("Calculations:", self.tools(r)["ptah_calc"]["function"]["description"])

    async def test_plan_given_to_the_first_request_is_asked_again_without_a_limit(self):
        await self.solve([step("thin plan"), step("full plan")] + self.script()[2:], headers=False, limit=10 ** 9)
        self.assertIn("full plan", self.model.requests[2]["messages"][1]["content"])

    async def test_small_requests_do_not_wait_a_minute_each(self):
        g = Governor(LIMIT, window=self.window, clock=self.clock)
        small = [{"role": "system", "content": "s"}, {"role": "user", "content": "write 4 to a.txt"}]
        for n in range(3):
            fitted = g.fit(small, [], 8000)
            g.hurry(fitted)
            self.assertEqual(g.wait_for(fitted.total), 0)
            self.assertGreaterEqual(fitted.max_output, governor.OUT_AMPLE)
            self.assertLessEqual(g.used() + fitted.total, LIMIT)
            g.reserve(900)

    async def test_one_odd_count_does_not_stay(self):
        g = Governor(LIMIT, window=self.window, clock=self.clock)
        usage = lambda n: mock.Mock(prompt_tokens=n, completion_tokens=50)
        g.settle(g.reserve(7000), usage(4137), 2893)
        self.assertGreater(g.correction, 1.4)
        for _ in range(3):
            g.settle(g.reserve(7000), usage(2152), int(2900 * g.correction))
        self.assertEqual(g.correction, 1.0)

    async def test_wait_follows_the_continuous_refill(self):
        g = Governor(LIMIT, window=self.window, clock=self.clock)
        g.reserve(2200)
        wait = g.wait_for(7200)
        self.assertLess(wait, 15)  # not a whole minute
        await self.clock.sleep(wait)
        self.assertEqual(g.wait_for(7200), 0)
        self.assertLessEqual(g.used() + 7200, LIMIT)

    async def test_limit_without_headers_is_learned_from_the_refusal(self):
        self.assertIn("Built.", await self.solve(self.script(), headers=False))
        self.assertEqual(len(self.model.refused), 1)
        self.assertEqual(governor.KNOWN["limit"], LIMIT)

    async def test_a_script_cut_by_the_length_limit_is_not_run_in_half(self):
        half, rest = "```python\nimport os\nvalues = [1,", "```python\n 2]\nprint(values)\n```"
        await self.solve([step("plan"), step(half, finish="length"), step(rest), step("done")] + [step("done")] * 20)
        scripts = [v.decode() for k, v in self.s.fs.items() if "/scripts/" in k and k.endswith(".py")]
        self.assertEqual(scripts, ["import os\nvalues = [1, 2]\nprint(values)"])
        later = self.model.requests[3]["messages"]
        self.assertFalse(any("was NOT run" in str(m.get("content")) for m in later))  # the parts are replaced by the whole

    async def test_task_too_big_for_the_assumed_limit_is_not_lost(self):
        g = Governor(window=self.window, clock=self.clock)
        big = [{"role": "system", "content": "s"}, {"role": "user", "content": "word 12 " * 20000}]
        self.assertEqual(g.fit(big, [], 32000).messages, big)
        g.learn({"limit-tokens": LIMIT})
        with self.assertRaises(governor.RequestTooLarge):
            g.fit(big, [], 32000)


class Focus(unittest.IsolatedAsyncioTestCase):
    def test_a_cut_block_is_joined_with_its_rest(self):
        begun = focus.open_block("Here:\n```python\nimport os\nx = [1,\n     2, 3")
        self.assertEqual(begun, "```python\nimport os\nx = [1,\n     2, 3")
        self.assertEqual(focus.open_block("```python\nprint(1)\n```"), "")
        whole = "```python\nimport os\nx = [1,\n     2, 3, 4]\nprint(x)\n```"
        for more in ("```python\n, 4]\nprint(x)\n```", "```python\n     2, 3, 4]\nprint(x)\n```",
                     "```python\nimport os\nx = [1,\n     2, 3, 4]\nprint(x)\n```"):
            self.assertEqual(focus.join_block(begun, more), whole)
        self.assertEqual(focus.join_block(begun, "I cannot go on."), "")
        self.assertTrue(focus.open_block(focus.join_block(begun, "```python\n, 4]\ny = (")))

    def test_catalogue_is_shorter_and_complete(self):
        from ptah.oracle import Engine
        engine = Engine()
        near = focus.nearest(engine, "Size the simply supported beam and check bending and shear")
        self.assertIn("beam", near)
        full, short = horus_tools.ptah_spec(engine), horus_tools.ptah_short(engine, near)
        size = [estimate_prompt([], [x]) - estimate_prompt([], []) for x in (full, short)]
        self.assertLess(size[1], size[0] / 5)
        text = short["function"]["description"]
        for n in engine.allowed:
            self.assertIn(n, text)
        self.assertLess(text.index(near[0]), text.index("manning"))

    async def test_inputs_are_loaded_on_demand(self):
        from ptah import CALCS
        from ptah.oracle import Engine
        engine = Engine()
        box = horus_tools.ToolBox(FakeSession(), harness.Evidence(), writable=True, engine=engine)
        for n in engine.allowed:
            out, _ = await box.run("ptah_calc", json.dumps({"calc": n}))
            self.assertIn(CALCS[n].inputs, out)
            self.assertFalse(out.startswith("error:"))  # asking is not a mistake
        out, _ = await box.run("ptah_calc", json.dumps({"calc": "ideal_gas", "inputs": {}}))
        self.assertIn("Inputs:", out)
        out, _ = await box.run("ptah_calc", json.dumps({"calc": "beam", "inputs": {"span": 6}}))
        self.assertTrue(out.startswith("error:"))
        self.assertIn(CALCS["beam"].inputs, out)  # one failed call is enough to know every input
        out, _ = await box.run("ptah_calc", json.dumps({"calc": "nothing"}))
        self.assertTrue(out.startswith("error:"))

    async def test_short_schemas_run_the_same_tools(self):
        from ptah.oracle import Engine
        thoth = mock.Mock(candidates=[1])
        box = horus_tools.ToolBox(FakeSession(), harness.Evidence(), writable=True, engine=Engine(), thoth=thoth)
        long, short = box.specs(), box.specs(short=True)
        self.assertEqual([t["function"]["name"] for t in long], [t["function"]["name"] for t in short])
        for a, b in zip(long, short):  # every parameter of a short schema exists in the full one
            self.assertLessEqual(set(b["function"]["parameters"]["properties"]),
                                 set(a["function"]["parameters"]["properties"]))
        items = json.dumps([{"description": "a", "unit": "kg", "quantity": "2", "unit_price": "3"}])
        out, _ = await box.run("calculate_apu", json.dumps({"items_json": items}))
        self.assertFalse(out.startswith("error:"), out)

    def test_salvage(self):
        text = 'to=functions.bash <|constrain|>json<|message|>{"command": "echo \n1"}<|call|>'
        self.assertEqual(json.loads(focus.salvage_calls(text, {"bash"})[0]["arguments"]), {"command": "echo \n1"})
        self.assertEqual(focus.salvage_calls(text, {"other"}), {})
        self.assertEqual(focus.salvage_calls("no call here", {"bash"}), {})

    async def test_long_result_is_saved(self):
        s = FakeSession()
        out = await focus.clip_result(s, "a" * 9000 + "END", 3000, 7)
        self.assertLess(len(out), 3300)
        self.assertTrue(out.endswith("END"))
        path = re.search(r"/tmp/\S+\.txt", out).group(0)
        self.assertEqual(len(s.fs[path]), 9003)


class Configuration(unittest.TestCase):
    def test_submission_sets_the_limit(self):
        with open(os.path.join(os.path.dirname(harness.__file__), "submission.yaml"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('HORUS_TPM_LIMIT: "auto"', text)
        for name in ("HORUS_OSIRIS:", "REASONING_EFFORT:", "MAX_OUTPUT_TOKENS:", "HORUS_COMPACT_CHARS:"):
            self.assertNotIn(name, text)  # nothing of the free tier is imposed on the official run

    def test_sdk_does_not_repeat_requests_under_a_limit(self):
        harness.set_client(None)
        self.addCleanup(harness.set_client, None)
        with mock.patch.dict(os.environ, {"HORUS_TPM_LIMIT": "8000", "OPENAI_API_KEY": "test"}):
            self.assertEqual(harness.get_client().max_retries, 0)


if __name__ == "__main__":
    unittest.main()
