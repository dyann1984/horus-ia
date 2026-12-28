"""Mission 022: the failures of the second PLE pilot, reproduced with synthetic tasks (no benchmark content)."""
import base64
import io
import json
import os
import sys
import unittest
import zipfile
import zlib
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bench", "sphinx"))

import harness
import horus_tools
from fakes import FakeSession, ScriptedModel, status_error, step
from make_package import DXF, PDF, package, xlsx
from sphinx import delivery, documents, focus
from sphinx.guard import Guard
from task_shape import BRIEF, FALSE_SUMMARY, FOLDER, INPUTS, MEMBERS, PACKAGE

CRITERIA = f"{FOLDER}/project/criteria_rev2.pdf"
OUT = f"{FOLDER}/output"


def build(files=None, opened=True):
    """A session of the synthetic brief with its guard and a writing toolbox."""
    s = FakeSession(instruction=BRIEF, files={**INPUTS, **(files or {})}, workdir="/filesystem")
    known = [f"./{p[len('/filesystem/'):]}" for p in INPUTS]

    async def changed():
        return {p: len(s.fs[p]) for p in s.modified if p in s.fs}
    guard = Guard(s, delivery.required_files(BRIEF, known), known, BRIEF, changed)
    if opened:
        guard.saw(CRITERIA)
    return s, guard, horus_tools.ToolBox(s, harness.Evidence(), writable=True, guard=guard)


def script(s, effects):
    """Commands whose text contains a key write that key's files."""
    def run(command, _timeout):
        text = command
        if command.startswith("python3 "):
            text = s.fs[command.split()[1]].decode()
        for key, files in effects.items():
            if key in text:
                for path, data in files.items():
                    if data is None:
                        s.fs.pop(path, None)
                    else:
                        s.fs[path] = data
                        s.modified.add(path)
                return {"exit_code": 0, "output": "done"}
        return None
    s.exec_hook = run


class Overwrites(unittest.IsolatedAsyncioTestCase):
    async def test_filler_never_replaces_a_valid_binary(self):
        s, guard, box = build()
        good = {f"{OUT}/{MEMBERS[0]}": xlsx(), f"{OUT}/{MEMBERS[1]}": DXF}
        script(s, {"build": good})
        await box.run("bash", json.dumps({"command": "python build.py"}))
        for path in good:
            for text in ("", "placeholder", "dummy content", "0\nEOF\n"):
                out, _ = await box.run("write_file", json.dumps({"path": path, "content": text}))
                self.assertTrue(out.startswith("error:"), (path, text, out))
                self.assertIn("was kept", out)
            self.assertEqual(s.fs[path], good[path])
        self.assertEqual(guard.stats["refused"], 8)

    async def test_text_filler_is_refused_and_real_text_is_written(self):
        s, _, box = build()
        path = f"{OUT}/{MEMBERS[4]}"
        for text in ("", "  \n", "TODO", "# Notes\n\nTo be completed."):
            out, _ = await box.run("write_file", json.dumps({"path": path, "content": text}))
            self.assertTrue(out.startswith("error:"), text)
        self.assertNotIn(path, s.fs)
        out, _ = await box.run("write_file", json.dumps({"path": path, "content": "# Notes\nStatic head 31.4 m.\n"}))
        self.assertTrue(out.startswith("wrote"))
        # a long document may use the word; other files are not the guard's business
        self.assertFalse(delivery.is_stub("The placeholder of rev 0 was replaced by the surveyed level. " * 8))
        out, _ = await box.run("write_file", json.dumps({"path": f"{OUT}/scratch.txt", "content": ""}))
        self.assertTrue(out.startswith("wrote"))

    async def test_a_script_that_breaks_a_valid_file_is_undone(self):
        s, guard, box = build()
        path, good = f"{OUT}/{MEMBERS[0]}", xlsx()
        script(s, {"build": {path: good}, "spoil": {path: b""}})
        await box.run("python", json.dumps({"code": "build()"}))
        out, _ = await box.run("python", json.dumps({"code": "spoil()"}))
        self.assertIn("put the last valid version back", out)
        self.assertEqual(s.fs[path], good)
        self.assertEqual(guard.stats["restored"], 1)

    async def test_a_better_valid_version_is_accepted(self):
        s, guard, box = build()
        path = f"{OUT}/{MEMBERS[1]}"
        newer = DXF.replace(b"Pipe", b"Valves")
        script(s, {"first": {path: DXF}, "second": {path: newer}})
        await box.run("bash", '{"command": "first"}')
        await box.run("bash", '{"command": "second"}')
        self.assertEqual((s.fs[path], guard.best[path]), (newer, newer))
        self.assertEqual(guard.stats["restored"], 0)

    async def test_a_broken_first_version_is_reported_at_once(self):
        s, _, box = build()
        script(s, {"build": {f"{OUT}/{MEMBERS[3]}": b"plain text"}})
        out, _ = await box.run("bash", '{"command": "build"}')
        self.assertIn("does not open", out)

    async def test_a_deleted_file_is_put_back(self):
        s, guard, box = build()
        path = f"{OUT}/{MEMBERS[3]}"
        script(s, {"build": {path: PDF}, "clean": {path: None}})
        await box.run("bash", '{"command": "build"}')
        await box.run("bash", '{"command": "clean"}')
        await guard.settle()
        self.assertEqual(s.fs[path], PDF)


