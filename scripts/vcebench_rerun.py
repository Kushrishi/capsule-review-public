#!/usr/bin/env python3
"""Exploratory: our training of VCEBench's Swin-Tiny TCN on Galar 1-60, an implementation stop gate on those same
(in-sample) exams, a reported run on the 100 Rhode Island development exams, then one scoring of the 321 Rhode
Island test exams, read by the locked warning. Galar 61-80 section labels stay unused (AGENTS.md).

Plan: research/docs/VCEBENCH_SECOND_NETWORK_PLAN_20261224.md (frozen with this file).
Amendment 1 (24 Dec 2026, before any download, training or scoring): research/docs/VCEBENCH_SECOND_NETWORK_AMENDMENT1_20261224.md.
Method code is VCEBench's own (github.com/Lottie-641/VCEBench, MIT, commit 7f55c35), imported unchanged
from --vcebench. Only the training loop, resume, inference cache and analysis are ours.

Every step that imports their code runs only inside scripts/vcebench_sandbox.sh (their() refuses otherwise).
The only safe pause is `touch RUN/PAUSE` (train only); a signal to the sandbox kills the run without a checkpoint.

    python scripts/vcebench_rerun.py split --vcebench VCE --out split.csv
    python scripts/vcebench_rerun.py shards --vcebench VCE --labels LABELS_1_60 --frames PREPARED --out GALARPACK
    python scripts/vcebench_rerun.py train --vcebench VCE --anchors A --context C --out RUN
    python scripts/vcebench_rerun.py check-cache --vcebench VCE --anchors A_TRAIN --context C --ckpt RUN/final.pt --out cache.json
    python scripts/vcebench_rerun.py gate --vcebench VCE --manifest GALARPACK/metadata/train_frame_manifest.csv --root GALARPACK --ckpt RUN/final.pt --out gate.json
    python scripts/vcebench_rerun.py score-ri --set dev --gate gate.json --cache-check cache.json --vcebench VCE --bundles DIR --ckpt RUN/final.pt --out DEVPROBS
    python scripts/vcebench_rerun.py dev-report --probs DEVPROBS --bundles DIR --out dev.json
    python scripts/vcebench_rerun.py score-ri --set test --gate gate.json --cache-check cache.json --dev-report dev.json --vcebench VCE --bundles DIR --ckpt RUN/final.pt --out PROBS
    (then position_warning.py warn / evaluate on PROBS, unchanged)
    python scripts/vcebench_rerun.py analyse --probs PROBS --evaluated out.json --ours LOCKED_RESULT --out analysis.json

`score-ri` reads image order only, never the section folder names.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

VCEBENCH_COMMIT = "7f55c3518497076917efb88f1dac2e734af318e7"
SWIN_T_SHA256 = "704ceda373461b0a224fcdddd75cd2a5e9f8064512ed47adbddef7f343fd147b"
CONFIG = {
    "train_videos": list(range(1, 61)),
    "num_classes": 5, "clip_len": 8, "temporal_stride": 4,
    "offsets": [-16, -12, -8, -4, 0, 4, 8, 12],
    "effective_batch": 64, "micro_batch": 16, "passes": 2,
    "warmup_steps": 4465, "lr": 1e-4, "weight_decay": 0.05, "betas": [0.9, 0.999],
    "min_class_weight": 0.1, "max_class_weight": 20.0,
    "hidden_dim": 512, "dropout": 0.2, "seed": 0, "checkpoints": 16,
    "train_precision": "bf16-autocast", "inference_precision": "fp32-no-tf32",
    "image_size": 224, "jpeg_quality": 90, "max_train_hours": 36.0,
    "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225],
}
ACCUM = CONFIG["effective_batch"] // CONFIG["micro_batch"]
UPPER = 3                         # mouth, esophagus, stomach -> upper; then small intestine, colon
GATE_PASS = 0.90                  # in-sample Galar 1-60; Galar fixed guess was 0.683-0.727 (GUT_POSITION docs)
DEV_RESULT = Path(__file__).resolve().parents[1] / "research/experiments/rhode-island-position/result.json"
FLOOR = np.log(1e-6)              # the locked floor (position_warning.FLOOR)
GALAR_1_60_FRAMES = 3_278_984     # annotated frames of Galar 1-60 (their split file)
GPU_LIMIT_GB = 14.0               # desktop limit, shared with gaming and TrueMargin
MAX_OPEN_ARCHIVES = 700           # their scripts/common.sh value; speed only, no effect on results


def in_sandbox() -> bool:
    """True only inside scripts/vcebench_sandbox.sh: /vce mounted, tmpfs home, no /mnt (Windows drives), no /run."""
    return (Path("/vce").is_dir() and Path("/home/sandbox").is_dir()
            and not Path("/mnt").exists() and not Path("/run").exists())


def their(vce: Path):
    """Put VCEBench on the path and return the pieces used unchanged. Refuses outside the sandbox."""
    if Path(vce) != Path("/vce") or not in_sandbox():
        raise SystemExit("VCEBench code is imported only inside scripts/vcebench_sandbox.sh.")
    for p in (vce, vce / "tools" / "pipeline"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from vcebench.models.pathology_temporal import SwinTinyTCN
    from vcebench.datasets.galar_context_block import GalarContextBlockDataset
    from vcebench.datasets.pathology_samplers import PathologyShuffledNoReplacementBatchSampler
    import train_galar_2d
    from PIL import ImageFile
    ImageFile.LOAD_TRUNCATED_IMAGES = False      # their galar_tar_io.py sets True at import: damaged images must fail
    return SwinTinyTCN, GalarContextBlockDataset, PathologyShuffledNoReplacementBatchSampler, train_galar_2d


def cap_gpu(dev) -> None:
    """Keep this process under the 14 GB GPU limit (an out-of-memory error, not a slowdown, if exceeded)."""
    import torch
    if dev.type == "cuda":
        # set_per_process_memory_fraction needs a device index; torch.device("cuda") has none (Amendment 5).
        index = dev.index if dev.index is not None else torch.cuda.current_device()
        total = torch.cuda.get_device_properties(index).total_memory / 1e9
        torch.cuda.set_per_process_memory_fraction(min(1.0, GPU_LIMIT_GB / total), index)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def peak_rss_gb() -> float:
    """Peak resident memory of this process plus its largest finished child. Running data workers are not
    counted, so this is a lower bound and is not evidence for the 4 GB target."""
    import resource
    kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss + resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return kb / 1e6


# ---------- schedule, batches, resume (pure; tested on synthetic data) ----------

def total_steps(n_anchors: int) -> int:
    """Two passes over every training anchor at the effective batch (their NUM_PASSES=2 protocol)."""
    return math.ceil(CONFIG["passes"] * n_anchors / CONFIG["effective_batch"])


def lr_factor(step: int, total: int, warmup: int = CONFIG["warmup_steps"]) -> float:
    """Their linear_warmup_cosine (train_galar_2d.py:2096-2101), copied as a formula and tested against it."""
    if warmup > 0 and step < warmup:
        return float(step + 1) / float(warmup)
    progress = min(1.0, max(0.0, float(step - warmup) / float(max(1, total - warmup))))
    return float(0.5 * (1.0 + math.cos(math.pi * progress)))


def sample_seed(step: int, part: int, slot: int) -> int:
    """Seed for one sample's random draws (the clip flip), fixed by position so a resumed run repeats it."""
    return (CONFIG["seed"] * 1_000_003 + step * 64 + part * 16 + slot) % (2 ** 31 - 1)


