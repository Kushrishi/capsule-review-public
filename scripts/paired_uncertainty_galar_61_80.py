"""Recheck the locked Galar 61-80 result from its public aggregate.

Recomputes the pre-registered primary endpoint and test, and adds a paired t
interval. The interval was not pre-registered and does not change the decision.

    python scripts/paired_uncertainty_galar_61_80.py
"""
from __future__ import annotations

import itertools
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.paired_uncertainty_galar_11_20 import t_quantile  # noqa: E402

AGGREGATE = ROOT / "research" / "experiments" / "galar-61-80" / "aggregate.json"


def analyse(aggregate: dict) -> dict:
    diffs, names = [], []
    for exam, result in aggregate["examinations"].items():
        runs = result["positive_annotation_runs"]
        if not runs:
            continue
        row = next(r for r in result["review_results"] if r["review_percent"] == 10)["policies"]
        hit = {m: row[m]["distinct_positive_annotation_runs_hit"] for m in ("score_bin", "uniform")}
        names.append(int(exam))
        diffs.append((hit["score_bin"] - hit["uniform"]) / runs)
    n, mean = len(diffs), statistics.mean(diffs)
    flips = [sum(s * d for s, d in zip(signs, diffs)) for signs in itertools.product((1, -1), repeat=n)]
    p = sum(f >= sum(diffs) - 1e-12 for f in flips) / len(flips)
    saved = aggregate["primary"]
    if abs(mean - saved["mean_score_bin_minus_uniform_run_recall"]) > 1e-9 or p != saved["one_sided_sign_flip_p"]:
        raise ValueError("The recomputed primary result does not match the saved aggregate.")
    half = t_quantile(0.975, n - 1) * statistics.stdev(diffs) / math.sqrt(n)
    return {"examinations": names, "differences_pp": [round(100 * d, 4) for d in diffs],
            "better_worse_tied": [sum(d > 0 for d in diffs), sum(d < 0 for d in diffs), sum(d == 0 for d in diffs)],
            "mean_difference_pp": 100 * mean, "one_sided_sign_flip_p": p, "decision": saved["decision"],
            "t95_interval_pp": [100 * (mean - half), 100 * (mean + half)]}


if __name__ == "__main__":
    print(json.dumps(analyse(json.loads(AGGREGATE.read_text(encoding="utf-8"))), indent=2))
