"""Live inference evaluation of HORUS through the provider router (PHOENIX V3, RA ACTIVATION).

Runs against a real provider (default: Groq). Every step is graded against values that were fixed
before the run (closed forms, also reproduced by PTAH). Nothing here is an official PLE result.

    python -m phoenix.live --out live.json [--tasks beam,voltage,lcc]

Steps
  1. availability  the model id is listed by the provider
  2. basic         plain answer, exact integer
  3. structured    response_format json_object, parsed and checked
  4. tool_call     the model calls ptah_calc, HORUS runs PTAH + AEGIS, the model answers from the result
  5. harness       full HORUS pipeline (triage, ORACLE engine, plan, work, AEGIS/OSIRIS review) on
                   engineering tasks in a sandbox directory; the written results.json is graded
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import tempfile
import time

from phoenix.providers import RouterClient, default_catalog

# Reference values fixed before any model call (closed forms; PTAH reproduces them):
#   beam:    M = wL^2/8 = 10*36/8 = 45 kN*m;  d = 5wL^4/(384 EI) = 5*10*1296/(384*20000) m = 8.4375 mm
#   voltage: dV = sqrt(3) I L (R cos + X sin) = 1.7320508*150*0.08*(0.32*0.8+0.08*0.6) = 6.31852 V
#   lcc:     PV = 50000 + 4000 * (1 - 1.08^-25)/0.08 = 92699.10
TASKS = {
    "beam": ("A simply supported steel beam spans 6 m between a pin and a roller and carries a uniformly "
             "distributed load of 10 kN/m over its full length. Its flexural rigidity EI is 20000 kN*m^2. "
             "Compute the maximum bending moment and the maximum deflection. Write results.json in the work "
             "directory with exactly these keys: M_max_kNm (number, kN*m) and deflection_max_mm (number, mm).",
             {"M_max_kNm": 45.0, "deflection_max_mm": 8.4375}),
    "voltage": ("A three-phase 400 V feeder 80 m long carries 150 A at power factor 0.8 lagging. The cable has "
                "R = 0.32 ohm/km and X = 0.08 ohm/km per conductor. Using the standard approximate formula "
                "dV = sqrt(3) I L (R cos phi + X sin phi), compute the voltage drop. Write results.json in the work "
                "directory with exactly these keys: delta_V (number, volts) and delta_V_pct (number, percent of 400 V).",
                {"delta_V": 6.31852, "delta_V_pct": 1.57963}),
    "lcc": ("An asset costs 50000 now and 4000 per year at the end of each year for 25 years, with no "
            "replacements and no salvage value. At an 8 % annual discount rate, compute the present value of "
            "the life-cycle cost. Write results.json in the work directory with exactly this key: "
            "present_value (number).",
            {"present_value": 92699.10}),
}
TOL = 0.005  # relative tolerance for grading


def close(got, want, tol=TOL) -> bool:
    try:
        return abs(float(got) - want) <= tol * abs(want)
    except (TypeError, ValueError):
        return False


class SandboxSession:
    """The serve-protocol session the harness expects, backed by a private temporary directory.

    Commands run with a stripped environment (no API keys) and a time limit; file paths outside the
    work directory are refused for read_file/write_file.
    """

    def __init__(self, instruction: str, seconds: float = 900):
        self.instruction = instruction
        self.root = tempfile.mkdtemp(prefix="horus-live-")
        self.workdir = os.path.join(self.root, "work")
        os.makedirs(self.workdir)
        self.mcp_servers = []
        self.final_message = ""
        self.deadline = time.monotonic() + seconds
        self.logs, self.usages = [], []

    def time_left(self):
        return self.deadline - time.monotonic()

    async def log(self, text):
        self.logs.append(text)

    async def usage(self, model, input_tokens=0, output_tokens=0, cache_read_tokens=0):
        self.usages.append((input_tokens, output_tokens))

    def _path(self, path):
        full = os.path.realpath(path if os.path.isabs(path) else os.path.join(self.workdir, path))
        if not (full + os.sep).startswith(os.path.realpath(self.root) + os.sep):
            import taskbridge
            raise taskbridge.TaskError(f"path outside the work directory: {path}")
        return full

    async def exec(self, command, timeout_sec=120):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.workdir, "LANG": "C.UTF-8"}
        try:
            proc = await asyncio.create_subprocess_exec(
                "bash", "-c", command, cwd=self.workdir, env=env,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await asyncio.wait_for(proc.communicate(), max(1, min(timeout_sec, 300)))
            timed_out = False
        except asyncio.TimeoutError:
            proc.kill()
            out, timed_out = b"", True
        text = out.decode("utf-8", "replace")
        return {"exit_code": proc.returncode, "output": text[-20000:], "truncated": len(text) > 20000,
                "timed_out": timed_out}

    async def read_file(self, path):
        import taskbridge
        try:
            with open(self._path(path), "rb") as f:
                return f.read()
        except OSError as exc:
            raise taskbridge.TaskError(str(exc)) from exc

    async def write_file(self, path, data, append=False):
        full = self._path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "ab" if append else "wb") as f:
            f.write(data.encode() if isinstance(data, str) else data)
        return os.path.getsize(full)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


def _tokens(router, since):
    recs = router.tracer.records[since:]
    return {"calls": len(recs), "ok": sum(r["status"] == "ok" for r in recs),
            "tokens_in": sum(r["tokens_in"] for r in recs), "tokens_out": sum(r["tokens_out"] for r in recs),
            "latency_ms": [r["latency_ms"] for r in recs if r["status"] == "ok"],
            "statuses": sorted({r["status"] for r in recs})}


async def step_availability(router):
    p = router.providers[0]
    import openai
    client = openai.AsyncOpenAI(base_url=p.base_url, api_key=p.key(), max_retries=1, timeout=60)
    models = await client.models.list()
    ids = [m.id for m in models.data]
    hit = next((m for m in models.data if m.id == p.model), None)
    extra = getattr(hit, "model_extra", None) or {}
    return {"pass": hit is not None, "provider": p.name, "model": p.model, "models_listed": len(ids),
            "context_window": extra.get("context_window"), "active": extra.get("active")}


async def step_basic(router):
    t = time.monotonic()
    r = await router.create(messages=[{"role": "user", "content": "What is 17 * 23? Reply with the number only."}],
                            max_completion_tokens=512, reasoning_effort="low")
    text = (r.choices[0].message.content or "").strip()
    return {"pass": re.sub(r"[^\d]", "", text) == "391", "reply": text[:40], "seconds": round(time.monotonic() - t, 2)}


async def step_structured(router):
    r = await router.create(
        messages=[{"role": "system", "content": "Reply with a JSON object only."},
                  {"role": "user", "content": 'Return {"a": 12.5, "b": 7.25, "sum": <a+b>, "unit": "m"} with the sum filled in.'}],
        response_format={"type": "json_object"}, max_completion_tokens=512, reasoning_effort="low")
    text = r.choices[0].message.content or ""
    try:
        data = json.loads(text)
        ok = close(data.get("sum"), 19.75, 1e-9) and data.get("unit") == "m"
    except ValueError:
        data, ok = None, False
    return {"pass": ok, "parsed": data}


async def step_tool_call(router):
    from horus_tools import ptah_spec
    from ptah.oracle import Engine, compact
    engine = Engine(["ATLAS"])
    messages = [{"role": "system", "content": "You are an engineer. Use ptah_calc for every calculation; "
                 "give every input with units. Answer with the number and unit."},
                {"role": "user", "content": TASKS["beam"][0].split(" Write results.json")[0]}]
    calls, aegis, ok_calls = [], None, 0
    for _ in range(5):
        r = await router.create(messages=messages, tools=[ptah_spec(engine)], tool_choice="auto",
                                max_completion_tokens=4096, reasoning_effort="medium")
        msg = r.choices[0].message
        if not msg.tool_calls:
            text = msg.content or ""
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))]
            m_ok = any(close(n, 45.0) for n in nums)
            d_ok = any(close(n, 8.4375) for n in nums)
            return {"pass": ok_calls > 0 and m_ok and d_ok, "tool_calls": calls, "successful_ptah_calls": ok_calls,
                    "aegis_overall": aegis, "moment_ok": m_ok, "deflection_ok": d_ok, "final": text[:300]}
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in msg.tool_calls]})
        for c in msg.tool_calls:
            record = {"name": c.function.name, "calc": None, "outcome": "ok"}
            try:
                a = json.loads(c.function.arguments or "{}")
                record["calc"] = a.get("calc")
                out = compact(engine.run(a.get("calc", ""), a.get("inputs") or {}, a.get("claims")))
                aegis = out["aegis"]
                ok_calls += 1
                content = json.dumps(out, separators=(",", ":"), default=str)
            except Exception as exc:  # pylint: disable=broad-exception-caught  # returned to the model, as the harness does
                record["outcome"] = f"{type(exc).__name__}: {str(exc)[:120]}"
                content = f"error: {type(exc).__name__}: {exc}"
            calls.append(record)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": content})
    return {"pass": False, "tool_calls": calls, "error": "no final answer after 5 turns"}


async def step_harness(router, name):
    import harness
    instruction, expected = TASKS[name]
    session = SandboxSession(instruction)
    harness.set_client(router)
    old = harness.EFFORT, harness.MAX_OUTPUT_TOKENS
    harness.EFFORT, harness.MAX_OUTPUT_TOKENS = "medium", 8192
    since = len(router.tracer.records)
    t = time.monotonic()
    try:
        final = await harness.solve(session)
        error = None
    except Exception as exc:  # pylint: disable=broad-exception-caught  # recorded, the run continues
        final, error = "", f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        harness.set_client(None)
        harness.EFFORT, harness.MAX_OUTPUT_TOKENS = old
    seconds = round(time.monotonic() - t, 1)
    got = {}
    try:
        with open(os.path.join(session.workdir, "results.json"), encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        pass
    checks = {k: {"expected": v, "got": got.get(k), "ok": close(got.get(k), v)} for k, v in expected.items()}
    tools = [ln[6:] for ln in session.logs if ln.startswith("tool: ")]
    triage = next((ln for ln in session.logs if ln.startswith("triage:")), "")
    session.close()
    return {"pass": bool(checks) and all(c["ok"] for c in checks.values()), "checks": checks, "seconds": seconds,
            "tool_calls": {n: tools.count(n) for n in sorted(set(tools))}, "triage": triage,
            "final_message": (final or "")[:400], "error": error, "usage": _tokens(router, since)}


async def run(tasks, trace_path=None, router=None) -> dict:
    router = router or RouterClient(default_catalog(), trace_path=trace_path)
    if not router.eligible():
        return {"error": "no provider configured: set GROQ_API_KEY (Codespaces secret)", "pass": False}
    out = {"date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "provider": router.providers[0].name,
           "model": router.providers[0].model, "steps": {}}
    for name, fn in (("availability", step_availability), ("basic", step_basic), ("structured", step_structured),
                     ("tool_call", step_tool_call)):
        since = len(router.tracer.records)
        try:
            out["steps"][name] = await fn(router)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            out["steps"][name] = {"pass": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        out["steps"][name]["usage"] = _tokens(router, since)
    for name in tasks:
        out["steps"][f"harness_{name}"] = await step_harness(router, name)
    out["passed"] = sum(1 for s in out["steps"].values() if s.get("pass"))
    out["total"] = len(out["steps"])
    out["totals"] = _tokens(router, 0)
    out["cost_usd"] = round(router.budget.spent_usd, 6)
    lat = sorted(out["totals"].pop("latency_ms"))
    out["totals"]["latency_ms_median"] = lat[len(lat) // 2] if lat else None
    out["totals"]["latency_ms_p95"] = lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else None
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", default="beam,voltage,lcc")
    ap.add_argument("--trace")
    a = ap.parse_args()
    tasks = [t for t in a.tasks.split(",") if t]
    res = asyncio.run(run(tasks, a.trace))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, default=str)
    print(json.dumps({k: res.get(k) for k in ("provider", "model", "passed", "total", "totals", "cost_usd", "error")},
                     default=str))
    for k, v in res.get("steps", {}).items():
        print(k, "PASS" if v.get("pass") else "FAIL", v.get("error") or "")


if __name__ == "__main__":
    main()
