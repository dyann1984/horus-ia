"""HORUS V4 PHARAOH: THOTH evidence, AEGIS formula/physics/normative checks, token compaction, quota handling,
Vertex preparation and the experimental benchmark's separation from official results."""
import asyncio
import copy
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

import harness
import ptah
from fakes import FakeSession
from horus_evidence import Evidence
from horus_tools import ToolBox
from phoenix.providers import Provider, QuotaExhausted, RouterClient, default_catalog, stated_limit
from ptah import aegis, formulas, physics
from ptah.oracle import Engine, compact
from thoth import Index, Thoth, citations
from test_phoenix import Err, Reply, router

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = ("Design basis\nLoads follow ASCE 7-22.\nSection 2.3.1 gives the basic combinations.\n"
        "Deflection limits: span/360 per project specification PS-01.\n\nElectrical\nCables per IEC 60364-5-52 "
        "Table B.52.4.\n")
BEAM = {"L": "6 m", "EI": "20000 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
        "loads": [{"type": "udl", "w": "10 kN/m"}]}


class Thot(unittest.IsolatedAsyncioTestCase):
    def index(self):
        idx = Index()
        idx.add("/app/spec.md", SPEC)
        return idx

    def test_search_quotes_with_location_and_hash(self):
        hits = self.index().search("basic load combinations")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["path"], "/app/spec.md")
        self.assertRegex(hits[0]["lines"], r"^\d+-\d+$")
        self.assertEqual(len(hits[0]["sha256_12"]), 12)
        self.assertEqual(Index().search("anything"), [])

    def test_locate_designation_and_clause_or_says_not_found(self):
        idx = self.index()
        self.assertTrue(idx.locate("ASCE 7-22 Section 2.3.1")["found"])
        self.assertTrue(idx.locate("IEC 60364-5-52 Table B.52.4")["found"])
        miss = idx.locate("ASCE 7-22 Section 12.8.6")
        self.assertFalse(miss["found"])
        self.assertIn("clause", miss["reason"])
        self.assertFalse(idx.locate("ACI 318-19")["found"])
        self.assertEqual(citations("built en 2026 with steel"), [])
        self.assertIn("ASCE 7-22 section 2.3.1", citations("per ASCE 7-22 section 2.3.1, the load"))

    async def test_task_files_indexed_through_the_session(self):
        s = FakeSession(files={"/app/spec.md": SPEC.encode(), "/app/data.bin": b"\x00\x01"})
        th = Thoth(s, [(len(SPEC), "/app/spec.md"), (2, "/app/data.bin")])
        box = ToolBox(s, Evidence(), writable=False, thoth=th)
        self.assertIn("thoth_search", [t["function"]["name"] for t in box.specs()])
        out, _ = await box.run("thoth_search", json.dumps({"locate": "ASCE 7-22 section 2.3.1"}))
        self.assertTrue(json.loads(out)["found"])
        out, _ = await box.run("thoth_search", json.dumps({"query": "cable table"}))
        self.assertEqual(json.loads(out)["hits"][0]["path"], "/app/spec.md")
        self.assertEqual(th.index.summary()["files"], 1)


