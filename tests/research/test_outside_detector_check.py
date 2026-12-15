import hashlib
import json
from argparse import Namespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from scripts.outside_detector_check import BLEEDING, auroc, average_precision, kvasir, seeai  # noqa: E402


def make(tmp_path, rows):
    """rows: name -> (score, pixel hash, classes)"""
    labels = tmp_path / "labels"
    labels.mkdir()
    for name, (_, _, classes) in rows.items():
        (labels / f"{name}.txt").write_text("".join(f"{c} .5 .5 .1 .1\n" for c in classes))
    scores = tmp_path / "scores.json"
    scores.write_text(json.dumps({"checkpoint_sha256": "c", "undecodable": [],
                                  "images": {n: [s, h] for n, (s, h, _) in rows.items()}}))
    return Namespace(scores=scores, sha256=hashlib.sha256(scores.read_bytes()).hexdigest(),
                     labels=labels, out=tmp_path / "out.json")


def test_metrics_handle_ties():
    y, s = np.array([True, False, True, False]), np.array([.5, .5, .9, .1])
    assert auroc(y, s) == pytest.approx(.875)
    assert average_precision(y, s) == pytest.approx(.5 + .5 * 2 / 3)


def test_labels_join_after_hash_and_copies_count_once(tmp_path):
    rows = {f"p{i}": (.9, f"p{i}", [BLEEDING, 1]) for i in range(5)}
    rows |= {f"n{i}": (.1, f"n{i}", []) for i in range(6)}
    rows |= {"o": (.2, "o", [1]), "copy": (.9, "p0", [BLEEDING]),
             "clash_a": (.9, "x", [BLEEDING]), "clash_b": (.9, "x", [])}
    a = make(tmp_path, rows)
    seeai(a)
    got = json.loads(a.out.read_text())
    assert (got["images"], got["bleeding_images"], got["normal_images"]) == (12, 5, 6)
    assert (got["exact_copies_dropped"], got["conflicting_copies_removed"]) == (1, 2)
    assert got["primary"]["auroc"] == 1 and got["primary"]["wording"] == "ranking carried over"
    with pytest.raises(FileExistsError):
        seeai(a)


def test_changed_scores_and_unknown_classes_are_refused(tmp_path):
    a = make(tmp_path, {"p": (.9, "p", [BLEEDING]), "n": (.1, "n", [12])})
    with pytest.raises(SystemExit, match="Unknown class"):
        seeai(a)
    a.scores.write_text(a.scores.read_text() + " ")
    with pytest.raises(SystemExit, match="recorded hash"):
        seeai(a)


def test_kvasir_keeps_videos_apart(tmp_path):
    images = {"blood_fresh__a_1": [.9, "1"], "ulcer__a_1": [.9, "1"], "blood_fresh__b_1": [.2, "2"],
              "normal__a_2": [.1, "3"], "normal__c_1": [.5, "4"], "blood_hematin__d_1": [.8, "5"]}
    scores = tmp_path / "scores.json"
    scores.write_text(json.dumps({"checkpoint_sha256": "c", "undecodable": [], "images": images}))
    a = Namespace(scores=scores, sha256=hashlib.sha256(scores.read_bytes()).hexdigest(), out=tmp_path / "out.json")
    kvasir(a)
    got = json.loads(a.out.read_text())
    assert (got["images"], got["videos"], got["hematin"]["positives"]) == (5, 4, 1)
    first, second = sorted(v["against_all_negatives"]["auroc"] for v in got["fresh_blood_videos"])
    assert (first, second) == (.5, 1)
    assert [v["inside_the_video"] for v in got["fresh_blood_videos"]].count(None) == 1
