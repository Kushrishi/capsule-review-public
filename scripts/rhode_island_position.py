#!/usr/bin/env python3
"""Test the frozen gut position model on complete examinations from Rhode Island.

Plan: research/docs/RHODE_ISLAND_POSITION_LOCK_20261216.md. Data: CC0, doi:10.6084/m9.figshare.c.6071216.v1

    python scripts/rhode_island_position.py choose
    python scripts/rhode_island_position.py score --bundles DIR --model final60.pt --out probs.json
    python scripts/rhode_island_position.py evaluate --bundles DIR --probs probs.json --sha256 HASH --out out.json

The archives keep each image in a folder named after its section. `score` orders images by
number, scores them and writes no folder name. Only `evaluate` reads the folder names.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
MODEL = "814a30e8c99c4a3afd60289760bc19552845bbeaf23385ebcb0822da9cf6feb3"
# Figshare article, file and MD5 are checked at download. 276-300 is left out: three of its studies were used before.
BUNDLES = ["001-025", "026-050", "051-075", "076-100", "101-125", "126-150", "151-175", "176-200", "201-225",
           "226-250", "251-275", "301-325", "326-350", "351-375", "376-400", "401-424"]
SECTION = {"1_esophagus": 0, "2_stomach": 0, "3_small_bowel": 1, "4_colon": 2}
IMAGE = re.compile(r"(?:^|/)([^/]+)/image-(\d+)\.png$")


def chosen() -> list[str]:
    return sorted(random.Random(17).sample(BUNDLES, 4))


def studies(folder: Path):
    """(name, bytes) of every study archive, whether bundled or on its own."""
    for path in sorted(folder.glob("*.zip")):
        if re.fullmatch(r"s\d+\.zip", path.name):
            yield path.stem, path.read_bytes()
            continue
        with zipfile.ZipFile(path) as outer:
            for item in sorted(outer.namelist()):
                if re.search(r"(?:^|/)s\d+\.zip$", item):
                    yield Path(item).stem, outer.read(item)


def images(archive: zipfile.ZipFile) -> list[tuple[int, str, str]]:
    """(number, member, folder) in image order."""
    found = sorted((int(m[2]), name, m[1]) for name in archive.namelist() if (m := IMAGE.search(name)))
    if len({number for number, _, _ in found}) != len(found):
        raise SystemExit("An image number appears twice.")
    return found


def score(a) -> None:
    import timm
    import torch
    import torch.nn.functional as F
    from gut_position import StoredImages, device

    if hashlib.sha256(a.model.read_bytes()).hexdigest() != MODEL:
        raise SystemExit("This is not the checkpoint named in the plan.")
    ck = torch.load(a.model, map_location="cpu")
    dev = device()
    model = timm.create_model(ck["arch"], num_classes=3)
    model.load_state_dict(ck["state"])
    model = model.to(dev).eval().to(memory_format=torch.channels_last)
    out = {}
    for name, data in studies(a.bundles):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rows = images(archive)
            stored = [io.BytesIO(archive.read(member)) for _, member, _ in rows]
        with torch.no_grad():
            logp = [F.log_softmax(model(x.to(dev).to(memory_format=torch.channels_last)), 1).float().cpu()
                    for x in torch.utils.data.DataLoader(StoredImages(stored), batch_size=256, num_workers=a.workers)]
        out[name] = {"images": [number for number, _, _ in rows],
                     "logp": [[round(v, 5) for v in row] for row in torch.cat(logp).tolist()]}
        print(f"{name}: {len(rows)}", flush=True)
    with open(a.out, "x") as f:
        json.dump(out, f)
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


def sign_flip(gain: np.ndarray, draws: int = 1_000_000) -> float:
    """One-sided p from random sign assignments, counting the observed one."""
    rng = np.random.default_rng(17)
    hits = sum(int((rng.choice([-1., 1.], (10_000, len(gain))) @ gain >= gain.sum() - 1e-12).sum())
               for _ in range(draws // 10_000))
    return (hits + 1) / (draws + 1)


def evaluate(a) -> None:
    from gut_position import crossings, reference

    if hashlib.sha256(a.probs.read_bytes()).hexdigest() != a.sha256:
        raise SystemExit("Predictions differ from the recorded hash.")
    probs, tests = json.loads(a.probs.read_text()), []
    for name, data in studies(a.bundles):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rows = images(archive)
        if [number for number, _, _ in rows] != probs[name]["images"]:
            raise SystemExit(f"{name}: images and labels do not line up.")
        classes = [SECTION.get(folder, -1) for _, _, folder in rows]
        tests.append((name, np.array(classes), np.array(probs[name]["logp"]), reference(classes)))
    if len(tests) != len(probs):
        raise SystemExit("A scored examination has no labels.")
    # The strongest fixed guess: set from the answers of these same examinations.
    guess = np.median([[x / len(y) for x in label] for _, y, _, label in tests], axis=0)
    result, pooled = [], np.zeros((3, 3), int)
    for name, y, logp, label in tests:
        n, known = len(y), y >= 0

        def place(path):
            return (np.arange(n) >= path[0]).astype(int) + (np.arange(n) >= path[1])

        path = crossings(logp)
        np.add.at(pooled, (y[known], place(path)[known]), 1)
        result.append({"exam": name, "images": n, "unknown_section": int((~known).sum()),
                       "agreement": {"model": float((place(path) == y)[known].mean()),
                                     "fixed_guess": float((place(np.round(guess * n)) == y)[known].mean()),
                                     "single_image": float((logp.argmax(1) == y)[known].mean()),
                                     "label": float((place(label) == y)[known].mean())},
                       "error_images": [int(m - t) for m, t in zip(path, label)],
                       "error_pct": [100 * abs(m - t) / n for m, t in zip(path, label)]})
    value = {k: np.array([r["agreement"][k] for r in result]) for k in result[0]["agreement"]}
    gain = value["model"] - value["fixed_guess"]
    p = sign_flip(gain)
    boots = np.random.default_rng(17).integers(0, len(gain), (10_000, len(gain)))
    error = np.array([r["error_pct"] for r in result])
    moved = np.abs(np.array([r["error_images"] for r in result]))
    f1 = 2 * np.diag(pooled) / np.maximum(1, pooled.sum(0) + pooled.sum(1))
    summary = {"schema_version": 1, "predictions_sha256": a.sha256, "examinations": len(result),
               "images": int(sum(r["images"] for r in result)),
               "primary": {"mean_gain_over_fixed_guess": float(gain.mean()), "p_one_sided": p,
                           "decision": "shown" if gain.mean() > 0 and p < .05 else "not shown"},
               "mean_agreement": {k: float(v.mean()) for k, v in value.items()},
               "model_agreement_interval_95": np.percentile(value["model"][boots].mean(1), [2.5, 97.5]).tolist(),
               "model_agreement_lowest": float(value["model"].min()),
               "large_misses": int((error > 5).any(1).sum()),
               "crossings": {name: {"median_error_images": float(np.median(moved[:, i])),
                                    "median_error_pct": float(np.median(error[:, i])),
                                    "within_1_pct": int((error[:, i] <= 1).sum()),
                                    "within_5_pct": int((error[:, i] <= 5).sum())}
                             for i, name in enumerate(("leaves_stomach", "enters_colon"))},
               "pooled": {"accuracy": float(np.trace(pooled) / pooled.sum()),
                          "f1": dict(zip(("upper_tract", "small_intestine", "colon"), f1.tolist()))},
               "by_examination": result}
    with open(a.out, "x") as f:
        f.write(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "by_examination"}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("choose")
    for name in ("score", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--bundles", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
    sub.choices["score"].add_argument("--model", type=Path, required=True)
    sub.choices["score"].add_argument("--workers", type=int, default=0)
    sub.choices["evaluate"].add_argument("--probs", type=Path, required=True)
    sub.choices["evaluate"].add_argument("--sha256", required=True)
    a = ap.parse_args()
    if a.step == "choose":
        print("\n".join(chosen()))
    else:
        {"score": score, "evaluate": evaluate}[a.step](a)


if __name__ == "__main__":
    main()
