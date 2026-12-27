#!/usr/bin/env python3
"""Development check: a warning cut-off set from unlabelled examinations.

Plan: research/docs/ADAPTIVE_CUTOFF_DEV_PLAN_20261227.md. Only the 100 Rhode Island development exams.

    python scripts/adaptive_cutoff_dev.py score --bundle Study101125.zip --onnx final60.onnx --out DIR
    python scripts/adaptive_cutoff_dev.py judge --scores DIR --out result.json

`judge` needs NumPy only. Scores and labels stay outside Git.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from position_warning import CUTOFF, FLOOR, WINDOW, best, certainty  # noqa: E402
from rhode_island_position import SECTION, images  # noqa: E402

STRIDE, SHARE, DRAWS, SEED, SIZES, DECIDES = 20, .30, 2_000, 20261227, (10, 20, 30, 50), 30
ALLOWED = [*range(101, 151), *range(326, 376)]
PIXELS = ("original", "colour", "soft")
CONDITIONS = {"original": ("original", 1.), "colour": ("colour", 1.), "soft": ("soft", 1.),
              "overconfident": ("original", .5), "underconfident": ("original", 2.)}
MEAN, STD = np.array([.485, .456, .406], np.float32), np.array([.229, .224, .225], np.float32)


def antialias(n: int, m: int) -> np.ndarray:
    """Weights of torch's bilinear antialiased resize from n to m pixels."""
    scale = n / m
    centre = (np.arange(m) + .5) * scale - .5
    w = np.clip(1 - np.abs(np.arange(n)[None] - centre[:, None]) / max(scale, 1), 0, None)
    return (w / w.sum(1, keepdims=True)).astype(np.float32)


def shifted(im, how: str):
    from PIL import Image
    if how == "colour":
        gain = np.array([.85, 1., 1.2])
        table = np.clip(255 * np.clip(np.arange(256)[:, None] / 255 * gain, 0, 1) ** 1.2, 0, 255).round().astype(np.uint8)
        a = np.asarray(im)
        return Image.fromarray(np.stack([table[a[..., c], c] for c in range(3)], -1))
    if how == "soft":
        small = im.resize((96, 96), Image.BILINEAR).resize(im.size, Image.BILINEAR)
        return Image.fromarray((127.5 + .8 * (np.asarray(small, np.float32) - 127.5)).round().astype(np.uint8))
    return im


def prepared(data: bytes, how: str) -> np.ndarray:
    """The same steps as StoredImages in gut_position.py."""
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
    s = 256 / min(im.size)
    im = shifted(im.resize(tuple(max(1, round(v * s)) for v in im.size), Image.BILINEAR), how)
    jpeg = io.BytesIO()
    im.save(jpeg, "JPEG", quality=95)
    with Image.open(jpeg) as im:
        x = np.asarray(im, np.float32) / 255
    t, l = (x.shape[0] - 240) // 2, (x.shape[1] - 240) // 2
    w = antialias(240, 224)
    x = np.einsum("ai,ijc->ajc", w, x[t:t + 240, l:l + 240])
    x = np.einsum("bj,ajc->abc", w, x)
    return ((x - MEAN) / STD).transpose(2, 0, 1)


def score(a) -> None:
    from concurrent.futures import ThreadPoolExecutor

    import onnxruntime as ort
    net = ort.InferenceSession(str(a.onnx), providers=["CPUExecutionProvider"])
    a.out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(a.bundle) as outer, ThreadPoolExecutor(4) as pool:
        for item in sorted(outer.namelist()):
            m = re.search(r"(?:^|/)s(\d+)\.zip$", item)
            if not m:
                continue
            if int(m[1]) not in ALLOWED:
                raise SystemExit("Only the 100 development examinations may be scored here.")
            path = a.out / f"s{m[1]}.npz"
            if path.exists():
                continue
            with zipfile.ZipFile(io.BytesIO(outer.read(item))) as archive:
                rows = images(archive)
                kept = rows[::STRIDE]
                stored = [archive.read(member) for _, member, _ in kept]
            out = {}
            for how in PIXELS:
                parts = []
                for i in range(0, len(stored), 32):
                    x = np.stack(list(pool.map(lambda d: prepared(d, how), stored[i:i + 32]))).astype(np.float32)
                    parts.append(net.run(None, {"x": x})[0])
                out[how] = np.concatenate(parts)
            np.savez(path.with_suffix(".tmp.npz"), section=np.array([SECTION.get(s, -1) for _, _, s in kept]), total=len(rows), **out)
            path.with_suffix(".tmp.npz").rename(path)
            print(path.stem, len(rows), len(kept), flush=True)


