"""HORUS V6 OSIRIS: requirements, deterministic verification, repair, checkpoints, recovery; raster v2.

Deterministic tests: the model is scripted (fakes.ScriptedModel), no inference is made.
"""
import io
import json
import math
import os
import re
import unittest
import zipfile

import harness
from anubis import ooxml, raster
from fakes import FakeSession, ScriptedModel, status_error, step
from osiris import loop, requirements, verify
from osiris.checkpoint import Checkpoint

TASK = ("Size the beam. Write the calculation workbook to out/beam.xlsx (sheet Results), a memo to out/memo.docx and "
        "a script out/check.py that prints the results. Report `M_max_kNm` and `delta_mm` as JSON.")


class TestRequirements(unittest.TestCase):
    def test_paths_and_keys(self):
        self.assertEqual(requirements.deliverables(TASK), {"out/beam.xlsx": "spreadsheet", "out/memo.docx": "document",
                                                           "out/check.py": "python"})
        self.assertEqual(requirements.answer_keys(TASK), ["M_max_kNm", "delta_mm"])
        self.assertEqual(requirements.deliverables("see https://x.org/a.pdf and section 3.5.md; /app/a.ifc."),
                         {"/app/a.ifc": "model"})
        self.assertIn("out/check.py (python)", requirements.checklist(TASK))
        self.assertEqual(requirements.deliverables("Write out/S1/a.xlsx and out/S1/p.zip containing a.xlsx."),
                         {"out/S1/a.xlsx": "spreadsheet", "out/S1/p.zip": "package"})

    def test_tools_focus_on_required_formats(self):
        from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
        from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
        os.environ["HORUS_ANUBIS"] = "1"
        self.addCleanup(os.environ.pop, "HORUS_ANUBIS", None)
        box = ToolBox(FakeSession(), Evidence(), writable=True)
        loop._focus_tools(box, requirements.deliverables(TASK), [])  # pylint: disable=protected-access
        names = {s["function"]["name"] for s in box.specs()}
        self.assertTrue({"write_xlsx", "write_docx", "check_deliverable", "bash"} <= names)
        worker = ToolBox(FakeSession(), Evidence(), writable=True)
        loop._focus_tools(worker, requirements.deliverables(TASK), [], TASK, early=True)  # pylint: disable=protected-access
        self.assertNotIn("check_deliverable", {s["function"]["name"] for s in worker.specs()})
        self.assertFalse({"write_dxf", "build_ifc", "package_zip", "inspect_file", "calculate_apu"} & names)
        box = ToolBox(FakeSession(), Evidence(), writable=True)
        loop._focus_tools(box, {}, [], "Unit price analysis in USD")  # pylint: disable=protected-access
        self.assertIn("calculate_apu", {s["function"]["name"] for s in box.specs()})

    def test_catalog_focus_keeps_every_calculation_callable(self):
        from ptah.oracle import Engine  # pylint: disable=import-outside-toplevel
        from horus_router import triage  # pylint: disable=import-outside-toplevel
        task = "A simply supported beam of span 6 m carries a uniform load; find the moment and the deflection."
        tri = triage(task, [], [])
        engine = Engine(tri.active, tri.tier, lambda: 1000)
        before = engine.catalog()
        loop._focus_catalog(engine, task)  # pylint: disable=protected-access
        after = engine.catalog()
        self.assertLessEqual(len(after), len(before))
        self.assertIn("- beam:", after)
        for name in engine.allowed:
            self.assertIn(name, after)


def _uncached_xlsx():
    data, _ = ooxml.write_xlsx({"Results": [["M", 54], ["2M", "=B1*2"]]})
    z = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as o:
        for n in z.namelist():
            body = z.read(n)
            if n.startswith("xl/worksheets/"):
                body = re.sub(rb"(<f>[^<]*</f>)<v>[^<]*</v>", rb"\1", body)
            o.writestr(n, body)
    return buf.getvalue()


