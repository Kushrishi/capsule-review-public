"""Short-event blood detector for the Galar 61-80 locked test (development code).

Trains an ImageNet-pretrained image model on Galar development examinations
(1-60 only), scores examinations, and measures development performance with
the unchanged locked queue code. See
research/docs/GALAR_61_80_SHORT_EVENT_LOCK_20261215.md and its amendment 1.

Private inputs stay outside Git: a frame cache (CACHE/<exam>/frame_NNNNNN.jpg,
shorter side 256 px) and corrected label CSVs (LABELS/<exam>.csv).

    python scripts/short_event_detector.py train --cache C --labels L --exams 1-10,21-29 --out model.pt
    python scripts/short_event_detector.py score --cache C --labels L --exams 11-20 --model model.pt --out scores.json
    python scripts/short_event_detector.py evaluate --labels L --scores scores.json

Design choices aimed at short annotation runs:
- every positive frame's sampling weight is 1/sqrt(run length), so a frame in a
  one-image run is drawn about 10x more often than one in a 100-image run;
- batches are half positive, half negative;
- the score for an image is the mean of the model on the image and its
  horizontal flip (fixed test-time rule, no tuning on test data).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

MEAN = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
SIZE = 224


def parse_exams(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    if any(e > 60 for e in out):
        raise SystemExit("Development code may only use examinations 1-60.")
    return out


def stream(labels: Path, exam: int) -> list[tuple[int, str]]:
    """(frame, blood) in published order, with amendment 1's stride rule."""
    with open(labels / f"{exam}.csv", newline="") as f:
        rows = [(int(r["frame"]), r["blood"]) for r in csv.DictReader(f)]
    diffs = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
    ones = sum(d == 1 for d in diffs) / max(1, len(diffs))
    fives = sum(d == 5 for d in diffs) / max(1, len(diffs))
    if fives >= .95:
        return rows
    if ones >= .95:
        return [r for r in rows if r[0] % 5 == 0]
    raise ValueError(f"exam {exam}: unsupported stride")


def runs_of(rows: list[tuple[int, str]]) -> list[list[int]]:
    runs, cur, last = [], [], None
    for frame, blood in rows:
        if cur and (blood != "1" or last is None or frame - last != 5):
            runs.append(cur)
            cur = []
        if blood == "1":
            cur.append(frame)
        last = frame
    if cur:
        runs.append(cur)
    return runs


def load(cache: Path, exam: int, frame: int, train: bool) -> torch.Tensor:
    im = Image.open(cache / str(exam) / f"frame_{frame:06d}.jpg").convert("RGB")
    x = torch.from_numpy(np.asarray(im, dtype=np.float32) / 255).permute(2, 0, 1)
    h, w = x.shape[1:]
    if train:
        s = random.randint(200, min(h, w))
        t, l = random.randint(0, h - s), random.randint(0, w - s)
        x = x[:, t:t + s, l:l + s]
        if random.random() < .5:
            x = x.flip(2)
        if random.random() < .5:
            x = x.flip(1)
        x = torch.rot90(x, random.randint(0, 3), (1, 2))
        x = x * random.uniform(.9, 1.1) + random.uniform(-.04, .04)
        x = x.clamp(0, 1)
    else:
        t, l = (h - 240) // 2, (w - 240) // 2
        x = x[:, t:t + 240, l:l + 240]
    x = F.interpolate(x[None], size=(SIZE, SIZE), mode="bilinear", antialias=True, align_corners=False)[0]
    return (x - MEAN) / STD


def build_model(arch: str, pretrained: bool = True):
    import timm
    return timm.create_model(arch, pretrained=pretrained, num_classes=1)


def device() -> torch.device:
    return torch.device("mps" if torch.backends.mps.is_available() else "cpu")


