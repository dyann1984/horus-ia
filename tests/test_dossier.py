"""Mission 024: one dossier per task and a token budget, so that a daily quota never ends before the deliverable exists."""
import collections
import io
import json
import os
import sys
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bench", "sphinx"))

import harness
from fakes import FakeSession, status_error, step
from groq_like import Clock, GroqLike
from sphinx import delivery, dossier, focus, governor
from sphinx.governor import Governor, estimate_prompt

LIMIT = 8000
TASK = ("Check whether the pump curve still covers the duty point and give me the result as a Word memo. The test report and the "
        "procedure in the project folder govern.\n\n## Where to put your answer\n\nSave the files that make up your answer under "
        "`output/` in this workspace, creating that directory if it does not exist.")
REPORT = "Pump test report\n" + "".join(f"row {n}: flow {n * 3} m3/h, head {90 - n / 9:.1f} m\n" for n in range(500))
FILES = {"/app/Projects/P1/pump_test_report.txt": REPORT.encode(), "/app/Projects/P1/procedure.md": b"Report heads in m. " * 60,
         "/app/Projects/P1/data.csv": ("t,q\n" + "1,2\n" * 900).encode()}
FACTS = "- head at 120 m3/h: 76.7 m [pump_test_report.txt]\n- report heads in m [procedure.md]"
MAKE = "```python\n# MAKE the memo\n```"
DAILY = "Rate limit reached on tokens per day (TPD): Limit 200000, Used 198866, Requested 4301. Please try again in {}."


def docx():
    main = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    package, office = "http://schemas.openxmlformats.org/package/2006", "http://schemas.openxmlformats.org/officeDocument/2006"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", f'<Types xmlns="{package}/content-types"><Default Extension="rels" ContentType="application/'
                   'vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/'
                   'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", f'<Relationships xmlns="{package}/relationships"><Relationship Id="rId1" '
                   f'Type="{office}/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{main}"><w:body><w:p><w:r><w:t>Memo: the duty point of 120 m3/h needs '
                   '71 m and the curve gives 76.7 m.</w:t></w:r></w:p></w:body></w:document>')
    return out.getvalue()


class Pieces(unittest.TestCase):
    def test_folder_and_kind(self):
        self.assertEqual(delivery.answer_folder(TASK), "output")
        self.assertEqual(delivery.answer_kind(TASK), "docx")
        self.assertEqual(delivery.answer_folder("Read the files in `inputs/` and reply."), "")
        self.assertEqual(delivery.answer_folder("Write it into `./out/final/`."), "out/final")

    def test_choice_is_limited_to_known_files(self):
        paths = ["a/b report.pdf", "a/c.csv", "d.txt"]
        self.assertEqual(dossier.pick("1. `a/c.csv`\n- b report.pdf\n/etc/passwd\nzzz", paths), ["a/c.csv", "a/b report.pdf"])

    def test_tables_are_sampled_and_long_documents_bounded(self):
        self.assertLess(len(dossier.sample("x.csv", FILES["/app/Projects/P1/data.csv"].decode())), 400)
        parts = dossier.cut("duty point flow", "filler text\n" * 9000 + "the duty point flow is 120\n" + "more\n" * 900)
        self.assertEqual(len(parts), dossier.PER_FILE)
        self.assertTrue(any("duty point flow is 120" in p for p in parts))

    def test_a_starting_file_is_not_a_deliverable_until_it_changes(self):
        task = "Fill in `submission/model.ifc`. Read `docs/example.ifc`. Deliver the model as text."
        items = delivery.starting_files(task, ["./submission/model.ifc", "./docs/example.ifc"])
        self.assertEqual([i.name for i in items], ["submission/model.ifc"])
        items[0].status, items[0].sha256 = delivery.OK, "a"
        self.assertEqual(delivery.failures(delivery.unchanged(items, {"submission/model.ifc": "b"})), [])
        self.assertEqual(len(delivery.failures(delivery.unchanged(items, {"submission/model.ifc": "a"}))), 1)

    def test_code_block_or_answer(self):
        self.assertTrue(focus.bare_block("```python\nprint(1)\n```"))
        self.assertFalse(focus.bare_block("The memo is ready. " * 40 + "```python\nprint(1)\n```"))

    def test_cached_tokens_are_not_charged(self):
        g = Governor(LIMIT, window=collections.deque())
        g.budget = 10_000
        g.charge(mock.Mock(prompt_tokens=5000, completion_tokens=500, prompt_tokens_details=mock.Mock(cached_tokens=3000)))
        self.assertEqual((g.spent, g.share()), (2500, 0.25))