class TestVerify(unittest.IsolatedAsyncioTestCase):
    async def test_findings(self):
        s = FakeSession(files={"/app/out/beam.xlsx": _uncached_xlsx(), "/app/out/check.py": b"print(1\n",
                               "/app/out/empty.dxf": b""})
        res = await verify.verify(s, requirements.deliverables(TASK), ["out/empty.dxf"])
        self.assertIn("no stored value", res["out/beam.xlsx"][0])
        self.assertTrue(res["out/memo.docx"][0].startswith("missing"))
        self.assertIn("does not compile", res["out/check.py"][0])
        self.assertEqual(res["out/empty.dxf"], ["the file is empty"])
        self.assertEqual(verify.report(res).count("\n"), 3)

    async def test_contents_digest(self):
        data, _ = ooxml.write_xlsx({"Results": [["M_max_kNm", 54], ["2M", "=B1*2"]]})
        s = FakeSession(files={"/app/out/beam.xlsx": data, "/app/out/check.py": b"print(1)\n"})
        s.exec_hook = lambda cmd, t: {"exit_code": 0, "output": "{\"M\": 54}", "timed_out": False} \
            if "python3" in cmd else None
        found = {}
        await verify.verify(s, {"out/beam.xlsx": "spreadsheet", "out/check.py": "python"}, contents=found)
        self.assertEqual(found["out/beam.xlsx"], "sheet Results: A1=M_max_kNm, B1=54, A2=2M, B2=108")
        self.assertEqual(found["out/check.py"], "exit 0; output: {\"M\": 54}")

    async def test_python_runs_and_exit_code(self):
        s = FakeSession(files={"/app/a.py": b"import sys\nsys.exit(3)\n"})
        s.exec_hook = lambda cmd, t: {"exit_code": 3, "output": "boom", "timed_out": False} if "python3" in cmd else None
        self.assertIn("exits with code 3", (await verify.verify(s, {"a.py": "python"}))["a.py"][0])


def _xlsx_call(path="out/beam.xlsx"):
    return ("write_xlsx", {"path": path, "sheets": {"Results": [["M_max_kNm", 54], ["delta_mm", "=B1/3"]]}})


def _docx_call():
    return ("write_docx", {"path": "out/memo.docx", "spec": {"blocks": [{"type": "paragraph", "text": "M = 54 kN m"}]}})


