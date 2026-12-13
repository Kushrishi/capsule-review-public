"""Save and reopen one complete, verified research examination.

The package contains typed JSON and owned display images, never a database or
model weights. Format 3 may carry a metadata-stripped copy of a JPEG source in
place of its normalized PNG, only when normalizing that copy reproduces the
PNG byte for byte; the PNG is rebuilt and checked when the project is reopened. Restoration creates a new
study and remaps database IDs while retaining imported provenance and history.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import tempfile
from typing import Annotated, Literal
import uuid
import warnings
import zipfile
import zlib

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import __version__
from .detections import DetectionImport, Frame as DetectionFrame, Provenance
from .importer import (MAX_FILE_BYTES, MAX_NORMALIZED_IMAGE_BYTES, MAX_PIXELS, PORTABLE_JPEG_SUFFIX,
                       normalize_image, now, validate_filename, _remove_import_metadata)
from .models import ModelInfo
from .priority import METHODS, select_positions
from .store import Store

MAX_UPLOAD_BYTES = 512 * 1024**2
MAX_V2_BYTES = 768 * 1024**2
MAX_EXPANDED_BYTES = 2 * 1024**3
MAX_JSON_BYTES = 32 * 1024**2
MAX_IMAGE_BYTES = MAX_NORMALIZED_IMAGE_BYTES
MAX_THUMB_BYTES = 1024**2
MAX_FRAMES = 25_000
MAX_EVENTS = 100_000
SPACE_RESERVE_BYTES = 16 * 1024**2
RECEIPT_NAME = "project-receipt.json"
MANIFESTS = {1: "project.json", 2: "project-v2.json", 3: "project-v3.json"}
LONGEST_MEMBER = len(f"images/{MAX_FRAMES - 1}{PORTABLE_JPEG_SUFFIX}")
# Rebuilding a PNG from a portable JPEG is CPU-bound; Pillow releases the GIL
# while encoding, so a few threads keep format 3 save and open times practical.
REBUILD_WORKERS = max(1, min(4, os.cpu_count() or 1))


class _Lookahead:
    """Call start(key) for a bounded number of upcoming keys; take() returns its result.

    start() runs on the caller's thread and normally submits work to a pool, so
    only a few frames are held in memory while later ones are being rebuilt.
    """

    def __init__(self, keys, start):
        self.keys, self.start, self.pending = iter(keys), start, {}

    def take(self, key):
        while len(self.pending) < 2 * REBUILD_WORKERS:
            upcoming = next(self.keys, None)
            if upcoming is None:
                break
            self.pending[upcoming] = self.start(upcoming)
        return self.pending.pop(key)
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Id = Annotated[int, Field(gt=0, le=2**63 - 1)]
Position = Annotated[int, Field(ge=0, lt=MAX_FRAMES)]
Timestamp = Annotated[str, Field(min_length=1, max_length=80)]


class ProjectCancelled(Exception):
    """Preparation stopped before an export was published."""


def _checkpoint(progress, cancelled, phase, completed=0, total=None, unit=None):
    if cancelled and cancelled():
        raise ProjectCancelled("Project preparation cancelled. The examination is unchanged.")
    if progress:
        progress({"phase": phase, "completed": completed, "total": total, "unit": unit})
    if cancelled and cancelled():
        raise ProjectCancelled("Project preparation cancelled. The examination is unchanged.")


class Record(BaseModel):
    # Do not strip or otherwise rewrite saved notes and provenance.
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Study(Record):
    id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    title: str = Field(min_length=1, max_length=120)
    source: str = Field(max_length=300)
    synthetic: bool
    frame_count: int = Field(gt=0, le=MAX_FRAMES)
    manifest_sha256: Digest
    created_at: Timestamp
    last_position: Position


class Frame(Record):
    position: Position
    source_index: Annotated[int, Field(ge=0, le=2**63 - 1)] | None
    filename: str = Field(min_length=1, max_length=240)
    source_sha256: Digest
    display_sha256: Digest
    width: int = Field(gt=0, le=MAX_PIXELS)
    height: int = Field(gt=0, le=MAX_PIXELS)
    reference_labels: dict[str, str | None]
    thumbnail_sha256: Digest
    image_bytes: int = Field(gt=0, le=MAX_IMAGE_BYTES)
    thumbnail_bytes: int = Field(gt=0, le=MAX_THUMB_BYTES)


class ReviewContent(Record):
    revision: int = Field(ge=1, le=MAX_EVENTS)
    bookmarked: bool
    note: str = Field(max_length=8000)
    label: str = Field(max_length=120)


class Review(ReviewContent):
    position: Position
    updated_at: Timestamp


class ReviewEvent(Record):
    id: Id
    position: Position
    revision: int = Field(ge=1, le=MAX_EVENTS)
    content: ReviewContent
    created_at: Timestamp


class Interval(Record):
    id: Id
    start_position: Position
    end_position: Position
    note: str = Field(max_length=2000)
    created_at: Timestamp


class IntervalEvent(Record):
    id: Id
    interval_id: Id
    action: Literal["created", "deleted"]
    start_position: Position
    end_position: Position
    note: str = Field(max_length=2000)
    created_at: Timestamp


class Prediction(Record):
    position: Position
    label: str = Field(min_length=1, max_length=120)
    score: float = Field(ge=0, le=1)


class ModelMetadata(ModelInfo):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False,
                              str_strip_whitespace=False)


class PredictionRun(Record):
    id: Id
    run_id: str = Field(min_length=1, max_length=120)
    model: ModelMetadata
    created_at: Timestamp
    predictions: list[Prediction] = Field(min_length=1, max_length=1_000_000)


class DetectionRun(Record):
    id: Id
    run_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
    provenance: Provenance
    created_at: Timestamp
    payload_sha256: Digest
    frames: list[DetectionFrame] = Field(min_length=1, max_length=MAX_FRAMES)


class Queue(Record):
    run: Id
    label: str = Field(min_length=1, max_length=120)
    selected_count: int = Field(ge=1, le=MAX_FRAMES)
    method: str
    ordered_positions: list[Position] = Field(min_length=1, max_length=MAX_FRAMES)


class PortableImage(Record):
    """A format-3 frame stored as its metadata-stripped source JPEG."""
    position: Position
    sha256: Digest
    bytes: int = Field(gt=0, le=MAX_FILE_BYTES)


class Project(Record):
    format: Literal["capsule-review-project"]
    format_version: Literal[1, 2, 3]
    application_version: str = Field(min_length=1, max_length=40)
    exported_at: Timestamp
    source_project_sha256: Digest | None = None
    study: Study
    frames: list[Frame] = Field(min_length=1, max_length=MAX_FRAMES)
    reviews: list[Review] = Field(max_length=MAX_FRAMES)
    review_events: list[ReviewEvent] = Field(max_length=MAX_EVENTS)
    intervals: list[Interval] = Field(max_length=100)
    interval_events: list[IntervalEvent] = Field(max_length=MAX_EVENTS)
    prediction_runs: list[PredictionRun] = Field(max_length=100)
    detection_runs: list[DetectionRun] = Field(max_length=100)
    queue: Queue | None
    # Format 3 only; absent from version 1 and 2 metadata.
    portable_images: list[PortableImage] | None = Field(default=None, max_length=MAX_FRAMES)


def _dump(project):
    exclude = None if project.format_version == 3 else {"portable_images"}
    return project.model_dump_json(exclude=exclude).encode()


def _json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key in project.")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Nonfinite project value.")))


def _unique(rows, key):
    result = {key(row): row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate project record identity.")
    return result


def _queue_positions(project, recipe):
    if set(recipe) != {"run", "label", "selected_count", "method"}:
        raise ValueError("Invalid saved queue fields.")
    # The typed snapshot validates types without coercing a boolean run/count.
    checked = Queue.model_validate({**recipe, "ordered_positions": [0]})
    if checked.method not in METHODS:
        raise ValueError("Unsupported saved queue method.")
    run = next((r for r in project.prediction_runs if r.id == checked.run), None)
    values = sorted((p for p in run.predictions if p.label == checked.label),
                    key=lambda p: p.position) if run else []
    if [p.position for p in values] != list(range(project.study.frame_count)):
        raise ValueError("Saved queue requires a complete prediction stream.")
    return select_positions([p.score for p in values], checked.selected_count, checked.method)


def _validate_records(project):
    n = project.study.frame_count
    if (project.portable_images is None) != (project.format_version != 3):
        raise ValueError("Portable source images belong only to format 3 projects.")
    if project.portable_images is not None:
        positions = [image.position for image in project.portable_images]
        if positions != sorted(set(positions)) or (positions and positions[-1] >= n):
            raise ValueError("Portable source images must reference distinct frames in order.")
    if [f.position for f in project.frames] != list(range(n)) or project.study.last_position >= n:
        raise ValueError("Project frame order, count or saved position differs.")
    _unique(project.frames, lambda f: f.filename.casefold())
    _unique([f for f in project.frames if f.source_index is not None], lambda f: f.source_index)
    for frame in project.frames:
        validate_filename(frame.filename)
        if frame.width * frame.height > MAX_PIXELS:
            raise ValueError("Project image exceeds the pixel limit.")
    identity = [{"position": f.position, "source_index": f.source_index,
                 "filename": f.filename, "sha256": f.source_sha256} for f in project.frames]
    if hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest() != project.study.manifest_sha256:
        raise ValueError("Project source manifest identity differs.")
    reviews = _unique(project.reviews, lambda r: r.position)
    _unique(project.review_events, lambda r: r.id)
    histories = {}
    for event in project.review_events:
        if event.position >= n or event.revision != event.content.revision:
            raise ValueError("Invalid review history reference.")
        histories.setdefault(event.position, []).append(event)
    if set(histories) != set(reviews):
        raise ValueError("Review history and saved entries differ.")
    for position, review in reviews.items():
        events = histories[position]
        if [e.revision for e in events] != list(range(1, review.revision + 1)):
            raise ValueError("Review history has a missing or repeated revision.")
        if events[-1].content.model_dump() != review.model_dump(exclude={"position", "updated_at"}) or events[-1].created_at != review.updated_at:
            raise ValueError("Saved review differs from its final event.")
    intervals = _unique(project.intervals, lambda r: r.id)
    _unique(project.intervals, lambda r: (r.start_position, r.end_position))
    _unique(project.interval_events, lambda r: r.id)
    active, origins = {}, {}
    for event in project.interval_events:
        if not 0 <= event.start_position < event.end_position < n:
            raise ValueError("Interval history references invalid frames.")
        content = (event.start_position, event.end_position, event.note)
        if event.action == "created":
            if event.interval_id in origins:
                raise ValueError("Repeated interval creation identity.")
            origins[event.interval_id] = event
            active[event.interval_id] = content
        elif active.pop(event.interval_id, None) != content:
            raise ValueError("Interval deletion has no matching creation.")
    if set(active) != set(intervals):
        raise ValueError("Active intervals differ from their history.")
    for key, interval in intervals.items():
        if active[key] != (interval.start_position, interval.end_position, interval.note) or origins[key].created_at != interval.created_at:
            raise ValueError("Active interval differs from its creation.")
    for runs in (project.prediction_runs, project.detection_runs):
        _unique(runs, lambda r: r.id)
        _unique(runs, lambda r: r.run_id)
    for run in project.prediction_runs:
        if run.run_id != run.model.run_id or any(p.position >= n for p in run.predictions):
            raise ValueError("Prediction identity differs from the study.")
        _unique(run.predictions, lambda p: (p.position, p.label))
    for run in project.detection_runs:
        if [f.position for f in run.frames] != list(range(n)):
            raise ValueError("Detection run is incomplete or reordered.")
        if run.provenance.profile == "synthetic-fixture-v1" and not project.study.synthetic:
            raise ValueError("Synthetic detection provenance requires a synthetic study.")
        for frame, source in zip(run.frames, project.frames):
            if any(getattr(frame, key) != getattr(source, key) for key in
                   ("source_sha256", "display_sha256", "width", "height")):
                raise ValueError("Detection frame identity differs.")
        payload = DetectionImport(schema_version="capsule-review-detections-v1", run_id=run.run_id,
                                  manifest_sha256=project.study.manifest_sha256,
                                  provenance=run.provenance, frames=run.frames)
        if hashlib.sha256(payload.model_dump_json().encode()).hexdigest() != run.payload_sha256:
            raise ValueError("Detection payload provenance digest differs.")
    if project.queue:
        recipe = project.queue.model_dump(exclude={"ordered_positions"})
        if _queue_positions(project, recipe) != project.queue.ordered_positions:
            raise ValueError("Saved queue selection cannot be reproduced.")


def _read_file(path, limit):
    if path.is_symlink():
        raise ValueError("Project source cannot be a symbolic link.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Project source exceeds its size limit or is not a file.")
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Project source exceeds its size limit.")
    return raw


def _require_space(path, required_bytes):
    # This is a best-effort preflight, not a reservation: another process can
    # consume space later. Existing failure cleanup must still remain in place.
    if shutil.disk_usage(path).free < required_bytes + SPACE_RESERVE_BYTES:
        raise OSError(errno.ENOSPC, "Not enough free space to transfer this project safely.")


def _image(raw, frame, thumbnail=False):
    digest = frame.thumbnail_sha256 if thumbnail else frame.display_sha256
    size = frame.thumbnail_bytes if thumbnail else frame.image_bytes
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Project image size or SHA-256 differs.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format != ("JPEG" if thumbnail else "PNG") or image.mode != "RGB" or getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Project image is not a normalized RGB image.")
                if thumbnail:
                    if not (0 < image.width <= 180 and 0 < image.height <= 180):
                        raise ValueError("Project thumbnail dimensions are invalid.")
                elif image.size != (frame.width, frame.height):
                    raise ValueError("Project decoded image dimensions differ.")
                image.load()
    except (OSError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise ValueError("Project image data could not be decoded safely.") from error


def _rebuild_display(raw):
    """Normalize a portable source exactly as import did; _image then checks the PNG identity."""
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format != "JPEG":
                raise ValueError("Portable source image is not a JPEG.")
        return normalize_image(raw)[0]
    except ValueError as error:
        raise ValueError("Portable source image could not be decoded safely.") from error


def _verify_members(archive, project, portable, staging, ahead, progress, cancelled):
    """Check every image member in frame order; stage them when opening."""
    for frame in project.frames:
        _checkpoint(progress, cancelled, "verifying", frame.position, len(project.frames), "images")
        if frame.position in portable:
            raw, rebuilding = ahead.take(frame.position)
            source = portable[frame.position]
            if len(raw) != source.bytes or hashlib.sha256(raw).hexdigest() != source.sha256:
                raise ValueError("Portable source image size or SHA-256 differs.")
            rebuilt = rebuilding.result()
            _image(rebuilt, frame)
            if staging is not None:
                _require_space(staging, len(raw) + len(rebuilt))
                with (staging / f"{frame.position}{PORTABLE_JPEG_SUFFIX}").open("xb") as output:
                    output.write(raw)
                with (staging / f"{frame.position}.png").open("xb") as output:
                    output.write(rebuilt)
            members = [("jpg", True, MAX_THUMB_BYTES)]
        else:
            members = [("png", False, MAX_IMAGE_BYTES), ("jpg", True, MAX_THUMB_BYTES)]
        for ext, thumb, limit in members:
            name = f"images/{frame.position}.{ext}"
            if archive.getinfo(name).file_size > limit:
                raise ValueError("Project image exceeds its size limit.")
            if staging is not None:
                _require_space(staging, archive.getinfo(name).file_size)
            raw = archive.read(name)
            _image(raw, frame, thumb)
            if staging is not None:
                with (staging / f"{frame.position}.{ext}").open("xb") as output:
                    output.write(raw)
        _checkpoint(progress, cancelled, "verifying", frame.position + 1, len(project.frames), "images")


def _summary(project, digest, size):
    return {"title": project.study.title, "source": project.study.source,
            "source_study_id": project.study.id, "frame_count": project.study.frame_count,
            "saved_reviews": len(project.reviews), "review_events": len(project.review_events),
            "intervals": len(project.intervals), "interval_events": len(project.interval_events),
            "prediction_runs": len(project.prediction_runs), "detection_runs": len(project.detection_runs),
            "format_version": project.format_version, "sha256": digest, "archive_bytes": size,
            "synthetic": project.study.synthetic, "queue_included": project.queue is not None,
            "last_position": project.study.last_position, "verified": True,
            "image_scope": ("All imported normalized display images; original source files are not included."
                            if project.format_version != 3 else
                            "All imported display images, as normalized PNGs or as metadata-stripped source "
                            "JPEGs that rebuild them exactly; unstripped original files are not included.")}


def _verified(path, staging=None, expected_sha256=None, *, progress=None, cancelled=None):
    """Verify one opened archive; optionally stage only validated image members."""
    try:
        if path.is_symlink():
            raise ValueError("Project archive cannot be a symbolic link.")
        with path.open("rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode) or not 22 <= before.st_size <= MAX_V2_BYTES:
                raise ValueError("Project archive must be at most 768 MiB.")
            if progress or cancelled:
                digest_state = hashlib.sha256()
                completed = 0
                _checkpoint(progress, cancelled, "hashing", 0, before.st_size, "bytes")
                while block := handle.read(1024 * 1024):
                    digest_state.update(block)
                    completed += len(block)
                    _checkpoint(progress, cancelled, "hashing", completed, before.st_size, "bytes")
                digest = digest_state.hexdigest()
            else:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if expected_sha256 is not None and digest != expected_sha256:
                raise ValueError("Project changed since inspection; inspect it again.")
            # v1 writes ordinary single-disk ZIPs, with no comment/ZIP64. Bound
            # member count before ZipFile allocates its central-directory list.
            handle.seek(-22, 2)
            end = struct.unpack("<4s4H2LH", handle.read(22))
            if (end[0] != b"PK\x05\x06" or end[1:3] != (0, 0) or end[3] != end[4]
                    or not 1 <= end[4] <= 2 * MAX_FRAMES + 1 or end[7] != 0
                    or end[5] > end[4] * (46 + LONGEST_MEMBER)
                    or end[5] + end[6] != before.st_size - 22):
                raise ValueError("Unsupported or oversized project ZIP directory.")
            handle.seek(0)
            with zipfile.ZipFile(handle) as archive:
                entries = archive.infolist()
                names = [item.filename for item in entries]
                if len(names) != len(set(names)) or len(names) != end[4]:
                    raise ValueError("Duplicate project archive members.")
                total = 0
                for entry in entries:
                    mode = stat.S_IFMT(entry.external_attr >> 16)
                    if mode not in (0, stat.S_IFREG) or entry.is_dir() or entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                        raise ValueError("Project archive contains an unsupported file type.")
                    total += entry.file_size
                if total > MAX_EXPANDED_BYTES:
                    raise ValueError("Expanded project exceeds 2 GiB.")
                present = [number for number, name in MANIFESTS.items() if name in names]
                if len(present) > 1:
                    raise ValueError("Project contains more than one format manifest.")
                version = present[0] if present else 1
                manifest = MANIFESTS[version]
                if version == 1 and before.st_size > MAX_UPLOAD_BYTES:
                    raise ValueError("Version 1 project exceeds 512 MiB.")
                if manifest not in names or archive.getinfo(manifest).file_size > MAX_JSON_BYTES:
                    raise ValueError("Project metadata is missing or exceeds 32 MiB.")
                metadata = _json(archive.read(manifest))
                if not isinstance(metadata, dict) or type(metadata.get("format_version")) is not int:
                    raise ValueError("Project format version must be an integer.")
                if metadata["format_version"] != version:
                    raise ValueError("Project manifest and format version differ.")
                if version != 3 and "portable_images" in metadata:
                    raise ValueError("Portable source images belong only to format 3 projects.")
                project = Project.model_validate(metadata)
                _validate_records(project)
                _checkpoint(progress, cancelled, "verifying", 0, len(project.frames), "images")
                portable = {image.position: image for image in project.portable_images or ()}
                expected = {manifest} | {f"images/{f.position}.jpg" for f in project.frames} | {
                    f"images/{f.position}{PORTABLE_JPEG_SUFFIX}" if f.position in portable
                    else f"images/{f.position}.png" for f in project.frames}
                if set(names) != expected:
                    raise ValueError("Project has missing or unexpected archive members.")
                if staging is not None:
                    # Include metadata in the estimate for the database/receipt,
                    # even though only image members are extracted verbatim.
                    # Rebuilt PNGs for portable frames are written as well.
                    _require_space(staging, total + sum(f.image_bytes for f in project.frames
                                                        if f.position in portable))
                def read_portable(position):
                    name = f"images/{position}{PORTABLE_JPEG_SUFFIX}"
                    if archive.getinfo(name).file_size > MAX_FILE_BYTES:
                        raise ValueError("Project image exceeds its size limit.")
                    raw = archive.read(name)  # Read on this thread; ZipFile is not shared.
                    return raw, pool.submit(_rebuild_display, raw)
                pool = ThreadPoolExecutor(REBUILD_WORKERS)
                ahead = _Lookahead([f.position for f in project.frames if f.position in portable], read_portable)
                try:
                    _verify_members(archive, project, portable, staging, ahead, progress, cancelled)
                finally:
                    pool.shutdown(cancel_futures=True)
            after = os.fstat(handle.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError("Project archive changed while being verified.")
        return project, _summary(project, digest, before.st_size)
    except ValidationError as error:
        raise ValueError("Project records do not match the supported format.") from error
    except (zipfile.BadZipFile, UnicodeDecodeError, zlib.error, EOFError, struct.error, RecursionError,
            UnidentifiedImageError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise ValueError("Project archive or image data could not be decoded safely.") from error


def inspect_project(path: Path, *, progress=None, cancelled=None) -> dict:
    """Validate all records and image bytes without changing any workspace."""
    return _verified(Path(path), progress=progress, cancelled=cancelled)[1]


def _receipt(store, study_id):
    path = store.images / study_id / RECEIPT_NAME
    return _json(_read_file(path, MAX_JSON_BYTES)) if path.exists() else None


def _snapshot(store, study_id):
    with store.connect() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT * FROM studies WHERE id=?", (study_id,)).fetchone()
        if row is None:
            raise ValueError("Examination not found.")
        study = dict(row)
        study["synthetic"] = bool(study["synthetic"])
        if not 0 < study["frame_count"] <= MAX_FRAMES:
            raise ValueError(f"Project packages support at most {MAX_FRAMES:,} imported frames.")
        def rows(table, order):
            return [{k: r[k] for k in r.keys() if k != "study_id"}
                    for r in db.execute(f"SELECT * FROM {table} WHERE study_id=? ORDER BY {order}", (study_id,))]
        frames = rows("frames", "position")
        reviews = rows("reviews", "position")
        review_events = rows("review_events", "id")
        for frame in frames:
            frame["reference_labels"] = _json(frame["reference_labels"])
        for review in reviews:
            review["bookmarked"] = bool(review["bookmarked"])
        for event in review_events:
            event["content"] = _json(event["content"])
        predictions = rows("prediction_runs", "id")
        for run in predictions:
            run["model"] = _json(run.pop("model_json"))
            run["predictions"] = [dict(r) for r in db.execute(
                "SELECT position,label,score FROM predictions WHERE run_id=? ORDER BY position,label", (run["id"],))]
        detections = rows("detection_runs", "id")
        for run in detections:
            run["provenance"] = _json(run["provenance"])
            run["frames"] = [_json(r[0]) for r in db.execute(
                "SELECT record FROM detection_frames WHERE run_id=? ORDER BY position", (run["id"],))]
        return {"format": "capsule-review-project", "format_version": 1,
                "application_version": __version__, "exported_at": now(), "study": study,
                "frames": frames, "reviews": reviews, "review_events": review_events,
                "intervals": rows("review_intervals", "id"),
                "interval_events": rows("review_interval_events", "id"),
                "prediction_runs": predictions, "detection_runs": detections, "queue": None}


def export_project(store: Store, study_id: str, destination: Path, queue: dict | None = None,
                   *, format_version=1, progress=None, cancelled=None, before_publish=None) -> dict:
    """Write a new package; None retains the queue from an imported project."""
    try:
        return _export_project(store, study_id, destination, queue, progress, cancelled, before_publish, format_version)
    except ValidationError as error:
        raise ValueError("Saved project records do not match the supported format.") from error
    except RecursionError as error:
        raise ValueError("Project metadata is nested too deeply.") from error


def _export_project(store, study_id, destination, queue, progress, cancelled, before_publish, format_version):
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Project output already exists.")
    _checkpoint(progress, cancelled, "snapshot")
    if type(format_version) is not int or format_version not in MANIFESTS:
        raise ValueError("Unsupported project format version.")
    limit = MAX_UPLOAD_BYTES if format_version == 1 else MAX_V2_BYTES
    data = _snapshot(store, study_id)
    data["format_version"] = format_version
    if format_version == 3:
        data["portable_images"] = []
    _checkpoint(progress, cancelled, "writing", 0, len(data["frames"]), "images")
    folder = store.images / study_id
    if folder.is_symlink():
        raise ValueError("Study image directory cannot be a symbolic link.")
    receipt = _receipt(store, study_id)
    if receipt:
        data["source_project_sha256"] = receipt["sha256"]
        if queue is None:
            queue = receipt.get("queue")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="capsule-project-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "project.zip"
        expanded = 0
        pool = ThreadPoolExecutor(REBUILD_WORKERS) if format_version == 3 else None

        def portable_source(position):
            path = folder / f"{position}{PORTABLE_JPEG_SUFFIX}"
            if not (path.exists() or path.is_symlink()):
                return None
            source = _read_file(path, MAX_FILE_BYTES)
            return source, _rebuild_display(source)

        ahead = pool and _Lookahead([f["position"] for f in data["frames"]],
                                    lambda position: pool.submit(portable_source, position))
        try:
            with zipfile.ZipFile(staged, "x", compression=zipfile.ZIP_STORED, allowZip64=False) as archive:
                for frame in data["frames"]:
                    _checkpoint(progress, cancelled, "writing", frame["position"], len(data["frames"]), "images")
                    png = _read_file(folder / f"{frame['position']}.png", MAX_IMAGE_BYTES)
                    jpg = _read_file(folder / f"{frame['position']}.jpg", MAX_THUMB_BYTES)
                    frame.update(thumbnail_sha256=hashlib.sha256(jpg).hexdigest(),
                                 image_bytes=len(png), thumbnail_bytes=len(jpg))
                    checked = Frame.model_validate(frame)
                    _image(png, checked)
                    _image(jpg, checked, True)
                    display, display_name = png, f"images/{frame['position']}.png"
                    source = ahead.take(frame["position"]).result() if ahead else None
                    # Only a source that rebuilds this exact PNG replaces it.
                    if source is not None and source[1] == png:
                        source = source[0]
                        data["portable_images"].append({"position": frame["position"], "bytes": len(source),
                                                        "sha256": hashlib.sha256(source).hexdigest()})
                        display, display_name = source, f"images/{frame['position']}{PORTABLE_JPEG_SUFFIX}"
                    expanded += len(display) + len(jpg)
                    if expanded > MAX_EXPANDED_BYTES:
                        raise ValueError("Expanded project exceeds 2 GiB.")
                    _require_space(Path(temporary), len(display) + len(jpg))
                    archive.writestr(display_name, display)
                    archive.writestr(f"images/{frame['position']}.jpg", jpg)
                    if staged.stat().st_size > limit:
                        raise ValueError("Project archive exceeds 512 MiB." if format_version == 1 else "Project archive exceeds 768 MiB.")
                    del display
                    _checkpoint(progress, cancelled, "writing", frame["position"] + 1, len(data["frames"]), "images")
                project = Project.model_validate(data)
                if queue is not None:
                    data["queue"] = {**queue, "ordered_positions": _queue_positions(project, queue)}
                    if receipt and queue == receipt.get("queue") and receipt.get("queue_positions") != data["queue"]["ordered_positions"]:
                        raise ValueError("Imported queue no longer reproduces its saved selection.")
                project = Project.model_validate(data)
                _validate_records(project)
                raw = _dump(project)
                if len(raw) > MAX_JSON_BYTES:
                    raise ValueError("Project metadata exceeds 32 MiB.")
                _require_space(Path(temporary), len(raw))
                archive.writestr(MANIFESTS[format_version], raw, compress_type=zipfile.ZIP_DEFLATED)
        finally:
            if pool:
                pool.shutdown(cancel_futures=True)
        del png, jpg  # Release the last media buffers before the independent readback.
        summary = (inspect_project(staged, progress=progress, cancelled=cancelled)
                   if progress or cancelled else inspect_project(staged))
        _checkpoint(progress, cancelled, "verifying", len(data["frames"]), len(data["frames"]), "images")
        # A job supplies an atomic cancellation/publication transition. Once it
        # succeeds, cancellation is no longer accepted for this prepared file.
        if before_publish:
            before_publish()
        if progress:
            progress({"phase": "publishing", "completed": 0, "total": None, "unit": None})
        os.link(staged, destination)  # Atomic publication that never replaces an existing file.
    return summary


def _insert_project(db, project, study_id):
    study = project.study
    db.execute("INSERT INTO studies VALUES(?,?,?,?,?,?,?,?)", (study_id, study.title, study.source,
               int(study.synthetic), study.frame_count, study.manifest_sha256, study.created_at, study.last_position))
    db.executemany("INSERT INTO frames VALUES(?,?,?,?,?,?,?,?,?)", [
        (study_id, f.position, f.source_index, f.filename, f.source_sha256, f.display_sha256,
         f.width, f.height, json.dumps(f.reference_labels, ensure_ascii=False)) for f in project.frames])
    db.executemany("INSERT INTO reviews VALUES(?,?,?,?,?,?,?)", [
        (study_id, r.position, r.revision, int(r.bookmarked), r.note, r.label, r.updated_at) for r in project.reviews])
    maps = {key: {} for key in ("review_events", "intervals", "interval_events", "prediction_runs", "detection_runs")}
    for event in project.review_events:
        cursor = db.execute("INSERT INTO review_events(study_id,position,revision,content,created_at) VALUES(?,?,?,?,?)",
                            (study_id, event.position, event.revision, event.content.model_dump_json(), event.created_at))
        maps["review_events"][event.id] = cursor.lastrowid
    # Allocate IDs for deleted as well as active intervals, retaining the normal
    # AUTOINCREMENT sequence so later edits cannot reuse a historical identity.
    for event in project.interval_events:
        if event.action == "created":
            cursor = db.execute("INSERT INTO review_intervals(study_id,start_position,end_position,note,created_at) VALUES(?,?,?,?,?)",
                                (study_id, event.start_position, event.end_position, event.note, event.created_at))
            maps["intervals"][event.interval_id] = cursor.lastrowid
            db.execute("DELETE FROM review_intervals WHERE id=?", (cursor.lastrowid,))
    for interval in project.intervals:
        db.execute("INSERT INTO review_intervals VALUES(?,?,?,?,?,?)", (maps["intervals"][interval.id],
                   study_id, interval.start_position, interval.end_position, interval.note, interval.created_at))
    for event in project.interval_events:
        cursor = db.execute("INSERT INTO review_interval_events(study_id,interval_id,action,start_position,end_position,note,created_at) VALUES(?,?,?,?,?,?,?)",
                            (study_id, maps["intervals"][event.interval_id], event.action, event.start_position,
                             event.end_position, event.note, event.created_at))
        maps["interval_events"][event.id] = cursor.lastrowid
    for run in project.prediction_runs:
        cursor = db.execute("INSERT INTO prediction_runs(study_id,run_id,model_json,created_at) VALUES(?,?,?,?)",
                            (study_id, run.run_id, run.model.model_dump_json(), run.created_at))
        maps["prediction_runs"][run.id] = cursor.lastrowid
        db.executemany("INSERT INTO predictions VALUES(?,?,?,?,?)", [
            (cursor.lastrowid, study_id, p.position, p.label, p.score) for p in run.predictions])
    for run in project.detection_runs:
        cursor = db.execute("INSERT INTO detection_runs(study_id,run_id,provenance,created_at,payload_sha256) VALUES(?,?,?,?,?)",
                            (study_id, run.run_id, run.provenance.model_dump_json(), run.created_at, run.payload_sha256))
        run_id = cursor.lastrowid
        maps["detection_runs"][run.id] = run_id
        db.executemany("INSERT INTO detection_frames VALUES(?,?,?)", [
            (run_id, f.position, f.model_dump_json()) for f in run.frames])
        db.executemany("INSERT INTO detection_category_frames VALUES(?,?,?)", [
            (run_id, category, f.position) for f in run.frames
            for category in ({-1} | {b.category for b in f.boxes} if f.boxes else set())])
        db.execute("INSERT INTO detection_indexed_runs VALUES(?)", (run_id,))
    return maps


def import_project(store: Store, path: Path, expected_sha256: str | None = None) -> dict:
    """Verify, stage and atomically publish a new study without merging records."""
    study_id = uuid.uuid4().hex
    temporary = store.root / (".import-" + study_id)
    destination = store.images / study_id
    temporary.mkdir(mode=0o700)
    published = False
    try:
        (temporary / ".import-pending").write_text(study_id)
        project, summary = _verified(Path(path), temporary, expected_sha256)
        _require_space(store.root, 0)
        temporary.rename(destination)
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            maps = _insert_project(db, project, study_id)
            queue = project.queue.model_dump(exclude={"ordered_positions"}) if project.queue else None
            if queue:
                queue["run"] = maps["prediction_runs"][queue["run"]]
                stored = db.execute("SELECT position,score FROM predictions WHERE run_id=? AND label=? ORDER BY position",
                                    (queue["run"], queue["label"])).fetchall()
                if select_positions([r["score"] for r in stored], queue["selected_count"], queue["method"]) != project.queue.ordered_positions:
                    raise ValueError("Restored queue differs from the saved selection.")
            receipt = {**summary, "imported_at": now(), "imported_study_id": study_id,
                       "queue": queue, "queue_positions": project.queue.ordered_positions if project.queue else None,
                       "id_maps": maps}
            (destination / RECEIPT_NAME).write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        published = True
        try:
            _remove_import_metadata(destination)
        except OSError:
            pass  # Normal marked-import recovery removes a surviving marker.
        return {"study": store.study(study_id), "receipt": receipt, "queue": queue}
    finally:
        if not published:
            shutil.rmtree(temporary, ignore_errors=True)
            shutil.rmtree(destination, ignore_errors=True)
