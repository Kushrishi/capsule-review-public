"""Run the pre-registered Galar 61-80 test in four separate, one-way steps.

Protocol: research/docs/GALAR_61_80_SHORT_EVENT_LOCK_20261215.md, amendments
1 and 2, and the stage 2 model record. Private inputs and outputs stay outside
Git; only the seal and the aggregate are meant for publication.

    eligible  read frame numbers and label availability only, never polarity
    score     score every eligible image with the frozen checkpoint
    seal      freeze all queues and print one SHA-256 to publish
    evaluate  check the published seal, then open the labels, once

With --rehearsal the same code runs on development examinations only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import itertools
import json
import os
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from capsule_review.unseen_evaluation import evaluate_frozen_queues, freeze_queues  # noqa: E402
from verify_galar_eligibility import LABEL_SHA, digest_file, project_csv  # noqa: E402

TEST = tuple(range(61, 81))
ALPHA, MIN_DEFINED = 0.05, 5
SEAL = "research/experiments/galar-61-80/seal.json"
STAGE2 = "research/docs/GALAR_61_80_SHORT_EVENT_LOCK_STAGE_2.json"


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def write_new(path: Path, value, *, private: bool) -> None:
    """Create only; a finished step is never overwritten."""
    if private and path.resolve().is_relative_to(ROOT):
        raise SystemExit("Private output must stay outside the repository.")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600 if private else 0o644)
    with os.fdopen(fd, "w") as out:
        out.write(json.dumps(value, indent=None if private else 2, allow_nan=False) + "\n")


def cohort(a) -> tuple[int, ...]:
    if not a.rehearsal:
        return TEST
    lo, hi = map(int, a.rehearsal.split("-"))
    if not 1 <= lo <= hi <= 60:
        raise SystemExit("A rehearsal may only use development examinations 1-60.")
    return tuple(range(lo, hi + 1))


def stride_rule(frames: list[int]) -> tuple[str, list[int]]:
    """Amendment 1, from frame numbers alone."""
    steps = Counter(b - a for a, b in zip(frames, frames[1:]))
    total = max(1, len(frames) - 1)
    if steps[5] / total >= .95:
        return "stride 5, unchanged", frames
    if steps[1] / total >= .95:
        return "stride 1, every fifth frame kept", [f for f in frames if f % 5 == 0]
    return "technical gate failed: unsupported stride", []


def sign_flip_p(diffs: list[float]) -> float:
    """Exact one-sided paired sign-flip p over all 2^m assignments."""
    observed = sum(diffs)
    hits = sum(sum(s * d for s, d in zip(signs, diffs)) >= observed - 1e-12
               for signs in itertools.product((1, -1), repeat=len(diffs)))
    return hits / 2 ** len(diffs)


def auroc_ap(positive: list[bool], scores: list[float]) -> tuple[float, float]:
    """AUROC with ties counted half; step-wise average precision."""
    p = sum(positive)
    n = len(positive) - p
    if not p or not n:
        raise ValueError("AUROC and average precision need both classes.")
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    tp = fp = 0
    area = ap = 0.0
    for _, group in itertools.groupby(order, key=lambda i: scores[i]):
        group = list(group)
        gained = sum(positive[i] for i in group)
        lost = len(group) - gained
        area += lost * (tp + gained / 2)
        tp, fp = tp + gained, fp + lost
        ap += gained / p * tp / (tp + fp)
    return area / (p * n), ap


def eligible(a) -> None:
    if digest_file(a.labels_zip) != LABEL_SHA:
        raise SystemExit("Label archive identity mismatch.")
    private, public = {}, {}
    with zipfile.ZipFile(a.labels_zip) as archive:
        for exam in cohort(a):
            with archive.open(f"{exam}.csv") as raw, io.TextIOWrapper(raw, "utf-8-sig", newline="") as text:
                rows = project_csv(text)  # both binary labels map to the same word
            rule, kept = stride_rule([r["frame"] for r in rows])
            binary = {r["frame"] for r in rows if r["eligibility"] == "binary"}
            frames = [f for f in kept if f in binary]
            images = {int(p.stem[6:]) for p in (a.cache / str(exam)).glob("frame_*.jpg")}
            missing = len(set(frames) - images)
            if frames and stride_rule(frames)[0] != "stride 5, unchanged":
                rule, frames = "technical gate failed: eligible frames are not a stride-5 stream", []
            public[exam] = {"published_rows": len(rows), "unknown": len(rows) - len(binary), "rule": rule,
                            "eligible": len(frames), "missing_images": missing}
            private[exam] = frames
            print(exam, public[exam], flush=True)
    if any(v["missing_images"] for v in public.values()):
        raise SystemExit("Eligible images are missing. Fix the source before scoring.")
    write_new(a.work / "eligible.json", {"frames": private, "public": public}, private=True)


def score(a) -> None:
    import torch
    from short_event_detector import Frames, build_model, device
    sha = digest_file(a.model)
    if not a.rehearsal and sha != json.loads((ROOT / STAGE2).read_text())["checkpoint_sha256"]:
        raise SystemExit("This is not the checkpoint frozen in stage 2.")
    ck = torch.load(a.model, map_location="cpu")
    if set(ck["exams"]) & set(TEST):
        raise SystemExit("Checkpoint was fitted on a test examination.")
    dev = device()
    model = build_model(ck["arch"], pretrained=False)
    model.load_state_dict(ck["state"])
    model = model.to(dev).eval().to(memory_format=torch.channels_last)
    hashes = {}
    with open(a.cache / "manifest.jsonl") as f:
        for line in f:
            r = json.loads(line)
            hashes[int(r["video"]), int(Path(r["file"]).stem[6:])] = r["sha256"]
    out = {}
    with torch.no_grad():
        for exam, frames in json.loads((a.work / "eligible.json").read_text())["frames"].items():
            if not frames:
                continue
            values = []
            for x in torch.utils.data.DataLoader(Frames(a.cache, [(int(exam), f) for f in frames]),
                                                 batch_size=256, num_workers=a.workers):
                x = x.to(dev).to(memory_format=torch.channels_last)
                p = (torch.sigmoid(model(x)) + torch.sigmoid(model(x.flip(3)))) / 2
                values += p.squeeze(1).float().cpu().tolist()
            out[exam] = {"frames": frames, "scores": [min(1.0, max(0.0, v)) for v in values],
                         "image_sha256": [hashes[int(exam), f] for f in frames]}
            print(f"exam {exam}: {len(frames)} scored", flush=True)
    write_new(a.work / "scores.json", {"checkpoint_sha256": sha, "exams": out}, private=True)


def frozen(work: Path):
    """Rebuild every queue from the stored scores, with one hash over all of it."""
    data = json.loads((work / "scores.json").read_text())
    queues = {e: freeze_queues(d["frames"], d["image_sha256"], d["scores"]) for e, d in data["exams"].items()}
    record = {e: {"input": q.input_commitment_sha256,
                  "queues": hashlib.sha256(canonical(q.selection_by_percent)).hexdigest()}
              for e, q in queues.items()}
    master = hashlib.sha256(canonical({"checkpoint": data["checkpoint_sha256"], "exams": record})).hexdigest()
    return data, queues, master


def seal(a) -> None:
    data, queues, master = frozen(a.work)
    value = {"schema_version": 1, "rehearsal": bool(a.rehearsal),
             "status": "All scores and queues frozen. No outcome label has been read.",
             "master_sha256": master, "checkpoint_sha256": data["checkpoint_sha256"],
             "eligibility": json.loads((a.work / "eligible.json").read_text())["public"]}
    write_new(a.work / "seal.json" if a.rehearsal else ROOT / SEAL, value, private=bool(a.rehearsal))
    print("master SHA-256", master)


def evaluate(a) -> None:
    data, queues, master = frozen(a.work)
    if a.rehearsal:
        published = json.loads((a.work / "seal.json").read_text())
    else:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, check=True)
        published = json.loads(subprocess.run(["git", "show", f"origin/main:{SEAL}"], cwd=ROOT, check=True,
                                              capture_output=True, text=True).stdout)
    if published["master_sha256"] != master:
        raise SystemExit("Scores or queues differ from the published seal.")
    output = a.work / "aggregate.json"
    if output.exists():
        raise SystemExit("This test has already been evaluated. It runs once.")
    if digest_file(a.labels_zip) != LABEL_SHA:
        raise SystemExit("Label archive identity mismatch.")
    exams, diffs, pooled_y, pooled_s = {}, [], [], []
    with zipfile.ZipFile(a.labels_zip) as archive:
        for exam, frozen_queues in queues.items():
            keep = set(frozen_queues.source_frames)
            with archive.open(f"{exam}.csv") as raw, io.TextIOWrapper(raw, "utf-8-sig", newline="") as text:
                rows = [(r["frame"], r["blood"]) for r in csv.DictReader(text) if int(r["frame"]) in keep]
            stream = io.StringIO()
            csv.writer(stream, lineterminator="\n").writerows([("frame", "blood"), *rows])
            result = evaluate_frozen_queues(frozen_queues, stream.getvalue().encode())
            y, s = [b == "1" for _, b in rows], data["exams"][exam]["scores"]
            pooled_y += y
            pooled_s += s
            quality = {"prevalence": sum(y) / len(y), "auroc": None, "average_precision": None,
                       "share_scoring_half_or_more": sum(v >= .5 for v in s) / len(s)}
            if any(y):
                quality["auroc"], quality["average_precision"] = auroc_ap(y, s)
                policies = next(r for r in result["review_results"] if r["review_percent"] == 10)["policies"]
                hit = {m: policies[m]["distinct_positive_annotation_runs_hit"] for m in ("score_bin", "uniform")}
                diffs.append((hit["score_bin"] - hit["uniform"]) / result["positive_annotation_runs"])
            exams[exam] = {**result, "detector_quality": quality}
    m = len(diffs)
    mean = sum(diffs) / m if m else None
    p = sign_flip_p(diffs) if m else None
    if m < MIN_DEFINED:
        decision = "underpowered, descriptive only"
    else:
        decision = "better than uniform" if mean > 0 and p < ALPHA else "not shown"
    defined = [e["detector_quality"] for e in exams.values() if e["detector_quality"]["auroc"] is not None]
    summary = {}
    for key in ("auroc", "average_precision"):
        values = [q[key] for q in defined]
        if values:
            summary[key] = {"mean_of_examinations": sum(values) / m, "lowest": min(values), "highest": max(values)}
    if any(pooled_y):
        pooled = auroc_ap(pooled_y, pooled_s)
        summary["pooled"] = {"auroc": pooled[0], "average_precision": pooled[1]}
    value = {"schema_version": 1, "rehearsal": bool(a.rehearsal), "master_sha256": master,
             "checkpoint_sha256": data["checkpoint_sha256"],
             "primary": {"workload_percent": 10, "examinations_with_positives": m,
                         "mean_score_bin_minus_uniform_run_recall": mean, "one_sided_sign_flip_p": p,
                         "leave_one_out_range": [min(x), max(x)] if (x := [(sum(diffs) - d) / (m - 1) for d in diffs]
                                                                    if m > 1 else []) else None,
                         "decision": decision},
             "detector_quality": summary, "examinations": exams}
    write_new(output, value, private=True)
    print(json.dumps({"primary": value["primary"], "detector_quality": summary}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("eligible", "score", "seal", "evaluate"))
    ap.add_argument("--work", type=Path, required=True, help="private folder outside the repository")
    ap.add_argument("--labels-zip", type=Path)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--model", type=Path)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--rehearsal", metavar="LO-HI", help="development examinations, for example 11-20")
    a = ap.parse_args()
    {"eligible": eligible, "score": score, "seal": seal, "evaluate": evaluate}[a.step](a)


if __name__ == "__main__":
    main()
