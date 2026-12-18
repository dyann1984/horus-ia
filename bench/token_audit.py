"""Static size audit of everything HORUS sends to the model besides the task itself (no model calls).

Counts characters and an approximate token figure (chars / 4, the usual rule of thumb for English
JSON/prose; it is an estimate, not a tokenizer count) for: the stage policies, the role briefs, the
worker tool specs and the PTAH tool spec for several role sets.

    python bench/token_audit.py [--json out.json]
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import harness  # noqa: E402
import horus_tools  # noqa: E402
from ptah.oracle import Engine  # noqa: E402

ROLE_SETS = {"ATLAS": ["ATLAS"], "IMHOTEP+ATLAS+MIDAS": ["IMHOTEP", "ATLAS", "MIDAS"],
             "all five": ["IMHOTEP", "ATLAS", "TESLA", "VULCAN", "MIDAS"]}


def size(obj) -> dict:
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return {"chars": len(s), "approx_tokens": round(len(s) / 4)}


def audit() -> dict:
    out = {"strings": {}, "tools": {}, "ptah_spec": {}}
    for name, val in vars(harness).items():
        if name.isupper() and isinstance(val, str) and len(val) > 200:
            out["strings"][f"harness.{name}"] = size(val)
    for name, val in vars(horus_tools).items():
        if name.isupper() and isinstance(val, dict) and val.get("type") == "function":
            out["tools"][name] = size(val)
    for label, roles in ROLE_SETS.items():
        out["ptah_spec"][label] = size(horus_tools.ptah_spec(Engine(roles)))
    worker = sum(v["chars"] for v in out["tools"].values())
    out["totals"] = {"worker_tools_chars": worker,
                     "worst_case_tools_chars": worker + out["ptah_spec"]["all five"]["chars"],
                     "policies_chars": sum(v["chars"] for v in out["strings"].values())}
    out["totals"]["approx_tokens_fixed_overhead_worst"] = round(
        (out["totals"]["worst_case_tools_chars"] + out["totals"]["policies_chars"]) / 4)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    rep = audit()
    print(json.dumps(rep, indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=1)


if __name__ == "__main__":
    main()
