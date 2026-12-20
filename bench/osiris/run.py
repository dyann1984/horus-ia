"""OSIRIS live campaign: the 24 problems solved by a real model through a harness version, graded externally.

  python bench/osiris/run.py campaign --state <dir> --version v6=<root> --version v5=<root> --osiris v6 \
      [--ids C1,S1] [--deadline 2026-12-21T14:30:00Z] [--seconds 1200]

One subprocess per (problem, version) (`one` mode), so two harness checkouts never share a process; the version
that goes first alternates from problem to problem. The model is the same for every version (MODEL_NAME, an
OpenAI-compatible endpoint from OPENAI_BASE_URL / OPENAI_API_KEY). Nothing is preprogrammed: the harness gets the
problem statement and a private work directory, and the model decides what to do. Grading (grade.py) happens in
the campaign process, with external readers, after the run.

Quota: when the provider reports a daily limit, the run is recorded as `interrupted` (not as a failure), the
campaign stops, and the next invocation runs it again: a V6 run resumes from its OSIRIS checkpoint in the same
work directory, a V5 run (which has none) starts over in a fresh one. Every row keeps tokens, model calls,
latency, seconds, the harness log and the final message.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ORDER = ["C1", "S1", "E1", "M1", "C2", "S2", "E2", "M2", "C3", "S3", "E3", "M3",
         "C4", "S4", "E4", "M4", "C5", "S5", "E5", "M5", "C6", "S6", "E6", "M6"]
DAILY = ("per day", "tokens per day", "requests per day", "(TPD)", "(RPD)")


# ---------------------------------------------------------------- one run (inside its own process)
class Session:
    """Serve-protocol session on a persistent private work directory (commands without API keys)."""

    def __init__(self, instruction, workdir, seconds):
        self.instruction, self.workdir = instruction, workdir
        self.root = workdir
        self.mcp_servers, self.final_message = [], ""
        self.deadline = time.monotonic() + seconds
        self.logs, self.usages = [], []

    def time_left(self):
        return self.deadline - time.monotonic()

    async def log(self, text):
        self.logs.append(f"{time.monotonic():.1f} {text}")

    async def usage(self, model, input_tokens=0, output_tokens=0, cache_read_tokens=0):
        self.usages.append((input_tokens, output_tokens, cache_read_tokens))

    def _path(self, path):
        import taskbridge  # pylint: disable=import-outside-toplevel
        full = os.path.realpath(path if os.path.isabs(path) else os.path.join(self.workdir, path))
        if not (full + os.sep).startswith(os.path.realpath(self.root) + os.sep):
            raise taskbridge.TaskError(f"path outside the work directory: {path}")
        return full

    async def exec(self, command, timeout_sec=120):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.workdir, "LANG": "C.UTF-8"}
        proc = await asyncio.create_subprocess_exec("bash", "-c", command, cwd=self.workdir, env=env,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), max(1, min(timeout_sec, 300)))
            timed_out = False
        except asyncio.TimeoutError:
            proc.kill()
            out, timed_out = b"", True
        text = out.decode("utf-8", "replace")
        return {"exit_code": proc.returncode, "output": text[-20000:], "truncated": len(text) > 20000,
                "timed_out": timed_out}

    async def read_file(self, path):
        import taskbridge  # pylint: disable=import-outside-toplevel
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


class Timed:
    """Wraps the OpenAI client: wall time of every model call (to the end of its stream) and its errors."""

    def __init__(self, client):
        self.client, self.calls, self.errors = client, [], []
        self.chat, self.completions = self, self

    async def create(self, **request):
        t0 = time.monotonic()
        try:
            res = await self.client.chat.completions.create(**request)
        except Exception as exc:
            self.errors.append({"status": getattr(exc, "status_code", None), "text": str(exc)[:400]})
            raise
        if hasattr(res, "__aiter__"):
            return self._stream(res, t0)
        self.calls.append(round((time.monotonic() - t0) * 1000))
        return res

    async def _stream(self, res, t0):
        try:
            async for chunk in res:
                yield chunk
        finally:
            self.calls.append(round((time.monotonic() - t0) * 1000))


def run_one(a):
    p = json.loads(a.problem_json)
    sys.path.insert(0, a.root)
    os.chdir(a.root)
    import harness  # pylint: disable=import-outside-toplevel
    import openai  # pylint: disable=import-outside-toplevel
    timed = Timed(openai.AsyncOpenAI(max_retries=2, timeout=harness.CALL_TIMEOUT))
    harness.set_client(timed)
    if a.osiris:
        from osiris.loop import solve  # pylint: disable=import-outside-toplevel
    else:
        solve = harness.solve
    session = Session(p["statement"], a.workdir, a.seconds)
    t0 = time.monotonic()
    row = {"error": None}
    try:
        final = asyncio.run(solve(session))
    except Exception as exc:  # pylint: disable=broad-exception-caught  # recorded; quota is told apart below
        final, row["error"] = session.final_message, f"{type(exc).__name__}: {str(exc)[:300]}"
    quota = [e for e in timed.errors if e["status"] == 429 and any(d in e["text"] for d in DAILY)]
    row.update(final=final or "", seconds=round(time.monotonic() - t0, 1), logs=session.logs[-60:],
               model_calls=len(timed.calls), call_ms=timed.calls, call_errors=timed.errors[-10:],
               tokens_in=sum(u[0] for u in session.usages), tokens_out=sum(u[1] for u in session.usages),
               tokens_cached=sum(u[2] for u in session.usages), quota_hit=bool(quota))
    with open(a.row_out, "w", encoding="utf-8") as f:
        json.dump(row, f, ensure_ascii=False, default=str)


# ---------------------------------------------------------------- campaign
def done(state, label):
    path = os.path.join(state, label, "results.jsonl")
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if not r.get("interrupted"):
                    out[r["id"]] = r
    return out


def commit_of(root):
    try:
        return subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=False).stdout.strip()
    except OSError:
        return ""


def campaign(a):
    from grade import grade, libs  # pylint: disable=import-outside-toplevel
    from problems import BY_ID  # pylint: disable=import-outside-toplevel
    versions = []
    for v in a.version:
        label, _, root = v.partition("=")
        versions.append((label, os.path.abspath(root), label in (a.osiris or [])))
    ids = [i for i in (a.ids.split(",") if a.ids else ORDER) if i]
    deadline = datetime.fromisoformat(a.deadline.replace("Z", "+00:00")) if a.deadline else None
    L = libs()
    log = open(os.path.join(a.state, "campaign.log"), "a", encoding="utf-8")  # pylint: disable=consider-using-with
    stop = None
    for n, pid in enumerate(ids):
        order = versions if n % 2 == 0 else list(reversed(versions))
        for label, root, osiris in order:
            if stop:
                break
            if deadline and datetime.now(timezone.utc) >= deadline:
                stop = f"deadline {a.deadline} reached"
                break
            if pid in done(a.state, label):
                continue
            p = BY_ID[pid]
            vdir = os.path.join(a.state, label)
            work = os.path.join(vdir, "work", pid)
            if not osiris and os.path.isdir(work):
                shutil.rmtree(work)  # V5 has no checkpoint: an interrupted run starts over
            os.makedirs(work, exist_ok=True)
            row_out = os.path.join(vdir, f"row_{pid}.json")
            env = dict(os.environ, HORUS_ANUBIS="1" if osiris else "", HORUS_OSIRIS="1" if osiris else "",
                       HORUS_CHECKPOINT_PATH=".horus_osiris/checkpoint.json", PYTHONDONTWRITEBYTECODE="1")
            cmd = [sys.executable, os.path.abspath(__file__), "one", "--root", root, "--workdir", work,
                   "--seconds", str(a.seconds), "--row-out", row_out,
                   "--problem-json", json.dumps({"id": pid, "statement": p["statement"]})] + (["--osiris"] if osiris else [])
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            log.write(f"{started} {label} {pid} start\n")
            log.flush()
            res = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False, cwd=root)
            try:
                with open(row_out, encoding="utf-8") as f:
                    row = json.load(f)
            except (OSError, ValueError):
                row = {"error": f"runner exit {res.returncode}: {res.stderr[-400:]}", "final": ""}
            row.update(id=pid, discipline=p["discipline"], version=label, root_commit=commit_of(root),
                       model=os.environ.get("MODEL_NAME", ""), started=started, osiris=osiris)
            ckpt = os.path.join(work, ".horus_osiris", "checkpoint.json")
            if os.path.isfile(ckpt):
                with open(ckpt, encoding="utf-8") as f:
                    cp = json.load(f)
                row["checkpoint"] = {k: cp.get(k) for k in ("phase", "saves", "resumed", "repairs")}
            if row.get("quota_hit"):
                row["interrupted"] = "daily quota"
                stop = "daily quota reached"
            elif not row.get("model_calls") and row.get("call_errors"):
                row["interrupted"] = "no model response: " + str(row["call_errors"][-1].get("text"))[:120]
                stop = "model endpoint not answering"
            else:
                row["grade"] = grade(p, work, row.get("final", ""), L)
                row["pass"] = row["grade"]["pass"]
            with open(os.path.join(vdir, "results.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            log.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {label} {pid} "
                      f"{'INTERRUPTED' if row.get('interrupted') else ('PASS' if row.get('pass') else 'FAIL')} "
                      f"{row.get('seconds')} s, {row.get('model_calls')} calls, {row.get('tokens_in')}+"
                      f"{row.get('tokens_out')} tokens\n")
            log.flush()
            print(pid, label, "INTERRUPTED" if row.get("interrupted") else row.get("pass"), flush=True)
        if stop:
            break
    summary = summarise(a.state, [v[0] for v in versions])
    summary["stopped"] = stop
    with open(os.path.join(a.state, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary)[:3000])
    return 3 if stop == "daily quota reached" else 0


def summarise(state, labels):
    out = {"versions": {}}
    rows_by = {lab: done(state, lab) for lab in labels}
    common = set.intersection(*(set(r) for r in rows_by.values())) if rows_by else set()
    for lab, rows in rows_by.items():
        rs = list(rows.values())
        cm = [r for r in rs if r["id"] in common]
        lat = [ms for r in rs for ms in r.get("call_ms", [])]

        def med(xs):
            return round(statistics.median(xs), 1) if xs else None
        out["versions"][lab] = {
            "runs": len(rs), "passed": sum(bool(r.get("pass")) for r in rs),
            "common": len(cm), "passed_common": sum(bool(r.get("pass")) for r in cm),
            "answer_accuracy_common": round(statistics.mean([r["grade"]["answer_accuracy"] for r in cm]), 4) if cm else None,
            "deliverable_checks_common": [sum(r["grade"]["deliverables_ok"] for r in cm),
                                          sum(r["grade"]["deliverables_total"] for r in cm)],
            "errors": sum(bool(r.get("error")) for r in rs),
            "tokens_in": sum(r.get("tokens_in", 0) for r in rs), "tokens_out": sum(r.get("tokens_out", 0) for r in rs),
            "model_calls": sum(r.get("model_calls", 0) for r in rs),
            "seconds_median": med([r["seconds"] for r in rs]), "call_ms_median": med(lat),
            "by_discipline": {d: [sum(bool(r.get("pass")) for r in rs if r["discipline"] == d),
                                  sum(1 for r in rs if r["discipline"] == d)]
                              for d in ("civil", "structural", "electrical", "mechanical")}}
    out["common_ids"] = sorted(common)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    one = sub.add_parser("one")
    one.add_argument("--root", required=True)
    one.add_argument("--workdir", required=True)
    one.add_argument("--seconds", type=float, default=1200)
    one.add_argument("--row-out", required=True)
    one.add_argument("--problem-json", required=True)
    one.add_argument("--osiris", action="store_true")
    camp = sub.add_parser("campaign")
    camp.add_argument("--state", required=True)
    camp.add_argument("--version", action="append", required=True, help="label=harness checkout")
    camp.add_argument("--osiris", action="append", help="label of a version run with the OSIRIS cycle")
    camp.add_argument("--ids", default="")
    camp.add_argument("--deadline", default="")
    camp.add_argument("--seconds", type=float, default=1200)
    a = ap.parse_args(argv)
    if a.mode == "one":
        run_one(a)
        return 0
    os.makedirs(a.state, exist_ok=True)
    return campaign(a)


if __name__ == "__main__":
    sys.exit(main())
