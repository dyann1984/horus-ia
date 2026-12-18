"""Regression guard against bench/baseline.json: no synthetic router case or APU golden value may be lost,
and final messages never claim a verification."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))

import run_bench  # noqa: E402
from horus_evidence import Evidence  # noqa: E402
import harness  # noqa: E402


class TestRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(run_bench.DATA, encoding="utf-8") as f:
            cls.data = json.load(f)
        with open(run_bench.BASELINE, encoding="utf-8") as f:
            cls.baseline = json.load(f)

    def test_router_keeps_every_baseline_pass(self):
        now = run_bench.router_eval(self.data["router_cases"])
        before = {r["id"] for r in self.baseline["router"]["rows"] if r["pass"]}
        after = {r["id"] for r in now["rows"] if r["pass"]}
        self.assertEqual(before - after, set())
        self.assertGreaterEqual(now["recall_required"], self.baseline["router"]["recall_required"])

    def test_ptah_lab_against_its_baseline(self):
        import ptah_lab
        with open(os.path.join(ROOT, "bench", "ptah_baseline.json"), encoding="utf-8") as f:
            base = json.load(f)
        for name in ("ptah_dev.json", "ptah_val.json"):
            with open(os.path.join(ROOT, "bench", name), encoding="utf-8") as f:
                cases = json.load(f)
            acc = ptah_lab.accuracy(cases["analytic"])
            self.assertEqual(acc["passed"], acc["cases"], [r for r in acc["rows"] if not r["pass"]])
            units = ptah_lab.unit_errors(cases["unit_errors"])
            self.assertEqual(units["refused"], units["cases"])
            ext = ptah_lab.extremes(cases["extremes"])
            self.assertEqual(ext["passed"], ext["cases"], ext["rows"])
        self.assertEqual(ptah_lab.metamorphic()["held"], base["metamorphic"]["held"])
        self.assertGreaterEqual(ptah_lab.ablation_faults()["detected_full"], base["ablation_faults"]["detected_full"])

    def test_compare_flags(self):
        self.assertEqual(run_bench.compare(self.baseline, self.baseline), [])
        worse = json.loads(json.dumps(self.baseline))
        worse["router"]["rows"] = [dict(r, **{"pass": False}) for r in worse["router"]["rows"]]
        worse["apu"]["passed"] = 0
        worse["overhead"]["latency_ms_median"] *= 10
        flags = run_bench.compare(worse, self.baseline)
        self.assertTrue(any("router regression" in f for f in flags))
        self.assertIn("APU golden regression", flags)
        self.assertIn("latency_ms_median more than doubled", flags)

    def test_apu_golden(self):
        result = run_bench.apu_eval(self.data["apu_golden"])
        self.assertEqual(result["passed"], result["cases"], result["rows"])

    def test_final_message_never_claims_review(self):
        for summary, gaps in (("r", ""), ("", ""), ("r", "1. gap")):
            text = harness.compose_final(summary, gaps, Evidence())
            self.assertNotIn("PASS", text)
            self.assertNotIn("not confirmed", text)
            self.assertNotIn("verified", text.lower())


if __name__ == "__main__":
    unittest.main()
