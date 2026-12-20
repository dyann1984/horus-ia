# Holds the ssh session (keeps the Codespace awake) and prints progress for about 9 minutes or until the pilot ends.
OUT=/workspaces/ple-pilot/pilot2-683d0b6
for i in $(seq 9); do [ -e $OUT/FINISHED ] && break; sleep 60; done
date -u +%FT%TZ; [ -e $OUT/FINISHED ] && echo "FINISHED $(cat $OUT/FINISHED)"; pgrep -f eval/run.py > /dev/null && echo "run alive"
python3 - <<'X'
import json,os
p='/workspaces/ple-pilot/pilot2-683d0b6/tap.jsonl'
r=[json.loads(l) for l in open(p)] if os.path.exists(p) else []
h=[x for x in r if 'gpt-oss' in str(x['model'])]; ok=[x for x in h if x['status']==200]
print('harness requests',len(h),'ok',len(ok),'statuses',{str(s):sum(x['status']==s for x in h) for s in {x['status'] for x in h}},'too_large',sum(bool(x.get('too_large')) for x in h))
print('tokens in',sum(x['prompt'] or 0 for x in ok),'out',sum(x['completion'] or 0 for x in ok),'max prompt',max([x['prompt'] or 0 for x in ok] or [0]),'cached',sum(x['cached'] or 0 for x in ok),'judge requests',len(r)-len(h))
c={}
for x in ok:
    for n in x.get('calls') or []: c[n]=c.get(n,0)+1
print('tool calls',c)
X
tail -3 $OUT/launcher.log | cut -c1-300; tail -3 $OUT/run.log 2>/dev/null | cut -c1-300