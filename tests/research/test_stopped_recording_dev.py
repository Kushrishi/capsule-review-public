import importlib.util
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("stopped_recording_dev", ROOT / "scripts/stopped_recording_dev.py")
dev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dev)


def scores(places, strength=4.):
    logits = np.eye(3)[places] * strength
    return logits - np.log(np.exp(logits).sum(1, keepdims=True))


def test_evidence_matches_a_search_over_every_path():
    lp = np.log(np.random.default_rng(3).dirichlet([1, 1, 1], 40))
    total = {(a, b): lp[:a, 0].sum() + lp[a:b, 1].sum() + lp[b:, 2].sum() for a in range(41) for b in range(a, 41)}
    want = max(v for (_, b), v in total.items() if b < 40) - max(v for (_, b), v in total.items() if b == 40)
    assert dev.evidence(lp) == pytest.approx(want / 2)


def test_a_stopped_recording_is_told_from_a_finished_one():
    places = np.array([0] * 100 + [1] * 200 + [2] * 100)
    assert dev.evidence(scores(places)) > 0 > dev.evidence(scores(places[:300]))
    assert dev.smoothed_reached(scores(places)) and not dev.smoothed_reached(scores(places[:300]))


def test_every_made_stop_holds_no_colon_and_every_finished_one_does():
    y = np.array([0] * 30 + [1] * 50 + [2] * 40)
    for u in (0., .5, .9999):
        n = dev.lengths(y, u)
        assert 30 < n["random_stop"] <= n["hardest_stop"] == 80
        assert not (y[:n["hardest_stop"]] == 2).any()
        assert 80 < n["short_colon"] < n["finished"] == 120


def test_marks_and_answers():
    low, high = dev.marks(np.arange(-99., 1.), np.arange(-5., 95.))
    assert (low, high) == (-4., -2.)
    assert [dev.answer(e, low, high) for e in (-9., -3., 5.)] == ["not_reached", "cant_tell", "reached"]
    assert len(set(dev.marks(np.arange(-100., 0.), np.arange(10., 110.)))) == 1


def test_a_right_proposal_takes_two_looks_and_every_place_is_found():
    flat = np.ones(65) / 65
    assert dev.looks(20, 64, flat, 20) == 2
    for truth in range(65):
        assert dev.looks(truth, 64, flat, None) <= 7
        assert dev.looks(truth, 64, flat, 20) <= 9
