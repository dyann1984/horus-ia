"""Vertex AI / PLE model-proxy readiness check (HORUS V4 PHARAOH). Offline: no network call, no charge.

Reports what an official run would need and what is in place, from local files and the names (never the values)
of environment variables:
  - submission.yaml declares a google-cloud model, and the official kit lists it (sponsored or not);
  - the kit's model proxy (kit/model_proxy) is present in the PLE checkout;
  - MODEL_PROXY_URL / MODEL_PROXY_KEY and Google Cloud project variables are set or not;
  - the gcloud CLI is installed or not;
  - the HORUS router keeps the vertex route closed at a 0 USD budget.

    python bench/vertex_readiness.py [--ple <path to google-research/ple checkout>] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEEDED_ENV = ("MODEL_PROXY_URL", "MODEL_PROXY_KEY")
GCP_ENV = ("GOOGLE_CLOUD_PROJECT", "GOOGLE_APPLICATION_CREDENTIALS", "CLOUDSDK_CORE_PROJECT")


def declared_model() -> str | None:
    try:
        with open(os.path.join(ROOT, "submission.yaml"), encoding="utf-8") as f:
            m = re.search(r"^\s*model(?:_api)?:\s*['\"]?([^\s'\"#]+)", f.read(), re.M)
            return m.group(1) if m else None
    except OSError:
        return None


def kit_mentions(ple: str, model: str) -> list:
    hits = []
    for base, dirs, files in os.walk(ple):
        dirs[:] = [d for d in dirs if d not in (".git", ".venv", "node_modules", "__pycache__")]
        for name in files:
            if not name.endswith((".py", ".yaml", ".yml", ".json", ".md")):
                continue
            path = os.path.join(base, name)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        if model.split("/")[-1] in line:
                            hits.append(f"{os.path.relpath(path, ple)}:{n}")
            except OSError:
                continue
    return hits[:10]


def check(ple: str | None) -> dict:
    sys.path.insert(0, ROOT)
    from phoenix.providers import RouterClient, default_catalog
    model = declared_model()
    out = {"offline": True, "declared_model": model,
           "declared_is_google_cloud": bool(model and model.startswith("google-cloud/")),
           "env_set": {k: bool(os.environ.get(k)) for k in NEEDED_ENV + GCP_ENV},
           "gcloud_cli": bool(shutil.which("gcloud")), "budget_usd": float(os.environ.get("HORUS_MAX_USD", "0") or 0)}
    if ple and os.path.isdir(ple):
        out["ple_checkout"] = ple
        out["kit_model_proxy_present"] = os.path.isdir(os.path.join(ple, "kit", "model_proxy"))
        out["ple_checkout_mentions_declared_model"] = kit_mentions(ple, model) if model else []
    vx = [p for p in default_catalog() if p.name == "vertex"]
    out["router_vertex_route"] = {"defined": bool(vx), "counts_as_paid": bool(vx) and not vx[0].free,
                                  "eligible_now": bool(vx) and bool(RouterClient(vx, factory=lambda p: None).eligible())}
    blockers = []
    if not out["declared_is_google_cloud"]:
        blockers.append("submission.yaml must declare a google-cloud/<id> model")
    for k in NEEDED_ENV:
        if not out["env_set"][k]:
            blockers.append(f"{k} not set: the kit's model proxy runs on a Google Cloud project with Vertex AI "
                            "billing (or organiser-sponsored access)")
    if out["budget_usd"] <= 0:
        blockers.append("HORUS budget is 0 USD: the vertex route stays closed (authorise spending or obtain "
                        "sponsored access first)")
    out["ready_for_official_run"] = not blockers
    out["blockers"] = blockers
    out["steps_when_authorised"] = [
        "obtain sponsored access from the organisers, or a Google Cloud project with Vertex AI and billing approved "
        "by ANURYX",
        "start kit/model_proxy for the declared model and export MODEL_PROXY_URL and MODEL_PROXY_KEY",
        "uv run python -m kit check <entry> (smoke + MCP tasks) until it prints ready",
        "uv run python eval/run.py with the declared model to produce artifacts/ (official results only from there)",
    ]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ple", default=os.environ.get("PLE_CHECKOUT", ""))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = check(a.ple or None)
    if a.json:
        print(json.dumps(res, indent=1))
        return
    print(f"declared model: {res['declared_model']} (google-cloud: {res['declared_is_google_cloud']})")
    print(f"router vertex route: {res['router_vertex_route']}")
    print(f"ready for an official run: {res['ready_for_official_run']}")
    for b in res["blockers"]:
        print(f"  blocker: {b}")


if __name__ == "__main__":
    main()
