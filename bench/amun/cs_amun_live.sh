#!/usr/bin/env bash
# V5 AMUN live campaign in the Codespace (resumable; stops itself at the daily free quota). Budget 0 USD.
# The key is read from the Codespaces secret file and never printed.
set -u
cd /workspaces/horus-ia
. /workspaces/venv/bin/activate
GROQ_API_KEY=$(grep -m1 "^GROQ_API_KEY=" /workspaces/.codespaces/shared/.env | cut -d= -f2-)
export GROQ_API_KEY HORUS_PROVIDERS=groq HORUS_MAX_USD=0 PYTHONDONTWRITEBYTECODE=1
export HORUS_GROQ_MODEL=${MODEL:-openai/gpt-oss-20b}
[ -n "$GROQ_API_KEY" ] && echo "groq key: present" || { echo "groq key: MISSING"; exit 2; }
echo "model: $HORUS_GROQ_MODEL; V5 $(git log --oneline -1)"
python bench/amun/campaign.py --roots v3=/workspaces/horus-v3,v4=/workspaces/horus-v4,v5=/workspaces/horus-ia \
  --state bench/experimental/amun/campaign --max-hours "${HOURS:-4.5}"
echo "campaign exit: $?"
