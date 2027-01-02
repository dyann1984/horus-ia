"""The guard against real shell commands that destroy a deliverable (needs a POSIX shell; skipped on Windows)."""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest

import taskbridge
from ptah import ifc
from sphinx import bim, delivery
from sphinx.guard import Guard
from test_ifc import SQUARE, built

DESTROY = {
    "rm": "rm -f model.ifc", "rm folder": "cd .. && rm -rf submission", "moved away": "mv model.ifc /tmp/elsewhere.$$ && rm /tmp/elsewhere.$$",
    "emptied": ": > model.ifc", "cut": "head -c 400 model.ifc > t && mv t model.ifc", "typed over": "printf 'ISO-10303-21; by hand' > model.ifc",
    "old file moved over": "cp ../old.ifc o.ifc && touch -d 2020-01-01 o.ifc && mv o.ifc model.ifc",
    "old copy over": "cp -p ../old.ifc model.ifc", "damaged in place": "sed -i 's/IFCSIUNIT/IFCSIUNITS/; s/^#1=.*//' model.ifc && touch -d 2020-01-01 model.ifc",
    "a folder in its place": "rm model.ifc && mkdir model.ifc", "a dead link": "ln -sf /nowhere/at/all model.ifc",
    "template put back": "cp -p ../empty.ifc model.ifc", "script that fails half way": "set -e; rm -f model.ifc; python3 -c 'raise SystemExit(1)'"}


class Shell:
    """The parts of a task session the guard uses, on a real folder."""

    def __init__(self, root):
        self.root, self.workdir, self.instruction = root, root, ""

    async def exec(self, command, timeout_sec=60):
        done = subprocess.run(["bash", "-c", command], cwd=self.root, capture_output=True, text=True, timeout=timeout_sec, check=False)
        return {"exit_code": done.returncode, "output": done.stdout + done.stderr}

    async def read_file(self, path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError as exc:
            raise taskbridge.TaskError(str(exc)) from exc

    async def write_file(self, path, data, append=False):
        try:
            with open(path, "wb") as f:
                return f.write(data.encode() if isinstance(data, str) else data)
        except OSError as exc:
            raise taskbridge.TaskError(str(exc)) from exc


@unittest.skipUnless(os.name == "posix", "needs a POSIX shell")
class Destruction(unittest.IsolatedAsyncioTestCase):
    async def lose(self, command, first):
        """(what is on disk after the guard looked, the guard) for one destructive command run on a file `first`."""
        with tempfile.TemporaryDirectory(dir="/var/tmp") as root:
            os.mkdir(root + "/submission")
            path = root + "/submission/model.ifc"
            for name, data in (("old.ifc", b"ISO-10303-21; rubbish"), ("empty.ifc", EMPTY)):
                with open(f"{root}/{name}", "wb") as f:
                    f.write(data)
                os.utime(f"{root}/{name}", (1.5e9, 1.5e9))
            shell = Shell(root)

            async def changed():
                out = (await shell.exec(f"find {root} -type f -mmin -5 -name '*.ifc' -printf '%s\\t%p\\n'"))["output"]
                return {p: int(n) for n, p in (line.split("\t") for line in out.splitlines() if "\t" in line)}
            guard = Guard(shell, [delivery.Item("submission/model.ifc", True)], [], "", changed)
            await shell.write_file(path, first)
            await guard.observe()
            await shell.exec("cd submission && " + command)
            await guard.observe()
            await guard.settle()
            try:
                return await shell.read_file(path), guard
            except taskbridge.TaskError:
                return None, guard

    async def test_no_command_loses_the_last_valid_model(self):
        good = built()
        for name, command in DESTROY.items():
            with self.subTest(name):
                left, guard = await self.lose(command, good)
                self.assertEqual(left, good)
                self.assertGreaterEqual(guard.stats["restored"], 1)

    async def test_nor_the_last_readable_one(self):
        rough, example = built(), built(lambda m, b: m.pset(b, "More", {"k": 1}))
        token = ifc.REFERENCES.set((("example.ifc", example),))
        self.addCleanup(ifc.REFERENCES.reset, token)
        for name, command in DESTROY.items():
            with self.subTest(name):
                self.assertEqual((await self.lose(command, rough))[0], rough)

    async def test_the_writer_keeps_a_copy_for_one_command(self):
        with tempfile.TemporaryDirectory(dir="/var/tmp") as root:
            with open(root + "/horus_ifc.py", "w", encoding="utf-8") as f:
                f.write(bim.source())
            os.mkdir(root + "/submission")
            code = (f"import sys, os; sys.path.insert(0, {root!r}); import horus_ifc as h; m = h.Model('P'); "
                    f"m.add('IfcBuilding', 'B', m.site, footprint={SQUARE!r}, height=3, storeys=[0]); "
                    "m.save('submission/model.ifc'); os.remove('submission/model.ifc')")
            shell = Shell(root)
            await shell.exec(f'python3 -c "{code}"')

            async def changed():
                return {}
            guard = Guard(shell, [delivery.Item("submission/model.ifc", True)], [], "", changed)
            guard.kept = root + "/kept"
            await guard.settle()
            self.assertEqual(ifc.check(await shell.read_file(root + "/submission/model.ifc"), ())[0], [])


def _empty() -> bytes:
    with contextlib.redirect_stdout(io.StringIO()):
        from test_ifc import writer
        m = writer().Model("empty")
        with tempfile.TemporaryDirectory() as d:
            m.save(os.path.join(d, "e.ifc"))
            with open(os.path.join(d, "e.ifc"), "rb") as f:
                return f.read()


EMPTY = _empty()

if __name__ == "__main__":
    unittest.main()
