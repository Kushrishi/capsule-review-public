"""Synthetic-data tests for scripts/vcebench_rerun.py. Tests that need VCEBench's own code run only when
VCEBENCH points at a checkout of commit 7f55c35 (they are skipped in CI)."""
import os
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import vcebench_rerun as v  # noqa: E402

VCE = os.environ.get("VCEBENCH")
needs_vce = pytest.mark.skipif(not VCE, reason="VCEBENCH checkout not given")


def test_schedule_length_and_shape():
    assert v.total_steps(3_278_984) == 102_469
    t = 102_469
    assert v.lr_factor(0, t) == pytest.approx(1 / 4465)
    assert v.lr_factor(4464, t) == pytest.approx(1.0)
    assert v.lr_factor(4465, t) == pytest.approx(1.0)
    assert v.lr_factor(t - 1, t) == pytest.approx(0.0, abs=1e-8)


def test_micro_batches_split_in_order_with_fixed_seeds():
    batch = list(range(100, 164))
    parts = v.micro_batches(batch, step=7)
    assert len(parts) == 4 and all(len(p) == 16 for p in parts)
    assert [i for p in parts for i, _ in p] == batch
    assert parts == v.micro_batches(batch, step=7)
    assert parts != v.micro_batches(batch, step=8)
    with pytest.raises(ValueError):
        v.micro_batches(batch[:63], step=0)


class FakeSampler:
    """Same contract as theirs: deterministic per instance, a fresh permutation stream per __iter__."""

    def __init__(self, n, num_batches, seed=0):
        self.n, self.num_batches, self.seed, self._iter_count = n, num_batches, seed, 0

    def __iter__(self):
        rng = np.random.default_rng(self.seed + 104729 * self._iter_count)
        self._iter_count += 1
        for _ in range(self.num_batches):
            yield rng.integers(0, self.n, 64).tolist()


def test_resume_gives_the_uninterrupted_order():
    full = [mb for _, b in v.batches_from(FakeSampler(1000, 10), 0) for mb in v.micro_batches(b, _)]
    first = list(v.MicroBatches(FakeSampler(1000, 10), 0))
    assert first == full
    resumed = list(v.MicroBatches(FakeSampler(1000, 10), 6))     # a new process after a crash at step 6
    assert resumed == full[6 * 4:]


def test_five_to_three_sums_upper_classes():
    z = np.array([[0., 0., 0., 0., 0.], [10., -10., -10., -10., -10.]])
    out = v.to_three(z)
    assert np.allclose(np.exp(out[0]), [0.6, 0.2, 0.2])
    assert out[1, 0] == pytest.approx(0, abs=1e-6) and out[1, 1] == pytest.approx(v.FLOOR)


def test_clip_index_clamps_at_the_ends():
    idx = v.clip_index(30)
    assert idx[0].tolist() == [0, 0, 0, 0, 0, 4, 8, 12]
    assert idx[20].tolist() == [4, 8, 12, 16, 20, 24, 28, 29]
    assert (idx[:, 4] == np.arange(30)).all()


def test_readings():
    assert v.reading(0.55, 0.8).startswith("ranked")
    assert v.reading(0.45, 0.7) == "not shown"
    assert v.reading(0.2, 0.45) == "worse than chance"
    assert v.q2_reading(1.2, 2.0) == "ours higher"
    assert v.q2_reading(-2.0, -1.2) == "theirs higher"
    assert v.q2_reading(-0.4, 0.8) == "no meaningful difference (within 1 point)"
    assert v.q2_reading(0.2, 0.9) == "no meaningful difference (within 1 point)"
    assert v.q2_reading(-0.5, 1.5) == "no difference shown"


def test_q1_counts_only_below_15_and_low_precision_below_25():
    rng = np.random.default_rng(0)
    kappa = rng.uniform(0, 5, 300)
    bad = np.zeros(300, bool); bad[:14] = True
    assert v.q1(bad, kappa)["verdict"].startswith("counts only")
    bad[:20] = True
    kappa[bad] -= 3
    out = v.q1(bad, kappa)
    assert out["precision"] == "low precision" and out["ci95"][0] > 0.5


def test_delong_ci_contains_the_difference():
    rng = np.random.default_rng(1)
    bad = rng.random(200) < .15
    x, y = rng.random(200) + bad, rng.random(200) + .3 * bad
    d, lo, hi = v.delong_ci(bad, x, y)
    assert lo < d < hi and d == pytest.approx(v.auroc(bad, x) - v.auroc(bad, y))