def micro_batches(batch: list[int], step: int) -> list[list[tuple[int, int]]]:
    """Split one effective batch of 64 indices into 4 micro-batches of (index, seed)."""
    if len(batch) != CONFIG["effective_batch"]:
        raise ValueError("The sampler must yield batches of the effective size.")
    m = CONFIG["micro_batch"]
    return [[(i, sample_seed(step, p, k)) for k, i in enumerate(batch[p * m:(p + 1) * m])] for p in range(ACCUM)]


def batches_from(sampler, start: int):
    """Their sampler's batches from optimiser step `start` on. The sampler is deterministic in its seed and
    restarts its permutation on each iteration, so skipping reproduces the uninterrupted order."""
    for step, batch in enumerate(iter(sampler)):
        if step >= start:
            yield step, list(batch)


class MicroBatches:
    """Batch sampler for the DataLoader: their effective batches from `start`, as micro-batches of (index, seed)."""

    def __init__(self, sampler, start: int):
        self.sampler, self.start = sampler, start

    def __iter__(self):
        for step, batch in batches_from(self.sampler, self.start):
            yield from micro_batches(batch, step)

    def __len__(self):
        return (self.sampler.num_batches - self.start) * ACCUM


def collate(items):
    import torch
    return torch.stack([it["inputs"] for it in items]), torch.stack([it["labels"] for it in items])


class Seeded:
    """Wrap their dataset: set torch's seed per sample, then call it unchanged."""

    def __init__(self, base):
        self.base = base

    def __len__(self):
        return len(self.base)

    def __getitem__(self, item):
        import torch
        index, seed = item
        torch.manual_seed(seed)
        return self.base[index]


# ---------- class mapping and clips ----------

