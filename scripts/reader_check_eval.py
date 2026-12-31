#!/usr/bin/env python3
"""Count the looks the viewer's own reader check needs on the 98 development exams.

Amendment 3 of research/docs/STOPPED_RECORDING_DEV_PLAN_20261231.md. Runs `capsule_review.anatomy.next_look`, the code
the viewer uses. The labels play a perfect reader, so this counts looks, not accuracy.

    python scripts/reader_check_eval.py --scores DIR --out result.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
from adaptive_cutoff_dev import ALLOWED, logp, reference  # noqa: E402
from capsule_review.anatomy import crossing_belief, next_look, ordered_crossings  # noqa: E402
from stopped_recording_dev import NO_SCORED_COLON, looks, typical  # noqa: E402

UNCLEAR, SEED = .10, 20261231


def settle(belief: list[float], suggested: int, truth: int, unclear: np.ndarray) -> tuple[int, int]:
    """(looks, places left) when images marked unclear get "can't tell"."""
    answers: dict[int, bool | None] = {}
    while (step := next_look(belief, suggested, answers))["look"] is not None:
        i = step["look"]
        answers[i] = None if unclear[i] else i < truth
    if not step["low"] <= truth <= step["high"]:
        raise SystemExit("The labelled crossing was lost.")
    return len(answers), step["high"] - step["low"]


def summary(v: list[int]) -> dict:
    a = np.array(v)
    return {"mean": float(a.mean()), "median": float(np.median(a)), "most": int(a.max()), "within_14": int((a <= 14).sum())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    paths = sorted(a.scores.glob("s*.npz"))
    if [int(p.stem[1:]) for p in paths] != ALLOWED:
        raise SystemExit(f"Expected the 100 development examinations, found {len(paths)}.")
    exams = [dict(np.load(p)) for p in paths if p.stem not in NO_SCORED_COLON]
    truth = [reference(d["section"]) for d in exams]
    share = np.array([[t / len(d["section"]) for t in at] for at, d in zip(truth, exams)])
    rng = np.random.default_rng(SEED)
    viewer, plain, vague, left = [], [], [], []
    for i, d in enumerate(exams):
        rows = [tuple(r) for r in np.exp(logp(d["original"], 1.)).tolist()]
        n, rest, path = len(rows), np.arange(len(exams)) != i, ordered_crossings(rows)
        blur, total = rng.random(n) < UNCLEAR, np.zeros(4, int)
        for c in (0, 1):
            belief = crossing_belief(rows, c)
            total[0] += settle(belief, path[c], truth[i][c], np.zeros(n, bool))[0]
            total[1] += looks(truth[i][c], n, typical(share[rest, c], n), None)
            total[2:] += settle(belief, path[c], truth[i][c], blur)
        for into, v in zip((viewer, plain, vague, left), total.tolist()):
            into.append(v)
    saved = 1 - float(np.mean(viewer) / np.mean(plain))
    out = {"plan": "STOPPED_RECORDING_DEV_PLAN_20261231.md, amendment 3", "examinations": len(exams),
           "note": "Development only. Perfect reader. Both crossings, to the nearest scored image (every 20th).",
           "viewer": summary(viewer), "without_model": summary(plain), "saved": saved,
           "passes": bool(saved >= .40 and sum(v <= 14 for v in viewer) >= .95 * len(exams)),
           "one_in_ten_unclear": summary(vague) | {"exams_not_settled_exactly": int(sum(v > 0 for v in left)), "most_places_left": int(max(left))}}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