class Batches(torch.utils.data.IterableDataset):
    def __init__(self, cache, pos, pos_w, neg, batch, steps, seed):
        self.cache, self.pos, self.pos_w, self.neg = cache, pos, pos_w, neg
        self.batch, self.steps, self.seed = batch, steps, seed

    def __iter__(self):
        info = torch.utils.data.get_worker_info()
        wid, nw = (info.id, info.num_workers) if info else (0, 1)
        rng = random.Random(self.seed * 1000 + wid)
        random.seed(self.seed * 1000 + wid)
        cum = np.cumsum(self.pos_w)
        for step in range(wid, self.steps, nw):
            half = self.batch // 2
            picks = [self.pos[int(np.searchsorted(cum, rng.random() * cum[-1]))] for _ in range(half)]
            picks += [self.neg[rng.randrange(len(self.neg))] for _ in range(self.batch - half)]
            x = torch.stack([load(self.cache, e, f, True) for e, f, _ in picks])
            y = torch.tensor([float(b) for _, _, b in picks])
            yield step, x, y


def train(a):
    torch.manual_seed(a.seed)
    random.seed(a.seed)
    cache, labels = Path(a.cache), Path(a.labels)
    pos, pos_w, neg = [], [], []
    for e in parse_exams(a.exams):
        rows = stream(labels, e)
        for run in runs_of(rows):
            for f in run:
                pos.append((e, f, 1))
                pos_w.append(1 / math.sqrt(len(run)))
        neg += [(e, f, 0) for f, b in rows if b == "0"]
    print(f"positives {len(pos)}, negatives {len(neg)}", flush=True)
    dev = device()
    model = build_model(a.arch).to(dev).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.05)
    warm = max(1, a.steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1, (s + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(1, s / a.steps))))
    data = torch.utils.data.DataLoader(
        Batches(cache, pos, pos_w, neg, a.batch, a.steps, a.seed),
        batch_size=None, num_workers=a.workers, persistent_workers=False, prefetch_factor=4)
    model.train()
    t0, avg = time.time(), None
    for step, x, y in data:
        x = x.to(dev, non_blocking=True).to(memory_format=torch.channels_last)
        y = y.to(dev)
        loss = F.binary_cross_entropy_with_logits(model(x).squeeze(1), y)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
        avg = loss.item() if avg is None else .98 * avg + .02 * loss.item()
        if step % 200 == 0:
            print(f"step {step} loss {avg:.4f} {time.time() - t0:.0f}s", flush=True)
    torch.save({"arch": a.arch, "state": model.state_dict(), "exams": parse_exams(a.exams),
                "steps": a.steps, "seed": a.seed, "lr": a.lr, "batch": a.batch}, a.out)
    print("sha256", hashlib.sha256(Path(a.out).read_bytes()).hexdigest())


class Frames(torch.utils.data.Dataset):
    def __init__(self, cache, items):
        self.cache, self.items = cache, items

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        e, f = self.items[i]
        return load(self.cache, e, f, False)


@torch.no_grad()
def score(a):
    cache, labels = Path(a.cache), Path(a.labels)
    ck = torch.load(a.model, map_location="cpu")
    dev = device()
    model = build_model(ck["arch"], pretrained=False)
    model.load_state_dict(ck["state"])
    model = model.to(dev).eval().to(memory_format=torch.channels_last)
    out = {}
    for e in parse_exams(a.exams):
        frames = [f for f, _ in stream(labels, e)]
        dl = torch.utils.data.DataLoader(Frames(cache, [(e, f) for f in frames]),
                                         batch_size=256, num_workers=a.workers)
        s = []
        for x in dl:
            x = x.to(dev).to(memory_format=torch.channels_last)
            p = (torch.sigmoid(model(x)) + torch.sigmoid(model(x.flip(3)))) / 2
            s += p.squeeze(1).float().cpu().tolist()
        out[str(e)] = {"frames": frames, "scores": [min(1.0, max(0.0, v)) for v in s]}
        print(f"exam {e}: {len(frames)} scored", flush=True)
    json.dump(out, open(a.out, "w"))


