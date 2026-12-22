"""Benchmark arena: the recorded evidence of each version, and a live run of the deterministic engine benchmark."""
from __future__ import annotations

import functools
import importlib.util
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(os.path.dirname(HERE), "bench", "pharaoh", "run.py")
SETS = {"pharaoh": 135, "dev": 200, "holdout": 120}


class Cancelled(Exception):
    pass


@functools.lru_cache(maxsize=1)
def evidence() -> dict:
    """Figures read from the result files of each campaign (bench/ra/build_evidence.py writes this file)."""
    with open(os.path.join(HERE, "evidence.json"), encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(maxsize=1)
def _runner():
    spec = importlib.util.spec_from_file_location("horus_pharaoh_run", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(which: str, stop: threading.Event | None = None, limit: int | None = None) -> dict:
    """The PHARAOH/AMUN engine benchmark on this very process: closed-form references, claims and injected faults."""
    mod, rows, t0 = _runner(), [], time.perf_counter()
    problems = mod.load_problems(which)[:limit]
    for p in problems:
        if stop is not None and stop.is_set():
            raise Cancelled()
        rows += mod.engine_mode([p], None)[0]
    s = mod.engine_summary(rows)
    return {"set": which, "official": False, "label": mod.LABEL, "seconds": round(time.perf_counter() - t0, 2),
            "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "problems": s["problems"],
            "families": s["families"], "exact": s["ptah_within_1e-4"]["true"],
            "faults_detected": s["fault_5pct_detected_by_aegis"]["true"],
            "wrong_claims_refused": s["claims_5pct_off_fail_gate2"]["true"],
            "false_alarms": s["aegis_integrity_fail_on_correct_results"],
            "engine_ms_median": s["engine_ms_median"], "by_discipline": s["by_discipline"],
            "rows": [{"id": r["id"], "discipline": r["discipline"], "calc": r["calc"], "ok": bool(r.get("ok")),
                      "fault_detected": bool(r.get("fault_detected")), "ms": r.get("engine_ms")} for r in rows]}