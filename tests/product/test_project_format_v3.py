"""Format 3 projects carry metadata-stripped source JPEGs instead of larger PNGs."""
import hashlib
import io
import json
import random
import zipfile

from PIL import Image
import pytest

from capsule_review import project_package as packages
from capsule_review.importer import PORTABLE_JPEG_SUFFIX, import_sources, normalize_image
from capsule_review.store import Store
from tests.product.test_project_api import normalized_snapshot, workspace_identity


def _textured(seed, size=(96, 72)):
    # Grain makes the normalized PNG much larger than the JPEG, as with photographs.
    rng = random.Random(seed)
    base = Image.new("RGB", size, (rng.randrange(256), 90, 140))
    grain = Image.frombytes("RGB", size, rng.randbytes(size[0] * size[1] * 3))
    return Image.blend(base, grain, 0.1)


def _jpeg(image, **options):
    output = io.BytesIO()
    image.save(output, "JPEG", quality=90, **options)
    return output.getvalue()


def _png(image):
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


@pytest.fixture
def mixed_study(tmp_path):
    store = Store(tmp_path / "original")
    exif = Image.Exif()
    exif[0x010E] = "PRIVATE IMAGE DESCRIPTION"
    exif[0x0112] = 1
    rotated = Image.Exif()
    rotated[0x0112] = 6
    sources = [
        ("frame_0000.jpg", _jpeg(_textured(0), exif=exif.tobytes(), comment=b"PRIVATE COMMENT")),
        ("frame_0001.jpg", _jpeg(_textured(1), progressive=True)),
        ("frame_0002.png", _png(_textured(2))),
        ("frame_0003.jpg", _jpeg(_textured(3), exif=rotated.tobytes())),
        ("frame_0004.jpg", _jpeg(_textured(4).convert("CMYK"))),
        ("frame_0005.jpg", _jpeg(_textured(5))),
    ]
    study = import_sources(store, sources, title="Generated v3 project", source="Generated software fixture",
                           synthetic=True)
    return store, study["id"], dict(sources)


PORTABLE = {0, 1, 5}


def test_import_keeps_stripped_source_only_when_it_rebuilds_the_png(mixed_study):
    store, key, sources = mixed_study
    folder = store.images / key
    kept = {int(p.name.split(".")[0]) for p in folder.glob(f"*{PORTABLE_JPEG_SUFFIX}")}
    assert kept == PORTABLE
    for position in PORTABLE:
        stripped = (folder / f"{position}{PORTABLE_JPEG_SUFFIX}").read_bytes()
        assert normalize_image(stripped)[0] == (folder / f"{position}.png").read_bytes()
        assert b"PRIVATE" not in stripped and b"Exif" not in stripped
    assert b"PRIVATE" in sources["frame_0000.jpg"]


def test_v3_roundtrip_restores_identical_media_and_records(mixed_study, tmp_path):
    store, key, _ = mixed_study
    v2 = packages.export_project(store, key, tmp_path / "v2.zip", format_version=2)
    archive = tmp_path / "v3.zip"
    summary = packages.export_project(store, key, archive, format_version=3)
    assert summary == packages.inspect_project(archive)
    assert summary["format_version"] == 3 and summary["archive_bytes"] < v2["archive_bytes"]
    with zipfile.ZipFile(archive) as data:
        names = set(data.namelist())
        metadata = json.loads(data.read("project-v3.json"))
    assert {p["position"] for p in metadata["portable_images"]} == PORTABLE
    for position in range(6):
        portable = position in PORTABLE
        assert (f"images/{position}{PORTABLE_JPEG_SUFFIX}" in names) == portable
        assert (f"images/{position}.png" in names) != portable
        assert f"images/{position}.jpg" in names

    target = Store(tmp_path / "target")
    restored = packages.import_project(target, archive, summary["sha256"])["study"]["id"]
    assert normalized_snapshot(target, restored) == normalized_snapshot(store, key)
    for position in range(6):
        for suffix in (".png", ".jpg", PORTABLE_JPEG_SUFFIX):
            original = store.images / key / f"{position}{suffix}"
            copy = target.images / restored / f"{position}{suffix}"
            assert copy.exists() == original.exists()
            if original.exists():
                assert copy.read_bytes() == original.read_bytes()
    again = packages.export_project(target, restored, tmp_path / "again.zip", format_version=3)
    with zipfile.ZipFile(tmp_path / "again.zip") as data:
        assert set(data.namelist()) == names


@pytest.mark.parametrize("version", [1, 2])
def test_earlier_formats_are_unchanged(mixed_study, tmp_path, version):
    store, key, _ = mixed_study
    archive = tmp_path / f"v{version}.zip"
    packages.export_project(store, key, archive, format_version=version)
    manifest = packages.MANIFESTS[version]
    with zipfile.ZipFile(archive) as data:
        assert "portable_images" not in json.loads(data.read(manifest))
        assert not [n for n in data.namelist() if n.endswith(PORTABLE_JPEG_SUFFIX)]
        assert {n for n in data.namelist() if n.endswith(".png")} == {f"images/{p}.png" for p in range(6)}


