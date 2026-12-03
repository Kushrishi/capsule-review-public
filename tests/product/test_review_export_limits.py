"""Generated-image checks for the standard illustrated review ZIP contract."""
import hashlib
import io
import json
import zipfile

import pytest
from PIL import Image

from capsule_review import exporter
from capsule_review.importer import MAX_FILE_BYTES
from capsule_review.interval_evidence import read_review_export


def test_verifier_accepts_normalized_png_larger_than_source_file_limit(tmp_path):
    # An uncompressed PNG keeps this boundary case deterministic and inexpensive.
    # Normalization of a smaller, noisy JPEG can also exceed the source-file cap.
    buffer = io.BytesIO()
    Image.new('RGB', (4096, 3072), '#286a78').save(buffer, 'PNG', compress_level=0)
    raw = buffer.getvalue()
    assert MAX_FILE_BYTES < len(raw) < 96 * 1024**2
    review = {
        'schema_version': 1, 'application': 'capsule-review',
        'frames': [{'position': 0, 'image': 'images/frame_000000.png',
                    'display_sha256': hashlib.sha256(raw).hexdigest()}],
    }
    path = tmp_path / 'generated-review.zip'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('review.json', json.dumps(review))
        archive.writestr('review.html', '<p>Generated image only.</p>')
        archive.writestr('images/frame_000000.png', raw)
    assert read_review_export(path) == review


def saved_export(app, client, headers, study, tmp_path, monkeypatch):
    monkeypatch.setattr(exporter, 'now', lambda: '2026-12-03T00:00:00+00:00')
    for position in (0, 1):
        response = client.put(f"/api/studies/{study['id']}/frames/{position}/review",
                              headers=headers, json={'revision': 0, 'bookmarked': True})
        assert response.status_code == 200, response.text
    raw = exporter.export_review(app.state.store, study['id'])
    path = tmp_path / 'review.zip'
    path.write_bytes(raw)
    with zipfile.ZipFile(path) as archive:
        sizes = {item.filename: item.file_size for item in archive.infolist()}
    return path, sizes


@pytest.mark.parametrize(('limit', 'member', 'writer_message', 'reader_message'), [
    ('MAX_EXPORT_IMAGE_BYTES', 'images/frame_000000.png', 'image-size', 'per-image'),
    ('MAX_EXPORT_METADATA_BYTES', 'review.json', 'metadata', 'JSON'),
    ('MAX_EXPORT_HTML_BYTES', 'review.html', 'illustration', 'illustration'),
    ('MAX_EXPORT_ZIP_BYTES', None, 'archive', 'oversized'),
])
def test_writer_and_reader_share_independent_size_bounds(
        app, client, headers, study, tmp_path, monkeypatch,
        limit, member, writer_message, reader_message):
    path, sizes = saved_export(app, client, headers, study, tmp_path, monkeypatch)
    size = sizes[member] if member else path.stat().st_size
    # Exercise the exact boundary with small valid fixtures, then one byte over.
    monkeypatch.setattr(exporter, limit, size)
    assert exporter.export_review(app.state.store, study['id'])
    assert len(read_review_export(path)['frames']) == 2
    monkeypatch.setattr(exporter, limit, size - 1)
    with pytest.raises(ValueError, match=writer_message):
        exporter.export_review(app.state.store, study['id'])
    with pytest.raises(ValueError, match=reader_message):
        read_review_export(path)


def test_total_png_budget_is_separate_from_individual_image_bound(
        app, client, headers, study, tmp_path, monkeypatch):
    path, sizes = saved_export(app, client, headers, study, tmp_path, monkeypatch)
    image_sizes = [size for name, size in sizes.items() if name.startswith('images/')]
    assert len(image_sizes) == 2
    monkeypatch.setattr(exporter, 'MAX_EXPORT_IMAGE_BYTES', max(image_sizes))
    monkeypatch.setattr(exporter, 'MAX_EXPORT_BYTES', sum(image_sizes))
    assert exporter.export_review(app.state.store, study['id'])
    assert len(read_review_export(path)['frames']) == 2
    monkeypatch.setattr(exporter, 'MAX_EXPORT_BYTES', sum(image_sizes) - 1)
    with pytest.raises(ValueError, match='export limit'):
        exporter.export_review(app.state.store, study['id'])
    with pytest.raises(ValueError, match='image budget'):
        read_review_export(path)


def test_frame_count_budget_is_shared(
        app, client, headers, study, tmp_path, monkeypatch):
    path, _ = saved_export(app, client, headers, study, tmp_path, monkeypatch)
    monkeypatch.setattr(exporter, 'MAX_EXPORT_FRAMES', 2)
    assert exporter.export_review(app.state.store, study['id'])
    assert len(read_review_export(path)['frames']) == 2
    monkeypatch.setattr(exporter, 'MAX_EXPORT_FRAMES', 1)
    with pytest.raises(ValueError, match='selected boundary/saved frames'):
        exporter.export_review(app.state.store, study['id'])
    with pytest.raises(ValueError, match='number of exported selected frames'):
        read_review_export(path)