class Budget(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.clock, self.window = Clock(), collections.deque()
        for p in (mock.patch.dict(os.environ, {"HORUS_TPM_LIMIT": "auto"}), mock.patch.dict(governor.KNOWN, clear=True),
                  mock.patch.object(harness, "Governor", lambda: Governor(window=self.window, clock=self.clock)),
                  mock.patch.object(harness.asyncio, "sleep", self.clock.sleep)):
            p.start()
            self.addCleanup(p.stop)

    async def solve(self, script):
        self.s = FakeSession(instruction=TASK, files=dict(FILES))

        def run(command, _timeout):
            words = command.split()
            text = command + "".join(self.s.fs.get(w.strip("'\""), b"").decode("utf-8", "replace") for w in words)
            if "MAKE" in text:
                self.s.fs["/app/output/memo.docx"] = docx()
                self.s.modified.add("/app/output/memo.docx")
                return {"exit_code": 0, "output": "saved"}
            return None
        self.s.exec_hook = run
        self.model = GroqLike(script, self.clock, estimate_prompt, limit=LIMIT,
                              headers={"llm_provider-x-ratelimit-limit-tokens": str(LIMIT)})
        harness.set_client(self.model)
        return await harness.solve(self.s)

    @staticmethod
    def start():
        """The probing request of the planner and the two reading requests."""
        return [step("plan")] + [step(FACTS)] * 3

    async def test_documents_are_read_once_and_facts_stay(self):
        final = await self.solve(self.start() + [step(MAKE), step("Done: 76.7 m."), step("PASS")])
        self.assertIn("Done: 76.7 m.", final)
        self.assertIn("memo.docx", final)
        self.assertNotIn("INCOMPLETE", final)
        self.assertEqual(self.model.outcomes(), {"ok": 7})
        first, second = self.model.requests[4:6]
        for r in (first, second):
            self.assertIn("76.7 m [pump_test_report.txt]", r["messages"][1]["content"])
            self.assertIn("ptah_calc", json.dumps(r["tools"]))
        self.assertEqual(first["messages"][:2], second["messages"][:2])  # the same start: providers cache it

    async def test_a_model_that_only_reads_still_delivers_inside_the_budget(self):
        """The pattern of the first official run: the same documents again and again."""
        def reply(request):
            body = json.dumps(request["messages"])
            if not request.get("tools"):
                return step(FACTS)
            if request.get("tool_choice") == "none":
                return step("Done.")
            if "HORUS: the budget" in body and "memo.docx" not in self.s.fs:
                return step(MAKE)
            reply.n = getattr(reply, "n", 0) + 1
            return step(calls=[("bash", {"command": f"sed -n {reply.n}p Projects/P1/pump_test_report.txt"})])
        final = await self.solve([reply] * 400)
        self.assertIn("memo.docx", final)
        self.assertNotIn("INCOMPLETE", final)
        self.assertLess(sum(i + o for _, i, o, _ in self.s.usages), harness.RUN_TOKENS * 1.15)

    async def test_nothing_in_the_folder_is_said_and_the_answer_kept(self):
        final = await self.solve(self.start() + [step("The curve covers the duty point: 76.7 m.")] * 9)
        self.assertIn("76.7 m", final)
        self.assertIn("INCOMPLETE", final)

    async def test_daily_quota_that_refills_soon_is_waited_for(self):
        error = step(error=status_error(429, DAILY.format("22m48.1s")))
        begin = self.clock.now
        final = await self.solve(self.start() + [error, step(MAKE), step("Done."), step("PASS")])
        self.assertIn("Done.", final)
        self.assertGreater(self.clock.now - begin, 1368)

    async def test_daily_quota_far_away_delivers_what_exists(self):
        error = step(error=status_error(429, DAILY.format("5h2m1s")))
        begin = self.clock.now
        final = await self.solve(self.start() + [step(MAKE)] + [error] * 5)
        self.assertIn("memo.docx", final)
        self.assertLess(self.clock.now - begin, 3000)


if __name__ == "__main__":
    unittest.main()
