import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("published_rank", ROOT / "scripts/rhode_island_published_rank.py")
rank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rank)


def test_esophagus_is_wrong_when_conservative_and_right_when_merged():
    # esophagus, stomach x2, small bowel x2, colon, unknown; model: 3 upper, 2 small bowel, 2 colon
    y4 = np.array([0, 1, 1, 2, 2, 3, -1])
    place = rank.placements(7, (3, 5))
    got = rank.score_exam(y4, place)
    assert got == {"images": 6, "esophagus": 1, "correct_conservative": 5, "correct_merged": 6}


def test_rank_uses_conservative_low_and_merged_high():
    assert rank.rank(0.981, 0.99, 0.9804) == "above"
    assert rank.rank(0.95, 0.97, 0.971) == "below"
    assert rank.rank(0.96, 0.99, 0.971) == "no difference shown"


def test_werner_needs_both_forms_to_agree():
    def form(w):
        return {"rank": {"charoen_2022": "above", "werner_2023": w}}

    agree = {"pooled_images": form("below"), "mean_over_examinations": form("below")}
    split = {"pooled_images": form("below"), "mean_over_examinations": form("no difference shown")}
    assert rank.decision(agree) == {"charoen_2022": "above", "werner_2023": "below"}
    assert rank.decision(split)["werner_2023"] == "no difference shown"


def test_summary_intervals_cover_values():
    rows = [{"images": 100, "correct_conservative": 96 + i % 3, "correct_merged": 98 + i % 2} for i in range(30)]
    out = rank.summarize(rows)
    for form in ("pooled_images", "mean_over_examinations"):
        for kind in ("conservative", "merged_upper_tract"):
            low, high = out[form][kind]["interval_95"]
            assert low <= out[form][kind]["value"] <= high


def test_exams_reads_bundles_and_single_studies(tmp_path):
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("s7/2_stomach/image-00001.png", b"x")
    with zipfile.ZipFile(tmp_path / "001-025.zip", "w") as outer:
        outer.writestr("bundle/s7.zip", inner.getvalue())
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "s9.zip").write_bytes(inner.getvalue())
    assert [name for name, _ in rank.exams(tmp_path)] == ["s7", "s9"]
