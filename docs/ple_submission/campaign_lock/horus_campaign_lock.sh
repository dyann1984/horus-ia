#!/usr/bin/env bash
# Shared lock for the HORUS campaigns in the Codespace (AMUN and OSIRIS): at most one runs at a time.
# usage: horus_campaign_lock.sh <owner> <command> [args...]   -> runs the command holding the lock
#        horus_campaign_lock.sh --status                       -> prints FREE, or BUSY and its owner
# The lock is a kernel flock on LOCK: it is released when the holding process exits, even if it is
# killed, so a stale owner file never blocks a run. Exit code 75 means another campaign holds it.
LOCK=/workspaces/.horus-campaign.lock
OWNER=/workspaces/.horus-campaign.owner
if [ "$1" = "--status" ]; then
  if flock -n "$LOCK" true 2>/dev/null; then echo "FREE"; else echo "BUSY: $(cat "$OWNER" 2>/dev/null)"; fi
  exit 0
fi
[ $# -ge 2 ] || { echo "usage: $0 <owner> <command> [args...] | --status" >&2; exit 64; }
owner=$1; shift
exec 9>>"$LOCK"
if ! flock -n 9; then
  echo "LOCKED: another campaign is running ($(cat "$OWNER" 2>/dev/null)); $owner not started"
  exit 75
fi
echo "$owner pid=$$ since=$(date -u +%FT%TZ)" > "$OWNER"
"$@"
rc=$?
: > "$OWNER"
exit $rc
