#!/usr/bin/env bash
# V3: redeploy HORUS with the Groq secret and run the live evaluation as a service job (no secret is printed)
set -u
cd /workspaces/horus-ia
envf=/workspaces/.codespaces/shared/.env
getv() { grep -m1 "^$1=" "$envf" | cut -d= -f2-; }
HORUS_ADMIN_TOKEN=$(getv HORUS_ADMIN_TOKEN); export HORUS_ADMIN_TOKEN
GROQ_API_KEY=$(getv GROQ_API_KEY); export GROQ_API_KEY
GITHUB_TOKEN=$(getv GITHUB_TOKEN); export GITHUB_TOKEN
[ -n "$GROQ_API_KEY" ] && echo "groq key: present (${#GROQ_API_KEY} chars)" || { echo "groq key: MISSING"; exit 2; }
git -c credential.helper= -c "credential.helper=!f() { echo username=x-access-token; echo password=\$GITHUB_TOKEN; }; f" pull -q --ff-only
git log --oneline -1
docker build -q -f Dockerfile.phoenix -t horus-phoenix:cs . >/dev/null && echo "image rebuilt"
docker rm -f horus-phoenix >/dev/null 2>&1
docker run -d --name horus-phoenix --restart unless-stopped -p 127.0.0.1:8080:8080 \
  -e HORUS_ADMIN_TOKEN -e GROQ_API_KEY -e HORUS_PROVIDERS=groq -e HORUS_MAX_USD=0 \
  --memory 1g --cpus 1 --pids-limit 256 -v phoenix-data:/data horus-phoenix:cs >/dev/null
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:8080/healthz >/dev/null 2>&1 && break; sleep 1; done
AUTH="Authorization: Bearer $HORUS_ADMIN_TOKEN"
J=$(curl -s -X POST -H "$AUTH" http://127.0.0.1:8080/api/jobs -d '{"kind":"live_eval","payload":{"tasks":["beam","voltage","lcc"]}}')
echo "job: $J"
JID=$(echo "$J" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
for i in $(seq 1 270); do
  S=$(curl -s -H "$AUTH" http://127.0.0.1:8080/api/jobs/$JID | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"])')
  { [ "$S" = done ] || [ "$S" = failed ]; } && break; sleep 10
done
mkdir -p local-runs
curl -s -H "$AUTH" http://127.0.0.1:8080/api/jobs/$JID > local-runs/v3_live_job.json
python3 - <<'PY'
import json
j = json.load(open("local-runs/v3_live_job.json"))
print("state:", j["state"], "| attempts:", j["attempts"], "| error:", (j.get("error") or "")[:300])
r = j.get("result") or {}
print("provider/model:", r.get("provider"), r.get("model"), "| passed", r.get("passed"), "/", r.get("total"), "| cost", r.get("cost_usd"))
print("totals:", r.get("totals"))
for k, v in (r.get("steps") or {}).items():
    extra = {x: v.get(x) for x in ("checks", "tool_calls", "seconds", "error", "reply", "parsed", "aegis_overall", "final", "triage") if v.get(x) not in (None, "", {})}
    print(f"-- {k}: {'PASS' if v.get('pass') else 'FAIL'} usage={ {u: v.get('usage', {}).get(u) for u in ('calls', 'ok', 'tokens_in', 'tokens_out', 'statuses')} }")
    print("   ", json.dumps(extra, default=str)[:700])
PY
echo "== backup /data out of the container"
rm -rf /workspaces/phoenix-backup && docker cp horus-phoenix:/data /workspaces/phoenix-backup && ls -la /workspaces/phoenix-backup
curl -s http://127.0.0.1:8080/api/status | python3 -c '
import json,sys; s=json.load(sys.stdin); i=s["inference"]
print("panel inference:", {k: i[k] for k in ("calls","ok","latency_ms_median","tokens_in","tokens_out","cost_usd")})
print("panel providers:", [(p["name"], p["configured"], p["usable"], p["requests_today"]) for p in s["providers"]])'
