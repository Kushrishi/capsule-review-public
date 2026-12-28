#!/usr/bin/env python3
"""Development check: places to look when the position warning fires.

Plan: research/docs/OTHER_PLACES_DEV_PLAN_20261228.md. Only the 100 Rhode Island development exams.

    python scripts/other_places_dev.py --scores DIR --out result.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_cutoff_dev import ALLOWED, PIXELS, logp, reference  # noqa: E402
from position_warning import CUTOFF, FLOOR, WINDOW, best, certainty  # noqa: E402

PLACES = 3


def forced(lp: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Best ordered path score with each crossing held at every position."""
    total = np.vstack([np.zeros(3), np.cumsum(lp, axis=0)])
    first, second = total[:, 0] - total[:, 1], total[:, 1] - total[:, 2]
    after = np.maximum.accumulate(second[::-1])[::-1]
    return first + after, second + np.maximum.accumulate(first)


def places(lp: np.ndarray) -> list[list[int]]:
    n, out = len(lp), []
    for score, start in zip(forced(lp), best(lp)[:2]):
        found, score = [start], score.copy()
        while len(found) < PLACES:
            score[np.abs(np.arange(n + 1) - found[-1]) <= WINDOW * n] = -np.inf
            found.append(int(np.argmax(score)))
        out.append(found)
    return out


def hit(options, label, n: int) -> int | None:
    """Index of the first place within one window of the label, or None."""
    near = [i for i, p in enumerate(options) if abs(p - label) <= WINDOW * n]
    return near[0] if near else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    exams = [(int(p.stem[1:]), np.load(p)) for p in sorted(a.scores.glob("s*.npz"))]
    if [i for i, _ in exams] != ALLOWED:
        raise SystemExit(f"Expected the 100 development examinations, found {len(exams)}.")
    truth = np.array([np.array(reference(d["section"])) / len(d["section"]) for _, d in exams])
    out = {"plan": "OTHER_PLACES_DEV_PLAN_20261228.md", "note": "Development only.", "places": PLACES, "conditions": {}}
    for pixels in PIXELS:
        rows = []
        for i, (_, d) in enumerate(exams):
            lp = np.maximum(logp(d[pixels], 1.), FLOOR)
            n, label = len(lp), reference(d["section"])
            typical = np.quantile(np.delete(truth, i, 0), [.5, .25, .75], axis=0).T * n
            ours = [hit(o, t, n) for o, t in zip(places(lp), label)]
            plain = [hit(o, t, n) for o, t in zip(typical, label)]
            rows.append((any(h != 0 for h in ours), certainty(lp) < CUTOFF, None not in ours, None not in plain,
                         max((h for h in ours if h is not None), default=0)))
        bad, warned, found, plain, which = (np.array(v) for v in zip(*rows))
        groups = {"warned_large_misses": bad & warned, "all_large_misses": bad, "warned_others": ~bad & warned, "others": ~bad}
        out["conditions"][pixels] = {k: {"exams": int(g.sum()), "found": int((g & found).sum()),
                                         "found_by_typical_positions": int((g & plain).sum()),
                                         "answer_at_second_place": int((g & found & (which == 1)).sum()),
                                         "answer_at_third_place": int((g & found & (which == 2)).sum())}
                                     for k, g in groups.items()}
    main_row = out["conditions"]["original"]["warned_large_misses"]
    out["passes"] = bool(4 * main_row["found"] >= 3 * main_row["exams"] and main_row["found"] > main_row["found_by_typical_positions"])
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
