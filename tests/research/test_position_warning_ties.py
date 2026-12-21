import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import position_warning_baselines as frozen  # noqa: E402
import position_warning_ties as ties  # noqa: E402


def test_no_ties_matches_frozen_step():
    rng = np.random.default_rng(1)
    bad = rng.random(200) < .15
    doubt = rng.random(200)
    assert np.allclose(ties.risk_coverage(bad, doubt)[1], frozen.risk_coverage(bad, doubt)[1])
    assert np.isclose(ties.auprc(bad, doubt), frozen.auprc(bad, doubt))
    assert ties.caught(bad, doubt, 30) == (frozen.top(doubt, 30) & bad).sum()
    assert ties.ties(doubt) == 0


def test_ties_give_the_average_over_random_orders():
    rng = np.random.default_rng(2)
    bad = rng.random(60) < .3
    doubt = rng.integers(0, 6, 60).astype(float)            # heavy ties
    sims, hits = [], []
    for _ in range(4000):
        p = rng.permutation(60)                              # random order within ties via the stable sort
        sims.append(frozen.risk_coverage(bad[p], doubt[p])[1].mean())
        hits.append((frozen.top(doubt[p], 20) & bad[p]).sum())
    assert abs(ties.aurc(bad, doubt) - np.mean(sims)) < 2e-3
    assert abs(ties.caught(bad, doubt, 20) - np.mean(hits)) < .1


def test_order_no_longer_matters():
    bad = np.array([1, 0, 0, 1, 0, 0, 0, 1], bool)
    doubt = np.array([1., 1., 1., 1., 0., 0., 0., 0.])
    p = np.array([1, 2, 0, 3, 5, 7, 4, 6])
    assert np.isclose(ties.aurc(bad, doubt), ties.aurc(bad[p], doubt[p]))
    assert np.isclose(ties.auprc(bad, doubt), ties.auprc(bad[p], doubt[p]))
    assert ties.ties(doubt) == 8
