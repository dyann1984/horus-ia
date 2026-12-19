#!/usr/bin/env bash
# V4 PHARAOH regression and deterministic benchmark in the Codespace: V3 (tag v3-certified) and V4 side by side.
# No model calls; no secrets are printed.
set -u
cd /workspaces/horus-ia
GITHUB_TOKEN=$(grep -m1 "^GITHUB_TOKEN=" /workspaces/.codespaces/shared/.env | cut -d= -f2-); export GITHUB_TOKEN
G() { git -c credential.helper= -c "credential.helper=!f() { echo username=x-access-token; echo password=\$GITHUB_TOKEN; }; f" "$@"; }
G fetch -q --tags origin
git checkout -q v4-pharaoh 2>/dev/null || git checkout -q -b v4-pharaoh origin/v4-pharaoh
G pull -q --ff-only origin v4-pharaoh
echo "V4: $(git log --oneline -1)"
[ -d /workspaces/horus-v3 ] || git worktree add -q /workspaces/horus-v3 v3-certified
echo "V3: $(git -C /workspaces/horus-v3 log --oneline -1)"
[ -x /workspaces/venv/bin/python ] || python3 -m venv /workspaces/venv
. /workspaces/venv/bin/activate
pip install -q -r requirements.txt 2>&1 | grep -v "notice" | tail -2
python --version
mkdir -p bench/experimental
for v in v3:/workspaces/horus-v3 v4:/workspaces/horus-ia; do
  name=${v%%:*}; root=${v#*:}
  echo "== $name unit suite"
  (cd "$root" && PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests 2>&1 | grep -E "^(Ran|OK|FAILED)")
  echo "== $name MAAT lab"
  (cd "$root" && PYTHONDONTWRITEBYTECODE=1 timeout 1800 python bench/maat_lab.py 2>/dev/null | python -c '
import json,sys; t=sys.stdin.read(); d=json.loads(t[t.index("{"):])
print({k: d.get(k) for k in ("maat_val","faults_detected","fuzz_calls","fuzz_defects","regression_flags")})')
  echo "== $name PHARAOH engine benchmark"
  PYTHONDONTWRITEBYTECODE=1 python bench/pharaoh/run.py engine --root "$root" --out "bench/experimental/pharaoh_engine_$name.json"
done
echo "== compat audit (V4)"
PYTHONDONTWRITEBYTECODE=1 python bench/compat_audit.py 2>&1 | tail -2
echo "== kit build (V4, official builder)"
export PATH="$HOME/.local/bin:$PATH" UV_LINK_MODE=copy
(cd /workspaces/ple && start=$(date +%s) && timeout 2400 uv run python -m kit validate /workspaces/horus-ia 2>&1 | tail -1 \
  && timeout 2400 uv run python -m kit build /workspaces/horus-ia 2>&1 | tail -2 && echo "kit build in $(( $(date +%s) - start )) s")
nproc; free -m | head -2
