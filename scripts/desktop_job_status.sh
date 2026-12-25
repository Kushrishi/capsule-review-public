#!/usr/bin/env bash
# One line per desktop job from ~/claude-work/job-status/<job>.status (written by the jobs themselves:
# "<UTC time>\t<state>\t<detail>"). A running job whose last line is older than STALE minutes (default 15)
# is shown as STALLED. Read-only. It cannot alert anyone: it only reports when someone runs it, and it knows
# nothing while the PC or WSL is off (a job stopped by a restart shows as STALLED until it is rerun).
ST=$HOME/claude-work/job-status; STALE=${STALE:-15}; now=$(date -u +%s)
shopt -s nullglob
for f in "$ST"/*.status; do
  IFS=$'\t' read -r t state detail < "$f"
  age=$(( (now - $(date -u -d "$t" +%s)) / 60 ))
  [ "$state" = running ] && [ "$age" -gt "$STALE" ] && state=STALLED
  printf '%-24s %-8s %4s min ago  %s\n' "$(basename "$f" .status)" "$state" "$age" "$detail"
done
