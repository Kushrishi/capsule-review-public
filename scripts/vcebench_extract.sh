#!/usr/bin/env bash
# Check one Galar .7z against its published MD5, then extract it inside a bubblewrap sandbox that sees only
# /usr, that archive (read-only) and a new, empty output folder: no network, no home, no host environment.
# Afterwards refuse anything that is not a plain file or folder (links, devices, fifos).
# Amendment 1, item 6: research/docs/VCEBENCH_SECOND_NETWORK_AMENDMENT1_20261224.md.
#
#   bash scripts/vcebench_extract.sh ARCHIVE.7z MD5 OUT_DIR [MEMBER ...]
# With MEMBER names (e.g. Labels/1.csv ... Labels/60.csv), only those members are extracted.
set -euo pipefail
ARCHIVE=$(realpath -e "${1:?archive}"); MD5="${2:?md5}"; OUT="${3:?output folder}"
SEVENZ=$(command -v 7z || command -v 7zz || true)
case "$SEVENZ" in /usr/*) ;; *) echo "refusing: no 7z/7zz under /usr (found '$SEVENZ')" >&2; exit 1;; esac
echo "$MD5  $ARCHIVE" | md5sum -c --quiet
mkdir "$OUT"                                   # fails if it exists: always a new, empty folder
OUT=$(realpath -e "$OUT")
for f in /proc/$$/fd/*; do n=${f##*/}; if [ "$n" -gt 2 ] && [ "$n" -ne 255 ]; then eval "exec $n>&-" 2>/dev/null || true; fi; done
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 bwrap \
  --unshare-all --unshare-user --disable-userns --die-with-parent --new-session \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --ro-bind /etc/ld.so.cache /etc/ld.so.cache --proc /proc --dev /dev --tmpfs /tmp \
  --ro-bind "$ARCHIVE" /in.7z --bind "$OUT" /out --chdir /out \
  "$SEVENZ" x -y -o/out /in.7z -- "${@:4}" </dev/null >/dev/null
BAD=$(find "$OUT" ! -type f ! -type d -print -quit)
if [ -n "$BAD" ]; then echo "refusing: non-regular entry in the archive: $BAD" >&2; exit 1; fi
echo "extracted $(find "$OUT" -type f | wc -l) files; top level: $(ls "$OUT" | head -20 | tr '\n' ' ')"