class TestLoop(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        os.environ["HORUS_ANUBIS"] = "1"
        self.addCleanup(os.environ.pop, "HORUS_ANUBIS", None)
        self.addCleanup(harness.set_client, None)

    def model(self, script):
        m = ScriptedModel(script)
        harness.set_client(m)
        return m

    async def test_repair_after_deterministic_findings(self):
        m = self.model([                                     # no input files: no separate planner conversation
            step(calls=[_xlsx_call(), _docx_call()]),                                             # worker
            step(calls=[("write_file", {"path": "out/check.py", "content": "print('M'\n"})]),
            step("Done: three files."),
            step(calls=[("write_file", {"path": "out/check.py", "content": "print('M_max_kNm', 54)\n"})]),  # repair
            step("Fixed the script."),
            step("PASS")])                                                                        # AEGIS review
        s = FakeSession(instruction=TASK, timeout=900)
        final = await loop.solve(s)
        repair = [r for r in m.requests if any("problems were found" in str(x.get("content")) for x in r["messages"])]
        self.assertTrue(repair, "the script error must go back to the worker")
        self.assertIn("does not compile", str(repair[0]["messages"][-1]["content"]))
        early = [x["content"] for x in repair[0]["messages"] if x.get("role") == "tool"]
        self.assertIn("[OSIRIS check of out/beam.xlsx: opens cleanly", early[0])
        self.assertIn("[OSIRIS check of out/check.py: the script does not compile", early[2])
        self.assertTrue(any("no input files; planning folded" in x for x in s.logs))
        review = m.requests[-1]["messages"][1]["content"]
        self.assertIn("Deliverable contents", review)
        self.assertIn("A1=M_max_kNm, B1=54", review)
        self.assertNotIn("still failing", final)
        cp = json.loads(s.fs["/tmp/horus_osiris/checkpoint.json"])
        self.assertEqual(cp["phase"], "delivered")
        self.assertEqual(cp["repairs"], 1)
        self.assertTrue(all(not f for f in cp["findings"].values()))
        self.assertEqual(m.script, [])

    async def test_resume_skips_finished_phases(self):
        s = FakeSession(instruction=TASK, timeout=900)
        cp = Checkpoint(s, TASK)
        await cp.save("worked", plan="p", summary="Wrote everything.", work=[{"role": "system", "content": "x"}])
        for c in (_xlsx_call(), _docx_call()):
            from anubis import tools as at  # pylint: disable=import-outside-toplevel
            from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
            from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
            await ToolBox(s, Evidence(), writable=True).run(c[0], json.dumps(c[1]))
            del at
        s.fs["/app/out/check.py"] = b"print(1)\n"
        m = self.model([step("PASS")])  # only the review is left
        final = await loop.solve(s)
        self.assertEqual(len(m.requests), 1)
        self.assertIn("Wrote everything.", final)
        self.assertTrue(any("resuming from checkpoint at phase 'worked'" in x for x in s.logs))

    async def test_model_failure_delivers_what_exists_and_says_so(self):
        err = status_error(400, "bad request")
        self.model([step(calls=[_xlsx_call()]), step(error=err), step(error=err), step(error=err)])
        s = FakeSession(instruction=TASK, timeout=900)
        final = await loop.solve(s)
        self.assertIn("still failing", final)
        self.assertIn("out/memo.docx: missing", final)
        cp = json.loads(s.fs["/tmp/horus_osiris/checkpoint.json"])
        self.assertEqual(cp["phase"], "delivered")

    async def test_nothing_produced_raises_for_a_rerun_and_keeps_the_checkpoint(self):
        err = status_error(400, "bad request")
        self.model([step(error=err)])
        s = FakeSession(instruction=TASK, timeout=900)
        with self.assertRaises(Exception):
            await loop.solve(s)
        cp = json.loads(s.fs["/tmp/horus_osiris/checkpoint.json"])
        self.assertEqual(cp["phase"], "working")
        self.assertIn("no input files", cp["plan"])

    async def test_planner_runs_when_there_are_input_files(self):
        m = self.model([step("1. read data.csv"), step(calls=[_xlsx_call(), _docx_call()]), step("Done."),
                        step("Done."), step("Done."), step("PASS"), step("Done.")])
        s = FakeSession(instruction=TASK, timeout=900, files={"/app/data.csv": b"a,b\n1,2\n"})
        await loop.solve(s)
        self.assertIn("at most 12 numbered steps", m.requests[0]["messages"][1]["content"])


class TestGenerationRetry(unittest.IsolatedAsyncioTestCase):
    async def test_malformed_tool_call_is_asked_again(self):
        from horus_llm import StreamBadRequest  # pylint: disable=import-outside-toplevel
        from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
        from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
        m = ScriptedModel([step(error=StreamBadRequest("Failed to parse tool call arguments as JSON")),
                           step("answer")])
        harness.set_client(m)
        self.addCleanup(harness.set_client, None)
        s = FakeSession(timeout=600)
        out = await harness.agent(s, [{"role": "user", "content": "x"}], ToolBox(s, Evidence(), writable=False), 0)
        self.assertEqual(out, "answer")
        self.assertTrue(any("unparsable tool call" in x for x in s.logs))

    async def test_request_too_large_compacts_and_retries(self):
        from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
        from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
        harness.set_client(ScriptedModel([step(error=status_error(413, "Request too large for model: reduce your "
                                                                       "message size")), step("answer")]))
        self.addCleanup(harness.set_client, None)
        s = FakeSession(timeout=600)
        msgs = [{"role": "user", "content": "x"}] + [
            {"role": "tool", "tool_call_id": f"t{i}", "content": "y" * 9000} for i in range(8)]
        out = await harness.agent(s, msgs, ToolBox(s, Evidence(), writable=False), 0)
        self.assertEqual(out, "answer")
        self.assertLess(sum(len(m["content"]) for m in msgs), 8 * 9000 / 2)
        self.assertTrue(any("request too large" in x for x in s.logs))

    async def test_salvaged_call_runs_without_asking_again(self):
        from horus_llm import StreamBadRequest  # pylint: disable=import-outside-toplevel
        from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
        from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
        err = StreamBadRequest("Failed to parse tool call arguments as JSON")
        err.body = {"message": "x", "code": "tool_use_failed", "failed_generation":
                    '<|channel|>commentary to=functions.bash <|constrain|>json<|message|>{"command": "echo hi\nthere"}'
                    "<|call|>"}
        m = ScriptedModel([step(error=err), step("answer")])
        harness.set_client(m)
        self.addCleanup(harness.set_client, None)
        s = FakeSession(timeout=600)
        msgs = [{"role": "user", "content": "x"}]
        out = await harness.agent(s, msgs, ToolBox(s, Evidence(), writable=False), 0)
        self.assertEqual(out, "answer")
        self.assertEqual(len(m.requests), 2)  # the salvaged call ran; no extra sample was asked for it
        self.assertTrue(any("salvaged (bash)" in x for x in s.logs))
        self.assertEqual(json.loads(msgs[1]["tool_calls"][0]["function"]["arguments"]), {"command": "echo hi\nthere"})

    async def test_unsalvageable_call_gets_one_hint_that_is_removed_after(self):
        from horus_llm import StreamBadRequest  # pylint: disable=import-outside-toplevel
        from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
        from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
        err = StreamBadRequest("Failed to parse tool call arguments as JSON")
        err.body = {"failed_generation": '{"name": "python", "arguments": {"code": "1"}}'}  # not a tool of the request
        m = ScriptedModel([step(error=err), step(error=err), step("answer")])
        harness.set_client(m)
        self.addCleanup(harness.set_client, None)
        s = FakeSession(timeout=600)
        msgs = [{"role": "user", "content": "x"}]
        await harness.agent(s, msgs, ToolBox(s, Evidence(), writable=False), 0)
        hints = [sum(1 for x in r["messages"] if x.get("content") == harness.GENERATION_HINT) for r in m.requests]
        self.assertEqual(hints, [0, 1, 1])
        self.assertFalse(any(x.get("content") == harness.GENERATION_HINT for x in msgs))
        self.assertTrue(any('provider copy: "{\\"name\\": \\"python\\"' in x for x in s.logs))

    def test_salvage_formats(self):
        names = {"bash", "write_file"}
        self.assertEqual(harness.salvage_calls('{"name": "bash", "arguments": "{\\"command\\": \\"ls\\"}"}', names)[0]
                         ["name"], "bash")
        self.assertEqual(json.loads(harness.salvage_calls('```json\n{"name": "write_file", "parameters": {"path": "a", '
                                                          '"content": "x\ny"}}\n``` trailing', names)[0]["arguments"]),
                         {"path": "a", "content": "x\ny"})
        self.assertEqual(harness.salvage_calls("to=functions.bash<|message|>{not json", names), {})
        self.assertEqual(harness.salvage_calls("plain text", names), {})

    async def test_other_bad_requests_still_fail(self):
        from horus_llm import StreamBadRequest  # pylint: disable=import-outside-toplevel
        from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
        from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
        harness.set_client(ScriptedModel([step(error=StreamBadRequest("invalid model name"))]))
        self.addCleanup(harness.set_client, None)
        s = FakeSession(timeout=600)
        with self.assertRaises(StreamBadRequest):
            await harness.agent(s, [{"role": "user", "content": "x"}], ToolBox(s, Evidence(), writable=False), 0)


def _scene(w=600, h=400):
    g = bytearray([255]) * (w * h)

    def rect(x0, y0, x1, y1):
        for y in range(y0, y1):
            g[y * w + x0:y * w + x1] = bytes(x1 - x0)
    rect(40, 40, 370, 50)
    rect(40, 225, 370, 235)
    rect(40, 50, 50, 225)
    rect(360, 50, 370, 225)
    for t in range(300):
        x, y = 420 + t * math.cos(math.radians(30)), 300 - t * math.sin(math.radians(30))
        for d in (-1, 0, 1):
            if int(x) < w and 0 <= int(y) + d < h:
                g[(int(y) + d) * w + int(x)] = 0
    for y in range(h):
        for x in range(w):
            if 38 <= math.hypot(x - 200, y - 320) <= 42:
                g[y * w + x] = 0
    return g


class TestRasterV2(unittest.TestCase):
    def test_elements(self):
        g = _scene()
        for filt in (0, 1, 2):
            o = raster.analyse_plan(raster.write_png_grey(600, 400, g, filt), units_per_pixel=0.02)
            self.assertEqual(o["lines_total"], 4)
            self.assertEqual(len(o["diagonals"]), 1)
            self.assertAlmostEqual(o["diagonals"][0]["angle_deg"], 30, delta=0.5)
            self.assertEqual(len(o["circles"]), 1)
            self.assertAlmostEqual(o["circles"][0]["radius_px"], 40, delta=1.5)
            self.assertEqual(o["rectangles"][0]["inner_size"], [6.2, 3.5])
            self.assertEqual(o["marks_total"], 0)

    def test_region_and_pooling(self):
        g = _scene()
        png = raster.write_png_grey(600, 400, g)
        o = raster.analyse_plan(png, region=[380, 0, 600, 400])
        self.assertEqual(o["lines_total"], 0)
        self.assertEqual(len(o["diagonals"]), 1)
        self.assertGreater(o["diagonals"][0]["from"][0], 400)  # full-image coordinates
        p = raster.analyse_plan(png, fast=True, units_per_pixel=0.02)
        self.assertEqual(p["pooling"], 2)
        self.assertAlmostEqual(p["rectangles"][0]["outer_size"][0], 6.6, delta=0.05)
        self.assertAlmostEqual(p["diagonals"][0]["angle_deg"], 30, delta=1)

    def test_crossed_diagonal_is_one_line(self):
        w, h = 400, 400
        g = bytearray([255]) * (w * h)
        for t in range(350):
            g[(380 - t) * w + 20 + t] = 0
            g[(381 - t) * w + 20 + t] = 0
        for y in range(h):
            g[y * w + 200] = 0  # a vertical line crossing it
        o = raster.analyse_plan(raster.write_png_grey(w, h, g))
        self.assertEqual(len(o["diagonals"]), 1)
        self.assertAlmostEqual(o["diagonals"][0]["length_px"], 350 * math.sqrt(2), delta=6)


if __name__ == "__main__":
    unittest.main()
