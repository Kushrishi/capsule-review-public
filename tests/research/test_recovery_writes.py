"""Generated local bytes only; no feature recovery or model execution."""
from pathlib import Path
import sys

import pytest

pytest.importorskip("numpy", reason="The recovery module imports optional NumPy")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import recover_frozen_mobilenet as recovery


def test_new_output_keeps_unrelated_fixed_temporary_file(tmp_path):
    target = tmp_path / "verified.bin"
    unrelated = tmp_path / "verified.bin.tmp"
    unrelated.write_bytes(b"another writer's staging file")
    recovery.safe_write_new(target, b"generated result")
    assert target.read_bytes() == b"generated result"
    assert unrelated.read_bytes() == b"another writer's staging file"
    assert sorted(p.name for p in tmp_path.iterdir()) == [target.name, unrelated.name]


@pytest.mark.parametrize("kind", ["file", "dangling_symlink"])
def test_existing_output_is_preserved(tmp_path, kind):
    target = tmp_path / "verified.bin"
    if kind == "file":
        target.write_bytes(b"existing result")
    else:
        target.symlink_to("missing-result.bin")
    with pytest.raises(FileExistsError):
        recovery.safe_write_new(target, b"new result")
    if kind == "file":
        assert target.read_bytes() == b"existing result"
    else:
        assert target.is_symlink() and target.readlink() == Path("missing-result.bin")
    assert [p.name for p in tmp_path.iterdir()] == [target.name]


def test_concurrent_output_wins_without_being_replaced(tmp_path, monkeypatch):
    target = tmp_path / "verified.bin"

    def race(operation):
        def publish(source, destination, *args, **kwargs):
            if Path(destination) == target:
                target.write_bytes(b"concurrent result")
            return operation(source, destination, *args, **kwargs)
        return publish

    monkeypatch.setattr(recovery.os, "replace", race(recovery.os.replace))
    monkeypatch.setattr(recovery.os, "link", race(recovery.os.link))
    with pytest.raises(FileExistsError):
        recovery.safe_write_new(target, b"generated result")
    assert target.read_bytes() == b"concurrent result"
    assert [p.name for p in tmp_path.iterdir()] == [target.name]


def test_write_failure_cleans_only_its_owned_staging_file(tmp_path, monkeypatch):
    target = tmp_path / "verified.bin"
    unrelated = tmp_path / "verified.bin.tmp"
    unrelated.write_bytes(b"unrelated work")

    def failed_sync(_descriptor):
        raise OSError("generated sync failure")

    monkeypatch.setattr(recovery.os, "fsync", failed_sync)
    with pytest.raises(OSError, match="generated sync failure"):
        recovery.safe_write_new(target, b"new result")
    assert unrelated.read_bytes() == b"unrelated work"
    assert not target.exists()
    assert [p.name for p in tmp_path.iterdir()] == [unrelated.name]
