"""Import numbered images, preserving source identity and optional Galar labels."""

import csv
import hashlib
import io
import errno
import os
import sqlite3
import stat
import json
import random
import re
import shutil
import uuid
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError

from .store import Store

MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 24_000_000
MAX_NORMALIZED_IMAGE_BYTES = 96 * 1024 * 1024  # A 24-MP RGB PNG can exceed the source-file cap.
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
FRAME_RE = re.compile(r"^frame_(\d+)\.(?:png|jpe?g|webp)$", re.I)
PUBLISHED_IMAGE_RE = re.compile(r"^image-(\d+)\.(?:png|jpe?g|webp)$", re.I)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def natural_key(name: str):
    return tuple((0, int(p)) if p.isdigit() else (1, p.casefold())
                 for p in re.split(r"(\d+)", name))


def validate_filename(name: str) -> str:
    if not name or len(name) > 240 or any(ord(c) < 32 or c in '/\\' for c in name):
        raise ValueError("Use plain image filenames without directory paths.")
    if name.startswith(".") or Path(name).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported image: {name}")
    return name


def normalize_image(data: bytes) -> tuple[bytes, bytes, int, int]:
    if not data or len(data) > MAX_FILE_BYTES:
        raise ValueError("Each image must be nonempty and at most 32 MiB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in {"PNG", "JPEG", "WEBP"}:
                    raise ValueError("Only PNG, JPEG and WebP images are supported.")
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Animated images are not supported.")
                if image.width * image.height > MAX_PIXELS:
                    raise ValueError("Image exceeds the 24-megapixel limit.")
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.load()
                width, height = image.size
                display = io.BytesIO()
                # Lossless PNG retains decoded pixels; metadata is intentionally not copied.
                image.save(display, format="PNG")
                image.thumbnail((180, 180))
                thumb = io.BytesIO()
                image.save(thumb, format="JPEG", quality=85)
                return display.getvalue(), thumb.getvalue(), width, height
    except (UnidentifiedImageError, OSError, Image.DecompressionBombWarning,
            Image.DecompressionBombError) as exc:
        raise ValueError("Cannot decode image safely.") from exc


PORTABLE_JPEG_SUFFIX = ".source.jpg"
# APP14 (Adobe) carries the colour-transform flag, APP2 ICC_PROFILE chunks carry
# the colour profile (which the normalized PNG also embeds) and a JFIF APP0
# without a thumbnail carries only version and density. Every other APPn and COM
# segment can hold metadata (EXIF, XMP, comments, thumbnails) and is dropped.
_KEPT_APP_MARKERS = {0xEE}
_ICC_PREFIX = b"ICC_PROFILE\x00"
_STANDALONE_MARKERS = {0x01, *range(0xD0, 0xD8)}


def _strip_jpeg_metadata(data: bytes) -> bytes | None:
    """Return the JPEG without APPn (except Adobe) and COM segments, or None.

    Entropy-coded data and every coding table are copied verbatim, so the
    result decodes to the same pixels when the dropped segments did not affect
    decoding. Callers must still check that by decoding the result.
    """
    if data[:2] != b"\xff\xd8":
        return None
    out = bytearray(b"\xff\xd8")
    i, n = 2, len(data)
    while i < n:
        if data[i] != 0xFF:
            return None
        while i < n and data[i] == 0xFF:
            i += 1  # Fill bytes before a marker.
        if i >= n:
            return None
        marker = data[i]
        i += 1
        if marker == 0xD9:
            out += b"\xff\xd9"
            return bytes(out)  # Anything after EOI is dropped.
        if marker in _STANDALONE_MARKERS:
            out += bytes((0xFF, marker))
            continue
        if i + 2 > n:
            return None
        length = int.from_bytes(data[i:i + 2], "big")
        if length < 2 or i + length > n:
            return None
        segment = data[i - 2:i + length]
        i += length
        kept_icc = marker == 0xE2 and segment[4:4 + len(_ICC_PREFIX)] == _ICC_PREFIX
        # A JFIF header holds only version and pixel density, unless it embeds a thumbnail.
        kept_jfif = marker == 0xE0 and segment[4:9] == b"JFIF\x00" and len(segment) >= 18 and segment[16:18] == b"\x00\x00"
        if (0xE0 <= marker <= 0xEF and marker not in _KEPT_APP_MARKERS and not kept_icc and not kept_jfif) or marker == 0xFE:
            continue
        out += segment
        if marker == 0xDA:
            # Copy entropy-coded data up to the next real marker. 0xFF00 is a
            # stuffed byte and 0xFFD0-0xFFD7 are restart markers inside the scan.
            start = i
            while i + 1 < n and not (data[i] == 0xFF and data[i + 1] not in (0x00, *range(0xD0, 0xD8), 0xFF)):
                i += 1
            if i + 1 >= n:
                return None
            out += data[start:i]
    return None


def portable_jpeg(data: bytes, display: bytes) -> bytes | None:
    """A metadata-free copy of a JPEG source whose normalization is exactly ``display``.

    Format-v3 projects carry this smaller file instead of the normalized PNG and
    rebuild the PNG when reopened. It is retained only when normalizing the
    stripped bytes reproduces the same PNG bytes, so EXIF-rotated, CMYK or
    otherwise transformed sources keep the PNG path.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "JPEG" or image.mode != "RGB":
                return None
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None
    stripped = _strip_jpeg_metadata(data)
    if stripped is None or len(stripped) > MAX_FILE_BYTES:
        return None
    if stripped == data:
        return stripped  # Nothing removed: normalization of identical bytes already gave ``display``.
    try:
        if normalize_image(stripped)[0] != display:
            return None
    except ValueError:
        return None
    return stripped


def read_galar_labels(path: Path) -> dict[int, dict[str, str | None]]:
    """Read official per-examination frame CSVs without inventing absent negatives.

    Schema is based on the authors' generate_folds.py: a `frame` integer column
    and named annotation columns. Unknown/blank values remain explicit.
    """
    rows = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "frame" not in reader.fieldnames:
            raise ValueError("Galar annotations need a 'frame' column.")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Duplicate annotation columns.")
        for line, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Malformed CSV row {line}.")
            try:
                index = int(row["frame"])
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid frame index on CSV row {line}.") from exc
            if index < 0 or index in rows:
                raise ValueError(f"Duplicate or negative frame index on row {line}.")
            rows[index] = {
                k: (v.strip() if v and v.strip() else None)
                for k, v in row.items() if k != "frame" and not k.startswith("Unnamed:")
            }
    return rows


class ImportCancelled(ValueError):
    """Import cancelled before the examination became visible."""


def _check_cancel(cancelled):
    if cancelled and cancelled():
        raise ImportCancelled('Import cancelled. No examination was added.')


def _remove_import_metadata(folder):
    for name in ('.import.sqlite3', '.import.sqlite3-journal', '.import-pending'):
        (folder / name).unlink(missing_ok=True)


def recover_interrupted_imports(store):
    """Desktop-lock owner only: clean marked imports; preserve committed studies.

    Never remove legacy/unmarked paths, links, source files or completed frames.
    """
    recovered = 0
    for parent, pattern in ((store.root, '.import-*'), (store.images, '*')):
        for folder in parent.glob(pattern):
            study_id = folder.name.removeprefix('.import-') if parent == store.root else folder.name
            if not re.fullmatch(r'[0-9a-f]{32}', study_id) or folder.is_symlink() or not folder.is_dir():
                continue
            marker = folder / '.import-pending'
            if marker.is_symlink() or not marker.is_file() or marker.stat().st_size != 32:
                continue
            if marker.read_text() != study_id:
                continue
            if parent == store.images and store.study(study_id):
                _remove_import_metadata(folder)
            else:
                shutil.rmtree(folder)
                recovered += 1
    return recovered


def import_sources(store: Store, sources: Iterable[tuple[str, bytes]], *, title: str,
                   source: str = "Local research images", synthetic: bool = False,
                   reference: dict | None = None, progress=None, cancelled=None,
                   total: int | None = None) -> dict:
    title, source = title.strip(), source.strip()
    if not title or len(title) > 120 or len(source) > 300:
        raise ValueError("A title of 1–120 characters and source up to 300 characters are required.")
    _check_cancel(cancelled)
    study_id = uuid.uuid4().hex
    temporary = store.root / ('.import-' + study_id)
    destination = store.images / study_id
    temporary.mkdir(mode=0o700)
    metadata = None
    published = False
    count = source_bytes = output_bytes = 0
    identity = hashlib.sha256(b'[')
    try:
        (temporary / '.import-pending').write_text(study_id)
        metadata = sqlite3.connect(temporary / '.import.sqlite3')
        metadata.execute('CREATE TABLE frames (study_id TEXT, position INTEGER PRIMARY KEY, '
                         'source_index INTEGER UNIQUE, filename TEXT, source_sha256 TEXT, '
                         'display_sha256 TEXT, width INTEGER, height INTEGER, reference_labels TEXT, '
                         'folded_name TEXT UNIQUE)')
        if progress:
            progress({'phase': 'importing', 'completed': 0, 'total': total})
        for position, (filename, data) in enumerate(sources):
            _check_cancel(cancelled)
            filename = validate_filename(filename)
            if metadata.execute('SELECT 1 FROM frames WHERE folded_name=?', (filename.casefold(),)).fetchone():
                raise ValueError(f"Duplicate image filename: {filename}")
            galar_match = FRAME_RE.match(filename)
            if reference is not None and not galar_match:
                raise ValueError('Galar reference annotations require frame_<index> filenames.')
            match = galar_match or PUBLISHED_IMAGE_RE.match(filename)
            source_index = int(match.group(1)) if match else None
            if source_index is not None and metadata.execute(
                    'SELECT 1 FROM frames WHERE source_index=?', (source_index,)).fetchone():
                raise ValueError("Duplicate numbered source frame.")
            try:
                display, thumb, width, height = normalize_image(data)
            except ValueError as exc:
                raise ValueError(f'{filename}: {exc}') from exc
            portable = portable_jpeg(data, display)
            _check_cancel(cancelled)
            needed = len(display) + len(thumb) + len(portable or b'') + 16 * 1024**2
            if shutil.disk_usage(store.root).free < needed:
                raise OSError(errno.ENOSPC, 'Not enough free workspace space to import the next frame safely.')
            (temporary / f"{position}.png").write_bytes(display)
            (temporary / f"{position}.jpg").write_bytes(thumb)
            if portable is not None:
                (temporary / f"{position}{PORTABLE_JPEG_SUFFIX}").write_bytes(portable)
            labels = reference.get(source_index, {}) if reference else {}
            source_hash = sha256(data)
            metadata.execute('INSERT INTO frames VALUES(?,?,?,?,?,?,?,?,?,?)',
                (study_id, position, source_index, filename, source_hash, sha256(display),
                 width, height, json.dumps(labels, ensure_ascii=False), filename.casefold()))
            # Byte-for-byte equivalent to the previous json.dumps(list, sort_keys=True),
            # without retaining rows or the manifest list in Python memory.
            if count:
                identity.update(b', ')
            identity.update(json.dumps({'position': position, 'source_index': source_index,
                                       'filename': filename, 'sha256': source_hash}, sort_keys=True).encode())
            count += 1
            source_bytes += len(data)
            output_bytes += len(display) + len(thumb) + len(portable or b'')
            if progress:
                progress({'phase': 'importing', 'completed': count, 'total': total,
                          'source_bytes': source_bytes, 'output_bytes': output_bytes, 'filename': filename})
        _check_cancel(cancelled)
        if not count:
            raise ValueError("No supported image files were supplied.")
        identity.update(b']')
        metadata.commit()
        # The progress consumer can atomically reject cancellation or enter the
        # short, uncancellable publication transaction. Nothing is visible yet.
        if progress:
            progress({'phase': 'committing', 'completed': count, 'total': count})
        metadata.close()
        metadata = None
        temporary.rename(destination)
        metadata = sqlite3.connect(destination / '.import.sqlite3')
        created_at = now()
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("INSERT INTO studies VALUES(?,?,?,?,?,?,?,?)",
                       (study_id, title, source, int(synthetic), count, identity.hexdigest(), created_at, 0))
            rows = metadata.execute('SELECT study_id,position,source_index,filename,source_sha256,'
                                    'display_sha256,width,height,reference_labels FROM frames ORDER BY position')
            db.executemany("INSERT INTO frames VALUES(?,?,?,?,?,?,?,?,?)", rows)
        published = True
        metadata.close()
        metadata = None
        try:
            _remove_import_metadata(destination)
        except OSError:
            pass  # Recovery removes only these marked metadata files on reopen.
        return {'id': study_id, 'title': title, 'source': source, 'synthetic': bool(synthetic),
                'frame_count': count, 'manifest_sha256': identity.hexdigest(), 'created_at': created_at,
                'last_position': 0, 'bookmark_count': 0, 'runs': []}
    finally:
        if metadata:
            metadata.close()
        if not published:
            shutil.rmtree(temporary, ignore_errors=True)
            shutil.rmtree(destination, ignore_errors=True)


def _file_identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _read_folder_image(path, expected):
    """Bound the read and reject replaced files/links, including scan/open races."""
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or _file_identity(before) != expected or path.is_symlink():
            raise ValueError(f'Source file changed since folder scan: {path.name}')
        data = handle.read(MAX_FILE_BYTES + 1)
        if (_file_identity(os.fstat(handle.fileno())) != expected or
                _file_identity(path.lstat()) != expected or path.is_symlink()):
            raise ValueError(f'Source file changed during import: {path.name}')
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f'Image too large: {path.name}')
    return data


def import_folder(store: Store, path: Path, *, title: str, source: str,
                  labels: Path | None = None, progress=None, cancelled=None,
                  max_files: int | None = None) -> dict:
    path = path.expanduser().resolve(strict=True)
    if not path.is_dir():
        raise ValueError("The image path must be a folder.")
    paths, ignored, scanned = [], 0, 0
    if progress:
        progress({'phase': 'scanning', 'completed': 0, 'total': None, 'ignored_files': 0})
    with os.scandir(path) as entries:
        for item in entries:
            entry = Path(item.path)
            _check_cancel(cancelled)
            scanned += 1
            if entry.suffix.lower() not in ALLOWED_EXTENSIONS:
                ignored += 1
            else:
                info = entry.lstat()
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("Image files must be regular files, not symlinks or folders.")
                validate_filename(entry.name)
                if info.st_size > MAX_FILE_BYTES:
                    raise ValueError(f'Image too large: {entry.name}')
                paths.append((entry, _file_identity(info)))
                if max_files is not None and len(paths) > max_files:
                    raise ValueError(f'Desktop folder import supports at most {max_files:,} images per examination.')
            if progress and scanned % 128 == 0:
                progress({'phase': 'scanning', 'scanned_entries': scanned, 'ignored_files': ignored})
    paths.sort(key=lambda item: (natural_key(item[0].name), item[0].name))
    annotations = read_galar_labels(labels) if labels else None
    if annotations and any(not FRAME_RE.match(p.name) for p, _ in paths):
        raise ValueError('Galar reference labels require frame_000001-style filenames.')
    if progress:
        progress({'phase': 'scanning', 'scanned_entries': scanned, 'ignored_files': ignored})
    def sources():
        for p, expected in paths:
            _check_cancel(cancelled)
            yield p.name, _read_folder_image(p, expected)
    return import_sources(store, sources(), title=title, source=source, reference=annotations,
                          progress=progress, cancelled=cancelled, total=len(paths))


_DEMO_W, _DEMO_H = 640, 480


def _demo_noise(rnd: random.Random, w: int, h: int) -> Image.Image:
    return Image.frombytes("L", (w, h), bytes(rnd.randrange(256) for _ in range(w * h)))


def _demo_frame(n: int) -> Image.Image:
    """One procedurally generated frame: a soft mucosa-like texture with no
    lesions, blood or other findings, tagged as generated in the corner."""
    W, H = _DEMO_W, _DEMO_H
    scene, step = divmod(n, 6)
    rnd = random.Random(7919 * (scene + 1))
    layers = []
    for cell, blur, weight in ((48, 22, 0.6), (16, 6, 0.3), (6, 2, 0.1)):
        small = _demo_noise(rnd, W // cell + 6, H // cell + 6)
        big = small.resize(((W // cell + 6) * cell, (H // cell + 6) * cell), Image.BICUBIC)
        dx, dy = step * cell // 2, step * cell // 3
        layers.append((big.crop((dx, dy, dx + W, dy + H)).filter(ImageFilter.GaussianBlur(blur)), weight))
    tex = layers[0][0]
    tex = Image.blend(tex, layers[1][0], 0.33)
    tex = Image.blend(tex, layers[2][0], 0.1)
    tex = ImageOps.autocontrast(tex, cutoff=2).point(lambda v: 70 + v * 120 // 255)
    img = ImageOps.colorize(tex, black="#b35a4c", mid="#d98a76", white="#f3c3ad")
    # mucosal folds: soft darker arcs
    folds = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(folds)
    for _ in range(4):
        x0, y0 = rnd.randint(-200, 300), rnd.randint(-100, 300)
        w, h = rnd.randint(300, 600), rnd.randint(200, 420)
        s = rnd.randint(0, 360)
        d.arc((x0 - step * 6, y0, x0 + w - step * 6, y0 + h), s, s + rnd.randint(70, 140), fill=255, width=rnd.randint(6, 12))
    folds = folds.filter(ImageFilter.GaussianBlur(7))
    img = Image.composite(Image.new("RGB", (W, H), "#9c4a3e"), img, folds.point(lambda v: v * 6 // 10))
    # lumen: dark, soft, off-centre
    lum = Image.new("L", (W, H), 0)
    cx, cy = 320 + rnd.randint(-80, 80) - step * 4, 240 + rnd.randint(-50, 50)
    r = rnd.randint(50, 75)
    ImageDraw.Draw(lum).ellipse((cx - r, cy - r * 0.75, cx + r, cy + r * 0.75), fill=255)
    lum = lum.filter(ImageFilter.GaussianBlur(40))
    img = Image.composite(Image.new("RGB", (W, H), "#3b1a14"), img, lum.point(lambda v: v * 8 // 10))
    # wet specular highlights
    spec = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(spec)
    for _ in range(10):
        x, y = rnd.randint(80, 560), rnd.randint(60, 420)
        a, b = rnd.randint(3, 10), rnd.randint(1, 3)
        d.ellipse((x - a, y - b, x + a, y + b), fill=rnd.randint(170, 240))
    img = Image.composite(Image.new("RGB", (W, H), "#fff6f0"), img, spec.filter(ImageFilter.GaussianBlur(1.4)))
    # circular field of view with vignette
    vig = Image.radial_gradient("L").resize((W, H)).point(lambda v: 255 - v * 7 // 10)
    img = ImageChops.multiply(img, Image.merge("RGB", [vig] * 3))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((W // 2 - 234, H // 2 - 234, W // 2 + 234, H // 2 + 234), fill=255)
    img = Image.composite(img, Image.new("RGB", (W, H), "black"), mask.filter(ImageFilter.GaussianBlur(3)))
    d = ImageDraw.Draw(img)
    d.text((14, 12), "Generated demo frame", fill="#cfcfcf", font_size=15)
    d.text((14, 452), f"{n + 1:02d} / 24", fill="#cfcfcf", font_size=15)
    return img


def create_demo(store: Store) -> dict:
    """Procedurally generated texture frames: never simulated medical evidence.

    The frames look like a capsule camera view (soft texture, folds, a dark
    lumen, glare) so the viewer can be tried on something realistic, but they
    contain no lesions, blood or other findings and are tagged as generated.
    """
    def frames():
        for n in range(24):
            buf = io.BytesIO()
            # Fast, lossless encoding for generated frames only. Imported
            # images keep the default PNG settings in normalize_image.
            _demo_frame(n).save(buf, format="PNG", compress_level=1)
            yield f"frame_{n:06d}.PNG", buf.getvalue()
    return import_sources(store, frames(), title="Test sequence", source="Generated software-test images",
                          synthetic=True)
