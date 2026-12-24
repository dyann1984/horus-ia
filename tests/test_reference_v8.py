"""A project of V8 must give the same in V9, section by section. If this fails, the figures changed: explain it or undo it."""
import importlib.util
import json
import os
import unittest

try:
    import reportlab  # noqa: F401
except ImportError:  # the PLE entry's environment has no web dependencies
    raise unittest.SkipTest("requirements-api.txt is not installed") from None

from amonra.project.run import execute  # noqa: E402
from amonra.project.scenarios import search  # noqa: E402

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference")
_spec = importlib.util.spec_from_file_location("reference_make", os.path.join(HERE, "make.py"))
make = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make)
with open(os.path.join(HERE, "v8.json"), encoding="utf-8") as f:
    V8 = json.load(f)


class SameFigures(unittest.TestCase):
    def test_every_reference_project(self):
        self.assertEqual(set(V8["projects"]), set(make.SPECS))
        for name, spec in make.SPECS.items():
            with self.subTest(name):
                got = make.freeze(execute, spec)
                self.assertEqual(got["figures"], V8["projects"][name]["figures"])
                self.assertEqual({k for k, v in got["sha256"].items() if v != V8["projects"][name]["sha256"][k]}, set())

    def test_the_same_refusals(self):
        self.assertTrue(all(V8["refused"].values()))
        self.assertEqual({k: make.refusal(execute, v) for k, v in make.REFUSED.items()}, V8["refused"])

    def test_scenario_lab(self):
        for name, sha in V8["search"].items():
            self.assertEqual(make.digest(search(make.SPECS[name])), sha, name)


if __name__ == "__main__":
    unittest.main()
