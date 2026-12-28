#!/usr/bin/env bash
# One tiny request per model: proves access and shows what is left of today's free quota. Never prints the key.
date -u +%FT%TZ
for M in openai/gpt-oss-120b qwen/qwen3.8-27b; do
  echo "== $M"
  printf 'header = "Authorization: Bearer %s"\n' "$GROQ_API_KEY" | curl -s -K - -D - -o /tmp/quota.json \
    -H 'Content-Type: application/json' -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply OK\"}],\"max_completion_tokens\":20}" \
    https://api.groq.com/openai/v1/chat/completions | grep -iE '^(HTTP|x-ratelimit|retry-after)'
  python3 -c 'import json; d=json.load(open("/tmp/quota.json")); print("usage",(d.get("usage") or {}).get("total_tokens"),"error",(d.get("error") or {}).get("message"))'
done