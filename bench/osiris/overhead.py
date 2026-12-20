"""Deterministic measure of the fixed part of every model request (tool specs + worker system/policy text) that a
HORUS checkout builds for each benchmark problem. No model is called.

    python bench/osiris/overhead.py --root <checkout> [--osiris]   -> JSON on stdout

Characters, not tokens: a provider's tokenizer is not available offline; for English JSON and prose one token is
roughly four characters.
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--osiris", action="store_true")
    a = ap.parse_args()
    if a.osiris:
        os.environ["HORUS_ANUBIS"] = "1"
    sys.path[:0] = [a.root, HERE, os.path.join(a.root, "tests")]
    from fakes import FakeSession  # pylint: disable=import-outside-toplevel
    import harness  # pylint: disable=import-outside-toplevel
    from horus_evidence import Evidence  # pylint: disable=import-outside-toplevel
    from horus_router import triage  # pylint: disable=import-outside-toplevel
    from horus_tools import ToolBox  # pylint: disable=import-outside-toplevel
    from ptah.oracle import Engine  # pylint: disable=import-outside-toplevel
    from problems import PROBLEMS  # pylint: disable=import-outside-toplevel
    loop = requirements = None
    if a.osiris:
        from osiris import loop, requirements  # pylint: disable=import-outside-toplevel
    rows = {}
    for p in PROBLEMS:
        task = p["statement"]
        tri = triage(task, [], [])
        engine = Engine(tri.active, tri.tier, lambda: 1200)
        if not engine.allowed:
            engine = None
        s = FakeSession(instruction=task)
        box = ToolBox(s, Evidence(), writable=True, apu="MIDAS" in tri.active, engine=engine)
        policy = harness.POLICY.format(roles=", ".join(tri.active), briefs=tri.brief()) + harness.PTAH_POLICY
        if loop is not None:
            required = requirements.deliverables(task)
            params = inspect.signature(loop._focus_tools).parameters  # pylint: disable=protected-access
            if "task" in params:
                loop._focus_tools(box, required, [], task, early=True)  # pylint: disable=protected-access
            else:
                loop._focus_tools(box, required, [])  # pylint: disable=protected-access
            if engine is not None and hasattr(loop, "_focus_catalog"):
                loop._focus_catalog(engine, task)  # pylint: disable=protected-access
            policy += loop.OSIRIS_POLICY + "\n\n" + requirements.checklist(task)
        specs = json.dumps(box.specs())
        rows[p["id"]] = {"tools": len(box.specs()), "spec_chars": len(specs),
                         "prompt_chars": len(harness.WORKER) + len(policy) + len(task)}
    total = {k: sum(r[k] for r in rows.values()) for k in ("spec_chars", "prompt_chars")}
    print(json.dumps({"root": a.root, "osiris": a.osiris, "per_problem": rows, "total": total}))


if __name__ == "__main__":
    main()
