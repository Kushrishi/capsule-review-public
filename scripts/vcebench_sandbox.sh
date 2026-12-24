#!/usr/bin/env bash
# Run one vcebench_rerun.py step inside a bubblewrap sandbox: no network, no home directory, no Windows
# drives, no credentials. Only the venv, the two code folders (read-only) and the work folder (read-write)
# are visible. Plan: research/docs/VCEBENCH_SECOND_NETWORK_PLAN_20261224.md.
#
#   WORK=~/claude-work/vcebench VENV=~/.venvs/abdomen-good VCE=$WORK/VCEBench-main REPO=$WORK/capsule-review-public \
#     bash scripts/vcebench_sandbox.sh train --anchors /work/anchors/section/train_anchors.csv ...
#
# Inside, paths are /work (read-write), /vce and /repo (read-only), /venv (read-only).
# The Swin-T starting weights must already be in $WORK/torch-cache/hub/checkpoints (sha256 checked below).
set -euo pipefail
: "${WORK:?}" "${VENV:?}" "${VCE:?}" "${REPO:?}"
SWIN="$WORK/torch-cache/hub/checkpoints/swin_t-704ceda3.pth"
echo "704ceda373461b0a224fcdddd75cd2a5e9f8064512ed47adbddef7f343fd147b  $SWIN" | sha256sum -c --quiet
# The VCEBench copy must be the pinned commit's files, unchanged.
(cd "$VCE" && sha256sum -c --quiet "$REPO/research/experiments/vcebench-rerun/vcebench_files.sha256")

exec bwrap \
  --unshare-all --die-with-parent --new-session \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/sbin /sbin \
  --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /etc/alternatives /etc/alternatives \
  --proc /proc --dev /dev --dev-bind /dev/dxg /dev/dxg --ro-bind /usr/lib/wsl /usr/lib/wsl \
  --tmpfs /tmp --tmpfs /home --dir /home/sandbox \
  --ro-bind "$VENV" /venv --ro-bind "$VCE" /vce --ro-bind "$REPO" /repo --bind "$WORK" /work \
  --setenv HOME /home/sandbox --setenv TORCH_HOME /work/torch-cache \
  --setenv LD_LIBRARY_PATH /usr/lib/wsl/lib --setenv PYTHONNOUSERSITE 1 \
  --setenv OMP_NUM_THREADS 4 --setenv MKL_NUM_THREADS 4 \
  --unsetenv GH_TOKEN --unsetenv GITHUB_TOKEN --unsetenv SSH_AUTH_SOCK \
  --chdir /work \
  /venv/bin/python -I /repo/scripts/vcebench_rerun.py "$1" --vcebench /vce "${@:2}"
