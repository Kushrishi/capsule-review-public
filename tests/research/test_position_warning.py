import importlib.util
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("position_warning", ROOT / "scripts/position_warning.py")
warning = importlib.util.module_from_spec(spec)
spec.loader.exec_module(warning)


def scores(places, strength=4.):
    logits = np.eye(3)[places] * strength
    return logits - np.log(np.exp(logits).sum(1, keepdims=True))


def test_clear_crossings_are_more_certain_than_vague_ones():
    places = [0] * 100 + [1] * 200 + [2] * 100
    assert warning.best(scores(places))[:2] == (100, 300)
    clear, vague = warning.certainty(scores(places)), warning.certainty(scores(places, .5))
    assert clear > warning.CUTOFF > vague


def test_certainty_matches_a_search_over_every_split():
    rng = np.random.default_rng(3)
    logp = np.log(rng.dirichlet([1, 1, 1], 40))
    total = {(a, b): logp[:a, 0].sum() + logp[a:b, 1].sum() + logp[b:, 2].sum() for a in range(41) for b in range(a, 41)}
    top = max(total, key=total.get)
    moved = [max(v for k, v in total.items() if abs(k[i] - top[i]) > 2) for i in (0, 1)]
    assert warning.certainty(logp) == pytest.approx((total[top] - max(moved)) / 2)


def test_bar_needs_both_halves():
    bad = np.array([True] * 3 + [False] * 6)
    doubt = np.arange(9)[::-1].astype(float)
    passing = np.array([1, 1, 0, 1, 1, 0, 0, 0, 0], bool)
    assert warning.summary(bad, passing, doubt)["decision"] == "passes"
    assert warning.summary(bad, np.array([1, 0, 0, 0, 0, 0, 0, 0, 0], bool), doubt)["decision"] == "fails"
    assert warning.summary(bad, np.ones(9, bool), doubt)["decision"] == "fails"


def test_plan_states_the_cutoff():
    plan = (ROOT / "research/docs/GUT_POSITION_WARNING_LOCK_20261216.md").read_text(encoding="utf-8")
    assert f"**below {warning.CUTOFF}**" in plan