class Package(unittest.IsolatedAsyncioTestCase):
    def loose(self):
        with zipfile.ZipFile(io.BytesIO(package())) as z:
            return {f"{OUT}/{n}": z.read(n) for n in MEMBERS}

    def names(self, s):
        with zipfile.ZipFile(io.BytesIO(s.fs[PACKAGE])) as z:
            self.assertIsNone(z.testzip())
            return set(z.namelist())

    async def test_stale_package_is_rebuilt_from_valid_files(self):
        # the second pilot: a ZIP with one empty file was delivered beside a valid workbook and drawing
        bad = io.BytesIO()
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr(MEMBERS[4], b"")
        s, guard, box = build()
        script(s, {"stale": {PACKAGE: bad.getvalue()}, "build": self.loose()})
        await box.run("bash", '{"command": "stale"}')
        await box.run("bash", '{"command": "build"}')
        log = await guard.settle()
        self.assertIn("rebuilt from 5 of 5", " ".join(log))
        self.assertEqual(self.names(s), set(MEMBERS))
        items = await delivery.inspect(s, guard.items, sorted(s.modified), BRIEF)
        self.assertEqual(delivery.failures(items), [])
        self.assertEqual(await guard.settle(), [])  # nothing left to do: no loop

    async def test_partial_package_stays_incomplete(self):
        s, guard, box = build()
        files = self.loose()
        files.pop(f"{OUT}/{MEMBERS[3]}")
        script(s, {"build": files})
        await box.run("bash", '{"command": "build"}')
        await guard.settle()
        self.assertEqual(self.names(s), set(MEMBERS) - {MEMBERS[3]})
        items = await delivery.inspect(s, guard.items, sorted(s.modified), BRIEF)
        text = delivery.statement(FALSE_SUMMARY, items)
        self.assertTrue(text.startswith("INCOMPLETE"))
        self.assertNotIn("1,234,567", text)

    async def test_only_newer_members_are_updated_and_extras_kept(self):
        whole = io.BytesIO()
        with zipfile.ZipFile(whole, "w") as z:
            for path, data in self.loose().items():
                z.writestr(path.rsplit("/", 1)[1], data)
            z.writestr("legend.csv", "layer,meaning\nPipe,main\n")
        s, guard, box = build()
        newer = DXF.replace(b"Pipe", b"Anchors")
        script(s, {"pack": {PACKAGE: whole.getvalue()}, "update": {f"{OUT}/{MEMBERS[1]}": newer}})
        await box.run("bash", '{"command": "pack"}')
        self.assertEqual(await guard.settle(), [])
        await box.run("bash", '{"command": "update"}')
        await guard.settle()
        self.assertEqual(self.names(s), {*MEMBERS, "legend.csv"})
        with zipfile.ZipFile(io.BytesIO(s.fs[PACKAGE])) as z:
            self.assertEqual(z.read(MEMBERS[1]), newer)

    async def test_nothing_is_invented(self):
        s, guard, _ = build()
        self.assertEqual(await guard.settle(), [])
        self.assertNotIn(PACKAGE, s.fs)


