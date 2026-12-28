#!/usr/bin/env bash
# PLE pilot (mission 015): one official dev task with the official candidate, measuring tokens, memory, storage
# and time. Linux + Docker only. Runs through the shared campaign lock, so it never overlaps AMUN or OSIRIS.
# Needs, in the environment (never in a file of the entry): HF_TOKEN (dataset access granted to its account),
# GROQ_API_KEY, MODEL_PROXY_KEY (any local secret). It does nothing without HF_TOKEN.
# usage: TASK=wind-diaphragm-shear bash pilot_one_task.sh
set -euo pipefail
TASK=${TASK:-wind-diaphragm-shear}
ENTRY=${ENTRY:-/workspaces/horus-official}      # clone of branch ple-official
KIT=${KIT:-/workspaces/ple}                      # google-research/ple
OUT=${OUT:-/workspaces/ple-pilot/$(date -u +%Y%m%dT%H%M%SZ)-$TASK}
HERE=$(cd "$(dirname "$0")" && pwd)
# DRY_RUN=1: check everything up to the kit run (gateway up, models listed, env file, Docker bridge, lock free)
# without any model call; HF_TOKEN is then not required.
DRY_RUN=${DRY_RUN:-0}
[ "$DRY_RUN" = 1 ] || : "${HF_TOKEN:?no HF_TOKEN: request dataset access first; nothing was run}"
HF_TOKEN=${HF_TOKEN:-}
: "${GROQ_API_KEY:?no GROQ_API_KEY}"
: "${MODEL_PROXY_KEY:?set MODEL_PROXY_KEY to any local secret}"
grep -q "JUDGE_MODEL_TO_CONFIRM" "$HERE/litellm_groq.yaml" && { echo "set the judge model in litellm_groq.yaml first"; exit 64; }
mkdir -p "$OUT"
export PATH=$HOME/.local/bin:$PATH

# 1. Gateway on 0.0.0.0 so verifier containers reach it through Docker's bridge (eval/README.md)
uvx --from 'litellm[proxy]' litellm --config "$HERE/litellm_groq.yaml" --host 0.0.0.0 --port 4100 > "$OUT/gateway.log" 2>&1 &
GW=$!; SAMPLER=; trap 'kill $GW $SAMPLER 2>/dev/null || true; rm -f "$OUT/local.env"' EXIT
UP=0
for _ in $(seq 150); do curl -sf -o /dev/null -H "Authorization: Bearer $MODEL_PROXY_KEY" http://127.0.0.1:4100/v1/models && { UP=1; break; }; sleep 2; done
[ "$UP" = 1 ] || { echo "gateway did not start in 5 min; see $OUT/gateway.log"; tail -20 "$OUT/gateway.log"; exit 69; }
BRIDGE=$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')
cat > "$OUT/local.env" <<EOF
MODEL_PROXY_URL=http://$BRIDGE:4100/v1
MODEL_PROXY_KEY=$MODEL_PROXY_KEY
JUDGE_BASE_URL=http://$BRIDGE:4100/v1
JUDGE_API_KEY=$MODEL_PROXY_KEY
JUDGE_MODEL=horus-judge
HF_TOKEN=$HF_TOKEN
EOF
chmod 600 "$OUT/local.env"
if [ "$DRY_RUN" = 1 ]; then
  echo "dry run: gateway models: $(curl -sf -H "Authorization: Bearer $MODEL_PROXY_KEY" http://127.0.0.1:4100/v1/models | python3 -c 'import json,sys; print([m["id"] for m in json.load(sys.stdin)["data"]])')"
  echo "dry run: reachable at the Docker bridge: $(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $MODEL_PROXY_KEY" http://$BRIDGE:4100/v1/models)"
  echo "dry run: env keys: $(cut -d= -f1 "$OUT/local.env" | tr '\n' ' ')"
  echo "dry run: lock $(/workspaces/horus_campaign_lock.sh --status); kit $(git -C "$KIT" log --oneline -1); entry $(git -C "$ENTRY" log --oneline -1)"
  rm -f "$OUT/local.env"; exit 0
fi

# 2. Samplers: memory/CPU of every container every 15 s; disk before/after
docker system df > "$OUT/disk_before.txt"; df -h /var/lib/docker /workspaces > "$OUT/df_before.txt" 2>&1 || true
( while true; do date -u +%FT%TZ; docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}'; sleep 15; done ) > "$OUT/docker_stats.log" 2>&1 &
SAMPLER=$!

# 3. Kit check, then the one task, timed (the shared lock keeps the campaigns out)
cd "$KIT"
START=$(date +%s)
RC=0
/workspaces/horus_campaign_lock.sh ple-pilot bash -c "
  if [ '${SKIP_CHECK:-0}' = 1 ]; then echo 'kit check skipped: passed on this commit before (SKIP_CHECK=1)' > '$OUT/kit_check.log'; else
  uv run python -m kit check '$ENTRY' ${CHECK_ARGS:-} --env-file '$OUT/local.env' > '$OUT/kit_check.log' 2>&1;
  echo kit_check_exit=\$? >> '$OUT/kit_check.log'; fi;
  [ '${CHECK_ONLY:-0}' = 1 ] && exit 0;
  uv run python eval/run.py '$ENTRY' --tasks '$TASK' --env-file '$OUT/local.env' > '$OUT/run.log' 2>&1" || RC=$?
END=$(date +%s)
kill $SAMPLER 2>/dev/null || true
docker system df > "$OUT/disk_after.txt"; df -h /var/lib/docker /workspaces > "$OUT/df_after.txt" 2>&1 || true

# 4. Measures: score and token usage from the kit's results.json, peak memory, time, artifacts size
RUN=$(ls -dt "$KIT"/runs/*/ 2>/dev/null | head -1)
{
  echo "task=$TASK exit=$RC seconds=$((END-START)) run=$RUN"
  echo "artifacts_bytes=$(du -sb "$ENTRY/artifacts/$TASK" 2>/dev/null | cut -f1)"
  echo "peak_mem_samples:"; grep -v '^20' "$OUT/docker_stats.log" | sort -k2 -h | tail -3
  [ -n "$RUN" ] && cp "$RUN/results.json" "$OUT/results.json" && python3 -m json.tool "$OUT/results.json" | head -80
  uv run python -m kit artifacts "$ENTRY" 2>&1 | tail -40
} | tee "$OUT/pilot_summary.txt"
echo "pilot folder: $OUT (local.env is deleted on exit)"