def _rewrite(source, destination, change):
    with zipfile.ZipFile(source) as archive:
        entries = {entry.filename: archive.read(entry) for entry in archive.infolist()}
    manifest = next(name for name in entries if name.startswith("project"))
    metadata = json.loads(entries[manifest])
    change(metadata, entries)
    entries[manifest] = json.dumps(metadata).encode()
    with zipfile.ZipFile(destination, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)


def _swap_source(metadata, entries):
    # A different, internally consistent JPEG must still fail the PNG identity check.
    other = _jpeg(_textured(99))
    entries[f"images/0{PORTABLE_JPEG_SUFFIX}"] = other
    record = next(p for p in metadata["portable_images"] if p["position"] == 0)
    record.update(sha256=hashlib.sha256(other).hexdigest(), bytes=len(other))


def _drop_record(metadata, entries):
    metadata["portable_images"] = [p for p in metadata["portable_images"] if p["position"] != 0]


def _unlisted_v1(metadata, entries):
    metadata["portable_images"] = []


@pytest.mark.parametrize("fault", ["swapped-source", "changed-bytes", "missing-record", "duplicate-record",
                                   "out-of-range", "portable-in-v1", "two-manifests", "png-instead"])
def test_damaged_v3_projects_are_rejected_without_changes(mixed_study, tmp_path, fault):
    store, key, _ = mixed_study
    archive = tmp_path / "v3.zip"
    packages.export_project(store, key, archive, format_version=3)
    existing = workspace_identity(store)
    damaged = tmp_path / "damaged.zip"
    if fault == "swapped-source":
        _rewrite(archive, damaged, _swap_source)
    elif fault == "changed-bytes":
        _rewrite(archive, damaged, lambda m, e: e.update({f"images/1{PORTABLE_JPEG_SUFFIX}":
                                                          e[f"images/1{PORTABLE_JPEG_SUFFIX}"][:-3] + b"\xff\xd9\x00"}))
    elif fault == "missing-record":
        _rewrite(archive, damaged, _drop_record)
    elif fault == "duplicate-record":
        _rewrite(archive, damaged, lambda m, e: m["portable_images"].append(m["portable_images"][-1]))
    elif fault == "out-of-range":
        _rewrite(archive, damaged, lambda m, e: m["portable_images"].append({**m["portable_images"][-1], "position": 6}))
    elif fault == "portable-in-v1":
        packages.export_project(store, key, tmp_path / "v1.zip")
        _rewrite(tmp_path / "v1.zip", damaged, _unlisted_v1)
    elif fault == "two-manifests":
        _rewrite(archive, damaged, lambda m, e: e.update({"project.json": e["project-v3.json"]}))
    else:
        png = (store.images / key / "0.png").read_bytes()
        _rewrite(archive, damaged, lambda m, e: (e.pop(f"images/0{PORTABLE_JPEG_SUFFIX}"),
                                                 e.update({"images/0.png": png})))
    with pytest.raises(ValueError):
        packages.inspect_project(damaged)
    with pytest.raises(ValueError):
        packages.import_project(store, damaged)
    assert workspace_identity(store) == existing
    assert not list(store.root.glob(".import-*"))


def test_reopen_fails_clearly_when_this_machine_rebuilds_different_png(mixed_study, tmp_path, monkeypatch):
    store, key, _ = mixed_study
    archive = tmp_path / "v3.zip"
    packages.export_project(store, key, archive, format_version=3)
    target = Store(tmp_path / "target")
    real = packages.normalize_image
    monkeypatch.setattr(packages, "normalize_image",
                        lambda raw: (real(raw)[0] + b"\x00", *real(raw)[1:]))
    with pytest.raises(ValueError, match="size or SHA-256 differs"):
        packages.import_project(target, archive)
    with target.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM studies").fetchone()[0] == 0
    assert not list(target.root.glob(".import-*"))


def test_export_falls_back_to_png_when_workspace_source_no_longer_matches(mixed_study, tmp_path):
    store, key, _ = mixed_study
    (store.images / key / f"5{PORTABLE_JPEG_SUFFIX}").write_bytes(_jpeg(_textured(42)))
    archive = tmp_path / "v3.zip"
    packages.export_project(store, key, archive, format_version=3)
    with zipfile.ZipFile(archive) as data:
        assert "images/5.png" in data.namelist()
        assert {p["position"] for p in json.loads(data.read("project-v3.json"))["portable_images"]} == {0, 1}


def test_jfif_header_kept_only_without_embedded_thumbnail():
    from capsule_review.importer import _strip_jpeg_metadata
    plain = _jpeg(_textured(7))
    assert plain[2:4] == b"\xff\xe0" and _strip_jpeg_metadata(plain) == plain
    length = int.from_bytes(plain[4:6], "big")
    # Rewrite the JFIF header to declare a 1x1 thumbnail (3 RGB bytes) and drop it.
    header = bytearray(plain[2:4 + length])
    header[16:18] = b"\x01\x01"
    header += b"\x00\x00\x00"
    header[2:4] = (len(header) - 2).to_bytes(2, "big")
    with_thumbnail = plain[:2] + bytes(header) + plain[4 + length:]
    assert _strip_jpeg_metadata(with_thumbnail) == plain[:2] + plain[4 + length:]
