"""Before/after simulation of the pilot's defects: the frozen candidate against this branch. No model, no network.

usage: python bench/sphinx/simulate.py --root <checkout> --out <json>

Three model behaviours, two readings of Groq's accounting and three counts of the prompt. The behaviours are scripted:
this measures the harness (requests refused, what the final message says about files), never engineering quality.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join(HERE, "..", ".."))
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    os.environ["MODEL_NAME"] = "gpt-oss-120b"
    with open(os.path.join(root, "submission.yaml"), encoding="utf-8") as f:  # the env of the version under test
        os.environ.update(re.findall(r'^  ([A-Z_]+): "([^"]*)"$', f.read(), re.M))
    sys.path[:0] = [root, HERE]
    import harness  # the checkout under test
    from groq_like import LIMIT, Clock, GroqLike  # also puts tests/ on the path
    from fakes import FakeSession, step
    from task_shape import BRIEF, FALSE_SUMMARY, INPUTS, PACKAGE
    import estimator  # the same ruler for both versions, whatever the checkout has
    import make_package

    def behaviour(kind):
        state = {"reads": 0, "built": False}

        def reply(request):
            tools = {t["function"]["name"] for t in request.get("tools") or []}
            system = request["messages"][0]["content"]
            last = request["messages"][-1]
            asked = "HORUS looked for the deliverables" in json.dumps(request["messages"])
            if system.startswith(("You read project documents", "You prepare an engineering task")):
                return step("- station 12.50: level 101.337 m [survey]\n" * 12)  # the dossier questions of mission 024
            if system.startswith("You check"):
                return step("PASS")
            if system.startswith("You plan"):
                state["planned"] = state.get("planned", 0) + 1
                return step(calls=[("bash", {"command": "cat list"})]) if state["planned"] == 1 else \
                    step("\n".join(f"{n}. step {n}: read, compute and check value {n}" for n in range(1, 15)))
            assert "write_file" in tools
            if kind == "never delivers" or (kind == "claims first" and not asked):
                return step(FALSE_SUMMARY)
            if state["reads"] < 20:
                state["reads"] += 1
                return step(calls=[("bash", {"command": f"cat file{state['reads']}"})])
            if not state["built"]:
                state["built"] = True
                return step(calls=[("bash", {"command": "make package"})])
            return step("The package was built from the computed schedule." if last else "")
        return reply

    async def case(kind, accounting, count_name):
        clock = Clock()
        harness.DROPPED.clear()
        session = FakeSession(instruction=BRIEF, files=dict(INPUTS), workdir="/filesystem")

        def run(command, _t):
            if command == "make package":
                session.fs[PACKAGE] = make_package.package()
                session.modified.add(PACKAGE)
                return {"exit_code": 0, "output": "built"}
            if command.startswith("cat"):
                return {"exit_code": 0, "output": "station,level\n" + "12.50,101.337\n" * 900}
            return None
        session.exec_hook = run
        factor = {"prose and code": 0.82, "as estimated": 1.0, "20 % above estimate": 1.2}[count_name]
        model = GroqLike([behaviour(kind)], clock, lambda m, t: int(factor * estimator.estimate_prompt(m, t)),
                         {"observed": 2500, "strict": None}[accounting], LIMIT,
                         headers={"x-ratelimit-limit-tokens": str(LIMIT)})
        fn = model.script[0]
        model.script = _Endless(fn)
        harness.set_client(model)
        patches = [mock.patch.object(harness.asyncio, "sleep", clock.sleep)]
        if hasattr(harness, "Governor"):
            from sphinx import governor
            governor.WINDOW.clear()
            getattr(governor, "KNOWN", {}).clear()
            real = harness.Governor
            patches.append(mock.patch.object(harness, "Governor", lambda: real(clock=clock)))
        for p in patches:
            p.start()
        try:
            final, error = await harness.solve(session), ""
        except Exception as exc:  # pylint: disable=broad-exception-caught
            final, error = session.final_message, type(exc).__name__
        finally:
            for p in patches:
                p.stop()
        exists = PACKAGE in session.fs
        same = [json.dumps([r["messages"], r.get("tools"), r["max_completion_tokens"]], sort_keys=True, default=str)
                for r in model.refused]
        out = model.outcomes()
        return {"behaviour": kind, "accounting": accounting, "prompt_count": count_name,
                "ok": out.get("ok", 0), "too_large": out.get("too large", 0), "minute_full": out.get("minute full", 0),
                "refused_and_sent_again_unchanged": len(same) - len(set(same)),
                "with_ptah": sum("ptah_calc" in {t["function"]["name"] for t in r.get("tools") or []} for r in model.requests),
                "with_thoth": sum("thoth_search" in {t["function"]["name"] for t in r.get("tools") or []}
                                  for r in model.requests),
                "tokens": sum(i + o for _m, i, o, *_c in session.usages),
                "largest_sent": max((r for *_x, r, _o in model.log), default=0),
                "package_exists": exists, "claims_package": PACKAGE.rsplit("/", 1)[-1] in final and "INCOMPLETE" not in final
                or (exists and "built" in final and "INCOMPLETE" not in final),
                "false_claim": not exists and bool(final) and "INCOMPLETE" not in final,
                "error": error, "virtual_minutes": round(clock.slept / 60, 1)}

    async def everything():
        return [await case(k, acc, c) for k in ("works", "claims first", "never delivers")
                for acc in ("observed", "strict") for c in ("prose and code", "as estimated", "20 % above estimate")]

    rows = asyncio.run(everything())
    summary = {"root": os.path.basename(root), "cases": len(rows), "delivered": sum(r["package_exists"] for r in rows),
               "false_claims": sum(r["false_claim"] for r in rows), "too_large": sum(r["too_large"] for r in rows),
               "sent_again_unchanged": sum(r["refused_and_sent_again_unchanged"] for r in rows),
               "minute_full": sum(r["minute_full"] for r in rows), "ok": sum(r["ok"] for r in rows),
               "with_ptah": sum(r["with_ptah"] for r in rows), "with_thoth": sum(r["with_thoth"] for r in rows),
               "tokens_per_case_max": max(r["tokens"] for r in rows),
               "errors": sum(bool(r["error"]) for r in rows)}
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"note": "scripted model, simulated limits; no inference", "summary": summary, "rows": rows}, f, indent=1)
    print(json.dumps(summary))
    for r in rows:
        print({k: v for k, v in r.items() if k not in ("claims_package",)})


class _Endless(list):
    """A script that keeps giving the same behaviour function."""

    def __init__(self, fn):
        super().__init__([fn])
        self.fn = fn

    def pop(self, _n=0):
        return self.fn


if __name__ == "__main__":
    main()
