# Mission 021: second PLE pilot. launch.sh dry -> checks only, no inference; launch.sh run -> one quota probe, then the pilot, once.
set -u
MODE=${1:-dry}; T=/workspaces/sphinx-tools; ENTRY=/workspaces/horus-sphinx-final; OUT=/workspaces/ple-pilot/pilot2-683d0b6
stop() { echo "STOP: $*"; exit 1; }
[ -e "$OUT/STARTED" ] && stop "the second pilot was already launched: $(cat $OUT/STARTED)"
H=$(git -C $ENTRY rev-parse HEAD); case $H in 683d0b6*) ;; *) stop "entry at $H";; esac
[ -z "$(git -C $ENTRY status --porcelain)" ] || stop "entry not clean: $(git -C $ENTRY status --porcelain | head -5)"
grep -q 'kit_check_exit=0' /workspaces/ple-pilot/kitcheck-sphinx-683d0b6/kit_check.log || stop "no kit check for this commit"
[ "$(/workspaces/horus_campaign_lock.sh --status)" = FREE ] || stop "campaign lock busy"
pgrep -af 'litellm|eval/run.py' | grep -v pgrep && stop "a gateway or run is alive"
export GROQ_API_KEY=$(bash -lc 'echo $GROQ_API_KEY') HF_TOKEN=$(bash -lc 'echo $HF_TOKEN')
[ -n "$GROQ_API_KEY" ] && [ -n "$HF_TOKEN" ] || stop "secret missing"
D=$(printf 'header = "Authorization: Bearer %s"\n' "$HF_TOKEN" | curl -sIL -K - -o /dev/null -w '%{http_code}' https://huggingface.co/datasets/google/physical-engineerings-last-exam/resolve/main/tasks/wind-diaphragm-shear/task.toml)
[ "$D" = 200 ] || stop "dataset access $D"
echo "entry $H clean; dataset 200; kit $(git -C /workspaces/ple log --oneline -1); cpu $(nproc) mem $(free -g | awk 'NR==2{print $2}')G"; df -h /workspaces /var/lib/docker | tail -2
export MODEL_PROXY_KEY=pilot-$(openssl rand -hex 16) PYTHONPATH=$T PYTHONUNBUFFERED=1 ENTRY TASK=wind-diaphragm-shear SKIP_CHECK=1
if [ "$MODE" = dry ]; then
  export OUT=/workspaces/ple-pilot/dryrun-m021 TAP_OUT=/tmp/tap_dry.jsonl; DRY_RUN=1 bash $T/pilot_one_task.sh; exit
fi
[ "$(nproc)" -ge 4 ] || stop "needs 4 CPU"
docker run --rm --cpus 4 --memory 8192m alpine:3 true || stop "docker refuses 4 CPU / 8 GB"
mkdir -p $OUT; bash $T/quota.sh | tee $OUT/quota_before.txt
R=$(grep -m1 -i 'x-ratelimit-remaining-requests' $OUT/quota_before.txt | tr -dc 0-9)
[ "${R:-0}" -ge 97 ] || stop "only ${R:-?} of 100 daily requests left; $(grep -m1 -i reset-requests $OUT/quota_before.txt)"
date -u +%FT%TZ > $OUT/STARTED
export OUT TAP_OUT=$OUT/tap.jsonl
nohup setsid bash -c "bash $T/pilot_one_task.sh; echo pilot_exit=\$?; bash $T/quota.sh > $OUT/quota_after.txt 2>&1; date -u +%FT%TZ > $OUT/FINISHED" > $OUT/launcher.log 2>&1 < /dev/null &
sleep 5; echo "LAUNCHED $(cat $OUT/STARTED)"