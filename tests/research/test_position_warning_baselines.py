import importlib.util
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("position_warning_baselines", ROOT / "scripts/position_warning_baselines.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


def scores(places, strength=4.):
    logits = np.eye(3)[places] * strength
    return logits - np.log(np.exp(logits).sum(1, keepdims=True))


def test_passes_agreeing_have_no_spread_and_disagreeing_do():
    same = np.stack([scores([0] * 50 + [1] * 100 + [2] * 50)] * len(base.PASSES))
    assert base.spread(same[base.ENSEMBLE]) == 0
    moved = same.copy()
    moved[base.ENSEMBLE[-1]] = scores([0] * 90 + [1] * 60 + [2] * 50)
    assert base.spread(moved[base.ENSEMBLE]) == pytest.approx(40 / 200)
    assert base.spread(moved[base.TTA]) == 0


def test_vague_images_raise_entropy_near_a_crossing():
    places = [0] * 100 + [1] * 200 + [2] * 100
    clear = np.stack([scores(places)] * len(base.PASSES))
    vague = clear.copy()
    vague[0, 280:320] = np.log(1 / 3)
    assert base.exam_signals(vague)["entropy_near"] > base.exam_signals(clear)["entropy_near"]
    assert base.exam_signals(clear)["certainty_check"] == pytest.approx(base.certainty(clear[0]))


def test_delong_and_holm():
    bad = np.array([True] * 5 + [False] * 20)
    x = np.r_[np.arange(5) + 20., np.arange(20.)]
    d, p = base.delong(bad, x, x)
    assert d == 0 and p == 1
    assert base.holm([.01, .04, .03]) == pytest.approx([.03, .06, .06])


def test_mcnemar_counts_only_discordant_misses():
    a = np.array([1, 1, 1, 1, 0], bool)
    assert base.mcnemar(a, a) == 1
    assert base.mcnemar(a, np.zeros(5, bool)) == pytest.approx(.125)


def test_plan_names_every_checkpoint_and_primary_signal():
    plan = (ROOT / "research/docs/POSITION_WARNING_BASELINES_LOCK_20261218.md").read_text(encoding="utf-8")
    for name, start in base.MODELS.items():
        assert name in plan and start in plan
    for name in base.PRIMARY:
        assert f"`{name}`" in plan


def test_posterior_matches_a_sum_over_every_split():
    rng = np.random.default_rng(5)
    logp = np.log(rng.dirichlet([1, 1, 1], 30))
    width = 3
    score = {(a, b): (logp[:a, 0].sum() + logp[a:b, 1].sum() + logp[b:, 2].sum()) / width
             for a in range(31) for b in range(a, 31)}
    top = max(score.values())
    weight = {k: np.exp(v - top) for k, v in score.items()}
    total = sum(weight.values())
    at = (5, 20)
    far = [sum(v for k, v in weight.items() if abs(k[i] - at[i]) > width) / total for i in (0, 1)]
    assert base.posterior_far(logp, at, width) == pytest.approx(max(far))


def test_risk_coverage_and_auprc():
    bad = np.array([True, False, True, False, False])
    doubt = np.array([5., 4., 3., 2., 1.])
    cov, risk = base.risk_coverage(bad, doubt)
    assert cov.tolist() == pytest.approx([1, .8, .6, .4, .2])
    assert risk.tolist() == pytest.approx([.4, .25, 1 / 3, 0, 0])
    assert base.auprc(bad, doubt) == pytest.approx((1 + 2 / 3) / 2)


def test_every_signal_has_a_cost():
    rows = base.exam_signals(np.stack([scores([0] * 50 + [1] * 100 + [2] * 50)] * len(base.PASSES)))
    assert set(rows) - {"certainty_check"} | {"warning"} == set(base.COST)
