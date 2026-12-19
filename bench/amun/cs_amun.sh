#!/usr/bin/env bash
# V5 AMUN deterministic verification in the Codespace: V3 (v3-certified), V4 (v4-certified) and V5 (v5-amun) side by
# side. No model calls; no secrets are printed.
set -u
cd /workspaces/horus-ia
GITHUB_TOKEN=$(grep -m1 "^GITHUB_TOKEN=" /workspaces/.codespaces/shared/.env | cut -d= -f2-); export GITHUB_TOKEN
G() { git -c credential.helper= -c "credential.helper=!f() { echo username=x-access-token; echo password=\$GITHUB_TOKEN; }; f" "$@"; }
G fetch -q --tags origin
mkdir -p /workspaces/untracked_backup && for f in $(git status --porcelain --untracked-files=all bench/experimental | awk '/^\?\?/{print $2}'); do mkdir -p /workspaces/untracked_backup/$(dirname $f) && mv "$f" /workspaces/untracked_backup/$f; done
git checkout -q v5-amun 2>/dev/null || git checkout -q -b v5-amun origin/v5-amun
G pull -q --ff-only origin v5-amun
[ "$(git rev-parse --abbrev-ref HEAD)" = v5-amun ] || { echo "not on v5-amun: stop"; exit 3; }
[ -d /workspaces/horus-v3 ] || git worktree add -q /workspaces/horus-v3 v3-certified
[ -d /workspaces/horus-v4 ] || git worktree add -q /workspaces/horus-v4 v4-certified
for d in /workspaces/horus-v3 /workspaces/horus-v4 /workspaces/horus-ia; do echo "$d: $(git -C $d log --oneline -1)"; done
. /workspaces/venv/bin/activate
pip install -q -r requirements.txt 2>&1 | grep -v "notice" | tail -2
export PYTHONDONTWRITEBYTECODE=1
OUT=/workspaces/horus-ia/bench/experimental/amun
mkdir -p $OUT
echo "== V5 unit suite"
python -m unittest discover -s tests 2>&1 | grep -E "^(Ran|OK|FAILED)"
for v in v3:/workspaces/horus-v3 v4:/workspaces/horus-v4 v5:/workspaces/horus-ia; do
  name=${v%%:*}; root=${v#*:}
  echo "== $name MAAT lab"
  (cd "$root" && timeout 1800 python bench/maat_lab.py 2>/dev/null | python -c '
import json,sys; t=sys.stdin.read(); d=json.loads(t[t.index("{"):])
print(json.dumps({k: d.get(k) for k in ("maat_val","faults_detected","fuzz_calls","fuzz_defects","regression_flags")}))' \
    | tee "$OUT/maat_$name.json")
  for s in pharaoh dev holdout; do
    echo "== $name engine: $s"
    python bench/pharaoh/run.py engine --root "$root" --set $s --out "$OUT/engine_${s}_$name.json"
  done
done
echo "== V5 extreme-case sweep"
python bench/amun/extremes.py --out $OUT/extremes_v5.json
echo "== compat audit (V5)"
python bench/compat_audit.py 2>&1 | grep '"ok"'
echo "== official kit (V5)"
export PATH="$HOME/.local/bin:$PATH" UV_LINK_MODE=copy
(cd /workspaces/ple && start=$(date +%s) && timeout 2400 uv run python -m kit validate /workspaces/horus-ia 2>&1 | tail -1 \
  && timeout 2400 uv run python -m kit build /workspaces/horus-ia 2>&1 | tail -2 && echo "kit build in $(( $(date +%s) - start )) s" \
  && timeout 600 uv run python -m kit check /workspaces/horus-ia --no-smoke 2>&1 | grep -E "^\[|ready")
IMG=$(docker images --format '{{.Repository}}:{{.Tag}}' | grep -m1 plebench-serve)
docker run --rm --network none --entrypoint sh "$IMG" -c 'cd /opt/harness/src && /opt/harness/venv/bin/python -c "import harness, amun.selfcheck, amun.cache, thoth, ptah.formulas, ptah.physics, ptah; print(\"serve image imports V5 modules:\", len(ptah.formulas.AUDITS), \"audits\")"'
nproc; free -m | head -2
