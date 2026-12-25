#!/bin/sh
# usage: vcebench_resume_dl.sh URL FILE SIZE TAG   Resume FILE in ~/claude-work/vcebench-work/downloads from its
# partial copy, at most 40 attempts; a transfer slower than 10 kB/s for 120 s is restarted. A finished file is
# recognised by its published size; the MD5 is checked separately, before extraction (vcebench_extract.sh).
cd "$HOME/claude-work/vcebench-work/downloads" || exit 1
URL=$1; F=$2; SIZE=$3; T=dl.$4
rm -f "$T.exit" "$T.end"; echo $$ > "$T.pid"; date -u +%FT%TZ > "$T.start"; n=0; rc=1
while [ $n -lt 40 ]; do
  s=$(stat -c %s "$F" 2>/dev/null || echo 0)
  [ "$s" -eq "$SIZE" ] && { rc=0; break; }
  [ "$s" -gt "$SIZE" ] && { rc=99; break; }
  n=$((n+1)); echo "attempt $n from byte $s at $(date -u +%FT%TZ)" >> "$T.attempts"
  curl -fL -C - --speed-limit 10000 --speed-time 120 -o "$F" "$URL" 2>> "$T.log"
  rc=$?; echo "attempt $n curl exit $rc, size $(stat -c %s "$F" 2>/dev/null || echo 0)" >> "$T.attempts"
  [ $rc -eq 0 ] || sleep 30
done
echo $rc > "$T.exit"; date -u +%FT%TZ > "$T.end"
