#!/usr/bin/env bash
# Galar exams 1-60 for the VCEBench rerun, one archive at a time, largest first (Amendment 2):
# download (resumable, scripts/vcebench_resume_dl.sh; it keeps running if the chain stops) -> MD5 -> sandboxed extraction -> sandboxed downscale -> per-exam count check
# -> delete the originals. Downloads run one ahead in the background, so the machine does not sit idle.
#
#   nice -n 19 taskset -c 13-15 bash scripts/vcebench_galar_chain.sh      (in tmux; safe to rerun after any stop)
#
# Safe to rerun: finished archives are marked done; a partial download resumes from its last byte; a partial
# extraction is removed and redone (its archive is still there). Controls, in ~/claude-work/vcebench-work:
#   PAUSE  wait between steps (and the download loop waits) until the file is removed
#   STOP   exit cleanly at the next step
# Status for scripts/desktop_job_status.sh: ~/claude-work/job-status/vcebench_galar.status (heartbeat every 60 s).
# A scientific or integrity failure (MD5 or extraction refusal, count mismatch, exam outside 1-60) writes HALTED
# and the chain refuses to start again until a person has read it and removed the file: it is never retried.
set -euo pipefail
W=$HOME/claude-work/vcebench-work; C=$HOME/claude-work/vcebench-code; R=$C/capsule-review-public; S=$R/scripts
D=$W/downloads; ST=$HOME/claude-work/job-status; mkdir -p "$D" "$ST" "$W/done"
FLOOR=${CHAIN_FLOOR:-100000000000}; DL_MIN_FREE=${CHAIN_DL_MIN_FREE:-300000000000}
# figshare+ 25304616 v2 (CC BY 4.0): file id, name, bytes, md5. 51-60 is already done (chain-51-60.log).
ARCHIVES=(
  "44809350 Galar_Frames_41_to_50.7z 173935092108 271dbe99761def791b54b999437dc080"
  "44755700 Galar_Frames_31_to_40.7z 69219317963 3bd4f9c9132e32d1a15d1ead5d96d0e2"
  "44725302 Galar_Frames_11_to_20.7z 40043548469 fdc88663514f5691a14c08dff13c667e"
  "45258019 Galar_Frames_21_to_29_2.7z 31989399751 dedad47ee55c83a4b991ca60d26fb6ee"
  "44724816 Galar_Frames_1_to_10.7z 31155949292 ae6b77548691faa05b288a89410aa62e"
)
# Test hooks only: CHAIN_ARCHIVES (a file of the same four-field lines) and CHAIN_URL_BASE.
if [ -n "${CHAIN_ARCHIVES:-}" ]; then mapfile -t ARCHIVES < "$CHAIN_ARCHIVES"; fi
URL_BASE=${CHAIN_URL_BASE:-https://ndownloader.figshare.com/files}
cd "$W"; exec >> galar-chain.log 2>&1
say() { echo "$(date -u +%FT%TZ) $*"; }
status() { printf '%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$1" "$2" > "$ST/vcebench_galar.status.tmp"; mv "$ST/vcebench_galar.status.tmp" "$ST/vcebench_galar.status"; }
free_bytes() { df -B1 --output=avail "$HOME" | tail -1 | tr -d ' '; }
controls() {   # PAUSE waits, STOP exits; free disk must stay above the floor
  while [ -e "$W/PAUSE" ]; do status paused "PAUSE file present"; sleep 60; done
  if [ -e "$W/STOP" ]; then status stopped "STOP file present"; say "STOP file: exiting cleanly"; exit 0; fi
  if [ "$(free_bytes)" -lt "$FLOOR" ]; then status failed "free disk below 100 GB"; say "FREE DISK BELOW FLOOR"; exit 1; fi
}
HBPID=
trap 'rc=$?; if [ $rc -ne 0 ] && [ $rc -ne 2 ]; then say "CHAIN STOPPED, exit $rc"; status failed "stopped (exit $rc), see galar-chain.log"; fi; kill $HBPID 2>/dev/null || true' EXIT

download_all() {   # background: one download at a time, in order, each resumable; waits for disk room
  for a in "${ARCHIVES[@]}"; do
    set -- $a; id=$1; f=$2; size=$3; tag=${f#Galar_Frames_}; tag=${tag%.7z}; tag=${tag/_to_/-}
    [ -e "done/$f" ] && continue
    while [ -e "$W/PAUSE" ] || [ "$(free_bytes)" -lt "$DL_MIN_FREE" ]; do [ -e "$W/STOP" ] && return 0; sleep 60; done
    [ -e "$W/STOP" ] && return 0
    # A download already running (e.g. started by an earlier chain) is waited for, never doubled.
    while [ -e "$D/dl.$tag.pid" ] && [ ! -e "$D/dl.$tag.exit" ] && kill -0 "$(cat "$D/dl.$tag.pid")" 2>/dev/null; do sleep "${CHAIN_BEAT:-60}"; done
    if [ "$(stat -c %s "$D/$f" 2>/dev/null || echo 0)" -ne "$size" ] || [ "$(cat "$D/dl.$tag.exit" 2>/dev/null)" != 0 ]; then
      sh "$S/vcebench_resume_dl.sh" "$URL_BASE/$id" "$f" "$size" "$tag"
    fi
    [ "$(cat "$D/dl.$tag.exit" 2>/dev/null)" = 0 ] || return 1
  done
}

heartbeat() {   # background: progress line every 60 s
  while sleep "${CHAIN_BEAT:-60}"; do
    [ -e "$W/PAUSE" ] && continue
    cur=$(cat "$W/.galar-stage" 2>/dev/null || echo idle)
    case "$cur" in
      download:*) f=${cur#download:}; n="$(stat -c %s "$D/$f" 2>/dev/null || echo 0) bytes";;
      prepare:*) n="$(find "$W/prepared" -mindepth 2 -maxdepth 2 -name '*.PNG' | wc -l) frames prepared in total";;
      *) n="";;
    esac
    status running "$cur $n"
  done
}

halt() { say "HALTED: $*"; echo "$(date -u +%FT%TZ) $*" > "$W/HALTED"; status halted "$*"; exit 2; }
if [ -e "$W/HALTED" ]; then say "refusing to start: HALTED present ($(cat "$W/HALTED"))"; status halted "$(cat "$W/HALTED")"; exit 2; fi
say "start, repo $(git -C "$R" rev-parse HEAD)"
status running "start"
download_all & DLPID=$!
heartbeat & HBPID=$!
for a in "${ARCHIVES[@]}"; do
  set -- $a; id=$1; f=$2; size=$3; md5=$4; tag=${f#Galar_Frames_}; tag=${tag%.7z}; tag=${tag/_to_/-}; X=extract-$tag
  [ -e "done/$f" ] && { say "$f already done"; continue; }
  echo "download:$f" > .galar-stage
  say "wait for $f"
  until [ "$(cat "$D/dl.$tag.exit" 2>/dev/null)" = 0 ] && [ "$(stat -c %s "$D/$f" 2>/dev/null || echo 0)" -eq "$size" ]; do
    controls
    if ! kill -0 $DLPID 2>/dev/null && [ "$(cat "$D/dl.$tag.exit" 2>/dev/null)" != 0 ]; then
      say "download of $f ended with exit $(cat "$D/dl.$tag.exit" 2>/dev/null)"; status failed "download $f failed: rerun to resume"; exit 1
    fi
    sleep "${CHAIN_BEAT:-60}"
  done
  controls
  echo "extract:$f" > .galar-stage
  if [ -e "$X" ]; then say "removing partial $X (archive still present)"; rm -rf -- "$W/$X"; fi
  say "extract $f (MD5 checked first)"
  bash "$S/vcebench_extract.sh" "$D/$f" "$md5" "$X" || halt "extraction of $f refused (MD5 or archive check)"
  VIDS=$(find "$X" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort -n | tr '\n' ' ')
  say "exams in $f: $VIDS"
  for v in $VIDS; do
    case "$v" in *[!0-9]*) halt "unexpected folder $v in $f";; esac
    if [ "$v" -lt 1 ] || [ "$v" -gt 60 ]; then halt "exam $v in $f is outside 1-60"; fi
  done
  controls
  echo "prepare:$f" > .galar-stage
  say "prepare $VIDS"
  env WORK="$W" VENV="$HOME/.venvs/abdomen-good" VCE="$C/VCEBench-main" REPO="$R" \
    bash "$S/vcebench_sandbox.sh" prepare --extracted "/work/$X" --out /work/prepared --videos $VIDS --workers 3
  for v in $VIDS; do
    m=$(wc -l < "prepared/$v.sha256"); e=$(find "$X/$v" -maxdepth 1 -type f -iname '*.png' | wc -l)
    say "exam $v: manifest $m, extracted $e"
    if [ "$m" -ne "$e" ] || [ "$e" -eq 0 ]; then halt "count mismatch in exam $v ($m vs $e)"; fi
  done
  say "delete the originals of $f (re-downloadable: figshare file $id)"
  rm -rf -- "$W/$X"; rm -f -- "$D/$f"; echo "$VIDS" > "done/$f"
  say "free $(free_bytes) bytes"
done
echo idle > .galar-stage
n=$(ls prepared/*.sha256 | wc -l)
say "all archives done; $n exams prepared"
status done "all archives done; $n exams prepared"