def to_three(logits5) -> np.ndarray:
    """Softmax over their five classes, sum the first three, log with the locked floor."""
    z = np.asarray(logits5, dtype=np.float64)
    p = np.exp(z - z.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    three = np.stack([p[:, :UPPER].sum(1), p[:, UPPER], p[:, UPPER + 1]], 1)
    return np.maximum(np.log(np.maximum(three, 1e-300)), FLOOR)


def clip_index(n: int) -> np.ndarray:
    """For each of n images, the positions of its clip in the image list, clamped at the ends."""
    return np.clip(np.arange(n)[:, None] + np.asarray(CONFIG["offsets"])[None, :], 0, n - 1)


def head_from_features(model, feats):
    """SwinTinyTCN.forward after the backbone: (N, T, 768) features -> logits."""
    return model.head(model.tcn(feats.transpose(1, 2)).mean(dim=-1))


def logits_cached(model, images, batch: int = 256):
    """Backbone once per image, then the TCN over each clip's cached features. images: (n, 3, 224, 224)."""
    import torch
    feats = torch.cat([model.backbone(images[i:i + batch]) for i in range(0, len(images), batch)])
    idx = torch.as_tensor(clip_index(len(images)))
    return torch.cat([head_from_features(model, feats[idx[i:i + batch]]) for i in range(0, len(idx), batch)])


def logits_full(model, images, batch: int = 32):
    """Reference: the model's own forward on every full clip (N, C, T, H, W)."""
    import torch
    idx = torch.as_tensor(clip_index(len(images)))
    out = []
    for i in range(0, len(idx), batch):
        clips = images[idx[i:i + batch]].permute(0, 2, 1, 3, 4)
        out.append(model(clips))
    return torch.cat(out)


def logits_stream(model, dev, tensors, batch: int = 256):
    """logits_cached for an exam given as an iterator of (3, 224, 224) CPU tensors in image order. Only the
    768-value features are kept, so memory does not grow with images (Amendment 1, item 7). Same arithmetic."""
    import torch
    feats, buf = [], []
    for x in tensors:
        buf.append(x)
        if len(buf) == batch:
            feats.append(model.backbone(torch.stack(buf).to(dev))); buf = []
    if buf:
        feats.append(model.backbone(torch.stack(buf).to(dev)))
    feats = torch.cat(feats)
    idx = torch.as_tensor(clip_index(len(feats)), device=feats.device)
    return torch.cat([head_from_features(model, feats[idx[i:i + batch]]) for i in range(0, len(idx), batch)])


def logits_full_stream(model, dev, tensors, n: int, batch: int = 32):
    """logits_full for an iterator of n images, holding only the images the current clips need."""
    import torch
    offs = CONFIG["offsets"]
    back, ahead = -min(offs), max(offs)
    idx, it, buf, loaded, out = clip_index(n), iter(tensors), {}, 0, []
    for s in range(0, n, batch):
        e = min(n, s + batch)
        while loaded <= min(n - 1, e - 1 + ahead):
            buf[loaded] = next(it); loaded += 1
        for k in [k for k in buf if k < s - back]:
            del buf[k]
        clips = torch.stack([torch.stack([buf[int(j)] for j in row]) for row in idx[s:e]])   # B, T, C, H, W
        out.append(model(clips.permute(0, 2, 1, 3, 4).to(dev)))
    return torch.cat(out)


def ri_transform(png: bytes):
    """RI image -> 224 Lanczos -> JPEG q90 4:2:0 -> normalised tensor, as their builder stores Galar."""
    import torch
    from PIL import Image
    img = Image.open(io.BytesIO(png)).convert("RGB").resize((CONFIG["image_size"],) * 2, Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=CONFIG["jpeg_quality"], subsampling=2)
    img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    x = torch.from_numpy(np.asarray(img, dtype=np.float32) / 255.0).permute(2, 0, 1)
    m, s = torch.tensor(CONFIG["mean"])[:, None, None], torch.tensor(CONFIG["std"])[:, None, None]
    return (x - m) / s


# ---------- commands ----------

def split(a) -> None:
    import pandas as pd
    t = pd.read_csv(a.vcebench / "splits" / "galar_split_64_16.csv")
    t = t[t["video_id"].isin(CONFIG["train_videos"])].assign(split="train")   # 61-80 are left out entirely
    t.to_csv(a.out, index=False)
    print(t.groupby("split")["num_frames"].sum().to_dict())


def downscale(src: Path, dst: Path) -> None:
    """One Galar frame -> RGB -> 224 Lanczos -> lossless PNG. Their builder then skips its resize
    (galar_wds_builder.py:365), so its JPEG output equals building from the original frame."""
    from PIL import Image
    with Image.open(src) as im:
        im.load()                                 # a truncated frame fails here (LOAD_TRUNCATED_IMAGES is False)
        rgb = im.convert("RGB")
        if rgb.size != (CONFIG["image_size"],) * 2:
            rgb = rgb.resize((CONFIG["image_size"],) * 2, resample=Image.Resampling.LANCZOS)
        tmp = dst.with_suffix(".tmp.png")
        rgb.save(tmp, format="PNG")
        tmp.rename(dst)


def _downscale_pair(pair) -> None:
    downscale(Path(pair[0]), Path(pair[1]))


def prepare(a) -> None:
    """Downscale every extracted frame of the given exams into OUT/<video_id>/ (same file names), then
    write a sha256 manifest. Exams outside Galar 1-60 are refused. Already finished frames are skipped,
    and --workers processes share the work (Amendment 2; same per-frame operation)."""
    from concurrent.futures import ProcessPoolExecutor
    vids = [int(v) for v in a.videos]
    if not set(vids) <= set(CONFIG["train_videos"]):
        raise SystemExit("Only Galar 1-60 are prepared.")
    for vid in vids:
        src, dst = a.extracted / str(vid), a.out / str(vid)
        if not src.is_dir():
            raise SystemExit(f"No extracted folder for exam {vid}: {src}")
        dst.mkdir(parents=True, exist_ok=True)
        frames = sorted(src.glob("*.PNG")) + sorted(src.glob("*.png"))
        todo = [(str(f), str(dst / f.name)) for f in frames if not (dst / f.name).exists()]
        if a.workers > 1:
            with ProcessPoolExecutor(a.workers) as pool:
                list(pool.map(_downscale_pair, todo, chunksize=256))
        else:
            for pair in todo:
                _downscale_pair(pair)
        done = [q for q in sorted(dst.glob("*.[Pp][Nn][Gg]")) if not q.name.endswith(".tmp.png")]
        if [q.name for q in done] != sorted(f.name for f in frames):
            raise SystemExit(f"Exam {vid}: prepared frames do not match the extracted frames.")
        lines = [f"{file_sha256(q)}  {vid}/{q.name}" for q in done]
        (a.out / f"{vid}.sha256").write_text("\n".join(lines) + "\n")
        print(f"{vid}: {len(frames)} frames", flush=True)


def check_labels(a) -> None:
    """Our own count, before any frame work: unique annotated frames per exam in <labels>/1.csv-60.csv
    against their split file. Decides which label set is used (Amendment 1). Reads frame numbers only."""
    import pandas as pd
    files = label_files_1_60(a.labels)
    split = pd.read_csv(a.vcebench / "splits" / "galar_split_64_16.csv").set_index("video_id")["num_frames"]
    got = {int(f.stem): int(pd.read_csv(f, usecols=["frame"])["frame"].nunique()) for f in files}
    off = {v: (n, int(split[v])) for v, n in got.items() if n != int(split[v])}
    out = {"labels": str(a.labels), "exams": len(got), "frames": sum(got.values()), "matches_split": not off,
           "differ_got_theirs": off}
    print(json.dumps(out))
    if off:
        raise SystemExit(1)


def label_files(labels: Path, videos: list[int]) -> list[Path]:
    """The label folder must hold exactly <v>.csv for the given exams (Galar 1-60): their loader reads every
    <number>.csv it finds, and the 61-80 section labels stay unread (AGENTS.md)."""
    numeric = sorted((p for p in labels.glob("*.csv") if p.stem.isdigit()), key=lambda p: int(p.stem))
    if [int(p.stem) for p in numeric] != list(videos):
        raise SystemExit(f"The label folder must hold exactly {videos[0]}.csv to {videos[-1]}.csv (no 61-80).")
    return numeric


def label_files_1_60(labels: Path) -> list[Path]:
    return label_files(labels, CONFIG["train_videos"])


def missing_frames(index, frames: Path) -> list[str]:
    """Every indexed frame must exist under frames/<video_id>/ (their own check samples 3 per exam)."""
    out = []
    for vid, group in index.groupby("video_id", sort=True):
        have = {p.name for p in (frames / str(int(vid))).glob("*")}
        out += [f"{int(vid)}/{m}" for m in group["source_member"] if m not in have]
    return out


def build_pack(vce: Path, labels: Path, frames: Path, out: Path, videos: list[int], n_frames: int | None) -> dict:
    """Their builder, unchanged: source index, frame shards, context-block shards, audit. Resumable (the
    builder skips finished shards). n_frames=None only in the synthetic test."""
    their(vce)
    label_files(labels, videos)
    if str(vce / "tools" / "data") not in sys.path:
        sys.path.insert(0, str(vce / "tools" / "data"))
    import galar_wds_builder as g
    index, summary = g.load_source_index(labels, corrected_results_csv=None)
    if set(index["video_id"].astype(int)) != set(videos) or (n_frames is not None and len(index) != n_frames):
        raise SystemExit(f"Labels must be exactly exams {videos[0]}-{videos[-1]} with {n_frames} frames, got {len(index):,}.")
    if n_frames == GALAR_1_60_FRAMES:                              # real Galar: per exam, against their split file
        import pandas as pd
        split = pd.read_csv(vce / "splits" / "galar_split_64_16.csv").set_index("video_id")["num_frames"]
        got = index.groupby("video_id").size()
        off = {int(k): (int(got[k]), int(split[k])) for k in got.index if int(got[k]) != int(split[k])}
        if off:
            raise SystemExit(f"Per-exam frame counts differ from their split file (got, theirs): {off}")
    gone = missing_frames(index, frames)
    if gone:
        raise SystemExit(f"{len(gone)} indexed frames are missing, e.g. {gone[:5]}")
    bad = g.validate_source_frames(index, frames)
    bad = bad[bad["status"] != "ok"]
    if len(bad):
        raise SystemExit(bad.head(10).to_string())
    out.mkdir(parents=True, exist_ok=True)
    g.build_frame_wds(index, raw_frames_root=frames, output_root=out, partition="train")
    g.build_context_block_wds(index, raw_frames_root=frames, output_root=out, partition="train")
    audit = g.audit_wds(out, partition="train")
    record = {"source": summary, "audit": audit}
    (out / "shards_summary.json").write_text(json.dumps(record, indent=1, default=str) + "\n")
    return record


def shards(a) -> None:
    """Galar 1-60 shards. Pass OUT/metadata/train_target_manifest.csv as --anchors and OUT/context_block_wds
    as --context to train."""
    print(build_pack(a.vcebench, a.labels, a.frames, a.out, CONFIG["train_videos"], GALAR_1_60_FRAMES))


def build(model_cls, pretrained: bool = True):
    return model_cls(num_outputs=CONFIG["num_classes"], pretrained=pretrained,
                     hidden_dim=CONFIG["hidden_dim"], dropout=CONFIG["dropout"])


_SIGNALLED = False


def _on_signal(signum, frame):            # SIGINT reaching Python directly (not through bwrap): finish the step
    global _SIGNALLED
    _SIGNALLED = True


def stop_requested(out: Path) -> bool:
    """A pause is asked for by creating the file PAUSE in the run folder (`touch RUN/PAUSE`, e.g. before gaming).
    That is the only safe pause: bwrap does not pass SIGTERM on, so killing the sandbox loses the work since
    the last checkpoint (at most ceil(total/16) = 6,405 steps, about 1.2 h)."""
    if (out / "PAUSE").exists():
        (out / "PAUSE").unlink()
        return True
    return _SIGNALLED


def save(path: Path, **state) -> None:
    """Write and fsync, hard-link the current file as <name>.prev, then rename into place. A crash at any point
    leaves <name> in place (never only .prev), so a resume never silently restarts at step 0."""
    import os
    import torch
    tmp = path.with_suffix(".partial")
    with open(tmp, "wb") as f:
        torch.save(state, f)
        f.flush(); os.fsync(f.fileno())
    if path.exists():
        prev = path.with_suffix(".prev")
        prev.unlink(missing_ok=True)
        os.link(path, prev)
    os.replace(tmp, path)
    d = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(d)
    finally:
        os.close(d)


def np_state_to_lists(st) -> list:
    """numpy's RNG state as plain values, so checkpoints load with weights_only=True."""
    return [st[0], st[1].tolist(), int(st[2]), int(st[3]), float(st[4])]


def np_state_from_lists(st) -> tuple:
    return (st[0], np.asarray(st[1], dtype=np.uint32), st[2], st[3], st[4])


def train(a) -> None:
    import torch
    SwinTinyTCN, Dataset, Sampler, t2d = their(a.vcebench)
    torch.manual_seed(CONFIG["seed"])
    np.random.seed(CONFIG["seed"])
    torch.set_num_threads(a.threads)
    ds = Dataset(target_manifest_csv=a.anchors, context_block_root=a.context, mode="clip", split="train",
                 clip_len=CONFIG["clip_len"], temporal_stride=CONFIG["temporal_stride"],
                 input_already_image_size="auto", task_type="multiclass", class_column="section_id",
                 target_columns=["mouth", "esophagus", "stomach", "small_intestine", "colon"],
                 max_open_archives=MAX_OPEN_ARCHIVES)
    if not set(ds.df["video_id"].astype(int)) <= set(CONFIG["train_videos"]):
        raise SystemExit("Training anchors include exams outside Galar 1-60.")
    total = total_steps(len(ds))
    weights = t2d._auto_multiclass_class_weight(ds, class_column="section_id", num_classes=CONFIG["num_classes"],
                                                min_class_weight=CONFIG["min_class_weight"],
                                                max_class_weight=CONFIG["max_class_weight"])
    weights = [float(w) for w in weights]
    dev = torch.device("cuda")
    cap_gpu(dev)
    model = build(SwinTinyTCN).to(dev)
    loss_fn = torch.nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device=dev))
    opt = torch.optim.AdamW(model.parameters(), lr=CONFIG["lr"], weight_decay=CONFIG["weight_decay"],
                            betas=tuple(CONFIG["betas"]))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: lr_factor(s, total))
    a.out.mkdir(parents=True, exist_ok=True)
    log, ck = a.out / "train_log.jsonl", a.out / "last.pt"
    start, hours = 0, 0.0
    if not ck.exists() and (ck.with_suffix(".prev").exists() or log.exists()):
        raise SystemExit("A run log or last.prev exists but last.pt does not: refusing to restart at step 0.")
    if ck.exists():
        st = torch.load(ck, map_location="cpu", weights_only=True)
        model.load_state_dict(st["model"]); opt.load_state_dict(st["opt"]); sched.load_state_dict(st["sched"])
        start, hours = st["step"], st["hours"]
        torch.set_rng_state(st["torch_rng"]); torch.cuda.set_rng_state(st["cuda_rng"])
        np.random.set_state(np_state_from_lists(st["np_rng"]))
        with open(log, "a") as f:
            f.write(json.dumps({"event": "restart", "step": start, "hours": hours, "time": time.time()}) + "\n")
    if hours > CONFIG["max_train_hours"]:
        raise SystemExit("Training passed 36 h: stop, and do not score Rhode Island.")
    sampler = Sampler(ds, batch_size=CONFIG["effective_batch"], num_batches=total, seed=CONFIG["seed"])
    every = math.ceil(total / CONFIG["checkpoints"])
    loader = torch.utils.data.DataLoader(Seeded(ds), batch_sampler=MicroBatches(sampler, start),
                                         num_workers=a.workers, collate_fn=collate, pin_memory=True,
                                         persistent_workers=a.workers > 0)
    import signal
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    model.train()
    t0 = time.time()
    parts = iter(loader)
    for step in range(start, total):
        opt.zero_grad(set_to_none=True)
        run = 0.0
        for _ in range(ACCUM):
            x, y = next(parts)
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = loss_fn(model(x).float(), y) / ACCUM
            loss.backward()
            run += float(loss)
        opt.step(); sched.step()
        done = step + 1
        pause = stop_requested(a.out)
        if done % every == 0 or done == total or pause:
            spent = hours + (time.time() - t0) / 3600
            save(ck, model=model.state_dict(), opt=opt.state_dict(), sched=sched.state_dict(), step=done,
                 hours=spent, torch_rng=torch.get_rng_state(), cuda_rng=torch.cuda.get_rng_state(),
                 np_rng=np_state_to_lists(np.random.get_state()))
            with open(log, "a") as f:
                f.write(json.dumps({"event": "checkpoint", "step": done, "loss": run, "hours": spent,
                                    "lr": sched.get_last_lr()[0], "peak_rss_gb": round(peak_rss_gb(), 2),
                                    "peak_gpu_gb": round(torch.cuda.max_memory_allocated(dev) / 1e9, 2)}) + "\n")
            if spent > CONFIG["max_train_hours"] and done < total:
                raise SystemExit("Training passed 36 h: stop, and do not score Rhode Island.")
            if pause and done < total:
                with open(log, "a") as f:
                    f.write(json.dumps({"event": "pause", "step": done, "hours": spent, "time": time.time()}) + "\n")
                print(f"Paused cleanly at step {done}; run the same command to resume.")
                return
    save(a.out / "final.pt", model=model.state_dict(), config=CONFIG, class_weights=weights, total_steps=total,
         vcebench_commit=VCEBENCH_COMMIT)
    print("final sha256", file_sha256(a.out / "final.pt"))


