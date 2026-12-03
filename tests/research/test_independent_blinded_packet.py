"""Generated solid-color PNGs and invented identities only; no clinical inputs."""
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from build_blinded_short_event_review import build_packet
from independent_blinded_packet_verification import verify


@pytest.fixture(scope="module")
def generated_packet(tmp_path_factory):
    folder = tmp_path_factory.mktemp("invented-review-packet")
    images, pairs, found, indices = [], [], {}, {}
    for exam, count in ((23, 23), (25, 20), (29, 11), (30, 15)):
        for run_id in range(count):
            frames = (0, 5) if (exam, run_id) == (23, 0) else (10, 5) if (exam, run_id) == (23, 1) else (100 + 20 * run_id, 105 + 20 * run_id)
            endpoints = []
            for frame, label in zip(frames, (1, 0)):
                key = exam, frame
                if key not in indices:
                    index = len(images)
                    png = io.BytesIO()
                    Image.new("RGB", (512, 512), (index, 64, 255 - index)).save(png, format="PNG")
                    raw = png.getvalue()
                    images.append({"exam": exam, "frame": frame, "blood": label,
                                   "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)})
                    found[key] = raw
                    indices[key] = index
                endpoints.append(indices[key])
            pairs.append({"exam": exam, "run_id": run_id, "run_length": 1 if len(pairs) < 21 else 2,
                          "positive_index": endpoints[0], "negative_index": endpoints[1]})
    assert len(images) == 137 and len(pairs) == 69
    manifest = {"images": images, "pairs": pairs}
    review_bytes, key_bytes, _ = build_packet(
        manifest, found, [], manifest_sha=hashlib.sha256(json.dumps(manifest).encode()).hexdigest(),
        deterministic_ids={i: f"{i + 1:024x}" for i in range(137)}, packet_id="e" * 24)
    review, key = folder / "generated-review.zip", folder / "generated-key.zip"
    review.write_bytes(review_bytes)
    key.write_bytes(key_bytes)
    sources = []
    for name, selected in (("complete", list(found.items())), ("partial", list(found.items())[:70])):
        path = folder / f"generated-{name}.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for (exam, frame), raw in selected:
                archive.writestr(f"images/{exam:03d}/frame_{frame:06d}.PNG", raw)
        sources.append(path)
    return review, key, *sources


def test_complete_distinct_source_coverage_verifies(generated_packet):
    review, key, complete, _ = generated_packet
    report = verify(review, key, [complete])
    assert report["pixel_identity_rechecked"] == 137
    assert report["source_bytes_rechecked_at_least"] == 137


def test_repeated_partial_archive_cannot_mask_missing_sources(generated_packet):
    review, key, _, partial = generated_packet
    # 140 matching reads cover only 70 of 137 distinct invented sources.
    with pytest.raises(ValueError, match="source.*not independently reverified"):
        verify(review, key, [partial, partial])


def test_repeated_complete_source_still_has_full_coverage(generated_packet):
    review, key, complete, _ = generated_packet
    report = verify(review, key, [complete, complete])
    assert report["pixel_identity_rechecked"] == 137
    assert report["source_bytes_rechecked_at_least"] == 274