class AegisV4(unittest.TestCase):
    def result(self, calc="beam", inputs=None):
        spec = ptah.CALCS[calc]
        inputs = copy.deepcopy(inputs or BEAM)
        return spec.fn(inputs, "normal") if spec.budgeted else spec.fn(inputs)

    def test_formula_audit_passes_correct_and_fails_corrupted_results(self):
        r = self.result()
        self.assertTrue(formulas.audit(r))
        self.assertTrue(all(s == "PASS" for s, _ in formulas.audit(r)))
        r.outputs["M_max"]["value"] *= 1.05
        r.outputs["M_max"]["si"] *= 1.05
        self.assertEqual(aegis.review(r)["gates"][aegis.GATES[1]]["status"], "FAIL")
        general = self.result(inputs={**BEAM, "loads": [{"type": "udl", "w": "10 kN/m"},
                                                        {"type": "point", "x": "2 m", "P": "5 kN"}]})
        self.assertEqual(formulas.audit(general), [])  # no closed form: nothing claimed

    def test_physics_rules(self):
        r = self.result("carnot_limits", {"T_hot": "800 K", "T_cold": "300 K"})
        self.assertTrue(physics.scan(r))
        self.assertTrue(all(s == "PASS" for s, _ in physics.scan(r)))
        r.outputs["eta_carnot"]["value"] = 1.2
        r.outputs["eta_carnot"]["si"] = 1.2
        self.assertIn("FAIL", [s for s, _ in physics.scan(r)])
        hx = self.result("heat_exchanger", {"flow": "counterflow", "T_hot_in": "90 degC", "T_cold_in": "20 degC",
                                            "C_hot": "2000 W/K", "C_cold": "3000 W/K", "UA": "4000 W/K"})
        self.assertEqual(aegis.review(hx)["gates"][aegis.GATES[2]]["status"], "PASS")

    def test_limit_sources_are_located_in_the_task_documents(self):
        idx = Index()
        idx.add("/app/spec.md", SPEC)
        lim = [{"quantity": "deflection_max", "op": "<=", "value": "20 mm", "source": "ASCE 7-22 Section 2.3.1"}]
        g4 = aegis.review(self.result(), limits=lim, evidence=idx)["gates"][aegis.GATES[3]]
        self.assertEqual(g4["status"], "PASS")
        self.assertIn("located by THOTH in /app/spec.md", " ".join(g4["findings"]))
        lim[0]["source"] = "EN 1990 clause 6.4.3"
        g4 = aegis.review(self.result(), limits=lim, evidence=idx)["gates"][aegis.GATES[3]]
        self.assertEqual(g4["status"], "UNKNOWN")
        self.assertIn("not found in the task documents", " ".join(g4["findings"]))
        g4 = aegis.review(self.result(), limits=lim)["gates"][aegis.GATES[3]]  # no index: V3 behaviour
        self.assertEqual(g4["status"], "PASS")

    def test_deliverable_citations_checked(self):
        idx = Index()
        idx.add("/app/spec.md", SPEC)
        ok = aegis.deliverable_integrity("/app/r.md", 40, "Combinations per ASCE 7-22 section 2.3.1.", idx)
        self.assertEqual(ok["status"], "PASS")
        bad = aegis.deliverable_integrity("/app/r.md", 40, "Checked to ACI 318-19 section 22.5.", idx)
        self.assertEqual(bad["status"], "UNKNOWN")


class Tokens(unittest.IsolatedAsyncioTestCase):
    def test_traceability_block_sent_once_per_calc_and_task(self):
        e = Engine()
        seen = {}
        first = compact(e.run("beam", copy.deepcopy(BEAM)), seen)
        second = compact(e.run("beam", copy.deepcopy(BEAM)), seen)
        self.assertIn("references", first["result"])
        self.assertIn("disclaimer", first)
        self.assertNotIn("references", second["result"])
        self.assertNotIn("disclaimer", second)
        self.assertIn("traceability", second["result"])
        self.assertEqual(first["result"]["outputs"]["M_max"], "45 kN*m")
        self.assertLess(len(json.dumps(second)), len(json.dumps(first)))
        self.assertIn("references", compact(e.run("beam", copy.deepcopy(BEAM)))["result"])  # V3 call form unchanged

    def test_context_compaction_cuts_old_tool_results_only(self):
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "task " * 5000}]
        for k in range(8):
            msgs += [{"role": "assistant", "content": "", "tool_calls": []}, {"role": "tool", "content": str(k) * 9000}]
        removed = harness.compact_history(msgs, limit=30000)
        self.assertGreater(removed, 0)
        tools = [m["content"] for m in msgs if m["role"] == "tool"]
        self.assertTrue(all(len(t) == 9000 for t in tools[-4:]))
        self.assertIn("context compaction", tools[0])
        self.assertEqual(len(msgs[1]["content"]), 25000)
        self.assertEqual(harness.compact_history(msgs, limit=10 ** 9), 0)


