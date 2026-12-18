"""Job kinds the PHOENIX service runs. Each handler is async and returns JSON-serialisable data."""
from __future__ import annotations

import asyncio
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


async def ptah(payload: dict) -> dict:
    """One deterministic PTAH calculation with AEGIS gates (compact view)."""
    from ptah.oracle import Engine, compact
    calc = payload.get("calc")
    if not isinstance(calc, str):
        raise ValueError("calc must be a string")
    out = Engine().run(calc, payload.get("inputs") or {}, payload.get("claims"), payload.get("limits"),
                       payload.get("rules"), payload.get("claim_tol"))
    return compact(out) if payload.get("detail") != "full" else out


async def _python(args, timeout):
    proc = await asyncio.create_subprocess_exec(sys.executable, *args, cwd=ROOT, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT,
                                                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise
    return proc.returncode, out.decode("utf-8", "replace")


async def selftest(payload: dict) -> dict:
    """The full offline test suite, as a job (unit, integration and regression tests)."""
    t = time.monotonic()
    code, out = await _python(["-m", "unittest", "discover", "-s", "tests"], 900)
    tail = [ln for ln in out.splitlines() if ln.startswith(("Ran ", "OK", "FAILED", "FAIL:", "ERROR:"))]
    return {"exit_code": code, "summary": tail[-12:], "seconds": round(time.monotonic() - t, 1)}


async def maat_lab(payload: dict) -> dict:
    """The MAAT laboratory (validation, fault injection, fuzzing) as a job."""
    t = time.monotonic()
    code, out = await _python(["bench/maat_lab.py"], 1800)
    import json
    try:
        start = out.index("{")
        data = json.loads(out[start:])
    except ValueError:
        data = {"raw_tail": out[-2000:]}
    keep = {k: data.get(k) for k in ("maat_val", "faults_detected", "fuzz_calls", "fuzz_defects", "regression_flags")
            if k in data}
    return {"exit_code": code, **keep, "seconds": round(time.monotonic() - t, 1)}


def llm_probe_factory(router):
    async def llm_probe(payload: dict) -> dict:
        """A short model call through the provider router (checks a provider end to end)."""
        question = str(payload.get("prompt") or "Reply with the single word: ready")[:2000]
        t = time.monotonic()
        result = await router.create(messages=[{"role": "user", "content": question}], max_tokens=64)
        text = result.choices[0].message.content or ""
        return {"reply": text[:500], "seconds": round(time.monotonic() - t, 2),
                "trace": router.tracer.records[-1] if router.tracer.records else None}
    return llm_probe


def live_eval_factory(router):
    async def live_eval(payload: dict) -> dict:
        """Real-model evaluation (phoenix.live) through this service's router, so the panel shows its traces."""
        from phoenix import live
        tasks = [t for t in (payload.get("tasks") or ["beam"]) if t in live.TASKS][:3]
        return await live.run(tasks, router=router)
    return live_eval


async def ple_task(payload: dict) -> dict:
    """Official PLE tasks are not run here: they need eval/run.py, Docker task images and the declared
    google-cloud model; results produced any other way are not valid artifacts (docs/rules.md)."""
    raise RuntimeError("PLE tasks run only through the official eval/run.py with Docker and the declared "
                       "google-cloud model; this service does not substitute the official evaluator")


def registry(router=None) -> dict:
    out = {"ptah": ptah, "selftest": selftest, "maat_lab": maat_lab, "ple_task": ple_task}
    if router is not None:
        out["llm_probe"] = llm_probe_factory(router)
        out["live_eval"] = live_eval_factory(router)
    return out


DETERMINISTIC = {"ptah"}  # cacheable kinds: same payload, same result
