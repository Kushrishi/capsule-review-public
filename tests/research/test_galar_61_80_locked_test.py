"""Synthetic checks of the locked-test runner: no Galar data is used."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import galar_61_80_locked_test as runner  # noqa: E402


def make(tmp_path, monkeypatch, step):
    """Exam 1 has two blood runs and one unknown label; exam 2 has none."""
    labels, cache, work = tmp_path / "labels.zip", tmp_path / "cache", tmp_path / "work"
    with zipfile.ZipFile(labels, "w") as z:
        for exam in (1, 2):
            blood = {i: "0" for i in range(0, 400 * step, step)}
            if exam == 1:
                blood.update({50: "1", 55: "1", 800 if step == 5 else 300: "1", 100: ""})
            z.writestr(f"{exam}.csv", "frame,blood\n" + "".join(f"{f},{b}\n" for f, b in blood.items()))
            (cache / str(exam)).mkdir(parents=True)
            for f in blood:
                (cache / str(exam) / f"frame_{f:06d}.jpg").touch()
    monkeypatch.setattr(runner, "LABEL_SHA", hashlib.sha256(labels.read_bytes()).hexdigest())
    return argparse.Namespace(labels_zip=labels, cache=cache, work=work, rehearsal="1-2")


def fake_scores(a):
    frames = json.loads((a.work / "eligible.json").read_text())["frames"]
    exams = {e: {"frames": f, "scores": [.9 if e == "1" and x in (50, 55) else .1 for x in f],
                 "image_sha256": [hashlib.sha256(f"{e}/{x}".encode()).hexdigest() for x in f]}
             for e, f in frames.items()}
    (a.work / "scores.json").write_text(json.dumps({"checkpoint_sha256": "0" * 64, "exams": exams}))


@pytest.mark.parametrize("step", [5, 1])
def test_full_rehearsal_runs_once_and_only_with_its_seal(tmp_path, monkeypatch, step):
    a = make(tmp_path, monkeypatch, step)
    runner.eligible(a)
    saved = json.loads((a.work / "eligible.json").read_text())
    assert all(f % 5 == 0 for f in saved["frames"]["1"]) and 100 not in saved["frames"]["1"]
    assert "polarity" not in json.dumps(saved) and saved["public"]["1"]["unknown"] == 1
    fake_scores(a)
    runner.seal(a)

    original = (a.work / "scores.json").read_text()
    changed = json.loads(original)
    changed["exams"]["2"]["scores"][0] = .5
    (a.work / "scores.json").write_text(json.dumps(changed))
    with pytest.raises(SystemExit, match="published seal"):
        runner.evaluate(a)
    assert not (a.work / "aggregate.json").exists()

    (a.work / "scores.json").write_text(original)
    runner.evaluate(a)
    result = json.loads((a.work / "aggregate.json").read_text())
    assert result["primary"]["examinations_with_positives"] == 1
    assert result["primary"]["decision"] == "underpowered, descriptive only"
    assert result["examinations"]["1"]["positive_annotation_runs"] == 2
    assert result["examinations"]["2"]["detector_quality"]["auroc"] is None
    with pytest.raises(SystemExit, match="runs once"):
        runner.evaluate(a)


def test_rehearsal_cannot_reach_the_test_examinations():
    with pytest.raises(SystemExit):
        runner.cohort(argparse.Namespace(rehearsal="60-61"))
    assert runner.cohort(argparse.Namespace(rehearsal=None)) == tuple(range(61, 81))


def test_statistics():
    assert runner.sign_flip_p([1, 1, 1, 1, 1]) == 1 / 32
    assert runner.sign_flip_p([0, .3, .4, 0, 0, .2]) == 1 / 8
    assert runner.auroc_ap([True, False, False], [.9, .1, .2]) == (1, 1)
    assert runner.auroc_ap([True, False], [.5, .5]) == (.5, .5)


def test_stride_rule():
    assert runner.stride_rule(list(range(0, 500, 5)))[1] == list(range(0, 500, 5))
    assert runner.stride_rule(list(range(500)))[1] == list(range(0, 500, 5))
    assert runner.stride_rule(list(range(0, 500, 3)))[1] == []
