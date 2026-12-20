"""Build the anonymised code bundle for double-blind review.

Usage::

    python scripts/make_review_bundle.py --ref HEAD --out capsule_review.zip

The bundle is the tracked files at ``--ref`` (no git history, no data), with
the issue-template folder, CITATION.cff, SECURITY.md and this script with its
test left out, and author names and links in text files replaced. The project name is
kept by default: renaming it changes hash-pinned files (``--rename``). Every
file in the finished zip, text or binary, is then scanned for the identifying
patterns, and the script fails if any remain, so a bundle that is written is
one that passed the check.

The commit hash is not written into the bundle, because it can be searched on
GitHub. ``REVIEW_BUNDLE.md`` lists each protocol with the SHA-256 of its
committed bytes and the files changed by anonymisation; the commits that froze
the protocols are linked in the final version of the paper.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

PATTERNS = [
    r"kush\s*rishi",
    r"kushrishi",
    r"\bkush\b",
    r"\brishi\b",
    r"91156440",
]

DROP_PREFIXES = (".github/ISSUE_TEMPLATE/",)
DROP_FILES = {
    "CITATION.cff",
    "SECURITY.md",
    # both list the identifiers, so they would fail the scan once anonymised
    "scripts/make_review_bundle.py",
    "tests/research/test_review_bundle.py",
}

REPLACEMENT = "Anonymous"
LINK_PATTERN = (
    rb"https?://(?:www\.)?(?:github\.com/kushrishi|kushrishi\.com)"
    rb"(?:[^\s)\"'>\]]*[^\s)\"'>\].,;:])?"
)
LINK_REPLACEMENT = b"https://anonymised.link"


def _identifier(extra: list[str] | None = None) -> re.Pattern[bytes]:
    parts = PATTERNS + [re.escape(e) for e in extra or []]
    return re.compile("|".join(parts).encode(), re.IGNORECASE)


def dropped(path: str) -> bool:
    return path in DROP_FILES or path.startswith(DROP_PREFIXES)


def _renamer(rename: tuple[str, str] | None):
    """Case-preserving replacement of the project name: lower, UPPER or Capitalised."""
    if not rename:
        return None
    old, new = rename

    def pick(found: str) -> str:
        if found.islower():
            return new.lower()
        if found.isupper():
            return new.upper()
        return new[:1].upper() + new[1:].lower()

    return re.compile(re.escape(old), re.IGNORECASE), pick


def rename_path(path: str, rename: tuple[str, str] | None) -> str:
    renamer = _renamer(rename)
    if renamer is None:
        return path
    regex, pick = renamer
    return regex.sub(lambda m: pick(m.group()), path)


def redact(data: bytes, pattern: re.Pattern[bytes], rename: tuple[str, str] | None = None) -> bytes:
    """Replace links, names and the package name in a UTF-8 text file.

    Files that are not UTF-8 text are returned unchanged; the leak scan then
    catches any identifier left inside them.
    """
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    data = re.sub(LINK_PATTERN, LINK_REPLACEMENT, data, flags=re.IGNORECASE)
    data = pattern.sub(REPLACEMENT.encode(), data)
    return rename_path(data.decode("utf-8"), rename).encode("utf-8")


def leaks(files: dict[str, bytes], pattern: re.Pattern[bytes]) -> list[str]:
    """Paths whose name or bytes still match an identifier."""
    return sorted(p for p, d in files.items() if pattern.search(p.encode()) or pattern.search(d))


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def tracked_files(ref: str) -> dict[str, bytes]:
    archive = _git("archive", "--format=tar", ref)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            if member.isfile():
                files[member.name] = tar.extractfile(member).read()
    return files


def protocol_lines(files: dict[str, bytes]) -> list[str]:
    """One table row per protocol: path and SHA-256 of the committed bytes.

    No dates: several protocols were frozen on a branch and reached main in a
    later squash merge, so the main-branch date can postdate the test. The
    server push times of the freezing commits are linked in the final version.
    """
    lines = []
    for path in sorted(p for p in files if p.startswith("research/docs/") and "_LOCK" in p):
        lines.append(f"| `{path}` | `{hashlib.sha256(files[path]).hexdigest()}` |")
    return lines


def build(
    ref: str, extra: list[str] | None = None, rename: tuple[str, str] | None = None
) -> dict[str, bytes]:
    pattern = _identifier(extra)
    source = tracked_files(ref)
    files = {
        rename_path(p, rename): redact(d, pattern, rename)
        for p, d in source.items()
        if not dropped(p)
    }
    changed = [
        p for p, d in source.items() if not dropped(p) and files[rename_path(p, rename)] != d
    ]
    readme = [
        "# Review bundle",
        "",
        "Code, per-examination result records and dated plans, anonymised for review.",
        "No image, label file or checkpoint is included; every dataset used is open.",
        "The commits that froze each protocol, with their server-recorded push times,",
        "will be linked in the final version.",
        "",
        "| Protocol | SHA-256 as committed |",
        "| --- | --- |",
        *protocol_lines(source),
        "",
        "Files below were changed in this copy only to remove names and links; every",
        "other file is byte-identical to the commit. Hashes above are of the committed files.",
        "",
        *[f"- `{p}`" for p in sorted(changed)],
        "",
        "Tests: `pip install -e .` then `git init && git add -A && git commit -m review`",
        "(some provenance checks read the commit), then `pytest`.",
        "",
    ]
    files["REVIEW_BUNDLE.md"] = "\n".join(readme).encode()
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--forbid", action="append", default=[], help="extra literal string to treat as identifying"
    )
    parser.add_argument(
        "--rename",
        default="",
        help=(
            "OLD=NEW: also replace the project name in paths and text; this changes "
            "hash-pinned files, so some tests then fail (off by default)"
        ),
    )
    args = parser.parse_args(argv)
    rename = tuple(args.rename.split("=", 1)) if args.rename else None
    forbid = args.forbid + ([rename[0]] if rename else [])
    files = build(args.ref, args.forbid, rename)
    bad = leaks(files, _identifier(forbid))
    if bad:
        print("REVIEW_BUNDLE FAIL: identifiers remain in", *bad, sep="\n  ")
        return 1
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(files):
            zf.writestr(f"code/{path}", files[path])
    size = args.out.stat().st_size / 1e6
    print(f"REVIEW_BUNDLE OK files={len(files)} size_mb={size:.1f} out={args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
