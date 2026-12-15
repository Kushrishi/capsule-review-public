"""Score the frozen Galar blood detector on outside labelled images, once.

Plan: research/docs/OUTSIDE_DETECTOR_CHECK_LOCK_20261215.md. Two separate steps,
so that scores are fixed before any label is joined. Inputs and individual
outputs stay outside Git; only the aggregate is meant for publication.

    score     shrink and score every image; never opens a label file
    seeai     check the recorded score hash, then join the SEE-AI labels
    kvasir    the same for Kvasir-Capsule, whose file names carry CLASS__VIDEO_FRAME

    python scripts/outside_detector_check.py score --images DIR --cache DIR --model M --out scores.json
    python scripts/outside_detector_check.py seeai --scores scores.json --sha256 HASH --labels DIR --out aggregate.json
    python scripts/outside_detector_check.py kvasir --scores scores.json --sha256 HASH --out aggregate.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]
STAGE2 = ROOT / "research/docs/GALAR_61_80_SHORT_EVENT_LOCK_STAGE_2.json"
SEEAI = ("angiodysplasia", "erosion", "stenosis", "lymphangiectasis", "lymph follicle", "SMT",
         "polyp like", "bleeding", "diverticula", "redness", "foreign body", "venous")
BLEEDING = SEEAI.index("bleeding")


def digest(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_new(path: Path, value) -> None:
    with open(path, "x", encoding="utf-8") as f:
        f.write(json.dumps(value, indent=1, allow_nan=False) + "\n")


def prepare(args: tuple[str, str]) -> tuple[str, str | None]:
    """Decode, hash the RGB pixels, and write the Galar-style 256 px JPEG."""
    from PIL import Image
    src, dst = args
    try:
        im = Image.open(src).convert("RGB")
    except (OSError, ValueError):
        return Path(src).stem, None
    rgb = hashlib.sha256(repr(im.size).encode() + im.tobytes()).hexdigest()
    s = 256 / min(im.size)
    im = im.resize(tuple(max(1, round(v * s)) for v in im.size), Image.BILINEAR)
    im.save(dst, "JPEG", quality=95)
    return Path(src).stem, rgb


def auroc(y: np.ndarray, s: np.ndarray) -> float:
    """Mann-Whitney AUROC; ties count half."""
    from scipy.stats import rankdata
    p = int(y.sum())
    n = len(y) - p
    return float((rankdata(s)[y].sum() - p * (p + 1) / 2) / (p * n))


def average_precision(y: np.ndarray, s: np.ndarray) -> float:
    order = np.argsort(-s, kind="stable")
    hit, value = np.cumsum(y[order]), s[order]
    last = np.r_[value[1:] != value[:-1], True]
    tp, seen = hit[last], np.flatnonzero(last) + 1
    return float((np.diff(np.r_[0, tp]) * tp / seen).sum() / hit[-1])


def score(a) -> None:
    import torch
    from short_event_detector import Frames, build_model, device
    sha = digest(a.model)
    if sha != json.loads(STAGE2.read_text())["checkpoint_sha256"]:
        raise SystemExit("This is not the frozen checkpoint.")
    (a.cache / "0").mkdir(parents=True, exist_ok=False)  # the folder layout the frozen loader expects
    files = sorted(p for p in a.images.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if len({p.stem for p in files}) != len(files):
        raise SystemExit("Image names are not unique.")
    with ProcessPoolExecutor() as pool:
        rgb = dict(pool.map(prepare, [(str(p), str(a.cache / "0" / f"frame_{i:06d}.jpg")) for i, p in enumerate(files)], chunksize=64))
    usable = [(i, p.stem) for i, p in enumerate(files) if rgb[p.stem]]
    names = [n for _, n in usable]
    ck = torch.load(a.model, map_location="cpu")
    dev = device()
    model = build_model(ck["arch"], pretrained=False)
    model.load_state_dict(ck["state"])
    model = model.to(dev).eval().to(memory_format=torch.channels_last)
    values: list[float] = []
    with torch.no_grad():
        for x in torch.utils.data.DataLoader(Frames(a.cache, [(0, i) for i, _ in usable]),
                                             batch_size=256, num_workers=10):
            x = x.to(dev).to(memory_format=torch.channels_last)
            p = (torch.sigmoid(model(x)) + torch.sigmoid(model(x.flip(3)))) / 2
            values += p.squeeze(1).float().cpu().tolist()
    write_new(a.out, {"checkpoint_sha256": sha, "undecodable": sorted(k for k, v in rgb.items() if not v),
                      "images": {n: [v, rgb[n]] for n, v in zip(names, values)}})
    print(f"{len(names)} scored; scores SHA-256 {digest(a.out)}")


def seeai(a) -> None:
    if digest(a.scores) != a.sha256:
        raise SystemExit("Scores differ from the recorded hash.")
    data = json.loads(a.scores.read_text())
    labels: dict[str, frozenset[int]] = {}
    for name in data["images"]:
        text = (a.labels / f"{name}.txt").read_text()
        found = frozenset(int(line.split()[0]) for line in text.splitlines() if line.strip())
        if any(c not in range(len(SEEAI)) for c in found):
            raise SystemExit("Unknown class index.")
        labels[name] = found
    groups: dict[str, list[str]] = {}
    for name, (_, rgb) in data["images"].items():
        groups.setdefault(rgb, []).append(name)
    keep, conflicts, copies = [], 0, 0
    for members in groups.values():
        if len({BLEEDING in labels[n] for n in members}) > 1:
            conflicts += len(members)
        else:
            keep.append(members[0])
            copies += len(members) - 1
    s = np.array([data["images"][n][0] for n in keep])
    y = np.array([BLEEDING in labels[n] for n in keep])
    normal = np.array([not labels[n] for n in keep])
    rng = np.random.default_rng(17)
    pos, neg = np.flatnonzero(y), np.flatnonzero(~y)
    boots = np.array([[auroc(y[i], s[i]), average_precision(y[i], s[i])] for i in (
        np.r_[rng.choice(pos, len(pos)), rng.choice(neg, len(neg))] for _ in range(10_000))])
    low, high = np.percentile(boots, [2.5, 97.5], axis=0)
    point = auroc(y, s)
    if low[0] <= .5 <= high[0]:
        wording = "not distinguishable from chance"
    else:
        wording = ("ranking carried over" if point >= .80 else
                   "ranking carried over in part" if point >= .65 else "ranking did not carry over")
    versus = lambda other: auroc(y[y | other], s[y | other])  # noqa: E731
    called = s >= .5
    by_class = {}
    for index, label in enumerate(SEEAI):
        other = np.array([index in labels[n] for n in keep]) & ~y
        if index != BLEEDING and other.sum() >= 50:
            by_class[label] = {"images": int(other.sum()), "auroc": versus(other)}
    write_new(a.out, {
        "schema_version": 1, "source": "SEE-AI, Kaggle capsuleyolo/kyucapsule version 8, CC BY 4.0",
        "plan": "research/docs/OUTSIDE_DETECTOR_CHECK_LOCK_20261215.md",
        "checkpoint_sha256": data["checkpoint_sha256"], "scores_sha256": a.sha256,
        "images": len(keep), "bleeding_images": int(y.sum()), "normal_images": int(normal.sum()),
        "undecodable": len(data["undecodable"]), "exact_copies_dropped": copies, "conflicting_copies_removed": conflicts,
        "primary": {"auroc": point, "interval_95": [float(low[0]), float(high[0])], "wording": wording,
                    "interval_method": "percentile bootstrap of images within class, 10,000 resamples, seed 17; "
                                       "too narrow because procedures are not identified"},
        "average_precision": {"value": average_precision(y, s), "interval_95": [float(low[1]), float(high[1])],
                              "share_positive": float(y.mean())},
        "secondary": {"auroc_vs_normal": versus(normal), "auroc_vs_other_findings": versus(~y & ~normal),
                      "auroc_vs_class": by_class,
                      "at_score_0.5": {"sensitivity": float(called[y].mean()), "specificity": float((~called[~y]).mean()),
                                       "precision": float(y[called].mean()) if called.any() else None}}})
    print(a.out.read_text())


def kvasir(a) -> None:
    """Descriptive only: the fresh-blood images come from two videos."""
    if digest(a.scores) != a.sha256:
        raise SystemExit("Scores differ from the recorded hash.")
    data = json.loads(a.scores.read_text())
    frames: dict[str, dict] = {}  # one image can be published under two classes
    for name, (value, rgb) in data["images"].items():
        label, frame = name.split("__", 1)
        row = frames.setdefault(frame, {"score": value, "rgb": rgb, "labels": set()})
        if row["rgb"] != rgb:
            raise SystemExit("One frame name has two different images.")
        row["labels"].add(label)
    groups: dict[str, list[str]] = {}
    for frame, row in frames.items():
        groups.setdefault(row["rgb"], []).append(frame)
    keep, conflicts, copies = [], 0, 0
    for members in groups.values():
        if len({"blood_fresh" in frames[m]["labels"] for m in members}) > 1:
            conflicts += len(members)
        else:
            keep.append(members[0])
            copies += len(members) - 1
    s = np.array([frames[f]["score"] for f in keep])
    video = np.array([f.rsplit("_", 1)[0] for f in keep])
    y = np.array(["blood_fresh" in frames[f]["labels"] for f in keep])
    hematin = np.array(["blood_hematin" in frames[f]["labels"] for f in keep]) & ~y
    neg = ~y & ~hematin

    def pair(pos, other):
        use = pos | other
        return {"positives": int(pos.sum()), "negatives": int(other.sum()), "auroc": auroc(pos[use], s[use]),
                "average_precision": average_precision(pos[use], s[use])}

    videos = []
    for v in sorted(set(video[y]), key=lambda v: -int((y & (video == v)).sum())):
        here = y & (video == v)
        inside = neg & (video == v)
        videos.append({"against_all_negatives": pair(here, neg),
                       "inside_the_video": pair(here, inside) if inside.any() else None,
                       "share_scoring_half_or_more": float((s[here] >= .5).mean())})
    write_new(a.out, {
        "schema_version": 1, "source": "Kvasir-Capsule labelled images, doi:10.17605/OSF.IO/DV2AG",
        "plan": "research/docs/OUTSIDE_DETECTOR_CHECK_LOCK_20261215.md",
        "status": "descriptive only; fresh blood comes from too few videos for an interval or a general claim",
        "checkpoint_sha256": data["checkpoint_sha256"], "scores_sha256": a.sha256,
        "images": len(keep), "videos": len(set(video)), "undecodable": len(data["undecodable"]),
        "exact_copies_dropped": copies, "conflicting_copies_removed": conflicts,
        "fresh_blood_videos": videos, "pooled_dominated_by_one_video": pair(y, neg),
        "hematin": pair(hematin, neg) if hematin.any() else None,
        "negatives_scoring_half_or_more": float((s[neg] >= .5).mean())})
    print(a.out.read_text())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("score")
    for flag in ("--images", "--cache", "--model", "--out"):
        p.add_argument(flag, type=Path, required=True)
    p = sub.add_parser("seeai")
    for flag in ("--scores", "--labels", "--out"):
        p.add_argument(flag, type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p = sub.add_parser("kvasir")
    for flag in ("--scores", "--out"):
        p.add_argument(flag, type=Path, required=True)
    p.add_argument("--sha256", required=True)
    a = ap.parse_args()
    {"score": score, "seeai": seeai, "kvasir": kvasir}[a.step](a)


if __name__ == "__main__":
    main()
