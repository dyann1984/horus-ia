"""Writes amonra/evidence.json from the result files of each campaign. No figure is typed by hand.

    python bench/ra/build_evidence.py --main <checkout with the untracked pilot and campaign files>

Every source is listed with its SHA-256. A source that is missing is reported in `missing`, never replaced.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
SOURCES, MISSING = [], []


def note(name: str, data: bytes) -> bytes:
    SOURCES.append({"file": name, "sha256": hashlib.sha256(data).hexdigest()})
    return data


def local(path: str, name: str) -> bytes | None:
    try:
        with open(path, "rb") as f:
            return note(name, f.read())
    except OSError:
        MISSING.append(name)
        return None


def from_git(ref: str, path: str) -> bytes:
    return subprocess.run(["git", "-C", ROOT, "show", f"{ref}:{path}"], capture_output=True, check=True).stdout


def engine(commit: str) -> list[dict]:
    raw = json.loads(local(os.path.join(ROOT, "HORUS_V5_BENCHMARK.json"), "HORUS_V5_BENCHMARK.json"))["engine_mode"]
    out = []
    for which, versions in raw.items():
        for key, label in (("v3", "V3"), ("v4", "V4"), ("v5_2", "V5")):
            v = versions[key]
            out.append({"set": which, "version": label, "commit": v["commit"], "problems": v["problems"],
                        "exact": v["ptah_within_1e-4"]["true"], "faults_detected": v["fault_5pct_detected_by_aegis"]["true"],
                        "false_alarms": v["aegis_integrity_fail_on_correct_results"], "ms_median": v["engine_ms_median"]})
    from amonra import bench
    for which in bench.SETS:
        r = bench.run(which)
        out.append({"set": which, "version": "V7", "commit": commit, "problems": r["problems"], "exact": r["exact"],
                    "faults_detected": r["faults_detected"], "false_alarms": r["false_alarms"],
                    "ms_median": r["engine_ms_median"]})
    return out


def campaign(main: str) -> list[dict]:
    """AMUN live campaign: committed chunks of v5-amun plus the archives copied from later sessions."""
    chunks: dict = {}
    names = subprocess.run(["git", "-C", ROOT, "ls-tree", "-r", "--name-only", "v5-amun", "bench/experimental/amun/campaign"],
                           capture_output=True, text=True, check=True).stdout.split()
    for n in names:
        if "/chunk_" in n:
            chunks[tuple(n.split("/")[-2:])] = note(f"v5-amun:{n}", from_git("v5-amun", n))
    folder = os.path.join(main, "bench", "experimental", "amun", "incoming")
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        data = local(os.path.join(folder, f), f"bench/experimental/amun/incoming/{f}")
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for m in tar.getmembers():
                parts = tuple(m.name.split("/")[-3:])
                if m.isfile() and len(parts) == 3 and parts[0] == "campaign" and parts[2].startswith("chunk_"):
                    chunks[parts[1:]] = tar.extractfile(m).read()
    out = []
    for v in ("v3", "v4", "v5"):
        first, stopped, tokens, models = {}, set(), 0, set()
        for (ver, _), data in sorted(chunks.items()):
            if ver != v:
                continue
            doc = json.loads(data)
            tokens += doc["summary"]["tokens_in"] + doc["summary"]["tokens_out"]
            models.add(doc["summary"]["model"])
            for p in doc["problems"]:
                if p.get("not_run"):
                    stopped.add(p["id"])  # the provider's quota ended before this problem: neither a pass nor a fail
                elif "pass" in p:
                    first.setdefault(p["id"], bool(p["pass"]))  # the first graded run of a problem counts
        out.append({"version": v.upper(), "problems": len(first), "passed": sum(first.values()), "of": 40, "tokens": tokens,
                    "not_run": sorted(stopped - set(first)),
                    "model": ", ".join(sorted(models)), "failed_ids": sorted(k for k, ok in first.items() if not ok),
                    "_first": first})
    common = set.intersection(*(set(o["_first"]) for o in out))
    for o in out:
        graded = o.pop("_first")
        o["common"] = {"problems": len(common), "passed": sum(graded[k] for k in common)}
    return out


def osiris() -> list[dict]:
    path = "bench/experimental/osiris/live/osiris-state/summary.json"
    data = json.loads(local(os.path.join(ROOT, path), path))["versions"]
    return [{"version": k.upper(), "problems": v["runs"], "passed": v["passed"], "of": 24, "common": v["common"],
             "tokens": v["tokens_in"] + v["tokens_out"], "model_calls": v["model_calls"],
             "seconds_median": v["seconds_median"]} for k, v in sorted(data.items())]


def pilots(main: str) -> list[dict]:
    base, out = os.path.join(main, "bench", "experimental", "ple-pilot"), []
    first = local(os.path.join(base, "incoming", "pilot.tgz"), "bench/experimental/ple-pilot/incoming/pilot.tgz")
    docs = []
    if first:
        with tarfile.open(fileobj=io.BytesIO(first)) as tar:
            docs += [(tar.extractfile(m).read(), "V5 AMUN") for m in tar.getmembers() if m.name.endswith("results.json")]
    second = local(os.path.join(base, "m021", "results", "pilot", "results.json"),
                   "bench/experimental/ple-pilot/m021/results/pilot/results.json")
    if second:
        docs.append((second, "V5 AMUN + SPHINX"))
    for data, version in docs:
        d = json.loads(data)
        t = d["tasks"][0]
        out.append({"version": version, "date": d["date"], "score": d["score"], "complete": d["complete"],
                    "seconds": t["seconds"], "tokens_in": t["tokens"]["input"], "tokens_out": t["tokens"]["output"]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", default=ROOT)
    a = ap.parse_args()
    commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()
    doc = {"official": False, "engine": engine(commit), "live_campaign": campaign(a.main), "osiris": osiris(),
           "ple_pilots": pilots(a.main), "missing": MISSING, "sources": SOURCES}
    with open(os.path.join(ROOT, "amonra", "evidence.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(json.dumps({k: v for k, v in doc.items() if k != "sources"}, indent=1), len(SOURCES), "sources")


if __name__ == "__main__":
    main()