class Reading(unittest.IsolatedAsyncioTestCase):
    async def test_deliverable_before_any_document_is_refused_twice_at_most(self):
        s, _, box = build(opened=False)
        call = json.dumps({"path": f"{OUT}/{MEMBERS[4]}", "content": "# Notes\nStatic head 31.4 m.\n"})
        outs = [(await box.run("write_file", call))[0] for _ in range(3)]
        self.assertTrue(all("no document of the project has been opened" in o for o in outs[:2]))
        self.assertIn("criteria_rev2.pdf", outs[0])
        self.assertTrue(outs[2].startswith("wrote"))

    def test_what_counts_as_opening(self):
        cases = {"ls -la project": 0, "find . -name '*.pdf'": 0, "pdftotext project/criteria_rev2.pdf -": 1,
                 "cd pump_station_k7 && ls project/criteria_rev2.pdf": 0, "head -5 project/survey.csv": 1,
                 "for f in pump_station_k7/project/*.pdf; do pdftotext $f -; done": 1}
        for command, wanted in cases.items():
            _, guard, _ = build(opened=False)
            guard.saw(command, command=True)
            self.assertEqual(bool(guard.opened), bool(wanted), command)

    def test_task_and_templates_are_not_sources(self):
        _, guard, _ = build()
        names = {p.rsplit("/", 1)[1] for p in guard.sources}
        self.assertEqual(names, {"criteria_rev2.pdf", "survey.csv", "pump_curves.xlsx", "criteria_rev0_SUPERSEDED.pdf"})
        self.assertIn("1 of 4", guard.coverage())

    async def test_office_files_are_read_as_text(self):
        book = xlsx()
        s = FakeSession(files={"/app/a.xlsx": book, "/app/b.dxf": DXF, "/app/c.bin": b"\0\1", "/app/d.xlsx": b"PK bad",
                               "/app/e.txt": b"plain"})
        box = horus_tools.ToolBox(s, harness.Evidence(), writable=True)
        text = {n: (await box.run("read_file", json.dumps({"path": n})))[0] for n in ("a.xlsx", "b.dxf", "c.bin", "d.xlsx", "e.txt")}
        self.assertIn("A1=item_id", text["a.xlsx"])
        self.assertIn("A2=3.5", text["a.xlsx"])
        self.assertIn("Pipe", text["b.dxf"])
        self.assertIn("binary file", text["c.bin"])
        self.assertIn("could not be read", text["d.xlsx"])
        self.assertEqual(text["e.txt"], "plain")

    async def test_pdf_without_pdftotext(self):
        s = FakeSession(files={"/app/x.pdf": PDF})
        s.exec_hook = lambda *_: {"exit_code": 127, "output": ""}
        self.assertIn("no readable text layer", await documents.read(s, "/app/x.pdf", PDF))
        body = base64.a85encode(zlib.compress(b"BT /F1 12 Tf (Wind pressure 1.23 kPa) Tj ET")) + b"~>"
        head = b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n2 0 obj\n<< /Filter [ /ASCII85Decode /FlateDecode ] /Length "
        data = head + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream\nendobj\n%%EOF\n"
        self.assertIn("Wind pressure 1.23 kPa", await documents.read(s, "/app/x.pdf", data))


