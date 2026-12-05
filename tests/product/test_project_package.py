"""Complete portable-project round trips using generated nonmedical pixels."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import stat
import struct
import zipfile

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from capsule_review.app import create_app
from capsule_review.importer import import_sources
from capsule_review import project_package as packages
from capsule_review.store import Store
from tests.detection_fixture import fixture as detection_fixture


@pytest.fixture
def complete_project(tmp_path):
    app = create_app(tmp_path / "original")
    sources = []
    for index in range(5):
        output = io.BytesIO()
        Image.new("RGB", (64, 48), (index * 40, 31, 70)).save(output, "PNG")
        sources.append((f"frame_{index * 5:04d}.png", output.getvalue()))
    study = import_sources(app.state.store, sources, title="Generated portable project",
                           source="Generated software fixture", synthetic=True,
                           reference={0: {"reference-only": "yes"}})
    key = study["id"]
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"X-Review-Token": client.get("/api/config").json()["token"]}
        def change(method, suffix, data=None):
            response = client.request(method, f"/api/studies/{key}{suffix}", headers=headers, json=data)
            assert response.is_success, response.text
            return response.json()
        for revision in range(2):
            change("PUT", "/frames/0/review", {"revision": revision, "bookmarked": True,
                    "note": f"Review revision {revision + 1}\nUnicode: 测量", "label": "Human note"})
        change("PUT", "/frames/3/review", {"revision": 0, "bookmarked": False,
                "note": "Saved independently", "label": ""})
        deleted = change("POST", "/intervals", {"start_position": 0, "end_position": 2,
                         "note": "Historical deleted interval"})
        change("DELETE", f"/intervals/{deleted['id']}")
        change("POST", "/intervals", {"start_position": 1, "end_position": 4,
                "note": "Active review interval"})
        change("PUT", "/position", {"position": 3})
        frames = client.get(f"/api/studies/{key}/manifest").json()["frames"]
        run = change("POST", "/predictions", {"schema_version": 1, "study_id": key,
                "model": {"name": "Generated scores", "version": "1", "run_id": "fixture",
                          "weights_sha256": "0" * 64, "description": "No trained model"},
                "predictions": [{"position": i, "image_sha256": f["source_sha256"],
                                  "label": "generated", "score": [0.1, 0.8, 0.3, 0.9, 0.2][i]}
                                 for i, f in enumerate(frames)]})
        change("POST", "/detections", detection_fixture(app.state.store, key))
    # Exact saved strings must survive; package validation must not strip them.
    with app.state.store.connect() as db:
        note = "  Original leading and trailing spaces\r\n  "
        db.execute("UPDATE reviews SET note=? WHERE study_id=? AND position=0", (note, key))
        event = db.execute("SELECT id,content FROM review_events WHERE study_id=? AND position=0 AND revision=2", (key,)).fetchone()
        content = json.loads(event["content"])
        content["note"] = note
        db.execute("UPDATE review_events SET content=? WHERE id=?", (json.dumps(content), event["id"]))
        model = json.loads(db.execute("SELECT model_json FROM prediction_runs WHERE id=?", (run["run_id"],)).fetchone()[0])
        model["description"] = "  Original provenance spacing\r\n  "
        db.execute("UPDATE prediction_runs SET model_json=? WHERE id=?", (json.dumps(model), run["run_id"]))
    queue = {"run": run["run_id"], "label": "generated", "selected_count": 2, "method": "score"}
    archive = tmp_path / "original.capsule-project.zip"
    summary = packages.export_project(app.state.store, key, archive, queue)
    return app.state.store, key, queue, archive, summary


def _rows(store, table, study):
    with store.connect() as db:
        return [dict(row) for row in db.execute(f"SELECT * FROM {table} WHERE study_id=?", (study,))]


def test_complete_roundtrip_preserves_records_pixels_and_editability(complete_project, tmp_path):
    source, original_id, queue, archive, summary = complete_project
    assert summary == packages.inspect_project(archive)
    assert summary["sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert {key: summary[key] for key in ("frame_count", "saved_reviews", "review_events", "intervals", "prediction_runs", "detection_runs")} == {
        "frame_count": 5, "saved_reviews": 2, "review_events": 3,
        "intervals": 1, "prediction_runs": 1, "detection_runs": 1}
    target = Store(tmp_path / "target")
    # Import twice: both copies must have independent study and relational IDs.
    first = packages.import_project(target, archive, summary["sha256"])
    imported = packages.import_project(target, archive, summary["sha256"])
    new_id = imported["study"]["id"]
    assert len({original_id, first["study"]["id"], new_id}) == 3
    assert imported["queue"]["run"] != queue["run"]
    assert imported["study"]["created_at"] == source.study(original_id)["created_at"]
    assert imported["study"]["last_position"] == 3
    assert imported["receipt"]["source_study_id"] == original_id
    mappings = imported["receipt"]["id_maps"]
    for table in ("frames", "reviews", "review_events", "review_intervals", "review_interval_events", "prediction_runs", "detection_runs"):
        before = _rows(source, table, original_id)
        after = _rows(target, table, new_id)
        assert len(before) == len(after)
        map_name = {"review_intervals": "intervals", "review_interval_events": "interval_events"}.get(table, table)
        for original, restored in zip(before, after):
            original["study_id"] = new_id
            if "id" in original:
                original["id"] = mappings[map_name][original["id"]]
            if "interval_id" in original:
                original["interval_id"] = mappings["intervals"][original["interval_id"]]
            for field in ("reference_labels", "content", "model_json", "provenance"):
                if field in original:
                    original[field] = json.loads(original[field])
                    restored[field] = json.loads(restored[field])
            assert restored == original
    for position in range(5):
        for extension in ("png", "jpg"):
            assert (target.images / new_id / f"{position}.{extension}").read_bytes() == (
                source.images / original_id / f"{position}.{extension}").read_bytes()
    for family, tables in (("prediction_runs", ("predictions",)),
                           ("detection_runs", ("detection_frames", "detection_category_frames"))):
        for old_run, new_run in mappings[family].items():
            for table in tables:
                with source.connect() as db:
                    before = [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE run_id=?", (old_run,))]
                with target.connect() as db:
                    after = [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE run_id=?", (new_run,))]
                for row in before:
                    row["run_id"] = new_run
                    if "study_id" in row:
                        row["study_id"] = new_id
                assert after == before
    # The source is no longer reachable. Continue in a genuinely different app.
    shutil.rmtree(source.root)
    app = create_app(target.root)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"X-Review-Token": client.get("/api/config").json()["token"]}
        result = client.get(f"/api/studies/{new_id}/priority", params={**imported["queue"], "page_size": 5})
        assert [item["position"] for item in result.json()["items"]] == [3, 1]
        assert client.get(f"/api/studies/{new_id}/frames/0/image").status_code == 200
        review = client.put(f"/api/studies/{new_id}/frames/0/review", headers=headers,
                            json={"revision": 2, "bookmarked": True, "label": "Continued", "note": "A new edit"})
        assert review.json()["revision"] == 3
        interval = client.post(f"/api/studies/{new_id}/intervals", headers=headers,
                               json={"start_position": 0, "end_position": 2, "note": "New interval"})
        assert interval.json()["id"] > max(mappings["intervals"].values())
    exported = tmp_path / "continued.zip"
    assert packages.export_project(target, new_id, exported)["queue_included"]
    with zipfile.ZipFile(exported) as data:
        document = json.loads(data.read("project.json"))
        assert document["source_project_sha256"] == summary["sha256"]
        assert document["queue"]["ordered_positions"] == [3, 1]


def _changed(source, destination, mutation):
    with zipfile.ZipFile(source) as archive:
        entries = {entry.filename: archive.read(entry) for entry in archive.infolist()}
    metadata = json.loads(entries["project.json"])
    mutation(metadata, entries)
    entries["project.json"] = json.dumps(metadata).encode()
    with zipfile.ZipFile(destination, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)


@pytest.mark.parametrize("fault", ["pixel", "missing", "extra", "traversal", "version", "boolean-version", "frame-order",
                                   "note", "review-history", "interval-history", "detection", "queue", "thumbnail"])
def test_corrupt_package_rejected_without_partial_study(complete_project, tmp_path, fault):
    _, _, _, original, _ = complete_project
    archive = tmp_path / "bad.zip"
    def mutate(data, entries):
        if fault == "pixel": entries["images/0.png"] += b"changed"
        elif fault == "missing": del entries["images/0.png"]
        elif fault == "extra": entries["weights.pt"] = b"not allowed"
        elif fault == "traversal": entries["../escape"] = b"not allowed"
        elif fault == "version": data["format_version"] = 2
        elif fault == "boolean-version": data["format_version"] = True
        elif fault == "frame-order": data["frames"].reverse()
        elif fault == "note": data["reviews"][0]["note"] = "changed without history"
        elif fault == "review-history": data["review_events"].pop(0)
        elif fault == "interval-history": data["interval_events"].pop(0)
        elif fault == "detection": data["detection_runs"][0]["payload_sha256"] = "f" * 64
        elif fault == "queue": data["queue"]["ordered_positions"].reverse()
        elif fault == "thumbnail": entries["images/0.jpg"] = b"not an image"
    _changed(original, archive, mutate)
    target = Store(tmp_path / "target")
    with pytest.raises(ValueError): packages.inspect_project(archive)
    with pytest.raises(ValueError): packages.import_project(target, archive)
    with target.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM studies").fetchone()[0] == 0
    assert list(target.images.iterdir()) == []
    assert list(target.root.glob(".import-*")) == []


@pytest.mark.parametrize("fault", ["duplicate", "symlink", "json", "unicode", "truncated"])
def test_bad_archive_encoding_is_controlled(complete_project, tmp_path, fault):
    _, _, _, original, _ = complete_project
    target = tmp_path / "malformed.zip"
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(target, "w") as output:
        for entry in source.infolist():
            raw = source.read(entry)
            if entry.filename == "project.json" and fault == "json": raw = b'{"duplicate":1,"duplicate":2}'
            if entry.filename == "project.json" and fault == "unicode": raw = b"\xff"
            if entry.filename == "images/0.png" and fault == "symlink":
                entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            output.writestr(entry, raw)
        if fault == "duplicate":
            with pytest.warns(UserWarning): output.writestr("images/0.png", b"duplicate")
    if fault == "truncated": target.write_bytes(target.read_bytes()[:-10])
    with pytest.raises(ValueError): packages.inspect_project(target)


def test_expected_digest_prevents_importing_changed_preview(complete_project, tmp_path):
    _, _, _, original, summary = complete_project
    changed = tmp_path / "changed.zip"
    _changed(original, changed, lambda data, entries: data["study"].update(title="Changed title"))
    assert packages.inspect_project(changed)["title"] == "Changed title"
    target = Store(tmp_path / "target")
    with pytest.raises(ValueError, match="changed since inspection"):
        packages.import_project(target, changed, summary["sha256"])
    assert list(target.images.iterdir()) == []


def test_schema_errors_do_not_echo_private_metadata(complete_project, tmp_path):
    _, _, _, original, _ = complete_project
    changed = tmp_path / "invalid-metadata.zip"
    private_text = "PRIVATE-NOTE-MUST-NOT-APPEAR-IN-ERROR" * 300
    _changed(original, changed, lambda data, entries: data["reviews"][0].update(note=private_text))
    with pytest.raises(ValueError) as error:
        packages.inspect_project(changed)
    assert str(error.value) == "Project records do not match the supported format."
    assert "PRIVATE-NOTE" not in str(error.value)


def test_transaction_failure_rolls_back_all_records_and_files(complete_project, tmp_path, monkeypatch):
    _, _, _, archive, _ = complete_project
    target = Store(tmp_path / "target")
    original = packages._insert_project
    def fail_after_insert(*args):
        original(*args)
        raise OSError("Generated publication failure")
    monkeypatch.setattr(packages, "_insert_project", fail_after_insert)
    with pytest.raises(OSError, match="Generated"):
        packages.import_project(target, archive)
    with target.connect() as db:
        for table in ("studies", "frames", "reviews", "review_events", "review_intervals",
                      "review_interval_events", "prediction_runs", "predictions", "detection_runs", "detection_frames"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    assert list(target.images.iterdir()) == []
    assert list(target.root.glob(".import-*")) == []


def test_export_preserves_existing_path_and_honors_archive_cap(complete_project, tmp_path, monkeypatch):
    store, study, queue, archive, _ = complete_project
    original = archive.read_bytes()
    with pytest.raises(FileExistsError): packages.export_project(store, study, archive, queue)
    assert archive.read_bytes() == original
    monkeypatch.setattr(packages, "MAX_UPLOAD_BYTES", 100)
    output = tmp_path / "too-large.zip"
    with pytest.raises(ValueError, match="512 MiB"):
        packages.export_project(store, study, output, queue)
    assert not output.exists()


def test_underdeclared_zip_directory_rejected_before_zipfile_allocation(tmp_path, monkeypatch):
    archive = tmp_path / "underdeclared.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("a", b"")
        output.writestr("b", b"")
    raw = archive.read_bytes()
    assert len(raw) == 178
    end = list(struct.unpack("<4s4H2LH", raw[-22:]))
    assert end[3:5] == [2, 2] and end[5] == 94
    end[3] = end[4] = 1
    archive.write_bytes(raw[:-22] + struct.pack("<4s4H2LH", *end))
    def must_not_allocate(*args, **kwargs):
        raise AssertionError("ZipFile must not parse the underdeclared directory")
    monkeypatch.setattr(packages.zipfile, "ZipFile", must_not_allocate)
    with pytest.raises(ValueError, match="ZIP directory"):
        packages.inspect_project(archive)


def test_pending_marker_write_failure_removes_staging(complete_project, tmp_path, monkeypatch):
    _, _, _, archive, _ = complete_project
    target = Store(tmp_path / "target")
    write = Path.write_text
    def fail_marker(path, *args, **kwargs):
        if path.name == ".import-pending":
            raise OSError("Generated marker failure")
        return write(path, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", fail_marker)
    with pytest.raises(OSError, match="Generated marker failure"):
        packages.import_project(target, archive)
    assert list(target.root.glob(".import-*")) == []
    assert list(target.images.iterdir()) == []
    with target.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM studies").fetchone()[0] == 0


def test_import_rejects_insufficient_space_before_reading_media(complete_project, tmp_path, monkeypatch):
    _, _, _, archive, _ = complete_project
    target = Store(tmp_path / "target")
    usage = shutil.disk_usage(target.root)
    monkeypatch.setattr(packages.shutil, "disk_usage", lambda path: usage._replace(free=0))
    read = zipfile.ZipFile.read
    def no_media_reads(archive, name, *args, **kwargs):
        assert not name.startswith("images/"), "Low-space preflight must precede image extraction"
        return read(archive, name, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, "read", no_media_reads)
    with pytest.raises(OSError, match="free space"):
        packages.import_project(target, archive)
    assert list(target.root.glob(".import-*")) == []
    assert list(target.images.iterdir()) == []
    with target.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM studies").fetchone()[0] == 0


def test_export_rejects_insufficient_space_before_writing_media(complete_project, tmp_path, monkeypatch):
    store, study, queue, original, summary = complete_project
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(packages.shutil, "disk_usage", lambda path: usage._replace(free=0))
    def no_media_writes(*args, **kwargs):
        raise AssertionError("Low-space preflight must precede archive writes")
    monkeypatch.setattr(zipfile.ZipFile, "writestr", no_media_writes)
    output = tmp_path / "no-space.zip"
    with pytest.raises(OSError, match="free space"):
        packages.export_project(store, study, output, queue)
    assert not output.exists()
    assert list(tmp_path.glob("capsule-project-*")) == []
    assert hashlib.sha256(original.read_bytes()).hexdigest() == summary["sha256"]


def test_import_space_loss_during_extraction_removes_partial_media(complete_project, tmp_path, monkeypatch):
    _, _, _, archive, _ = complete_project
    target = Store(tmp_path / "target")
    usage = shutil.disk_usage(target.root)
    writes = []
    opened = Path.open
    def track(path, *args, **kwargs):
        if path.parent.name.startswith(".import-") and path.suffix in {".png", ".jpg"}:
            writes.append(path.name)
        return opened(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", track)
    monkeypatch.setattr(packages.shutil, "disk_usage", lambda path: usage._replace(
        free=0 if len(writes) >= 3 else 1024**3))
    with pytest.raises(OSError, match="free space"):
        packages.import_project(target, archive)
    assert len(writes) == 3
    assert list(target.root.glob(".import-*")) == []
    assert list(target.images.iterdir()) == []
    with target.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM studies").fetchone()[0] == 0


def test_export_space_loss_during_save_preserves_original(complete_project, tmp_path, monkeypatch):
    store, study, queue, original, summary = complete_project
    usage = shutil.disk_usage(tmp_path)
    writes = []
    write = zipfile.ZipFile.writestr
    def track(archive, name, *args, **kwargs):
        writes.append(name)
        return write(archive, name, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, "writestr", track)
    monkeypatch.setattr(packages.shutil, "disk_usage", lambda path: usage._replace(
        free=0 if len(writes) >= 2 else 1024**3))
    output = tmp_path / "interrupted-save.zip"
    with pytest.raises(OSError, match="free space"):
        packages.export_project(store, study, output, queue)
    assert len(writes) == 2
    assert not output.exists()
    assert list(tmp_path.glob("capsule-project-*")) == []
    assert hashlib.sha256(original.read_bytes()).hexdigest() == summary["sha256"]


def test_inspection_remains_read_only_when_workspace_is_full(complete_project, monkeypatch):
    _, _, _, archive, summary = complete_project
    def no_disk_check(path):
        raise AssertionError("Read-only inspection does not need extraction space")
    monkeypatch.setattr(packages.shutil, "disk_usage", no_disk_check)
    assert packages.inspect_project(archive) == summary


@pytest.mark.parametrize("fault", ["corruption", "truncation", "interruption", "save-space", "open-space",
                                    "v1-reader-limit", "manifest-mismatch"])
def test_v2_failure_preserves_existing_work(complete_project, tmp_path, monkeypatch, fault):
    from tests.product.test_project_api import workspace_identity

    store, key, queue, v1, _ = complete_project
    existing = workspace_identity(store)
    source_digest = hashlib.sha256(v1.read_bytes()).digest()
    archive = tmp_path / "v2.zip"
    summary = packages.export_project(store, key, archive, queue, format_version=2)
    assert summary["format_version"] == 2
    unpublished = tmp_path / "unpublished.zip"
    if fault in {"save-space", "open-space"}:
        usage = shutil.disk_usage(tmp_path)
        monkeypatch.setattr(packages.shutil, "disk_usage", lambda path: usage._replace(free=0))
        with pytest.raises(OSError, match="free space"):
            if fault == "save-space":
                packages.export_project(store, key, unpublished, queue, format_version=2)
            else:
                packages.import_project(store, archive, summary["sha256"])
    elif fault == "interruption":
        state = {"stop": False}
        def progress(event):
            if event["phase"] == "writing" and event["completed"] == 1:
                state["stop"] = True
        with pytest.raises(packages.ProjectCancelled):
            packages.export_project(store, key, unpublished, queue, format_version=2,
                                    progress=progress, cancelled=lambda: state["stop"])
    elif fault == "v1-reader-limit":
        monkeypatch.setattr(packages, "MAX_UPLOAD_BYTES", v1.stat().st_size - 1)
        with pytest.raises(ValueError, match="512 MiB"):
            packages.inspect_project(v1)
        assert packages.inspect_project(archive) == summary
    else:
        damaged = tmp_path / "damaged.zip"
        if fault == "truncation":
            damaged.write_bytes(archive.read_bytes()[:-30])
        else:
            with zipfile.ZipFile(archive) as src, zipfile.ZipFile(damaged, "w") as out:
                for name in src.namelist():
                    payload = src.read(name)
                    if fault == "corruption" and name == "images/3.png":
                        payload = src.read("images/0.png")
                    if fault == "manifest-mismatch" and name == "project-v2.json":
                        name = "project.json"
                    out.writestr(name, payload)
        with pytest.raises(ValueError):
            packages.import_project(store, damaged)
    assert workspace_identity(store) == existing
    assert hashlib.sha256(v1.read_bytes()).digest() == source_digest
    assert not unpublished.exists()
    assert not list(tmp_path.glob("capsule-project-*"))
    assert not list(store.root.glob(".import-*"))
