"""HELIOS-method benchmark for HORUS (no model calls, no network, no cost).

Measures what can be measured honestly without a real model:
  1. Router quality on the independent synthetic set (bench/synthetic_tasks.json).
  2. APU golden values (hand-calculated).
  3. Harness overhead per simulated task: wall latency, CPU time, peak Python
     allocations and process peak memory, with a scripted model and an in-memory
     task container. It says nothing about engineering score: that needs a real
     model and the official evaluator.
Writes bench/results/<stamp>.json, appends one line to experiments/registro.jsonl,
and compares with bench/baseline.json (regression flags) when it exists.

Usage: python bench/run_bench.py [--tasks N] [--save-baseline]
"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import datetime as dt
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from decimal import Decimal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.environ.setdefault("MODEL_NAME", "gemini-4-argon")

import harness  # noqa: E402
from fakes import FakeSession, MockMCP, ScriptedModel, mcp_tool, step  # noqa: E402
from horus_core import calculate_apu  # noqa: E402
from horus_mcp import MCPHub  # noqa: E402
from horus_router import triage  # noqa: E402

DATA = os.path.join(ROOT, "bench", "synthetic_tasks.json")
BASELINE = os.path.join(ROOT, "bench", "baseline.json")
REGISTRY = os.path.join(ROOT, "experiments", "registro.jsonl")


def peak_rss_mb() -> float | None:
    """Process peak memory (Windows: peak working set; Linux: ru_maxrss)."""
    try:
        if sys.platform == "win32":
            class PMC(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
            if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return pmc.PeakWorkingSetSize / 2**20
            return None
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except Exception:  # noqa: BLE001 - metrics are best effort
        return None


def git_sha() -> str | None:
    try:
        return subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except OSError:
        return None


def git_dirty() -> bool | None:
    try:
        out = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"], capture_output=True, text=True, timeout=10)
        return bool(out.stdout.strip()) if out.returncode == 0 else None
    except OSError:
        return None


def router_eval(cases):
    rows, tp, fp, fn, active_total = [], 0, 0, 0, 0
    for c in cases:
        t = triage(c["instruction"], [tuple(f) for f in c["files"]], c["mcp"])
        active = set(t.active)
        missing = [r for r in c["must"] if r not in active]
        wrong = [r for r in c["must_not"] if r in active]
        tp += len(c["must"]) - len(missing)
        fn += len(missing)
        fp += len(wrong)
        optional = len(active) - 3  # beyond HORUS CORE, AEGIS, OSIRIS
        active_total += optional
        rows.append({"id": c["id"], "pass": not missing and not wrong, "active": sorted(active),
                     "missing": missing, "unexpected": wrong, "tier": t.tier})
    return {
        "cases": len(cases), "passed": sum(r["pass"] for r in rows),
        "recall_required": round(tp / max(1, tp + fn), 4),
        "forbidden_activations": fp,
        "mean_optional_roles": round(active_total / max(1, len(cases)), 3),
        "rows": rows,
    }


def apu_eval(cases):
    rows = []
    for c in cases:
        r = calculate_apu(c["items"], c["indirect_pct"], c["profit_pct"], c["financing_pct"])
        rows.append({"id": c["id"], "pass": Decimal(r["unit_price_before_tax"]) == Decimal(c["expected_total"]),
                     "got": r["unit_price_before_tax"], "expected": c["expected_total"]})
    return {"cases": len(rows), "passed": sum(r["pass"] for r in rows), "rows": rows}


def scripted_task(i: int):
    """A simulated task: plan, two tool calls, summary, review; every 3rd uses MCP."""
    out = f"/app/out/r{i}.md"
    script = [step("Plan: inspect, compute, write " + out),
              step(calls=[("bash", {"command": "ls /app"}), ("write_file", {"path": out, "content": "x" * 2000})]),
              step(f"Wrote {out}."), step("PASS")]
    mcp = {}
    if i % 3 == 0:
        mcp = {"apps": MockMCP([mcp_tool(f"op_{k}", "record operation " * 20, {"id": {"type": "integer"}})
                                for k in range(120)])}
        script.insert(1, step(calls=[("mcp_call", {"tool": "apps__op_1", "arguments": {"id": 1}})]))
    files = {f"/app/in/f{k}.pdf": b"%PDF" + b"0" * 1000 for k in range(20)}
    return ScriptedModel(script), FakeSession(instruction="Check the steel beam and write the calculation note.",
                                              files=files, mcp=mcp)


async def overhead(n: int):
    lat, cpu, ok = [], [], 0
    tracemalloc.start()
    for i in range(n):
        model, session = scripted_task(i)
        harness.set_client(model)
        t0, c0 = time.perf_counter(), time.process_time()
        final = await harness.solve(session)
        lat.append((time.perf_counter() - t0) * 1000)
        cpu.append((time.process_time() - c0) * 1000)
        ok += final.startswith("Wrote")
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    harness.set_client(None)
    # MCP selection cost on a 500-tool catalog
    session = FakeSession(mcp={"apps": MockMCP([mcp_tool(f"tool_{k}", "x" * 300) for k in range(500)], page=100)})
    hub = MCPHub(session)
    t0 = time.perf_counter()
    await hub.connect()
    hub.select("check the beam drawing")
    mcp_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    calculate_apu([{"description": f"i{k}", "unit": "u", "quantity": "1.5", "unit_price": "2.25"} for k in range(1000)],
                  10, 10, 5)
    apu_ms = (time.perf_counter() - t0) * 1000
    return {
        "simulated_tasks": n, "completed": ok,
        "latency_ms_median": round(statistics.median(lat), 2), "latency_ms_p95": round(sorted(lat)[int(0.95 * (n - 1))], 2),
        "cpu_ms_median": round(statistics.median(cpu), 2),
        "python_alloc_peak_mb": round(peak / 2**20, 2),
        "process_peak_mb": round(peak_rss_mb() or 0, 1) or None,
        "mcp_500_tools_connect_select_ms": round(mcp_ms, 2),
        "apu_1000_items_ms": round(apu_ms, 2),
    }


def compare(result, baseline):
    flags = []
    r, b = result["router"], baseline["router"]
    lost = {x["id"] for x in b["rows"] if x["pass"]} - {x["id"] for x in r["rows"] if x["pass"]}
    if lost:
        flags.append(f"router regression: cases no longer passing {sorted(lost)}")
    if r["recall_required"] < b["recall_required"]:
        flags.append("router recall dropped")
    if result["apu"]["passed"] < baseline["apu"]["passed"]:
        flags.append("APU golden regression")
    for key in ("latency_ms_median", "python_alloc_peak_mb"):
        if result["overhead"][key] > 2 * max(baseline["overhead"][key], 1):
            flags.append(f"{key} more than doubled")
    return flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=int, default=30)
    ap.add_argument("--save-baseline", action="store_true")
    args = ap.parse_args()
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    result = {
        "kind": "bench-synthetic", "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "git": git_sha(), "dirty": git_dirty(), "python": platform.python_version(),
        "platform": platform.platform(), "dataset_version": data["version"],
        "router": router_eval(data["router_cases"]), "apu": apu_eval(data["apu_golden"]),
        "overhead": asyncio.run(overhead(args.tasks)),
        "model_calls": 0, "cost": 0,
        "note": "Simulated model; measures harness behaviour and overhead only, not engineering score.",
    }
    flags = []
    if os.path.exists(BASELINE) and not args.save_baseline:
        with open(BASELINE, encoding="utf-8") as f:
            flags = compare(result, json.load(f))
    result["regression_flags"] = flags
    os.makedirs(os.path.join(ROOT, "bench", "results"), exist_ok=True)
    stamp = result["created"].replace(":", "").replace("-", "")[:15]
    with open(os.path.join(ROOT, "bench", "results", f"{stamp}.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2)
    if args.save_baseline:
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, indent=2)
    os.makedirs(os.path.dirname(REGISTRY), exist_ok=True)
    with open(REGISTRY, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({
            "date": result["created"], "kind": "bench-synthetic", "git": result["git"], "dirty": result["dirty"],
            "outcome": "success" if not flags else "regression",
            "router_passed": f"{result['router']['passed']}/{result['router']['cases']}",
            "apu_passed": f"{result['apu']['passed']}/{result['apu']['cases']}",
            "latency_ms_median": result["overhead"]["latency_ms_median"],
            "process_peak_mb": result["overhead"]["process_peak_mb"], "model_calls": 0, "cost": 0,
            "flags": flags}) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("router", "apu")}, indent=2))
    print("router:", {k: v for k, v in result["router"].items() if k != "rows"})
    for row in result["router"]["rows"]:
        if not row["pass"]:
            print("  FAIL", row["id"], "missing", row["missing"], "unexpected", row["unexpected"], row["active"])
    print("apu:", {k: v for k, v in result["apu"].items() if k != "rows"})
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
