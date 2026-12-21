"""Live check of the short schemas and of large requests on an original synthetic brief (never a benchmark task).

usage: GROQ_API_KEY=... python bench/sphinx/live_tools.py --out <json> [--max 12]
Prints and stores counts, tool names and token figures only.
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
os.environ.update(MODEL_NAME="openai/gpt-oss-120b", HORUS_TPM_LIMIT="auto", OPENAI_API_KEY=os.environ["GROQ_API_KEY"],
                  OPENAI_BASE_URL="https://api.groq.com/openai/v1")
sys.path[:0] = [ROOT, HERE, os.path.join(ROOT, "tests")]
import harness  # noqa: E402
from fakes import FakeSession  # noqa: E402
from ptah.oracle import Engine  # noqa: E402
from sphinx.focus import nearest  # noqa: E402
from task_shape import BRIEF  # noqa: E402
from thoth import Thoth  # noqa: E402

SPEC = "\n".join(f"{n}.{k} Station {n * 10 + k}: level {100 + n * 0.137 + k * 0.011:.3f} m, tolerance {k + 2} mm."
                 for n in range(1, 40) for k in range(1, 6)) + "\nClause 41.2 Beam deflection shall not exceed L/360.\n"
QUESTIONS = """

## Questions for this session (answer these only; the files of the task above are not here, only
/filesystem/specification.md; do not write files)
1. A simply supported beam, span 6 m, uniform load 12 kN/m over the whole span, E = 200 GPa, I = 8.0e7 mm^4: maximum
   bending moment and deflection, with ptah_calc.
2. Which clause of the project specification limits beam deflection, and to what? Find it with thoth_search.
3. Unit cost of 1 m2 of wall: 12.5 blocks at 1.80 each and 0.02 m3 of mortar at 95.00 per m3, indirect 10 %, profit
   8 %, with calculate_apu.
4. The level of station 32 in the specification, with read_file.
Reply with the four answers, one line each."""


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--max", type=int, default=12)
    a = ap.parse_args()
    s = FakeSession(instruction=BRIEF + QUESTIONS, files={"/filesystem/specification.md": SPEC.encode()}, workdir="/filesystem")
    box_name = "sphinx-live-tools"  # commands of the model run here: no network, no key, removed at the end
    subprocess.run(["docker", "run", "-d", "--rm", "--name", box_name, "--network", "none", "-w", "/filesystem",
                    "python:3.12-slim", "sleep", "1800"], check=True, capture_output=True)
    subprocess.run(["docker", "exec", "-i", box_name, "sh", "-c", "cat > /filesystem/specification.md"],
                   input=SPEC.encode(), check=True)

    def shell(command, timeout):
        r = subprocess.run(["docker", "exec", box_name, "timeout", str(min(timeout, 60)), "bash", "-c", command],
                           capture_output=True, text=True, check=False)
        return {"exit_code": r.returncode, "output": (r.stdout + r.stderr)[-20000:]}
    s.exec_hook = shell
    rows, real = [], harness.complete

    async def tap(client, reply, **request):
        if len(rows) >= a.max:
            raise harness.RequestTooLarge("request budget of this check used up")
        row = {"estimated_prompt": gov.prompt_tokens(request["messages"], request.get("tools")),
               "max_out": request["max_completion_tokens"], "effort": request["reasoning_effort"],
               "tools": [t["function"]["name"] for t in request.get("tools") or []]}
        rows.append(row)
        t0 = time.time()
        try:
            await real(client, reply, **request)
        except Exception as exc:
            row.update(status=getattr(exc, "status_code", None), error=str(exc)[:160].split("organization")[0])
            raise
        u = reply.usage
        row.update(status=200, prompt=u.prompt_tokens, completion=u.completion_tokens, seconds=round(time.time() - t0, 2),
                   cached=getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", None),
                   calls=[[c["name"], c["arguments"][:300]] for c in reply.calls.values()], limits=reply.limits)
        return reply

    harness.complete = tap
    gov = harness.Governor()
    gov.task = s.instruction
    roles = ["ATLAS", "THOTH", "MIDAS"]
    engine = Engine(roles)
    box = harness.ToolBox(s, harness.Evidence(), writable=True, apu=True, engine=engine,
                          thoth=Thoth(s, [(len(SPEC), "/filesystem/specification.md")]))
    box.near = nearest(engine, s.instruction)
    results, run = [], box.run

    async def watched(name, args):
        out = await run(name, args)
        results.append([name, out[0][:260]])
        return out
    box.run = watched
    error = ""
    try:
        final = await harness.agent(s, harness.conversation(harness.WORKER, s, s.instruction), box, 0, gov=gov)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        final, error = "", f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        subprocess.run(["docker", "rm", "-f", box_name], capture_output=True, check=False)
    out = {"requests": rows, "tool_results": results, "governor": gov.stats, "limit": gov.limit, "final": final, "error": error}
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps(out, indent=0, ensure_ascii=False))


asyncio.run(main())
