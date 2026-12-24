"""The two ways to reach Vercel, a push to GitHub and a manual upload, must send the same files and the same settings."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "deploy"))
import on_vercel  # noqa: E402  pylint: disable=wrong-import-position
import stage  # noqa: E402  pylint: disable=wrong-import-position


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class TestDeploy(unittest.TestCase):
    def test_the_allow_lists_are_the_same(self):
        kept = {line[2:] for line in read(".vercelignore").splitlines() if line.startswith("!/")}
        parents = {"bench", "bench/pharaoh", "web", "deploy"}
        own = {"vercel.json", "requirements-api.txt", "deploy/on_vercel.py"}
        self.assertEqual(kept - parents - own, set(stage.ENGINE) | set(stage.WEB))
        self.assertEqual({f"web/{n}" for n in on_vercel.WEB}, set(stage.WEB))
        closed = {line for line in read(".vercelignore").splitlines() if line.startswith("/")}
        self.assertEqual(closed, {"/*"} | {f"/{p}/*" for p in parents})

    def test_the_settings_are_the_same(self):
        git, manual = json.loads(read("vercel.json")), json.loads(read("deploy/vercel.json"))
        for key in ("framework", "functions", "rewrites"):
            self.assertEqual(git[key], manual[key], key)

    def test_a_push_to_main_never_publishes_to_production(self):
        self.assertIs(json.loads(read("vercel.json"))["git"]["deploymentEnabled"]["main"], False)

    def test_v9_is_not_built_inside_the_project_of_v8(self):
        """Until V9 has a Vercel project of its own, a build would run with the keys of V8."""
        self.assertIs(json.loads(read("vercel.json"))["git"]["deploymentEnabled"]["v9-amon"], False)

    def test_the_web_moves_to_the_root(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("web/app", "web/tests", "tests"):
                os.makedirs(os.path.join(d, name))
            for name, text in (("web/package.json", "web"), ("web/app/page.tsx", "p"), ("package.json", "{}"),
                               ("requirements.txt", "engine"), ("requirements-api.txt", "api")):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
            self.assertEqual(on_vercel.arrange(d), 2)
            self.assertEqual(on_vercel.arrange(d), 0)
            for name, text in (("package.json", "web"), ("app/page.tsx", "p"), ("requirements.txt", "api"), (".python-version", "3.12\n")):
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    self.assertEqual(f.read(), text)

    def test_it_refuses_to_run_outside_a_vercel_build(self):
        done = subprocess.run([sys.executable, os.path.join(ROOT, "deploy", "on_vercel.py")], capture_output=True, text=True,
                              env={**os.environ, "VERCEL": "1"}, check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "web", "package.json")))


if __name__ == "__main__":
    unittest.main()