def load_final(a):
    import torch
    SwinTinyTCN, *_ = their(a.vcebench)
    model = build(SwinTinyTCN, pretrained=False)
    model.load_state_dict(torch.load(a.ckpt, map_location="cpu", weights_only=True)["model"])
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    dev = torch.device("cuda") if torch.cuda.is_available() else torch.device("cpu")
    cap_gpu(dev)
    return model.to(dev).eval(), dev


def check_cache(a) -> None:
    """FP32: cached-feature logits equal the full-clip forward on Galar 1-60 clips (training exams, not RI)."""
    import torch
    model, dev = load_final(a)
    _, Dataset, _, _ = their(a.vcebench)
    ds = Dataset(target_manifest_csv=a.anchors, context_block_root=a.context, mode="clip", split="val",
                 clip_len=CONFIG["clip_len"], temporal_stride=CONFIG["temporal_stride"],
                 input_already_image_size="auto", task_type="multiclass", class_column="section_id",
                 max_open_archives=MAX_OPEN_ARCHIVES)
    pick = np.random.default_rng(20261224).choice(len(ds), size=min(a.n, len(ds)), replace=False)
    diffs, same = [], 0
    with torch.no_grad():
        for i in pick:
            clip = ds[int(i)]["inputs"].unsqueeze(0).to(dev)              # 1, C, T, H, W
            full = model(clip)
            feats = model.backbone(clip[0].permute(1, 0, 2, 3)).unsqueeze(0)
            cached = head_from_features(model, feats)
            diffs.append(float((full - cached).abs().max())); same += int(full.argmax() == cached.argmax())
    out = {"n": len(pick), "max_abs_diff": max(diffs), "argmax_same": same,
           "passed": max(diffs) < 1e-3 and same == len(pick), "ckpt_sha256": file_sha256(a.ckpt)}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(out)