def logp(z: np.ndarray, temperature: float) -> np.ndarray:
    z = z.astype(float) / temperature
    z -= z.max(1, keepdims=True)
    return z - np.log(np.exp(z).sum(1, keepdims=True))


def reference(y: np.ndarray) -> tuple[int, int]:
    return best(np.vstack([np.eye(3), np.zeros(3)])[y])[:2]


def rates(certain: np.ndarray, bad: np.ndarray, cut: float) -> tuple[float, float]:
    warned = certain < cut
    return warned[bad].mean() if bad.any() else np.nan, warned[~bad].mean()


def judge(a) -> None:
    exams = sorted(a.scores.glob("s*.npz"))
    if [int(p.stem[1:]) for p in exams] != ALLOWED:
        raise SystemExit(f"Expected the 100 development examinations, found {len(exams)}.")
    table = {}
    for name, (pixels, temperature) in CONDITIONS.items():
        certain, bad, agree = [], [], []
        for p in exams:
            d = np.load(p)
            lp, y = np.maximum(logp(d[pixels], temperature), FLOOR), d["section"]
            n, path, label = len(y), best(lp)[:2], reference(y)
            certain.append(certainty(lp))
            bad.append(max(abs(u - v) for u, v in zip(path, label)) > WINDOW * n)
            place = (np.arange(n) >= path[0]).astype(int) + (np.arange(n) >= path[1])
            agree.append((place == y)[y >= 0].mean())
        table[name] = np.array(certain), np.array(bad), float(np.mean(agree))
    middle = float(np.median(table["original"][0]))
    out = {"plan": "ADAPTIVE_CUTOFF_DEV_PLAN_20261227.md", "note": "Development only. Simulated shifts.", "conditions": {}}
    for name, (certain, bad, agree) in table.items():
        high, low = -certain[bad][:, None], -certain[~bad][None]
        row = {"large_misses": int(bad.sum()), "agreement": agree, "median_certainty": float(np.median(certain)),
               "auroc": float(((high > low) + .5 * (high == low)).mean()),
               "fixed": {"caught": int((certain[bad] < CUTOFF).sum()), "flagged_others": int((certain[~bad] < CUTOFF).sum())},
               "rules": {}}
        for size in SIZES:
            rng, seen = np.random.default_rng(SEED), {"fixed": [], "R1": [], "R2": []}
            for _ in range(DRAWS):
                order = rng.permutation(len(bad))
                unlabelled, rest = certain[order[:size]], order[size:]
                for rule, cut in (("fixed", CUTOFF), ("R1", np.quantile(unlabelled, SHARE)),
                                  ("R2", CUTOFF * np.median(unlabelled) / middle)):
                    seen[rule].append(rates(certain[rest], bad[rest], cut))
            row["rules"][size] = {}
            for rule, v in seen.items():
                v = np.array(v)
                caught, false = np.nanmean(v[:, 0]), v[:, 1].mean()
                row["rules"][size][rule] = {"caught": float(caught), "flagged_others": float(false),
                                            "meets_bar": bool(caught >= 2 / 3 and false <= 1 / 3),
                                            "draws_meeting_bar": float(((v[:, 0] >= 2 / 3) & (v[:, 1] <= 1 / 3)).mean())}
        out["conditions"][name] = row
    judged = [r for r in out["conditions"].values() if r["large_misses"] >= 8]
    out["passes"] = {rule: all(r["rules"][DECIDES][rule]["meets_bar"] for r in judged) for rule in ("fixed", "R1", "R2")}
    out["conditions_judged"] = len(judged)
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    s = sub.add_parser("score")
    s.add_argument("--bundle", type=Path, required=True)
    s.add_argument("--onnx", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("judge")
    s.add_argument("--scores", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    {"score": score, "judge": judge}[a.step](a)


if __name__ == "__main__":
    main()
