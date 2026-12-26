"""Check Git-tracked public source for prohibited private research file formats.

This is a conservative accidental-disclosure guard, not a substitute for
reviewing file contents, Git history, external Actions artifacts or logs.
It never reads medical input directories or downloads research material.
"""
from __future__ import annotations

import os
import hashlib
from pathlib import Path, PurePosixPath
import subprocess

MAX_TRACKED_FILE_BYTES = 2 * 1024 * 1024

# Manually inspected captures of the generated 24-frame browser-smoke fixture.
# Desktop: native 1440x1180 crop of the CI browser smoke (grey numbered test frames); comparison: the six-method table.
# Results overview: a chart drawn from aggregate.json percentages only (no images).
# README picture: one square per held-out exam, drawn from gut-position-warning-2
# result.json outcomes only (no exam images); rendered by kushrishi.com /kit.
# A path alone never permits a replacement image: exact bytes must match.
REVIEWED_SYNTHETIC_SCREENSHOTS = {
    "docs/images/viewer-desktop.png": "0f202740bc1abb66a495e8e773d30119228ce9479f19d31806539d2696d4c72e",
    "docs/images/synthetic-policy-comparison.png": "933c0f0cc7b0594cb604e6adaa1db260f200365359ff9e5f2d9f4101c8c19c34",
    "docs/images/results-overview.png": "047d1a428f7690a83493ecddedc8dc89174d26c0091914d71a8cd410cf34f528",
    "docs/assets/overview.png": "9c8201ad0f1d78a2b57f35d54b99280d63f3f5c012daf85ff3ff099dca6e9f21",
}

PRIVATE_SUFFIXES = frozenset({
    ".7z", ".bmp", ".bz2", ".ckpt", ".csv", ".db", ".dcm", ".dicom",
    ".feather", ".gif", ".gz", ".h5", ".hdf5", ".jpeg", ".jpg",
    ".key", ".npy", ".npz", ".onnx", ".p12", ".parquet", ".pem",
    ".pfx", ".pickle", ".pkl", ".png", ".pt", ".pth", ".safetensors",
    ".sqlite", ".sqlite3", ".tar", ".tgz", ".tif", ".tiff", ".tsv",
    ".webp", ".xz", ".zip", ".zst",
})

PRIVATE_DIRECTORY_SEGMENTS = frozenset({
    "checkpoints", "credentials", "datasets", "downloads", "exports",
    "images", "labels", "model_outputs", "patient_data", "predictions",
    "private", "private_outputs", "raw_data", "runs", "secrets",
    "uploads", "weights", "workspace",
})

BINARY_PREFIXES = (
    b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"PK\x03\x04",
    b"7z\xbc\xaf\x27\x1c", b"SQLite format 3\x00",
)


class PublicSourceBoundaryError(RuntimeError):
    """The public Git checkout cannot be certified by this conservative gate."""


def check_tracked_file(root: Path, relative_path: str) -> list[str]:
    """Return generic reasons; never echo potentially sensitive filenames."""
    relative = PurePosixPath(relative_path)
    reasons: list[str] = []
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        return ["invalid repository-relative path"]
    segments = [part.casefold() for part in relative.parts]
    name = segments[-1]
    if set(segments[:-1]) & PRIVATE_DIRECTORY_SEGMENTS:
        reasons.append("private research directory")
    if name == ".env" or name.startswith(".env."):
        reasons.append("environment credential filename")
    if PurePosixPath(name).suffix in PRIVATE_SUFFIXES:
        reasons.append("blocked research, archive, model, credential or binary suffix")

    path = root.joinpath(*relative.parts)
    if path.is_symlink():
        reasons.append("tracked symlink")
        return reasons
    if not path.is_file():
        reasons.append("tracked file absent or not a regular file")
        return reasons
    if path.stat().st_size > MAX_TRACKED_FILE_BYTES:
        reasons.append("oversized tracked file requires separate privacy review")
        return reasons

    if relative_path in REVIEWED_SYNTHETIC_SCREENSHOTS:
        if hashlib.sha256(path.read_bytes()).hexdigest() == REVIEWED_SYNTHETIC_SCREENSHOTS[relative_path]:
            return []
        return ["reviewed synthetic screenshot hash mismatch"]

    with path.open("rb") as source:
        first_bytes = source.read(4096)
    if any(first_bytes.startswith(prefix) for prefix in BINARY_PREFIXES):
        reasons.append("binary medical image, archive, or database signature")
    if b"\x00" in first_bytes:
        reasons.append("embedded NUL in nominal public source")
    return reasons


def git_tracked_paths(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--cached", "--full-name"],
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise PublicSourceBoundaryError("Cannot enumerate Git-tracked files; fail closed.")
    paths = [os.fsdecode(p) for p in result.stdout.split(b"\x00") if p]
    if not paths:
        raise PublicSourceBoundaryError("Empty tracked-file manifest; fail closed.")
    return paths


def check_repository(root: Path) -> tuple[int, list[str]]:
    paths = git_tracked_paths(root)
    failures: list[str] = []
    for relative in paths:
        failures.extend(check_tracked_file(root, relative))
    return len(paths), failures


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    try:
        checked, failures = check_repository(root)
    except PublicSourceBoundaryError as exc:
        print(f"PUBLIC SOURCE PRIVACY GATE FAILED: {exc}")
        return 1
    if failures:
        print(f"PUBLIC SOURCE PRIVACY GATE FAILED: {len(failures)} violations in {checked} tracked files.")
        for reason in sorted(set(failures)):
            print(f"- {reason}")
        print("No source paths or file contents printed; review locally before publication.")
        return 1
    print(f"Public source boundary: {checked} tracked paths passed format/path checks.")
    print("This does not validate content, history, CI artifacts, or medical efficacy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
