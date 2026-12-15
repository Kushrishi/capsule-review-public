"""Find where a capsule leaves the stomach and where it enters the colon.

Plan: research/docs/GUT_POSITION_LOCK_20261215.md. An image model gives each image
a probability of upper tract (mouth, esophagus, stomach), small intestine or
colon. A capsule passes these in order, so the two crossing points are the pair
that makes the whole ordered sequence most probable. Either end may be missing:
a recording can start in the small intestine or never reach the colon.

Private inputs stay outside Git: the frame cache and label CSVs of
scripts/short_event_detector.py, whose image loading is reused unchanged.

    python scripts/gut_position.py train --cache C --labels L --exams 1-10,21-60 --out model.pt
    python scripts/gut_position.py predict --cache C --exams 11-20 --model model.pt --out probs.json
    python scripts/gut_position.py evaluate --labels L --probs probs.json --sha256 HASH --baseline-exams 1-10,21-60 --out out.json

To show the two crossings as suggestions in the viewer, with your own checkpoint:

    python scripts/gut_position.py suggest --data-dir WORKSPACE --study STUDY_ID --model model.pt

`predict` takes no label file: it scores every cached image, so the output can be
hashed before any section label is read.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from short_event_detector import MEAN, SIZE, STD, Frames, device, load, parse_exams  # noqa: E402

SECTION = {"mouth": 0, "esophagus": 0, "stomach": 0, "small intestine": 1, "colon": 2}
PLAN = Path(__file__).resolve().parents[1] / "research/docs/GUT_POSITION_LOCK_20261215.md"
NEAR = 300  # images around a labelled crossing that are drawn more often


def sections(labels: Path, exam: int) -> tuple[list[int], list[int]]:
    """Frame numbers and section class at the stride-5 positions; -1 is an unknown section."""
    with open(labels / f"{exam}.csv", newline="") as f:
        rows = [(int(r["frame"]), SECTION.get(r["section"], -1)) for r in csv.DictReader(f) if int(r["frame"]) % 5 == 0]
    return [f for f, _ in rows], [s for _, s in rows]


def crossings(logp: np.ndarray) -> tuple[int, int]:
    """Best ordered split: images [0,a) upper, [a,b) small intestine, [b,n) colon."""
    n = len(logp)
    total = np.vstack([np.zeros(3), np.cumsum(logp, axis=0)])
    enter = total[:, 0] - total[:, 1]          # value of leaving the upper tract at a
    best = np.maximum.accumulate(enter)
    b = int(np.argmax(best + total[:, 1] + total[n, 2] - total[:, 2]))
    return int(np.argmax(enter[:b + 1])), b


def reference(classes: list[int]) -> tuple[int, int]:
    """The ordered split that agrees with the most labels."""
    return crossings(np.vstack([np.eye(3), np.zeros(3)])[classes])


class Batches(torch.utils.data.IterableDataset):
    """Equal thirds by class. Half of each third comes from near a crossing."""

    def __init__(self, cache, far, near, batch, steps, seed):
        self.cache, self.far, self.near, self.batch, self.steps, self.seed = cache, far, near, batch, steps, seed

    def __iter__(self):
        info = torch.utils.data.get_worker_info()
        wid, nw = (info.id, info.num_workers) if info else (0, 1)
        rng = random.Random(self.seed * 1000 + wid)
        random.seed(self.seed * 1000 + wid)
        for step in range(wid, self.steps, nw):
            picks = []
            for i in range(self.batch):
                c = i % 3
                # an examination first, then an image, so long recordings do not dominate
                pool = (self.near if rng.random() < .5 else self.far)[c]
                e, frames = pool[rng.randrange(len(pool))]
                picks.append((e, frames[rng.randrange(len(frames))], c))
            yield (step, torch.stack([load(self.cache, e, f, True) for e, f, _ in picks]),
                   torch.tensor([c for _, _, c in picks]))


def train(a) -> None:
    import timm
    torch.manual_seed(a.seed)
    far, near = [[], [], []], [[], [], []]
    for e in parse_exams(a.exams):
        frames, classes = sections(a.labels, e)
        edges = [x for x in reference(classes) if 0 < x < len(frames)]
        for c in range(3):
            mine = [i for i, v in enumerate(classes) if v == c]
            close = [i for i in mine if any(abs(i - x) <= NEAR for x in edges)]
            if mine:
                far[c].append((e, [frames[i] for i in mine]))
            if close:
                near[c].append((e, [frames[i] for i in close]))
    dev = device()
    model = timm.create_model(a.arch, pretrained=True, num_classes=3).to(dev).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=.05)
    warm = max(1, a.steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1, (s + 1) / warm) * .5 * (1 + math.cos(math.pi * min(1, s / a.steps))))
    data = torch.utils.data.DataLoader(Batches(a.cache, far, near, a.batch, a.steps, a.seed),
                                       batch_size=None, num_workers=a.workers, prefetch_factor=4)
    model.train()
    t0, avg = time.time(), None
    for step, x, y in data:
        loss = F.cross_entropy(model(x.to(dev).to(memory_format=torch.channels_last)), y.to(dev), label_smoothing=.05)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
        avg = loss.item() if avg is None else .98 * avg + .02 * loss.item()
        if step % 200 == 0:
            print(f"step {step} loss {avg:.4f} {time.time() - t0:.0f}s", flush=True)
    torch.save({"arch": a.arch, "state": model.state_dict(), "exams": parse_exams(a.exams), "steps": a.steps,
                "seed": a.seed, "lr": a.lr, "batch": a.batch}, a.out)
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


@torch.no_grad()
def predict(a) -> None:
    import timm
    ck = torch.load(a.model, map_location="cpu")
    if a.exams == "61-80":  # the locked test: only the checkpoint named in the plan
        if hashlib.sha256(a.model.read_bytes()).hexdigest() not in PLAN.read_text():
            raise SystemExit("Examinations 61-80 are only for the checkpoint named in the plan.")
        exams = list(range(61, 81))
    else:
        exams = parse_exams(a.exams)
    if set(exams) & set(ck["exams"]):
        print("warning: some examinations were used to fit this model")
    dev = device()
    model = timm.create_model(ck["arch"], num_classes=3)
    model.load_state_dict(ck["state"])
    model = model.to(dev).eval().to(memory_format=torch.channels_last)
    out = {}
    for e in exams:
        frames = sorted(int(p.stem.removeprefix("frame_")) for p in (a.cache / str(e)).glob("frame_*.jpg"))
        values = []
        for x in torch.utils.data.DataLoader(Frames(a.cache, [(e, f) for f in frames]), batch_size=256,
                                             num_workers=a.workers):
            values.append(F.log_softmax(model(x.to(dev).to(memory_format=torch.channels_last)), 1).float().cpu())
        out[e] = {"frames": frames, "logp": [[round(v, 5) for v in r] for r in torch.cat(values).tolist()]}
        print(f"exam {e}: {len(frames)}", flush=True)
    with open(a.out, "x") as f:
        json.dump(out, f)
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


class StoredImages(torch.utils.data.Dataset):
    """Viewer images, shrunk the same way as the frame cache the model was fitted on."""

    def __init__(self, paths):
        self.paths = paths

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, i):
        with Image.open(self.paths[i]) as im:
            im = im.convert("RGB")
        s = 256 / min(im.size)
        im = im.resize(tuple(max(1, round(v * s)) for v in im.size), Image.BILINEAR)
        jpeg = io.BytesIO()
        im.save(jpeg, "JPEG", quality=95)
        with Image.open(jpeg) as im:  # from here on, the same steps as `load`
            x = torch.from_numpy(np.array(im, dtype=np.float32) / 255).permute(2, 0, 1)
        t, l = (x.shape[1] - 240) // 2, (x.shape[2] - 240) // 2
        x = F.interpolate(x[None, :, t:t + 240, l:l + 240], size=(SIZE, SIZE), mode="bilinear", antialias=True,
                          align_corners=False)[0]
        return (x - MEAN) / STD


@torch.no_grad()
def suggest(a) -> None:
    """Score a study in the viewer. The viewer works out the crossings and marks nothing."""
    import timm
    from capsule_review.anatomy import POSITION_LABELS
    from capsule_review.models import ModelInfo, Prediction, PredictionImport
    from capsule_review.prediction_service import save_predictions
    from capsule_review.store import Store
    store = Store(a.data_dir)
    study = store.study(a.study)
    if study is None or study["synthetic"]:
        raise SystemExit("Choose an imported, non-synthetic examination.")
    with store.connect() as db:
        rows = [(r["position"], r["source_sha256"]) for r in db.execute(
            "SELECT position,source_sha256 FROM frames WHERE study_id=? ORDER BY position", (a.study,))]
    ck = torch.load(a.model, map_location="cpu")
    dev = device()
    model = timm.create_model(ck["arch"], num_classes=3)
    model.load_state_dict(ck["state"])
    model = model.to(dev).eval().to(memory_format=torch.channels_last)
    images = StoredImages([store.images / a.study / f"{p}.png" for p, _ in rows])
    scores = torch.cat([model(x.to(dev).to(memory_format=torch.channels_last)).softmax(1).float().cpu()
                        for x in torch.utils.data.DataLoader(images, batch_size=256, num_workers=a.workers)])
    sha = hashlib.sha256(a.model.read_bytes()).hexdigest()
    saved = save_predictions(store, a.study, PredictionImport(
        schema_version=1, study_id=a.study,
        model=ModelInfo(name="Gut position (research only)", version="1", run_id=f"gut-position-{sha[:16]}",
                        weights_sha256=sha, description="Suggests where the capsule leaves the stomach and enters "
                        "the colon. Not a landmark detector and not clinically validated."),
        predictions=[Prediction(position=p, image_sha256=h, label=label, score=min(1., max(0., v)))
                     for (p, h), row in zip(rows, scores.tolist()) for label, v in zip(POSITION_LABELS, row)]))
    print(f"Saved run {saved['run_id']}. Open the examination and look under Landmarks and transit.")


def sign_flip(differences: list[float]) -> float:
    """Exact one-sided p over every sign assignment."""
    sums = np.zeros(1)
    for d in differences:
        sums = np.concatenate([sums + d, sums - d])
    return float((sums >= sum(differences) - 1e-12).mean())


def evaluate(a) -> None:
    """Share of images placed in the labelled section, beside a fixed-position guess."""
    if hashlib.sha256(a.probs.read_bytes()).hexdigest() != a.sha256:
        raise SystemExit("Predictions differ from the recorded hash.")
    fractions = []
    for e in parse_exams(a.baseline_exams):
        _, classes = sections(a.labels, e)
        fractions.append([x / len(classes) for x in reference(classes)])
    guess = np.median(fractions, axis=0)
    rows = []
    for e, v in json.loads(a.probs.read_text()).items():
        frames, classes = sections(a.labels, int(e))
        if frames != v["frames"]:
            raise SystemExit(f"Examination {e}: images and labels do not line up.")
        n, y, logp = len(classes), np.array(classes), np.array(v["logp"])
        known = y >= 0
        paths = {"model": crossings(logp), "fixed_guess": tuple(int(round(g * n)) for g in guess),
                 "label": reference(classes)}

        def agree(path):
            place = (np.arange(n) >= path[0]).astype(int) + (np.arange(n) >= path[1])
            return float((place == y)[known].mean())

        rows.append({"exam": int(e), "images": n, "unknown_section": int((~known).sum()),
                     "agreement": {k: agree(p) for k, p in paths.items()}
                     | {"single_image": float((logp.argmax(1) == y)[known].mean())},
                     "crossings": {k: list(p) for k, p in paths.items()},
                     "error_pct": {k: [100 * abs(m - t) / n for m, t in zip(paths[k], paths["label"])]
                                   for k in ("model", "fixed_guess")}})
    gain = [r["agreement"]["model"] - r["agreement"]["fixed_guess"] for r in rows]
    p = sign_flip(gain)
    mean = {k: float(np.mean([r["agreement"][k] for r in rows])) for k in rows[0]["agreement"]}
    rng = np.random.default_rng(17)
    model = np.array([r["agreement"]["model"] for r in rows])
    boots = model[rng.integers(0, len(rows), (10_000, len(rows)))].mean(1)
    result = {"schema_version": 1, "predictions_sha256": a.sha256, "examinations": len(rows),
              "primary": {"mean_gain_over_fixed_guess": float(np.mean(gain)), "p_one_sided": p,
                          "decision": "shown" if np.mean(gain) > 0 and p < .05 else "not shown"},
              "mean_agreement": mean,
              "model_agreement_interval_95": [float(x) for x in np.percentile(boots, [2.5, 97.5])],
              "model_agreement_lowest": float(model.min()),
              "crossings": {name: {k: {"median_error_pct": float(np.median([r["error_pct"][k][i] for r in rows])),
                                       "within_1_pct": sum(r["error_pct"][k][i] <= 1 for r in rows),
                                       "within_5_pct": sum(r["error_pct"][k][i] <= 5 for r in rows)}
                                   for k in ("model", "fixed_guess")}
                            for i, name in enumerate(("leaves_stomach", "enters_colon"))},
              "by_examination": rows}
    with open(a.out, "x") as f:
        f.write(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "by_examination"}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    for name in ("train", "predict", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
        if name != "predict":
            p.add_argument("--labels", type=Path, required=True)
        if name != "evaluate":
            p.add_argument("--cache", type=Path, required=True)
            p.add_argument("--exams", required=True)
            p.add_argument("--workers", type=int, default=10)
    g = sub.add_parser("suggest")
    g.add_argument("--data-dir", type=Path, required=True)
    g.add_argument("--study", required=True)
    g.add_argument("--model", type=Path, required=True)
    g.add_argument("--workers", type=int, default=4)
    t, p, e = (sub.choices[n] for n in ("train", "predict", "evaluate"))
    t.add_argument("--arch", default="convnext_tiny.fb_in22k_ft_in1k")
    t.add_argument("--steps", type=int, default=3000)
    t.add_argument("--batch", type=int, default=66)
    t.add_argument("--lr", type=float, default=1e-4)
    t.add_argument("--seed", type=int, default=17)
    p.add_argument("--model", type=Path, required=True)
    e.add_argument("--probs", type=Path, required=True)
    e.add_argument("--sha256", required=True)
    e.add_argument("--baseline-exams", required=True)
    a = ap.parse_args()
    {"train": train, "predict": predict, "evaluate": evaluate, "suggest": suggest}[a.step](a)


if __name__ == "__main__":
    main()