def score_images(model, dev, tensors, n: int, cached: bool, batch: int) -> np.ndarray:
    """tensors: an iterator of n normalised images in image order (streamed, Amendment 1 item 7)."""
    import torch
    with torch.no_grad():
        z = logits_stream(model, dev, tensors, batch) if cached else logits_full_stream(model, dev, tensors, n, max(1, batch // 8))
    return to_three(z.float().cpu().numpy())


def run_record(folder: Path) -> Path:
    return folder.with_name(folder.name + ".run.json")


def require_ckpt(path: Path, ckpt_sha: str, what: str) -> dict:
    """Run order (Amendment 1): a later step needs the earlier step's record for this same checkpoint."""
    if not path.exists():
        raise SystemExit(f"{what} is missing: {path}")
    rec = json.loads(path.read_text())
    if rec.get("ckpt_sha256") != ckpt_sha:
        raise SystemExit(f"{what} was made with another checkpoint ({rec.get('ckpt_sha256')} != {ckpt_sha}).")
    return rec


def score_ri(a) -> None:
    """Writes PROBS/<exam>.json in the position_warning.py format. Reads image order only."""
    import zipfile
    from rhode_island_position import images, studies
    from position_warning_tta_rerun import RESULT, USED
    sha = file_sha256(a.ckpt)
    if not require_ckpt(a.gate, sha, "The gate record")["passed"]:
        raise SystemExit("The implementation gate did not pass: Rhode Island is not scored.")
    if a.set == "test":
        if a.dev_report is None:
            raise SystemExit("Scoring the 321 test exams needs --dev-report (the development report comes first).")
        require_ckpt(a.dev_report.with_suffix(".run.json"), sha, "The development report")
    if not a.full_clips and not require_ckpt(a.cache_check, sha, "The cache check")["passed"]:
        raise SystemExit("The cache check failed: score with --full-clips.")
    model, dev = load_final(a)
    source = RESULT if a.set == "test" else DEV_RESULT
    wanted = {r["exam"] for r in json.loads(source.read_text())["by_examination"]}
    a.out.mkdir(parents=True, exist_ok=True)
    run = run_record(a.out)                                        # beside PROBS, not in it (warn hashes PROBS/*.json)
    if run.exists():
        rec = require_ckpt(run, sha, "This output folder")
        if rec.get("set") != a.set or rec.get("cached") != (not a.full_clips):
            raise SystemExit("This output folder was started with another set or cache setting: use a new folder.")
    else:
        run.write_text(json.dumps({"ckpt_sha256": sha, "set": a.set, "gate_sha256": file_sha256(a.gate),
                                   "cached": not a.full_clips}) + "\n")
    for name, data in studies(a.bundles):
        if name in USED or name not in wanted or (a.out / f"{name}.json").exists():
            continue                                               # resume: unfinished exams only
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rows = images(archive)
            logp = score_images(model, dev, (ri_transform(archive.read(m)) for _, m, _ in rows), len(rows),
                                not a.full_clips, a.batch)
        tmp = a.out / f"{name}.partial"
        tmp.write_text(json.dumps({name: {"images": [n for n, _, _ in rows],
                                          "logp": [[round(float(v), 5) for v in r] for r in logp]}}))
        tmp.rename(a.out / f"{name}.json")
        print(f"{name}: {len(rows)}", flush=True)


def regions(logp: np.ndarray) -> np.ndarray:
    """Decoded 3-class region of every image (locked ordered decoder)."""
    from position_warning import best
    a, b, _ = best(np.maximum(logp, FLOOR))
    n = np.arange(len(logp))
    return (n >= a).astype(int) + (n >= b)


def fixed_guess_agreement(labels: dict) -> dict:
    """Agreement of the strongest fixed guess: both crossings at the median share over these exams
    (as rhode_island_position.evaluate)."""
    def split_of(y):
        y = np.asarray(y)
        return [int(np.argmax(y >= 1)) / len(y) if (y >= 1).any() else 1.0,
                int(np.argmax(y >= 2)) / len(y) if (y >= 2).any() else 1.0]
    g = np.median([split_of(y) for y in labels.values()], axis=0)
    out = {}
    for k, y in labels.items():
        n = np.arange(len(y))
        place = (n >= round(g[0] * len(y))).astype(int) + (n >= round(g[1] * len(y)))
        out[k] = float((place == np.asarray(y)).mean())
    return out


def gate_result(logps: dict, labels: dict) -> dict:
    model = {k: float((regions(np.asarray(logps[k])) == np.asarray(labels[k])).mean()) for k in labels}
    guess = fixed_guess_agreement(labels)
    m, f = float(np.mean(list(model.values()))), float(np.mean(list(guess.values())))
    return {"exams": len(model), "mean_agreement": m, "fixed_guess": f, "pass_mark": GATE_PASS,
            "passed": m >= GATE_PASS and m > f, "by_exam": model,
            "note": "in-sample (training exams): checks the implementation, says nothing about new exams"}


def gate(a) -> None:
    """Stop gate for implementation defects: final checkpoint, eval mode, full scoring path, Galar 1-60."""
    import tarfile
    import pandas as pd
    import torch
    from PIL import Image
    model, dev = load_final(a)
    man = pd.read_csv(a.manifest)
    if set(man["video_id"].astype(int)) != set(CONFIG["train_videos"]):
        raise SystemExit("The gate runs on exactly Galar 1-60 (all 60 exams).")
    m, s_ = torch.tensor(CONFIG["mean"])[:, None, None], torch.tensor(CONFIG["std"])[:, None, None]

    def frames(rows):                                             # one image at a time, in video_pos order
        name, t = None, None
        try:
            for tar, key in zip(rows["tar_path"], rows["sample_key"]):
                if tar != name:
                    if t is not None:
                        t.close()
                    name, t = tar, tarfile.open(a.root / tar)
                img = Image.open(io.BytesIO(t.extractfile(f"{key}.jpg").read())).convert("RGB")
                yield ((torch.from_numpy(np.asarray(img, np.float32) / 255).permute(2, 0, 1)) - m) / s_
        finally:
            if t is not None:
                t.close()

    logps, labels = {}, {}
    for vid, rows in man.sort_values(["video_id", "video_pos"]).groupby("video_id"):
        with torch.no_grad():
            logps[str(vid)] = to_three(logits_stream(model, dev, frames(rows)).float().cpu().numpy())
        sec = rows["section_id"].to_numpy()
        labels[str(vid)] = np.where(sec <= 2, 0, sec - 2).tolist()      # mouth/esophagus/stomach -> upper
        print(f"gate {vid}: {len(rows)}", flush=True)
    out = gate_result(logps, labels) | {"ckpt_sha256": file_sha256(a.ckpt)}
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    print({k: out[k] for k in ("exams", "mean_agreement", "fixed_guess", "passed")})


def dev_report(a) -> None:
    """The 100 RI development exams: always reported, never a pass mark (unchanged rhode_island_position evaluate)."""
    import subprocess
    run = json.loads(run_record(a.probs).read_text())
    if run["set"] != "dev":
        raise SystemExit("The development report reads development-set scores only.")
    merged = {}
    for p in sorted(a.probs.glob("*.json")):
        merged |= json.loads(p.read_text())
    if set(merged) != {r["exam"] for r in json.loads(DEV_RESULT.read_text())["by_examination"]}:
        raise SystemExit("The development report needs exactly the 100 development exams.")
    one = a.out.with_suffix(".probs.json")
    one.write_text(json.dumps(merged))
    sha = hashlib.sha256(one.read_bytes()).hexdigest()
    subprocess.run([sys.executable, str(Path(__file__).with_name("rhode_island_position.py")), "evaluate",
                    "--bundles", str(a.bundles), "--probs", str(one), "--sha256", sha, "--out", str(a.out)], check=True)
    m = json.loads(a.out.read_text())["mean_agreement"]
    a.out.with_suffix(".run.json").write_text(json.dumps({"ckpt_sha256": run["ckpt_sha256"], "probs_sha256": sha,
                                                         "report_sha256": file_sha256(a.out)}) + "\n")
    if m["model"] <= m["fixed_guess"]:
        print("Not above the fixed guess: look for a named defect in the RI input path before scoring the 321.")


# ---------- analysis (after position_warning.py evaluate) ----------

def auroc(bad: np.ndarray, doubt: np.ndarray) -> float:
    order = np.argsort(doubt, kind="mergesort")
    r = np.empty(len(doubt)); r[order] = np.arange(1, len(doubt) + 1)
    for val in np.unique(doubt[np.r_[False, np.diff(doubt[order]) == 0][np.argsort(order)] | False]):
        tie = doubt == val
        r[tie] = r[tie].mean()                    # average ranks for ties
    n1, n0 = int(bad.sum()), int((~bad).sum())
    return float((r[bad].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def boot_auroc(bad: np.ndarray, doubt: np.ndarray, draws: int = 10_000, seed: int = 20261224) -> list[float]:
    """95% percentile interval, exam-level draws stratified by miss."""
    rng = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(bad), np.flatnonzero(~bad)
    vals = []
    for _ in range(draws):
        i = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
        vals.append(auroc(bad[i], doubt[i]))
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def delong_ci(bad: np.ndarray, x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    """Paired AUROC difference x - y with a two-sided 95% DeLong interval (as position_warning_baselines.delong)."""
    def parts(s):
        c = (s[bad][:, None] > s[~bad][None]) + .5 * (s[bad][:, None] == s[~bad][None])
        return c.mean(1), c.mean(0), c.mean()
    xp, xn, ax = parts(x)
    yp, yn, ay = parts(y)
    var = np.cov(xp, yp) / bad.sum() + np.cov(xn, yn) / (~bad).sum()
    se = math.sqrt(max(var[0, 0] + var[1, 1] - 2 * var[0, 1], 1e-18))
    d = float(ax - ay)
    return d, d - 1.959964 * se, d + 1.959964 * se


def reading(lo: float, hi: float) -> str:
    if lo > 0.5:
        return "ranked this second network's large misses better than chance on these exams"
    if hi < 0.5:
        return "worse than chance"
    return "not shown"


def q2_reading(lo: float, hi: float, band: float = 1.0) -> str:
    if (lo > 0 or hi < 0) and (hi > band or lo < -band):
        return "ours higher" if lo > 0 else "theirs higher"
    if -band <= lo and hi <= band:
        return "no meaningful difference (within 1 point)"
    return "no difference shown"


def paired_boot(diff: np.ndarray, draws: int = 10_000, seed: int = 20261225) -> list[float]:
    rng = np.random.default_rng(seed)
    m = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(draws)]
    return [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]


def q1(bad: np.ndarray, kappa: np.ndarray) -> dict:
    n = int(bad.sum())
    out = {"large_misses": n}
    if n < 15:
        out["verdict"] = "counts only (fewer than 15 large misses)"
        return out
    lo, hi = boot_auroc(bad, -kappa)
    out |= {"auroc": auroc(bad, -kappa), "ci95": [lo, hi], "verdict": reading(lo, hi),
            "precision": "low precision" if n < 25 else "as planned"}
    return out


def _plain(o):
    """numpy scalars to Python for JSON (the first analyse run stopped on a numpy bool; Amendment 7)."""
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def analyse(a) -> None:
    from position_warning_baselines import entropy, near, decode, WINDOW
    from position_warning import certainty, wilson, CUTOFF
    ev = json.loads(a.evaluated.read_text())
    ours = {r["exam"]: r for r in json.loads(a.ours.read_text())["by_examination"]}
    probs = {}
    for p in sorted(a.probs.glob("*.json")):
        probs |= json.loads(p.read_text())
    rows = sorted(ev["by_examination"], key=lambda r: r["exam"])
    names = [r["exam"] for r in rows]
    bad = np.array([max(r["error_pct"]) > 100 * WINDOW for r in rows])
    kappa = np.array([r["certainty"] for r in rows])
    ent = []
    for n in names:
        lp = np.maximum(np.array(probs[n]["logp"]), FLOOR)
        ent.append(near(entropy(lp), decode(lp), max(1, int(WINDOW * len(lp)))))
    ent = np.array(ent)
    our_bad = np.array([max(ours[n]["error_pct"]) > 100 * WINDOW for n in names])
    our_kappa = np.array([ours[n]["certainty"] for n in names])
    out = {"q1": q1(bad, kappa)}
    if bad.sum() >= 15:
        warned = kappa < CUTOFF
        k, f = int((bad & warned).sum()), int((~bad & warned).sum())
        diff, lo95, hi95 = delong_ci(bad, -kappa, ent)
        only = ~(bad & our_bad)
        out["secondary_cutoff_2_2"] = {"caught": k, "of": int(bad.sum()), "caught_ci": wilson(k, int(bad.sum())),
                                       "flagged": f, "of_others": int((~bad).sum()),
                                       "flagged_ci": wilson(f, int((~bad).sum())),
                                       "passed": bool(k / bad.sum() >= 2 / 3 and f / (~bad).sum() <= 1 / 3)}
        out["a_entropy_near"] = {"auroc": auroc(bad, ent), "delong_diff_kappa_minus_entropy": diff,
                                 "ci95_two_sided": [lo95, hi95]}
        out["b_overlap_with_our_misses"] = {"both": int((bad & our_bad).sum()), "new_only": int((bad & ~our_bad).sum()),
                                            "ours_only": int((~bad & our_bad).sum())}
        out["c_our_kappa_for_new_misses"] = {"auroc": auroc(bad, -our_kappa)}
        out["d_new_kappa_without_shared_misses"] = ({"auroc": auroc(bad[only], -kappa[only]), "n_misses": int(bad[only].sum())}
                                                    if 0 < bad[only].sum() < only.sum() else None)
    acc_new = np.array([r["agreement"] for r in rows])
    acc_ours = np.array([ours[n]["agreement"] for n in names])
    lo, hi = paired_boot(100 * (acc_ours - acc_new))
    out["q2"] = {"ours_mean": float(acc_ours.mean()), "new_mean": float(acc_new.mean()),
                 "diff_points": float(100 * (acc_ours - acc_new).mean()), "ci95": [lo, hi], "verdict": q2_reading(lo, hi),
                 "large_misses": {"ours": int(our_bad.sum()), "new": int(bad.sum())},
                 # Plan Q2 secondary, missing from the first version (Amendment 7): per crossing, % of recording.
                 "median_abs_crossing_error_pct": {
                     "ours": [float(np.median([abs(ours[n]["error_pct"][i]) for n in names])) for i in (0, 1)],
                     "new": [float(np.median([abs(r["error_pct"][i]) for r in rows])) for i in (0, 1)],
                     "order": ["stomach exit", "colon entry"]}}
    text = json.dumps(out, indent=1, default=_plain)
    Path(a.out).write_text(text + "\n")
    print(text)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("split"); s.add_argument("--vcebench", type=Path, required=True); s.add_argument("--out", type=Path, required=True)
    q = sub.add_parser("prepare")
    q.add_argument("--extracted", type=Path, required=True); q.add_argument("--out", type=Path, required=True)
    q.add_argument("--videos", nargs="+", required=True); q.add_argument("--workers", type=int, default=1)
    L = sub.add_parser("check-labels")
    L.add_argument("--vcebench", type=Path, required=True); L.add_argument("--labels", type=Path, required=True)
    h = sub.add_parser("shards")
    for k in ("--vcebench", "--labels", "--frames", "--out"):
        h.add_argument(k, type=Path, required=True)
    t = sub.add_parser("train")
    for k in ("--vcebench", "--anchors", "--context", "--out"):
        t.add_argument(k, type=Path, required=True)
    t.add_argument("--threads", type=int, default=4); t.add_argument("--workers", type=int, default=3)
    c = sub.add_parser("check-cache")
    for k in ("--vcebench", "--anchors", "--context", "--ckpt", "--out"):
        c.add_argument(k, type=Path, required=True)
    c.add_argument("--n", type=int, default=1000)
    r = sub.add_parser("score-ri")
    for k in ("--vcebench", "--bundles", "--ckpt", "--out"):
        r.add_argument(k, type=Path, required=True)
    r.add_argument("--batch", type=int, default=256); r.add_argument("--full-clips", action="store_true")
    r.add_argument("--set", choices=("dev", "test"), required=True); r.add_argument("--gate", type=Path, required=True)
    r.add_argument("--dev-report", type=Path); r.add_argument("--cache-check", type=Path, required=True)
    g = sub.add_parser("gate")
    for k in ("--vcebench", "--manifest", "--root", "--ckpt", "--out"):
        g.add_argument(k, type=Path, required=True)
    d = sub.add_parser("dev-report")
    for k in ("--probs", "--bundles", "--out"):
        d.add_argument(k, type=Path, required=True)
    n = sub.add_parser("analyse")
    for k in ("--probs", "--evaluated", "--ours", "--out"):
        n.add_argument(k, type=Path, required=True)
    a = p.parse_args()
    {"split": split, "shards": shards, "prepare": prepare, "check-labels": check_labels, "train": train, "check-cache": check_cache, "score-ri": score_ri, "gate": gate,
     "dev-report": dev_report,
     "analyse": analyse}[a.cmd](a)


if __name__ == "__main__":
    main()
