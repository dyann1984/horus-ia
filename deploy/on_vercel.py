"""Gives a checkout of the repository the layout that Vercel builds: the web at the root, beside api/ and the engine.

Vercel runs it as the install command of /vercel.json when a push to GitHub starts a build. deploy/stage.py makes the
same layout in another directory for a manual upload. It refuses to run anywhere else, because it moves files.
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = ("app", "components", "i18n", "lib", "public", "package.json", "package-lock.json", "next.config.ts", "postcss.config.mjs",
       "tsconfig.json")


def arrange(root: str) -> int:
    """Moves web/* to the root and puts the API's requirements where the Python builder reads them. Safe to repeat."""
    web = os.path.join(root, "web")
    names = [n for n in WEB if os.path.exists(os.path.join(web, n))]  # Vercel leaves the ignored directories, empty
    clash = [n for n in names if os.path.isdir(os.path.join(root, n))]
    if clash:
        raise SystemExit("already at the root: " + ", ".join(clash))
    for name in names:  # a file of the same name is replaced: Vercel leaves an empty package.json before it installs
        os.replace(os.path.join(web, name), os.path.join(root, name))
    shutil.copyfile(os.path.join(root, "requirements-api.txt"), os.path.join(root, "requirements.txt"))
    with open(os.path.join(root, ".python-version"), "w", encoding="ascii", newline="\n") as f:
        f.write("3.12\n")
    return len(names)


if __name__ == "__main__":
    if not (os.environ.get("VERCEL") and ROOT.startswith("/vercel/")):  # "vercel build" on a computer also sets VERCEL
        sys.exit("this script moves files of the checkout: it only runs in a Vercel build")
    print(f"{arrange(ROOT)} entries of web/ moved to the root")