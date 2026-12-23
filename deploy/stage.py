"""Builds the directory that is uploaded to Vercel: the web, the API and the engine modules it imports, nothing else.

    python deploy/stage.py <empty or previous staging directory>

The list below is an allow list. Campaign data, notes, tests and anything untracked never reach the host: only files
that git tracks at HEAD are copied, and the script stops if one of them has uncommitted changes.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = ["api", "amonra", "ptah", "thoth", "amun", "anubis", "osiris", "phoenix", "harness.py", "taskbridge.py", "LICENSE",
          "horus_core.py", "horus_evidence.py", "horus_llm.py", "horus_mcp.py", "horus_router.py", "horus_tools.py",
          "bench/pharaoh/run.py", "bench/pharaoh/problems.py"]
WEB = ["web/app", "web/components", "web/i18n", "web/lib", "web/public", "web/package.json", "web/package-lock.json", "web/next.config.ts",
       "web/postcss.config.mjs", "web/tsconfig.json"]
MARK = ".horus-stage"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, check=True).stdout


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    out = os.path.abspath(sys.argv[1])
    dirty = git("status", "--porcelain", "--", *ENGINE, *WEB, "requirements-api.txt", "deploy")
    if dirty:
        print("commit these changes first:\n" + dirty)
        return 1
    if os.path.isdir(out) and os.listdir(out) and not os.path.exists(os.path.join(out, MARK)):
        print(f"{out} is not empty and was not made by this script")
        return 1
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):  # .vercel holds the link to the project
        path = os.path.join(out, name)
        if name != ".vercel":
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    files = git("ls-files", "-z", "--", *ENGINE, *WEB).split("\0")[:-1]
    pairs = [(f, f[4:] if f.startswith("web/") else f) for f in files]
    pairs += [("requirements-api.txt", "requirements.txt"), ("deploy/vercel.json", "vercel.json")]
    for src, dst in pairs:
        target = os.path.join(out, *dst.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, *src.split("/")), target)
    for name, text in ((MARK, ""), (".python-version", "3.12\n")):
        with open(os.path.join(out, name), "w", encoding="ascii", newline="\n") as f:
            f.write(text)
    print(f"{len(pairs)} files from {git('rev-parse', '--short=12', 'HEAD').strip()} in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