def test_ri_transform_shape():
    from PIL import Image
    import io
    buf = io.BytesIO(); Image.new("RGB", (576, 576), (120, 60, 30)).save(buf, format="PNG")
    x = v.ri_transform(buf.getvalue())
    assert tuple(x.shape) == (3, 224, 224)


@needs_vce
def test_cached_features_equal_full_clips_in_fp32():
    torch = pytest.importorskip("torch")
    SwinTinyTCN, *_ = v.their(Path(VCE))
    torch.manual_seed(0)
    model = v.build(SwinTinyTCN, pretrained=False).eval()
    images = torch.randn(20, 3, 64, 64)
    with torch.no_grad():
        a, b = v.logits_cached(model, images, 8), v.logits_full(model, images, 4)
    assert (a - b).abs().max() < 1e-3 and (a.argmax(1) == b.argmax(1)).all()


@needs_vce
def test_lr_matches_their_scheduler():
    torch = pytest.importorskip("torch")
    *_, t2d = v.their(Path(VCE))
    total = 1000
    cfg = {"optim_wrapper": {"optimizer": {"type": "AdamW", "lr": 1e-4, "weight_decay": 0.05}},
           "scheduler": {"type": "linear_warmup_cosine"}, "total_steps": total, "warmup_steps": 100}
    opt, sched = t2d._build_optimizer_and_scheduler(cfg, torch.nn.Linear(2, 2))
    for s in (0, 50, 99, 100, 500, 999):
        assert sched.lr_lambdas[0](s) == pytest.approx(v.lr_factor(s, total, 100))


@needs_vce
def test_class_weights_are_theirs():
    pd = pytest.importorskip("pandas")
    *_, t2d = v.their(Path(VCE))

    class D:
        df = pd.DataFrame({"section_id": [0] * 10 + [2] * 500 + [3] * 2000 + [4] * 490})
    w = t2d._auto_multiclass_class_weight(D, class_column="section_id", num_classes=5)
    n = 3000
    expect = [min(max(n / (5 * max(c, 1)), .1), 20.) for c in (10, 0, 500, 2000, 490)]
    assert w == pytest.approx(expect)


def test_gate_needs_more_than_the_fixed_guess():
    rng = np.random.default_rng(2)
    labels, good, bad = {}, {}, {}
    for k in range(10):
        n = 400
        a, b = int(rng.integers(30, 80)), int(rng.integers(250, 350))
        y = np.r_[np.zeros(a, int), np.ones(b - a, int), 2 * np.ones(n - b, int)]
        labels[str(k)] = y.tolist()
        lp = np.full((n, 3), np.log(0.05)); lp[np.arange(n), y] = np.log(0.9)
        good[str(k)] = lp
        bad[str(k)] = np.full((n, 3), np.log(1 / 3)) + np.r_[[0., 0., 1e-3]]   # always colon
    g = v.gate_result(good, labels)
    assert g["passed"] and g["mean_agreement"] == pytest.approx(1.0)
    assert not v.gate_result(bad, labels)["passed"]
    assert g["fixed_guess"] < g["mean_agreement"]


def test_regions_follow_the_decoder():
    lp = np.log(np.array([[.9, .05, .05]] * 5 + [[.05, .9, .05]] * 10 + [[.05, .05, .9]] * 5))
    assert v.regions(lp).tolist() == [0] * 5 + [1] * 10 + [2] * 5


def test_pause_file_is_consumed_once(tmp_path):
    assert not v.stop_requested(tmp_path)
    (tmp_path / "PAUSE").write_text("")
    assert v.stop_requested(tmp_path)
    assert not (tmp_path / "PAUSE").exists() and not v.stop_requested(tmp_path)


def test_downscale_is_224_lossless_and_idempotent(tmp_path):
    from PIL import Image
    src = tmp_path / "frame_000001.PNG"
    Image.fromarray((np.random.default_rng(0).random((576, 576, 3)) * 255).astype("uint8")).save(src)
    out = tmp_path / "out.PNG"
    v.downscale(src, out)
    with Image.open(out) as a, Image.open(src) as b:
        ref = b.convert("RGB").resize((224, 224), resample=Image.Resampling.LANCZOS)
        assert a.size == (224, 224) and np.array_equal(np.asarray(a), np.asarray(ref))
    again = tmp_path / "again.PNG"
    v.downscale(out, again)                       # already 224: no second resize
    with Image.open(out) as a, Image.open(again) as b:
        assert np.array_equal(np.asarray(a), np.asarray(b))
