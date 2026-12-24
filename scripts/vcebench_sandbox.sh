#!/usr/bin/env bash
# Run one vcebench_rerun.py step, or the tests that import VCEBench, inside a bubblewrap sandbox: no network,
# no home directory, no Windows drives, no host environment, no inherited file descriptors. Only the venv and
# the two code folders (read-only) and the work folder (read-write) are visible.
# Plan: research/docs/VCEBENCH_SECOND_NETWORK_PLAN_20261224.md; Amendment 1 (this version):
# research/docs/VCEBENCH_SECOND_NETWORK_AMENDMENT1_20261224.md.
#
# The code folders must sit BESIDE the work folder, never inside it (refused below):
#   C=~/claude-work/vcebench-code
#   WORK=~/claude-work/vcebench-work VENV=~/.venvs/abdomen-good VCE=$C/VCEBench-main REPO=$C/capsule-review-public \
#     bash $C/capsule-review-public/scripts/vcebench_sandbox.sh train --anchors /work/pack/metadata/train_target_manifest.csv ...
#   ... vcebench_sandbox.sh test        # the tests that need VCEBench, inside the sandbox only
#   ... vcebench_sandbox.sh probe       # our own check of the sandbox (no VCEBench code)
#
# Inside, paths are /work (read-write), /vce and /repo (read-only), /venv (read-only).
# The Swin-T starting weights must already be in $WORK/torch-cache/hub/checkpoints (sha256 checked below).
# Pause training only with `touch $WORK/<run>/PAUSE`: killing the sandbox loses the work since the last checkpoint.
set -euo pipefail
: "${WORK:?}" "${VENV:?}" "${VCE:?}" "${REPO:?}"
MODE="${1:?mode}"
WORK=$(realpath -e "$WORK"); VENV=$(realpath -e "$VENV"); VCE=$(realpath -e "$VCE"); REPO=$(realpath -e "$REPO")
for d in "$VENV" "$VCE" "$REPO"; do
  case "$d/" in "$WORK"/*) echo "refusing: $d is inside the writable work folder" >&2; exit 1;; esac
  case "$WORK/" in "$d"/*) echo "refusing: work folder is inside $d" >&2; exit 1;; esac
done
# The venv's interpreter must resolve under /usr or the venv itself, the only places visible inside.
PY=$(realpath -e "$VENV/bin/python")
case "$PY" in /usr/*|"$VENV"/*) ;; *) echo "refusing: $VENV/bin/python resolves to $PY, not visible in the sandbox" >&2; exit 1;; esac
# Our code must be a clean checkout (the record of what ran is its commit).
ST=$(git -C "$REPO" status --porcelain --untracked-files=all) || { echo "refusing: $REPO is not a readable git checkout" >&2; exit 1; }
if [ -n "$ST" ]; then echo "refusing: $REPO has uncommitted or untracked files" >&2; exit 1; fi
HEAD=$(git -C "$REPO" rev-parse HEAD) || exit 1
echo "capsule-review-public $HEAD"
if [ "$MODE" != probe ]; then
  SWIN="$WORK/torch-cache/hub/checkpoints/swin_t-704ceda3.pth"
  echo "704ceda373461b0a224fcdddd75cd2a5e9f8064512ed47adbddef7f343fd147b  $SWIN" | sha256sum -c --quiet
  # The VCEBench copy must be exactly the pinned commit's files: same hashes and no added files.
  LIST="$REPO/research/experiments/vcebench-rerun/vcebench_files.sha256"
  (cd "$VCE" && sha256sum -c --quiet --strict "$LIST" \
     && diff <(cut -c67- "$LIST" | LC_ALL=C sort) <(find . ! -type d | LC_ALL=C sort))
fi
case "$MODE" in
  prepare|dev-report|analyse|probe) CMD=();;
  test) CMD=();;
  *) CMD=(--vcebench /vce);;
esac
case "$MODE" in
  test)  RUN=(--setenv VCEBENCH /vce /venv/bin/python -I -m pytest -q --noconftest -p no:cacheprovider
              /repo/tests/research/test_vcebench_rerun.py "${@:2}");;
  probe) RUN=(/venv/bin/python -I /repo/scripts/vcebench_sandbox_probe.py "${@:2}");;
  *)     RUN=(/venv/bin/python -I /repo/scripts/vcebench_rerun.py "$MODE" "${CMD[@]}" "${@:2}");;
esac
# Close every inherited file descriptor above stderr (bash keeps 255 for itself).
for f in /proc/$$/fd/*; do n=${f##*/}; if [ "$n" -gt 2 ] && [ "$n" -ne 255 ]; then eval "exec $n>&-" 2>/dev/null || true; fi; done
GPU=()
if [ -e /dev/dxg ]; then GPU=(--dev-bind /dev/dxg /dev/dxg --ro-bind /usr/lib/wsl /usr/lib/wsl --setenv LD_LIBRARY_PATH /usr/lib/wsl/lib); fi
# env -i: nothing from the host environment (tokens, WSL_INTEROP, ...) reaches the sandbox, not even via /proc/1/environ.
exec env -i PATH=/usr/bin:/bin LANG=C.UTF-8 bwrap \
  --unshare-all --unshare-user --disable-userns --die-with-parent --new-session \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/sbin /sbin \
  --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /etc/alternatives /etc/alternatives \
  --proc /proc --dev /dev "${GPU[@]}" \
  --tmpfs /tmp --tmpfs /home --dir /home/sandbox \
  --ro-bind "$VENV" /venv --ro-bind "$VCE" /vce --ro-bind "$REPO" /repo --bind "$WORK" /work \
  --setenv HOME /home/sandbox --setenv USER sandbox --setenv LOGNAME sandbox --setenv TORCH_HOME /work/torch-cache \
  --setenv PYTHONNOUSERSITE 1 --setenv PYTHONDONTWRITEBYTECODE 1 \
  --setenv OMP_NUM_THREADS 4 --setenv MKL_NUM_THREADS 4 --chdir /work \
  "${RUN[@]}" </dev/null
