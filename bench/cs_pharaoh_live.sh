#!/usr/bin/env bash
# V4 PHARAOH live comparison in the Codespace: the same problems, the same Groq model, V3 code then V4 code.
# The key is read from the Codespaces secret file and never printed. Budget 0 USD (free tier only).
set -u
cd /workspaces/horus-ia
. /workspaces/venv/bin/activate
GROQ_API_KEY=$(grep -m1 "^GROQ_API_KEY=" /workspaces/.codespaces/shared/.env | cut -d= -f2-)
export GROQ_API_KEY HORUS_PROVIDERS=groq HORUS_MAX_USD=0 PYTHONDONTWRITEBYTECODE=1
export HORUS_GROQ_MODEL=${MODEL:-openai/gpt-oss-20b}
PER=${PER:-2}
[ -n "$GROQ_API_KEY" ] && echo "groq key: present" || { echo "groq key: MISSING"; exit 2; }
python - <<'PY'
import os, openai
c = openai.OpenAI(base_url="https://api.groq.com/openai/v1", api_key=os.environ["GROQ_API_KEY"])
ids = sorted(m.id for m in c.models.list().data)
want = os.environ["HORUS_GROQ_MODEL"]
print("model available:", want, want in ids, "| gpt-oss models:", [i for i in ids if "gpt-oss" in i])
PY
mkdir -p bench/experimental local-runs
for v in v3:/workspaces/horus-v3 v4:/workspaces/horus-ia; do
  name=${v%%:*}; root=${v#*:}
  echo "== $name live ($HORUS_GROQ_MODEL, $PER per discipline)"
  python bench/pharaoh/run.py live --root "$root" --per-discipline "$PER" \
    --out "bench/experimental/pharaoh_live_$name.json" --trace "local-runs/pharaoh_trace_$name.jsonl"
  [ "$name" = v3 ] && sleep 75  # let the minute window empty before the next version starts
done
python - <<'PY'
import json
for v in ("v3", "v4"):
    d = json.load(open(f"bench/experimental/pharaoh_live_{v}.json"))
    print(v, "|", d["horus_commit"], "|", {k: d["summary"].get(k) for k in ("passed", "ran", "selected", "model_calls",
          "http_429", "tokens_in", "tokens_out", "tokens_per_solved_problem", "latency_ms_median", "seconds_total", "cost_usd")})
    for p in d["problems"]:
        print("  ", p["id"], "PASS" if p["pass"] else "FAIL", p.get("not_run") or p.get("error") or "",
              {k: (round(c["got"], 5) if c["got"] is not None else None, round(c["expected"], 5))
               for k, c in (p.get("checks") or {}).items() if not c["ok"]})
PY
