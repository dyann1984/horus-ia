#!/usr/bin/env bash
# Progressive evaluation of the PLE dev tasks inside the free quotas (0 USD). Linux + Docker, run in the Codespace.
#   bash run_campaign.sh check            kit check (build, smoke, MCP) and the cancel test; no Groq inference
#   bash run_campaign.sh run              next tasks of the list, one at a time, while today's quota lasts
#   bash run_campaign.sh daily            check (only if this harness has none passed) and then run: one call a day
#   bash run_campaign.sh status           what has been measured so far
# It can be interrupted at any point: a finished task is recorded and never repeated; an unfinished one starts again.
# artifacts/ is written only by eval/run.py. Nothing here edits, fills or removes a deliverable.
set -u
BRANCH=ple-final-anuryx
ENTRY=${ENTRY:-/workspaces/horus-ple-final}; KIT=${KIT:-/workspaces/ple}; T=${T:-/workspaces/sphinx-tools}
CAMP=${CAMP:-/workspaces/ple-pilot/final}; MIN_REQUESTS=${MIN_REQUESTS:-55}
# Order and reasons: docs/ple_submission/TAREAS.md. First the tasks that state partial credit and need no judge.
TASKS=${TASKS:-"data-center-site-model seismic-diaphragm-shear roof-deck-design wind-diaphragm-shear data-hall-device-takeoff division-26-specifications mv-conveyance-study heat-rejection-life-cycle-cost cooling-water-flush-plan landscape-sheet-revision fire-test-validation-memo lv-cable-sizing frame-extension-method foundation-strategy eor-review-corrections data-hall-mep-routing data-hall-mep-routing-offset"}
stop() { echo "STOP: $*"; exit 1; }
mkdir -p "$CAMP"; LEDGER=$CAMP/ledger.tsv; [ -e "$LEDGER" ] || touch "$LEDGER"  # its date tells when the last run ended

if [ "${1:-status}" = status ]; then
  echo "commit, task, score, status, seconds, tokens in, cached, out"; cat "$LEDGER"; [ -d "$ENTRY/artifacts" ] && ls "$ENTRY/artifacts"; exit 0
fi

[ -d "$ENTRY/.git" ] || git clone -q -b $BRANCH https://github.com/dyann1984/horus-ia "$ENTRY" || stop "clone failed"
[ -n "$(git -C "$ENTRY" status --porcelain)" ] || git -C "$ENTRY" pull -q --ff-only || stop "entry cannot be updated"
# The harness must stay the same for every task: only artifacts/ may differ from the commit.
[ -z "$(git -C "$ENTRY" status --porcelain | grep -v ' "\?artifacts/')" ] || stop "entry has changes outside artifacts/"
H=$(git -C "$ENTRY" log -1 --format=%h -- . ':!artifacts' ':!docs' ':!README.md')  # texts do not change the harness
[ "$(/workspaces/horus_campaign_lock.sh --status)" = FREE ] || stop "campaign lock busy"
export GROQ_API_KEY=$(bash -lc 'echo $GROQ_API_KEY') HF_TOKEN=$(bash -lc 'echo $HF_TOKEN')
[ -n "$GROQ_API_KEY" ] && [ -n "$HF_TOKEN" ] || stop "GROQ_API_KEY or HF_TOKEN missing in the Codespace secrets"
export MODEL_PROXY_KEY=campaign-$(openssl rand -hex 16) PYTHONPATH=$T PYTHONUNBUFFERED=1 ENTRY KIT PATH=$HOME/.local/bin:$PATH

# Groq gives the daily tokens back evenly over 24 hours (seen on 2026-12-28), and no header states what is left.
AGE=$(( $(date +%s) - $(stat -c %Y "$LEDGER") ))
rested() { [ ! -s "$LEDGER" ] || [ $AGE -ge 72000 ] || [ -n "${FORCE:-}" ] || stop "last run ended $((AGE / 3600)) h ago; wait 20 h, when five sixths of the daily tokens are back (FORCE=1 to run anyway)"; }
passed() { grep -q 'kit_check_exit=0' "$CAMP/check-$H/kit_check.log" 2>/dev/null; }
if [ "$1" = daily ]; then
  rested; passed || bash "$0" check || stop "kit check not passed for $H"
fi
if [ "$1" = check ]; then
  D=$CAMP/check-$H; mkdir -p "$D"
  OUT=$D CHECK_ONLY=1 CHECK_ARGS=--cancel-test bash "$T/pilot_one_task.sh" > "$D/launcher.log" 2>&1
  RC=$(grep -oP "kit_check_exit=\K[0-9]+" "$D/kit_check.log" || echo 1)
  echo "kit_check_exit=$RC" | tee -a "$D/kit_check.log"; tail -30 "$D/kit_check.log"; exit $RC
fi

[ "$(nproc)" -ge 4 ] || stop "a task needs 4 CPU / 16 GB: change the machine type of the Codespace first (it uses the free core-hours faster)"
passed || stop "no passed kit check for $H"
rested
for TASK in $TASKS; do
  grep -qP "^$H\t$TASK\t" "$LEDGER" && continue
  OUT=$CAMP/$TASK-$(date -u +%m%dT%H%M); mkdir -p "$OUT"
  bash "$T/quota.sh" > "$OUT/quota_before.txt" 2>&1
  LEFT=$(grep -m1 -i 'x-ratelimit-remaining-requests' "$OUT/quota_before.txt" | tr -dc 0-9)
  [ "${LEFT:-0}" -ge "$MIN_REQUESTS" ] || stop "only ${LEFT:-?} free requests left today; run again after the daily reset"
  echo "== $TASK"
  OUT=$OUT TAP_OUT=$OUT/tap.jsonl TASK=$TASK SKIP_CHECK=1 bash "$T/pilot_one_task.sh" > "$OUT/launcher.log" 2>&1
  python3 - "$OUT/results.json" "$H" "$TASK" >> "$LEDGER" <<'X' || stop "$TASK was not measured; see $OUT"
import json, sys
t = next(x for x in json.load(open(sys.argv[1]))["tasks"] if x["id"] == sys.argv[3])
if not t["measured"]:
    sys.exit(1)
k = t.get("tokens") or {}
print(*sys.argv[2:4], t["score"], t["status"], t["seconds"], k.get("input"), k.get("cache"), k.get("output"), sep="\t")
X
  tail -1 "$LEDGER"
  (cd "$KIT" && uv run python -m kit artifacts "$ENTRY" 2>&1 | head -2)
  # Each result goes to GitHub at once, unless something in it looks like a key.
  if grep -rqE 'gsk_[A-Za-z0-9]{10}|hf_[A-Za-z0-9]{20}|github_pat_|gh[pousr]_[A-Za-z0-9]{20}|campaign-[0-9a-f]{20}' "$ENTRY/artifacts"; then stop "a file in artifacts/ looks like a key; not committed"; fi
  git -C "$ENTRY" add artifacts && git -C "$ENTRY" commit -qm "Evaluator artifacts: $TASK, harness $H" && git -C "$ENTRY" push -q origin $BRANCH || stop "result not pushed"
  break  # one task a day is what the free tokens allow
done
