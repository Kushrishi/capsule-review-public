import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("rhode_island_position", ROOT / "scripts/rhode_island_position.py")
rhode = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rhode)


def archive(names):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name in names:
            z.writestr(name, b"x")
    return zipfile.ZipFile(data)


def test_images_follow_number_not_folder():
    found = rhode.images(archive(["s1/4_colon/image-00002.png", "s1/2_stomach/image-00010.png", "s1/notes.txt"]))
    assert [(number, folder) for number, _, folder in found] == [(2, "4_colon"), (10, "2_stomach")]


def test_repeated_image_number_stops():
    with pytest.raises(SystemExit):
        rhode.images(archive(["s1/4_colon/image-00002.png", "s1/2_stomach/image-00002.png"]))


def test_draw_matches_the_plan():
    plan = (ROOT / "research/docs/RHODE_ISLAND_POSITION_LOCK_20261216.md").read_text(encoding="utf-8")
    assert rhode.MODEL in plan
    assert all(f"| {name} |" in plan for name in rhode.chosen())
    assert "276-300" not in rhode.BUNDLES


def test_sign_flip_is_one_sided():
    gain = np.full(12, .1)
    assert rhode.sign_flip(gain, 20_000) < .01
    assert rhode.sign_flip(-gain, 20_000) == 1