class Calls(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.addCleanup(harness.set_client, None)

    async def test_python_tool(self):
        s = FakeSession()
        box = horus_tools.ToolBox(s, harness.Evidence(), writable=True)
        out, canonical = await box.run("python", 'print("bare code")\n')  # not JSON at all
        self.assertTrue(out.startswith("exit code 0"))
        self.assertIn("bare code", json.loads(canonical)["code"])
        self.assertRegex(s.execs[-1][0], r"^python3 /tmp/horus_sphinx/scripts/\w+\.py$")

    async def test_repeated_call_is_pointed_out(self):
        box = horus_tools.ToolBox(FakeSession(), harness.Evidence(), writable=True)
        outs = [(await box.run("bash", '{"command": "ls"}'))[0] for _ in range(3)]
        self.assertNotIn("Do not make it again", outs[1])
        self.assertIn("3 times with the same result", outs[2])

    def test_code_blocks(self):
        call = focus.fenced_call("Here:\n```python\nprint(\"a\\n\")\n```\n", {"python", "bash"})
        self.assertEqual(json.loads(call[0]["arguments"]), {"code": 'print("a\\n")'})
        self.assertEqual(focus.fenced_call("```bash\nls", {"bash"})[0]["name"], "bash")  # cut by the output limit
        self.assertEqual(focus.fenced_call("```json\n{}\n```", {"bash"}), {})
        call = focus.salvage_calls('to=functions.python <|message|>print("x")<|call|>', {"python"})
        self.assertEqual(json.loads(call[0]["arguments"]), {"code": 'print("x")'})

    async def run_agent(self, steps):
        async def no_wait(_sec):
            return None
        patch = mock.patch.object(harness.asyncio, "sleep", no_wait)
        patch.start()
        self.addCleanup(patch.stop)
        self.model, self.s = ScriptedModel(steps), FakeSession()
        harness.set_client(self.model)
        box = horus_tools.ToolBox(self.s, harness.Evidence(), writable=True)
        return await harness.agent(self.s, harness.conversation(harness.WORKER, self.s, "t"), box, 0)

    async def test_broken_json_twice_leads_to_a_code_block(self):
        bad = [step(error=status_error(400, "Failed to parse tool call arguments as JSON")) for _ in range(2)]
        text = await self.run_agent(bad + [step("```python\nprint('ok')\n```"), step("M = 45 kN*m")])
        self.assertEqual(text, "M = 45 kN*m")
        self.assertNotIn("tools", self.model.requests[2])
        self.assertNotIn("tool_choice", self.model.requests[2])
        self.assertIn("fenced", self.model.requests[2]["messages"][-1]["content"])
        last = self.model.requests[3]
        self.assertTrue(last["tools"])  # back to normal, without the hint
        self.assertNotIn("one fenced", json.dumps(last["messages"]))
        self.assertTrue(any(c.startswith("python3 ") for c, _ in self.s.execs))

    async def test_provider_that_refuses_the_code_block_request(self):
        bad = [step(error=status_error(400, "Failed to parse tool call arguments as JSON")) for _ in range(2)]
        text = await self.run_agent(bad + [step(error=status_error(500, "tools are required")), step("done")])
        self.assertEqual(text, "done")
        self.assertTrue(self.model.requests[3]["tools"])

    async def test_prefixed_tool_name(self):
        await self.run_agent([step(calls=[("functions/bash", {"command": "echo 1"})]), step("done")])
        self.assertIn(("echo 1", 120), self.s.execs)
        self.assertEqual(self.model.requests[1]["messages"][-2]["tool_calls"][0]["function"]["name"], "bash")

    async def test_task_token_cap_wraps_up(self):
        old, harness.TASK_TOKENS = harness.TASK_TOKENS, 200
        self.addCleanup(setattr, harness, "TASK_TOKENS", old)
        ls = [step(calls=[("bash", {"command": f"echo {n}"})]) for n in range(2)]
        self.assertEqual(await self.run_agent(ls + [step("what I have")]), "what I have")
        self.assertEqual(self.model.requests[-1]["tool_choice"], "none")


class SmallQuota(unittest.IsolatedAsyncioTestCase):
    """Mission 023: what the first official run lost its daily quota on."""

    async def test_reopened_document_goes_on_where_it_stopped(self):
        text = "".join(f"line {n:04d} of the report\n" for n in range(700))
        pages, seen, s = focus.Pages(), "", FakeSession()
        for n in range(20):
            out = await pages.show(s, text, 3000, n, document=True)
            self.assertLess(len(out), 4700)
            head, body = out.split("\n", 1)
            seen += body
            if "last part" in head:
                break
        self.assertEqual(seen, text)  # every character once, in order
        self.assertIn(text[:200], await pages.show(s, text, 3000, 99, document=True))  # then from the start again
        self.assertEqual(await pages.show(s, "short", 3000, 1, document=True), "short")

    async def test_command_output_shows_its_middle_when_repeated(self):
        text = "H" * 2000 + "M" * 4000 + "T" * 2000
        pages, s = focus.Pages(), FakeSession()
        self.assertIn("T" * 900, await pages.show(s, text, 3000, 1))
        self.assertIn("M" * 4000, await pages.show(s, text, 3000, 2))

    async def test_reading_on_is_not_reported_as_going_in_circles(self):
        s = FakeSession(files={"/app/r.txt": (b"x" * 99 + b"\n") * 120})
        box = horus_tools.ToolBox(s, harness.Evidence(), writable=False)
        box.page = 3000
        for _ in range(4):
            out, _args = await box.run("read_file", json.dumps({"path": "/app/r.txt"}))
            self.assertNotIn("Do not make it again", out)


class WholeTask(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.addCleanup(harness.set_client, None)

    async def solve(self, steps, effects):
        s = FakeSession(instruction=BRIEF, files=dict(INPUTS), workdir="/filesystem")
        script(s, effects)
        self.model = ScriptedModel(steps)
        harness.set_client(self.model)
        return s, await harness.solve(s)

    async def test_model_that_reads_nothing_is_sent_to_the_documents(self):
        files = {PACKAGE: package()}
        _, final = await self.solve(
            [step("plan"), step(calls=[("bash", {"command": "build"})]), step("Built from memory."),
             step(calls=[("read_file", {"path": CRITERIA})]), step("Checked against the criteria."), step("PASS")], {"build": files})
        asked = [m["content"] for r in self.model.requests for m in r["messages"] if m["role"] == "user"]
        self.assertTrue(any("No document of the project was opened" in a and "criteria_rev2.pdf" in a for a in asked))
        self.assertIn("Checked against the criteria.", final)
        record = self.model.requests[-1]["messages"][1]["content"]
        self.assertIn("Project documents opened: 1 of 4", record)

    async def test_files_never_packed_are_delivered(self):
        with zipfile.ZipFile(io.BytesIO(package())) as z:
            loose = {f"{OUT}/{n}": z.read(n) for n in MEMBERS}
        s, final = await self.solve(
            [step("plan"), step(calls=[("python", {"code": "build('criteria_rev2.pdf')"})]), step("Five files written."), step("PASS")],
            {"build": loose})
        self.assertNotIn("INCOMPLETE", final)
        self.assertEqual(delivery.check_bytes(PACKAGE, s.fs[PACKAGE])[0], delivery.OK)


if __name__ == "__main__":
    unittest.main()
