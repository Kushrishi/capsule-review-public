"""Synthetic-data tests for scripts/vcebench_rerun.py. Tests that need VCEBench's own code run only inside
scripts/vcebench_sandbox.sh (`vcebench_sandbox.sh test`, which sets VCEBENCH=/vce); they are skipped elsewhere."""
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


# ---------- Amendment 1 ----------

def test_their_code_is_refused_outside_the_sandbox(tmp_path):
    if v.in_sandbox():
        pytest.skip("inside the sandbox")
    for path in (tmp_path, Path("/vce")):
        with pytest.raises(SystemExit, match="only inside"):
            v.their(path)


def _toy_model():
    torch = pytest.importorskip("torch")

    class Toy(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.proj = torch.nn.Linear(3 * 4 * 4, 6)
            self.tcn = torch.nn.Conv1d(6, 6, 3, padding=1)
            self.head = torch.nn.Linear(6, 5)

        def backbone(self, x):                       # (N, 3, 4, 4) -> (N, 6)
            return self.proj(x.flatten(1))

        def forward(self, clips):                    # (B, C, T, H, W), as SwinTinyTCN
            b, c, t = clips.shape[:3]
            f = self.backbone(clips.permute(0, 2, 1, 3, 4).reshape(b * t, c, *clips.shape[3:])).view(b, t, -1)
            return v.head_from_features(self, f)
    torch.manual_seed(0)
    return Toy().eval(), torch


def test_streamed_scoring_equals_whole_exam_scoring():
    model, torch = _toy_model()
    images = torch.randn(57, 3, 4, 4)
    with torch.no_grad():
        whole = v.logits_cached(model, images, 7)
        streamed = v.logits_stream(model, torch.device("cpu"), iter(images), 7)
        full = v.logits_full(model, images, 5)
        full_streamed = v.logits_full_stream(model, torch.device("cpu"), iter(images), len(images), 5)
    assert torch.allclose(whole, streamed, atol=1e-6)
    assert torch.allclose(full, full_streamed, atol=1e-6)
    assert torch.allclose(whole, full, atol=1e-5)           # the cache is the same arithmetic as full clips


def test_run_order_needs_the_same_checkpoint(tmp_path):
    rec = tmp_path / "gate.json"
    with pytest.raises(SystemExit, match="missing"):
        v.require_ckpt(rec, "abc", "The gate record")
    rec.write_text('{"ckpt_sha256": "other", "passed": true}')
    with pytest.raises(SystemExit, match="another checkpoint"):
        v.require_ckpt(rec, "abc", "The gate record")
    rec.write_text('{"ckpt_sha256": "abc", "passed": true}')
    assert v.require_ckpt(rec, "abc", "The gate record")["passed"]
    assert v.run_record(tmp_path / "PROBS") == tmp_path / "PROBS.run.json"   # beside the scores, not among them


def test_label_folder_must_be_exactly_1_to_60(tmp_path):
    for i in range(1, 61):
        (tmp_path / f"{i}.csv").write_text("frame,section\n")
    assert len(v.label_files_1_60(tmp_path)) == 60
    (tmp_path / "61.csv").write_text("frame,section\n")
    with pytest.raises(SystemExit):
        v.label_files_1_60(tmp_path)


def test_missing_frames_are_listed(tmp_path):
    pd = pytest.importorskip("pandas")
    (tmp_path / "1").mkdir()
    (tmp_path / "1" / "frame_000005.PNG").write_bytes(b"")
    index = pd.DataFrame({"video_id": [1, 1], "source_member": ["frame_000005.PNG", "frame_000010.PNG"]})
    assert v.missing_frames(index, tmp_path) == ["1/frame_000010.PNG"]


def test_checkpoints_load_with_weights_only_and_keep_the_previous(tmp_path):
    torch = pytest.importorskip("torch")
    rng = np.random.RandomState(3); rng.rand(5)
    st = v.np_state_to_lists(rng.get_state())
    path = tmp_path / "last.pt"
    v.save(path, step=1, np_rng=st, model={"w": torch.ones(2)})
    v.save(path, step=2, np_rng=st, model={"w": torch.ones(2)})
    got = torch.load(path, weights_only=True)
    assert got["step"] == 2 and torch.load(path.with_suffix(".prev"), weights_only=True)["step"] == 1
    v.save(path, step=3, np_rng=st, model={"w": torch.ones(2)})       # .prev is replaced, last.pt never missing
    assert torch.load(path.with_suffix(".prev"), weights_only=True)["step"] == 2
    back = np.random.RandomState(); back.set_state(v.np_state_from_lists(got["np_rng"]))
    assert back.rand() == rng.rand()


@needs_vce
def test_their_import_loads_no_timm_or_mm_packages():
    v.their(Path(VCE))
    loaded = {m.split(".")[0] for m in sys.modules}
    assert not loaded & {"timm", "mmengine", "mmcv", "mmaction", "mmpretrain"}


@needs_vce
def test_shards_and_their_dataset_on_a_tiny_synthetic_galar(tmp_path):
    """The shards step end to end with their builder, then one training clip through their dataset."""
    pd = pytest.importorskip("pandas")
    from PIL import Image
    labels, frames, out = tmp_path / "labels", tmp_path / "frames", tmp_path / "pack"
    labels.mkdir()
    rng = np.random.default_rng(0)
    sections = ["mouth"] * 4 + ["esophagus"] * 4 + ["stomach"] * 10 + ["small_intestine"] * 12 + ["colon"] * 10
    for vid in (1, 2):
        idx = [5 * k for k in range(len(sections))]
        pd.DataFrame({"frame": idx, "section": sections}).to_csv(labels / f"{vid}.csv", index=False)
        (frames / str(vid)).mkdir(parents=True)
        for i in idx:
            Image.fromarray((rng.random((64, 64, 3)) * 255).astype("uint8")).save(frames / str(vid) / f"frame_{i:06d}.PNG")
    rec = v.build_pack(Path(VCE), labels, frames, out, [1, 2], 80)
    assert rec["source"]["num_frames"] == 80
    with pytest.raises(SystemExit):
        v.build_pack(Path(VCE), labels, frames, out, [1, 2], 81)          # a wrong count is refused
    _, Dataset, Sampler, t2d = v.their(Path(VCE))
    ds = Dataset(target_manifest_csv=out / "metadata" / "train_target_manifest.csv",
                 context_block_root=out / "context_block_wds", mode="clip", split="train",
                 clip_len=8, temporal_stride=4, input_already_image_size="auto", task_type="multiclass",
                 class_column="section_id", max_open_archives=v.MAX_OPEN_ARCHIVES)
    assert len(ds) == 80 and ds.input_already_image_size is True
    item = ds[0]
    assert tuple(item["inputs"].shape) == (3, 8, 224, 224)
    sampler = Sampler(ds, batch_size=64, num_batches=3, seed=0)
    assert [len(b) for b in sampler] == [64, 64, 64]


# ---------- Amendment 2 ----------

def test_prepare_with_workers_matches_one_process(tmp_path):
    from PIL import Image
    import argparse
    src = tmp_path / "x" / "51"; src.mkdir(parents=True)
    rng = np.random.default_rng(1)
    for i in range(6):
        Image.fromarray((rng.random((96, 96, 3)) * 255).astype("uint8")).save(src / f"frame_{5 * i:06d}.PNG")
    for w, out in ((1, tmp_path / "o1"), (3, tmp_path / "o3")):
        v.prepare(argparse.Namespace(videos=["51"], extracted=tmp_path / "x", out=out, workers=w))
    assert (tmp_path / "o1" / "51.sha256").read_text() == (tmp_path / "o3" / "51.sha256").read_text()
    with pytest.raises(SystemExit):
        v.prepare(argparse.Namespace(videos=["61"], extracted=tmp_path / "x", out=tmp_path / "o1", workers=1))


def test_check_labels_against_the_split_file(tmp_path):
    import argparse
    pd = pytest.importorskip("pandas")
    vce, labels = tmp_path / "vce", tmp_path / "Labels"
    (vce / "splits").mkdir(parents=True); labels.mkdir()
    pd.DataFrame({"video_id": range(1, 61), "num_frames": [3] * 60}).to_csv(vce / "splits" / "galar_split_64_16.csv", index=False)
    for i in range(1, 61):
        pd.DataFrame({"frame": [0, 5, 10, 10], "section": ["mouth"] * 4}).to_csv(labels / f"{i}.csv", index=False)
    v.check_labels(argparse.Namespace(vcebench=vce, labels=labels))           # duplicates count once
    pd.DataFrame({"frame": [0, 5], "section": ["mouth"] * 2}).to_csv(labels / "7.csv", index=False)
    with pytest.raises(SystemExit):
        v.check_labels(argparse.Namespace(vcebench=vce, labels=labels))


def test_cap_gpu_passes_a_device_index(monkeypatch):
    """torch rejects torch.device("cuda") (no index) in set_per_process_memory_fraction; the first GPU run
    crashed on it (Amendment 5). The fake below is as strict as torch."""
    torch = pytest.importorskip("torch")
    seen = {}

    class Props:
        total_memory = 16e9

    def fraction(f, device=None):
        if not isinstance(device, int):
            raise ValueError("Expected a torch.device with a specified index or an integer")
        seen["fraction"], seen["device"] = f, device

    monkeypatch.setattr(torch.cuda, "current_device", lambda: 0)
    monkeypatch.setattr(torch.cuda, "get_device_properties", lambda d: Props())
    monkeypatch.setattr(torch.cuda, "set_per_process_memory_fraction", fraction)
    v.cap_gpu(torch.device("cuda"))
    assert seen == {"fraction": pytest.approx(v.GPU_LIMIT_GB / 16), "device": 0}
    v.cap_gpu(torch.device("cuda", 0))
    assert seen["device"] == 0
    v.cap_gpu(torch.device("cpu"))  # no-op


def test_analyse_output_accepts_numpy_scalars():
    import json
    out = {"passed": np.bool_(True), "auroc": np.float64(0.5), "n": np.int64(3)}
    assert json.loads(json.dumps(out, default=v._plain)) == {"passed": True, "auroc": 0.5, "n": 3}
    with pytest.raises(TypeError):
        json.dumps({"passed": np.bool_(True)})
