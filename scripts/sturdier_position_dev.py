#!/usr/bin/env python3
"""Development check: can extra training make the position model hold up when the images change?

Plan: research/docs/STURDIER_TRAINING_DEV_PLAN_20270101.md. Trains on Galar 1-60; judged on the 100 Rhode Island
development exams only.

    python scripts/sturdier_position_dev.py calibrate --frames PREPARED --labels L --model final60.pt --out levels.json
    python scripts/sturdier_position_dev.py train --arm sturdy --seed 17 --frames PREPARED --labels L --model final60.pt --out sturdy17.pt
    python scripts/sturdier_position_dev.py score --bundles DIR --levels levels.json --models DIR --out SCORES
    python scripts/sturdier_position_dev.py judge --scores SCORES --out result.json

`judge` needs NumPy only. Images, labels, per-exam scores and checkpoints stay outside Git.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import random
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_cutoff_dev import ALLOWED, MEAN, STD, STRIDE, antialias, logp, reference, shifted  # noqa: E402
from position_warning import CUTOFF, FLOOR, WINDOW, best, certainty  # noqa: E402

MODELS = ("final60", "control17", "sturdy17", "sturdy18", "sturdy19")
RELATED = ("soft", "colour")                       # exact 27 December versions; training uses the same families
LEVELS = {"noise": (6, 12, 20, 30, 42),            # standard deviation, of 255
          "jpeg": (40, 25, 15, 9, 5),              # quality
          "light": (.3, .45, .6, .75, .9),         # light lost at the far edge
          "debris": (.1, .2, .3, .4, .5)}          # share of the picture covered
UNSEEN = tuple(LEVELS)                             # never used in training
CONDITIONS = ("original", *RELATED, *UNSEEN)
DROP, EVERY = .05, 200                             # calibration: agreement lost, image spacing
STEPS, BATCH, LR, NEAR = 3000, 66, 3e-5, 300
SEED, DRAWS, STOP_SEED = 20270101, 10_000, 20261231


def changed(im, how: str, level: float | None, key: int):
    """One test change on the 256-pixel picture. The same key always gives the same picture."""
    from PIL import Image
    if how in ("original", *RELATED):
        return shifted(im, how)
    rng = np.random.default_rng([UNSEEN.index(how), key])
    a = np.asarray(im, np.float32)
    h, w = a.shape[:2]
    if how == "jpeg":
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=int(level))
        with Image.open(buf) as out:
            return out.convert("RGB")
    if how == "noise":
        a = a + rng.normal(0, level, a.shape)
    else:
        y, x = np.mgrid[:h, :w].astype(np.float32)
        if how == "light":
            cy, cx = rng.uniform(.2, .8, 2) * (h, w)
            r2 = (y - cy) ** 2 + (x - cx) ** 2
            a = a * (1 - level * r2 / r2.max())[..., None]
        else:                                      # cloudy specks, added until enough is covered
            cover = np.zeros((h, w), bool)
            while cover.mean() < level:
                cy, cx, r = rng.uniform(0, h), rng.uniform(0, w), rng.uniform(.02, .1) * min(h, w)
                cover |= (y - cy) ** 2 + (x - cx) ** 2 < r * r
            a = np.where(cover[..., None], .3 * a + .7 * np.array([205, 190, 130], np.float32), a)
    return Image.fromarray(a.clip(0, 255).round().astype(np.uint8))


def small(im):
    from PIL import Image
    s = 256 / min(im.size)
    return im.convert("RGB").resize(tuple(max(1, round(v * s)) for v in im.size), Image.BILINEAR)


def tensor(im) -> np.ndarray:
    """The published steps after shrinking: JPEG 95, middle 240 pixels, 224, normalised."""
    from PIL import Image
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=95)
    with Image.open(buf) as out:
        x = np.asarray(out, np.float32) / 255
    t, l = (x.shape[0] - 240) // 2, (x.shape[1] - 240) // 2
    w = antialias(240, 224)
    x = np.einsum("bj,ajc->abc", w, np.einsum("ai,ijc->ajc", w, x[t:t + 240, l:l + 240]))
    return ((x - MEAN) / STD).transpose(2, 0, 1).astype(np.float32)


# ---------------------------------------------------------------- training

def sturdy_change(x, rng: random.Random):
    """Training change on a 0-1 tensor (3, H, W): blur, colour and contrast. None of the UNSEEN kinds."""
    import torch
    import torch.nn.functional as F
    if rng.random() < .25:
        return x
    if rng.random() < .5:
        s = math.exp(rng.uniform(math.log(.5), math.log(5)))
        r = max(1, math.ceil(3 * s))
        k = torch.exp(-.5 * (torch.arange(-r, r + 1) / s) ** 2)
        k = (k / k.sum()).repeat(3, 1)
        x = F.pad(x[None], (r, r, r, r), mode="reflect")
        x = F.conv2d(F.conv2d(x, k[:, None, None], groups=3), k[:, None, :, None], groups=3)[0]
    if rng.random() < .5:
        x = (x * torch.tensor([rng.uniform(.75, 1.3) for _ in range(3)]).view(3, 1, 1)).clamp(0, 1)
    if rng.random() < .5:
        x = x.clamp(0, 1) ** rng.uniform(.7, 1.5)
    if rng.random() < .5:
        x = .5 + rng.uniform(.6, 1.3) * (x - .5)
    if rng.random() < .5:
        grey = x.mean(0, keepdim=True)
        x = grey + rng.uniform(.5, 1.5) * (x - grey)
    return x.clamp(0, 1)


def draw(path: Path, arm: str, rng: random.Random):
    """A training picture: the published crops, turns and brightness, then the sturdy change for that arm."""
    import torch
    import torch.nn.functional as F
    from PIL import Image
    with Image.open(path) as im:
        x = torch.from_numpy(np.array(small(im), dtype=np.float32) / 255).permute(2, 0, 1)
    h, w = x.shape[1:]
    s = rng.randint(200, min(h, w))
    t, l = rng.randint(0, h - s), rng.randint(0, w - s)
    x = x[:, t:t + s, l:l + s]
    x = x.flip(2) if rng.random() < .5 else x
    x = x.flip(1) if rng.random() < .5 else x
    x = torch.rot90(x, rng.randint(0, 3), (1, 2))
    x = (x * rng.uniform(.9, 1.1) + rng.uniform(-.04, .04)).clamp(0, 1)
    x = F.interpolate(x[None], size=(224, 224), mode="bilinear", antialias=True, align_corners=False)[0]
    if arm == "sturdy":
        x = sturdy_change(x, rng)
    return (x - torch.from_numpy(MEAN).view(3, 1, 1)) / torch.from_numpy(STD).view(3, 1, 1)


def frame(frames: Path, exam: int, number: int) -> Path:
    return frames / str(exam) / f"frame_{number:06d}.PNG"


def pause(out: Path) -> None:
    """Free the computer when asked. Nothing is saved: the same command starts this run again from its first step."""
    if (out.parent / "PAUSE").exists():
        print("PAUSE file present: stopped, nothing saved", flush=True)
        raise SystemExit(3)


def pools(frames: Path, labels: Path):
    """(examination, image numbers) per class, far from and near a crossing, as in gut_position.train."""
    from gut_position import reference as split, sections
    far, near = [[], [], []], [[], [], []]
    for e in range(1, 61):
        names = set(os.listdir(frames / str(e)))               # names only, so 3 million files are not each looked up
        numbers, classes = sections(labels, e)
        gone = sum(frame(frames, e, n).name not in names for n in numbers)
        if gone:
            raise SystemExit(f"Examination {e}: {gone} labelled images are missing.")
        edges = [x for x in split(classes) if 0 < x < len(numbers)]
        for c in range(3):
            mine = [i for i, v in enumerate(classes) if v == c]
            close = [i for i in mine if any(abs(i - x) <= NEAR for x in edges)]
            for pool, kept in ((far, mine), (near, close)):
                if kept:
                    pool[c].append((e, np.array([numbers[i] for i in kept])))
    return far, near


def network(path: Path):
    import timm
    import torch
    ck = torch.load(path, map_location="cpu", weights_only=True)
    net = timm.create_model(ck["arch"], num_classes=3)
    net.load_state_dict(ck["state"])
    return net.cuda().to(memory_format=torch.channels_last), ck


def frozen(path: Path) -> Path:
    from rhode_island_position import MODEL
    if hashlib.sha256(path.read_bytes()).hexdigest() != MODEL:
        raise SystemExit("This is not the published model.")
    return path


def train(a) -> None:
    import torch
    import torch.nn.functional as F
    if a.out.exists():
        raise SystemExit("Already trained. One run per arm and seed.")
    torch.manual_seed(a.seed)
    far, near = pools(a.frames, a.labels)

    class Batches(torch.utils.data.Dataset):
        def __len__(self):
            return a.steps

        def __getitem__(self, step):
            rng, xs = random.Random(a.seed * 1_000_003 + step), []
            for i in range(BATCH):
                pool = (near if rng.random() < .5 else far)[i % 3]
                e, numbers = pool[rng.randrange(len(pool))]    # an examination first, then an image
                xs.append(draw(frame(a.frames, e, int(numbers[rng.randrange(len(numbers))])), a.arm, rng))
            return torch.stack(xs), torch.arange(BATCH) % 3

    net, ck = network(frozen(a.model))
    opt = torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=.05)
    warm = max(1, a.steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1, (s + 1) / warm) * .5 * (1 + math.cos(math.pi * min(1, s / a.steps))))
    net.train()
    t0, avg = time.time(), None
    for step, (x, y) in enumerate(torch.utils.data.DataLoader(Batches(), batch_size=None, num_workers=a.workers,
                                                               multiprocessing_context="fork")):
        pause(a.out)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            out = net(x.cuda(non_blocking=True).to(memory_format=torch.channels_last))
        loss = F.cross_entropy(out.float(), y.cuda(), label_smoothing=.05)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
        avg = loss.item() if avg is None else .98 * avg + .02 * loss.item()
        if step % 200 == 0:
            print(f"step {step} loss {avg:.4f} {time.time() - t0:.0f}s", flush=True)
    if not math.isfinite(avg):
        raise SystemExit("Training diverged.")
    torch.save({"arch": ck["arch"], "state": {k: v.cpu() for k, v in net.state_dict().items()}, "arm": a.arm, "seed": a.seed,
                "steps": a.steps, "lr": LR, "batch": BATCH, "exams": list(range(1, 61)), "started_from": "final60"}, a.out)
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


# ---------------------------------------------------------------- scoring

def run(net, pictures: list[np.ndarray]) -> np.ndarray:
    import torch
    out = []
    with torch.inference_mode():
        for i in range(0, len(pictures), 256):
            x = torch.from_numpy(np.stack(pictures[i:i + 256])).cuda().to(memory_format=torch.channels_last)
            out.append(net(x).float().cpu().numpy())
    return np.concatenate(out)


def _galar(job):
    from PIL import Image
    path, how, level, key = job
    with Image.open(path) as im:
        return tensor(changed(small(im), how, level, key))


def agreement(lp: np.ndarray, y: np.ndarray) -> float:
    a, b = best(lp)[:2]
    place = (np.arange(len(y)) >= a).astype(int) + (np.arange(len(y)) >= b)
    return float((place == y)[y >= 0].mean())


def calibrate(a) -> None:
    """Strength of each unseen change, set on the training exams with the published model only."""
    from multiprocessing import get_context
    from gut_position import sections
    net = network(frozen(a.model))[0].eval()
    exams = []
    for e in range(1, 61):
        numbers, classes = sections(a.labels, e)
        kept = range(0, len(numbers), EVERY // 5)
        exams.append((e, [frame(a.frames, e, numbers[i]) for i in kept], np.array([classes[i] for i in kept])))
    table = {}
    with get_context("spawn").Pool(a.workers) as pool:
        for how, level in [(c, None) for c in ("original", *RELATED)] + [(k, v) for k in UNSEEN for v in LEVELS[k]]:
            seen = []
            for e, paths, y in exams:
                pause(a.out)
                z = run(net, pool.map(_galar, [(p, how, level, e * 1_000_000 + i) for i, p in enumerate(paths)], 16))
                seen.append(agreement(np.maximum(logp(z, 1.), FLOOR), y))
            table[f"{how}:{level}"] = float(np.mean(seen))
            print(how, level, round(table[f"{how}:{level}"], 4), flush=True)
    clean = table["original:None"]
    levels = {k: next((v for v in LEVELS[k] if clean - table[f"{k}:{v}"] >= DROP), LEVELS[k][-1]) for k in UNSEEN}
    with open(a.out, "x") as f:
        f.write(json.dumps({"levels": levels, "agreement_galar_1_60": table}, indent=1) + "\n")
    print(json.dumps(levels))


def _island(job):
    from PIL import Image
    data, levels, key = job
    with Image.open(io.BytesIO(data)) as im:
        im = small(im)
    return [tensor(changed(im, how, levels.get(how), key)) for how in CONDITIONS]


def score(a) -> None:
    from multiprocessing import get_context
    from rhode_island_position import SECTION, images
    levels = json.loads(a.levels.read_text())["levels"]
    frozen(a.models / "final60.pt")
    nets = {m: network(a.models / f"{m}.pt")[0].eval() for m in MODELS}
    a.out.mkdir(parents=True, exist_ok=True)
    with get_context("spawn").Pool(a.workers) as pool:
        for bundle in sorted(a.bundles.glob("*.zip")):
            with zipfile.ZipFile(bundle) as outer:
                for item in sorted(outer.namelist()):
                    m = re.search(r"(?:^|/)s(\d+)\.zip$", item)
                    if not m or int(m[1]) not in ALLOWED or (a.out / f"s{m[1]}.npz").exists():
                        continue
                    pause(a.out)
                    with zipfile.ZipFile(io.BytesIO(outer.read(item))) as archive:
                        rows = images(archive)
                        kept = rows[::STRIDE]
                        stored = [archive.read(member) for _, member, _ in kept]
                    jobs = [(d, levels, int(m[1]) * 1_000_000 + n) for d, (n, _, _) in zip(stored, kept)]
                    parts = {f"{name}__{how}": [] for name in nets for how in CONDITIONS}
                    for i in range(0, len(jobs), 128):             # a few at a time, to keep memory small
                        ready = pool.map(_island, jobs[i:i + 128], 8)
                        for name, net in nets.items():
                            for c, how in enumerate(CONDITIONS):
                                parts[f"{name}__{how}"].append(run(net, [r[c] for r in ready]))
                    out = {k: np.concatenate(v) for k, v in parts.items()}
                    tmp = a.out / f"partial-{m[1]}.npz"
                    np.savez(tmp, section=np.array([SECTION.get(s, -1) for _, _, s in kept]), total=len(rows), **out)
                    tmp.rename(a.out / f"s{m[1]}.npz")
                    print(m[1], len(rows), len(kept), flush=True)


# ---------------------------------------------------------------- judging

def measure(exams: list[dict], model: str, how: str) -> dict:
    """Per exam: agreement, large error, warned; and a colon invented at the 31 December random stop."""
    agree, bad, warned, invented = [], [], [], []
    with_colon = [d for d in exams if (d["section"] == 2).any()]
    for d in exams:
        lp, y = np.maximum(logp(d[f"{model}__{how}"], 1.), FLOOR), d["section"]
        agree.append(agreement(lp, y))
        bad.append(max(abs(u - v) for u, v in zip(best(lp)[:2], reference(y))) > WINDOW * len(y))
        warned.append(certainty(lp) < CUTOFF)
    for d, u in zip(with_colon, np.random.default_rng(STOP_SEED).random(len(with_colon))):
        a, b = reference(d["section"])
        m = a + 1 + int(u * (b - a))
        invented.append(best(np.maximum(logp(d[f"{model}__{how}"][:m], 1.), FLOOR))[1] < m)
    return {"agree": np.array(agree), "bad": np.array(bad), "warned": np.array(warned), "invented": int(sum(invented))}


def interval(diff: np.ndarray) -> list[float]:
    """95% interval of the mean, exams resampled."""
    picks = np.random.default_rng(SEED).integers(0, len(diff), (DRAWS, len(diff)))
    return np.percentile(diff[picks].mean(1), [2.5, 97.5]).tolist()


def marks(t: dict, model: str) -> dict:
    """The pass marks of the plan for one sturdy model."""
    old, new, same = t["final60"], t[model], t["control17"]
    n = len(old["original"]["bad"])
    errors = {m: {c: int(t[m][c]["bad"].sum()) for c in CONDITIONS} for m in ("final60", "control17", model)}
    pooled = lambda m: sum(t[m][c]["bad"].astype(int) for c in UNSEEN)                       # noqa: E731
    was, now = int(pooled("final60").sum()), int(pooled(model).sum())
    damaged = [c for c in UNSEEN if errors["final60"][c] - errors["final60"]["original"] >= 8]
    gain = [n * v for v in interval(pooled(model) - pooled("final60"))]
    over_control = [n * v for v in interval(pooled(model) - pooled("control17"))]
    kept = interval(new["original"]["agree"] - old["original"]["agree"])
    bad, warned = new["original"]["bad"], new["original"]["warned"]
    caught, flagged = int((bad & warned).sum()), int((~bad & warned).sum())
    out = {"errors": errors, "unseen_damaged": damaged, "unseen_pooled": [was, now], "unseen_change_95": gain,
           "unseen_against_control_95": over_control, "original_agreement_change_95": kept,
           "original_warning": {"large_errors": int(bad.sum()), "caught": caught, "others_flagged": flagged},
           "invented_colon": {c: [old[c]["invented"], new[c]["invented"]] for c in CONDITIONS}}
    out["A_soft"] = bool(2 * errors[model]["soft"] <= errors["final60"]["soft"]
                         and 2 * new["soft"]["invented"] <= old["soft"]["invented"])
    out["B_unseen"] = bool(len(damaged) >= 2 and 4 * now <= 3 * was and gain[1] < 0
                           and all(errors[model][c] <= errors["final60"][c] + 3 for c in UNSEEN))
    out["C_normal"] = bool(kept[0] > -.01 and errors[model]["original"] <= errors["final60"]["original"] + 2
                           and new["original"]["invented"] <= 3)
    out["D_warning"] = bool((bad.sum() < 8 or 3 * caught >= 2 * bad.sum()) and 3 * flagged <= int((~bad).sum()))
    out["E_not_just_more_training"] = bool(over_control[1] < 0 and new["soft"]["bad"].sum() < same["soft"]["bad"].sum())
    out["passes"] = all(out[k] for k in ("A_soft", "B_unseen", "C_normal", "D_warning", "E_not_just_more_training"))
    return out


def judge(a) -> None:
    paths = sorted(a.scores.glob("s*.npz"))
    if [int(p.stem[1:]) for p in paths] != ALLOWED:
        raise SystemExit(f"Expected the 100 development examinations, found {len(paths)}.")
    exams = [dict(np.load(p)) for p in paths]
    t = {m: {c: measure(exams, m, c) for c in CONDITIONS} for m in MODELS}
    o = t["final60"]["original"]
    check = [int(o["bad"].sum()), int((o["bad"] & o["warned"]).sum()), int((~o["bad"] & o["warned"]).sum()),
             int(t["final60"]["soft"]["bad"].sum())]
    if any(abs(u - v) > w for u, v, w in zip(check, (10, 8, 20, 51), (1, 1, 2, 3))):
        raise SystemExit(f"The published model does not match the recorded check: {check}. Stop; do not judge.")
    out = {"plan": "STURDIER_TRAINING_DEV_PLAN_20270101.md", "note": "Development only. Simulated image changes.",
           "check": check, "table": {m: {c: {"agreement": float(v["agree"].mean()), "large_errors": int(v["bad"].sum()),
                                            "caught": int((v["bad"] & v["warned"]).sum()),
                                            "others_flagged": int((~v["bad"] & v["warned"]).sum()),
                                            "invented_colon": v["invented"]} for c, v in rows.items()} for m, rows in t.items()},
           "marks": {m: marks(t, m) for m in MODELS if m.startswith("sturdy")}}
    out["passes"] = out["marks"]["sturdy17"]["passes"] and any(out["marks"][m]["passes"] for m in ("sturdy18", "sturdy19"))
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    needs = {"calibrate": ("frames", "labels", "model"), "train": ("frames", "labels", "model"),
             "score": ("bundles", "levels", "models"), "judge": ("scores",)}
    for step, names in needs.items():
        p = sub.add_parser(step)
        for name in (*names, "out"):
            p.add_argument(f"--{name}", type=Path, required=True)
        if step != "judge":
            p.add_argument("--workers", type=int, default=6)
    p = sub.choices["train"]
    p.add_argument("--arm", choices=("sturdy", "control"), required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--steps", type=int, default=STEPS, help="only a rehearsal uses fewer")
    a = ap.parse_args()
    {"calibrate": calibrate, "train": train, "score": score, "judge": judge}[a.step](a)


if __name__ == "__main__":
    main()