class Quota(unittest.IsolatedAsyncioTestCase):
    def err(self, kind, limit, used, req, wait="1m2.5s"):
        """A 429 shaped like Groq's (synthetic text; the organisation id is fake)."""
        unit = {"TPM": "tokens per minute", "TPD": "tokens per day", "RPM": "requests per minute"}[kind]
        e = Err(429)
        e.args = (f"Error code: 429 - Rate limit reached for model `m` in organization `org_01abc` on {unit} "
                  f"({kind}): Limit {limit}, Used {used}, Requested {req}. Please try again in {wait}.",)
        return e

    def test_limit_statement_parsed(self):
        self.assertEqual(stated_limit(str(self.err("TPD", 200000, 199000, 3000)))[:4], ("TPD", 200000, 199000, 3000))
        self.assertEqual(stated_limit(str(self.err("TPD", 1, 1, 1, "7m12.5s")))[4], 432.5)
        self.assertIsNone(stated_limit("status 429"))

    async def test_paces_instead_of_hitting_the_minute_limit(self):
        now = [1000.0]
        slept = []

        async def sleep(s):
            slept.append(s)
            now[0] += s
        p = Provider("a", "https://a.invalid", "", "m", tpm=1000)
        r, c = router({"a": [Reply(tin=700, tout=100), Reply()]}, providers=[p], clock=lambda: now[0], sleep=sleep)
        await r.create(messages=[{"role": "user", "content": "x"}], max_completion_tokens=100)
        now[0] += 10
        await r.create(messages=[{"role": "user", "content": "y"}], max_completion_tokens=400)
        self.assertEqual(len(slept), 1)
        self.assertGreater(slept[0], 45)
        self.assertEqual(r.status()[0]["tpm"], 1000)

    async def test_learns_minute_limit_and_stops_on_daily_quota(self):
        p = Provider("a", "https://a.invalid", "", "m", tpm=None)
        r, c = router({"a": [self.err("TPM", 6000, 5900, 500), self.err("TPD", 200000, 199999, 900)]}, providers=[p])
        with self.assertRaises(Exception) as first:
            await r.create(messages=[])
        self.assertEqual(getattr(first.exception, "status_code", None), 429)  # minute limit: the harness waits
        self.assertEqual(p.tpm, 6000)
        r.health["a"].failures = 0
        r.health["a"].open_until = 0
        with self.assertRaises(QuotaExhausted) as daily:
            await r.create(messages=[])
        self.assertEqual(daily.exception.status_code, 402)  # not retried by harness.recover
        self.assertFalse(r.eligible())
        self.assertIn("Limit 200000", r.tracer.records[-1]["error"])
        self.assertNotIn("org_01abc", json.dumps(r.tracer.records))

    async def test_concurrency_slots_released_after_errors(self):
        p = Provider("a", "https://a.invalid", "", "m", max_concurrency=1)
        r, c = router({"a": [Err(500), Reply("ok")]}, providers=[p], breaker_after=10)
        with self.assertRaises(Err):
            await r.create(messages=[])
        out = await asyncio.wait_for(r.create(messages=[]), 2)
        self.assertEqual(out.choices[0].message.content, "ok")

    def test_vertex_prepared_but_blocked_at_zero_budget(self):
        env = {"MODEL_PROXY_URL": "https://proxy.invalid/v1", "MODEL_PROXY_KEY": "k", "HORUS_ENABLE_VERTEX": "1",
               "HORUS_MAX_USD": "0"}
        with mock.patch.dict(os.environ, env, clear=False):
            cat = default_catalog()
            vx = [p for p in cat if p.name == "vertex"][0]
            self.assertFalse(vx.free)
            r = RouterClient([vx], factory=lambda p: None)
            self.assertEqual(r.eligible(), [])
        with mock.patch.dict(os.environ, {**env, "HORUS_MAX_USD": "5", "HORUS_ENABLE_VERTEX": ""}, clear=False):
            r = RouterClient([vx], factory=lambda p: None)
            self.assertEqual(r.eligible(), [])  # the explicit switch is still off


class Benchmark(unittest.TestCase):
    def test_problem_set(self):
        sys.path.insert(0, os.path.join(ROOT, "bench", "pharaoh"))
        try:
            import problems as P
        finally:
            sys.path.pop(0)
        ps = P.problems()
        self.assertGreaterEqual(len(ps), 100)
        self.assertEqual({p["discipline"] for p in ps}, set(P.DISCIPLINES))
        self.assertEqual(len({p["id"] for p in ps}), len(ps))
        with open(os.path.join(ROOT, "bench", "pharaoh", "problems.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("import ptah", src)  # references are independent of PTAH
        self.assertNotIn("from ptah", src)
        self.assertEqual(P.problems(), ps)  # reproducible

    def test_experimental_results_never_go_to_artifacts(self):
        run = os.path.join(ROOT, "bench", "pharaoh", "run.py")
        bad = subprocess.run([sys.executable, run, "engine", "--root", ROOT, "--out",
                              os.path.join(ROOT, "artifacts", "x.json")], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("refused", bad.stdout + bad.stderr)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "artifacts", "x.json")))


if __name__ == "__main__":
    unittest.main()
