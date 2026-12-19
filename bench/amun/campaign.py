"""AMUN live campaign: V3, V4 and V5 under equivalent conditions, spread over days by the free quota.

    python bench/amun/campaign.py --roots v3=<dir>,v4=<dir>,v5=<dir> --state bench/experimental/amun/campaign

Each invocation resumes where the last one stopped and runs until the provider's daily quota stops it:
  phase A  one reserved (holdout) problem per family, 40 problems, in chunks; within a chunk every version runs
           the same problems, one process per version, the order rotating from chunk to chunk, with a pause
           between processes so each starts with an empty per-minute token window;
  phase B  the THOTH document test (V4 and V5; V3 has no document retrieval).
Same model, same prompts, same runner for every version. A problem counts in the comparison only once every
version has run it. Every reply, tool call and tool result is kept (transcripts.jsonl), and the router trace.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
PAUSE_S = 65


def selection():
    spec = importlib.util.spec_from_file_location("pp", os.path.join(BENCH, "pharaoh", "problems.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    hold = mod.amun_sets()["holdout"]
    firsts = [p for p in hold if p["id"].endswith("-1")]
    by = {}
    for p in firsts:
        by.setdefault(p["discipline"], []).append(p["id"])
    order, k = [], 0
    while any(by.values()):  # round robin over disciplines, so every day covers all five
        d = sorted(by)[k % len(by)]
        if by[d]:
            order.append(by[d].pop(0))
        k += 1
    return order


def done_ids(vdir):
    ids = set()
    if not os.path.isdir(vdir):
        return ids
    for name in os.listdir(vdir):
        if name.startswith("chunk_") and name.endswith(".json"):
            with open(os.path.join(vdir, name), encoding="utf-8") as f:
                for r in json.load(f)["problems"]:
                    if "usage" in r or "error" in r:
                        ids.add(r["id"])
    return ids


def stopped(path):
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return True
    rows = doc.get("problems", [])
    return any("not_run" in r for r in rows) or bool((doc.get("summary") or {}).get("stopped"))


def run(cmd, log):
    log.write(f"$ {' '.join(cmd)}\n")
    log.flush()
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    log.write(res.stdout[-2000:] + res.stderr[-2000:] + "\n")
    log.flush()
    print(res.stdout.strip()[-400:], flush=True)
    return res.returncode


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", required=True, help="v3=<dir>,v4=<dir>,v5=<dir>")
    ap.add_argument("--state", required=True)
    ap.add_argument("--chunk", type=int, default=4)
    ap.add_argument("--max-hours", type=float, default=5.0)
    a = ap.parse_args(argv)
    roots = dict(x.split("=", 1) for x in a.roots.split(","))
    versions = sorted(roots)
    os.makedirs(a.state, exist_ok=True)
    log = open(os.path.join(a.state, "campaign.log"), "a", encoding="utf-8")  # pylint: disable=consider-using-with
    t_end = time.time() + a.max_hours * 3600
    py = sys.executable
    runner = os.path.join(BENCH, "pharaoh", "run.py")
    order = selection()
    # ---- phase A
    while time.time() < t_end:
        done = {v: done_ids(os.path.join(a.state, v)) for v in versions}
        todo = [i for i in order if not all(i in done[v] for v in versions)]
        if not todo:
            break
        chunk = todo[:a.chunk]
        k = len(order) - len(todo)
        rot = versions[k // a.chunk % len(versions):] + versions[:k // a.chunk % len(versions)]
        quota_hit = False
        for n, v in enumerate(rot):
            need = [i for i in chunk if i not in done[v]]
            if not need:
                continue
            if n:
                time.sleep(PAUSE_S)
            vdir = os.path.join(a.state, v)
            os.makedirs(vdir, exist_ok=True)
            out = os.path.join(vdir, f"chunk_{int(time.time())}.json")
            run([py, runner, "live", "--root", roots[v], "--set", "holdout", "--ids", ",".join(need), "--out", out,
                 "--trace", os.path.join(vdir, "trace.jsonl"), "--transcripts", os.path.join(vdir, "transcripts.jsonl")],
                log)
            if stopped(out):
                quota_hit = True
                break
        if quota_hit:
            print("daily quota reached: campaign paused (run again after the reset)", flush=True)
            return 3
        time.sleep(PAUSE_S)
    # ---- phase B
    thoth = os.path.join(HERE, "thoth_live.py")
    for v in versions:
        out = os.path.join(a.state, f"thoth_{v}.json")
        if os.path.exists(out) and not stopped(out):
            continue
        if time.time() > t_end:
            return 4
        time.sleep(PAUSE_S)
        run([py, thoth, "--root", roots[v], "--out", out, "--trace", os.path.join(a.state, v, "trace_thoth.jsonl"),
             "--transcripts", os.path.join(a.state, v, "transcripts_thoth.jsonl")], log)
        if stopped(out):
            print("daily quota reached during the THOTH test: campaign paused", flush=True)
            return 3
    print("campaign complete", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