def evaluate(a):
    from capsule_review.priority import select_positions
    from sklearn.metrics import average_precision_score, roc_auc_score
    labels = Path(a.labels)
    sc = json.load(open(a.scores))
    rows_all, diffs, short = [], [], [0, 0, 0]
    y_all, s_all = [], []
    quality = []
    for e, d in sc.items():
        rows = stream(labels, int(e))
        assert [f for f, _ in rows] == d["frames"]
        runs = runs_of(rows)
        y_all += [b == "1" for _, b in rows]
        s_all += d["scores"]
        if not runs:
            flagged = sum(v >= .5 for v in d["scores"]) / len(rows)
            print(f"exam {e} no positives: AUROC and AP undefined, {100 * flagged:.2f}% of images score 0.5 or more")
            continue
        y = [b == "1" for _, b in rows]
        quality.append((int(e), sum(y), sum(y) / len(y), roc_auc_score(y, d["scores"]),
                        average_precision_score(y, d["scores"])))
        member = {f: i for i, r in enumerate(runs) for f in r}
        n = len(rows)
        k = min(n, max(1, (n * a.percent + 50) // 100))
        rec = {}
        for m in ("uniform", "score_bin", "score"):
            pos = select_positions(d["scores"], k, m)
            hit = {member[rows[p][0]] for p in pos if rows[p][0] in member}
            rec[m] = len(hit) / len(runs)
            if m != "score":
                sh = sum(1 for i in hit if len(runs[i]) <= 5)
                short[0 if m == "uniform" else 1] += sh
        short[2] += sum(1 for r in runs if len(r) <= 5)
        diffs.append(rec["score_bin"] - rec["uniform"])
        rows_all.append((int(e), len(runs), *(round(100 * rec[m], 1) for m in ("uniform", "score_bin", "score"))))
    for r in sorted(rows_all):
        print("exam %d runs %d uniform %.1f score_bin %.1f score %.1f" % r)
    for q in sorted(quality):
        print("exam %d positives %d prevalence %.4f AUROC %.3f AP %.3f" % q)
    print(f"mean of exams: AUROC {np.mean([q[3] for q in quality]):.3f}, AP {np.mean([q[4] for q in quality]):.3f}")
    m = len(diffs)
    mean = sum(diffs) / m
    # exact one-sided sign-flip test
    import itertools
    if m <= 20:
        cnt = sum(1 for signs in itertools.product((1, -1), repeat=m)
                  if sum(s * d for s, d in zip(signs, diffs)) / m >= mean - 1e-12)
        p = cnt / 2 ** m
    else:
        p = float("nan")
    print(f"{a.percent}% workload, {m} exams: mean score_bin-uniform {100 * mean:+.2f} pp, one-sided p {p:.4f}")
    print(f"short runs (1-5) hit: uniform {short[0]}/{short[2]}, score_bin {short[1]}/{short[2]}")
    print(f"pooled image AUROC {roc_auc_score(y_all, s_all):.4f}, AP {average_precision_score(y_all, s_all):.4f}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--cache", required=True)
    t.add_argument("--labels", required=True)
    t.add_argument("--exams", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--arch", default="convnext_tiny.fb_in22k_ft_in1k")
    t.add_argument("--steps", type=int, default=6000)
    t.add_argument("--batch", type=int, default=64)
    t.add_argument("--lr", type=float, default=1e-4)
    t.add_argument("--seed", type=int, default=17)
    t.add_argument("--workers", type=int, default=10)
    s = sub.add_parser("score")
    s.add_argument("--cache", required=True)
    s.add_argument("--labels", required=True)
    s.add_argument("--exams", required=True)
    s.add_argument("--model", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--workers", type=int, default=10)
    v = sub.add_parser("evaluate")
    v.add_argument("--labels", required=True)
    v.add_argument("--scores", required=True)
    v.add_argument("--percent", type=int, default=10)
    a = ap.parse_args()
    {"train": train, "score": score, "evaluate": evaluate}[a.cmd](a)


if __name__ == "__main__":
    main()
