"""Uncertainty for the Galar 11-20 primary comparison at the 10% budget.

Reads the saved per-examination results and prints paired statistics for
score-per-bin minus uniform annotation-run recall. Standard library only.

    python scripts/paired_uncertainty_galar_11_20.py

The six defined examinations are weighted equally, as in the original
analysis. With n=6 these numbers describe how little the data can say;
they are not evidence of no effect.
"""
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
import statistics

AGGREGATE = (Path(__file__).resolve().parents[1] / "research" / "experiments"
             / "galar-unseen-11-20-20261104" / "aggregate.json")


def t_cdf(x: float, df: int, steps: int = 4000) -> float:
    """Student t CDF by Simpson integration of the density from 0 to x."""
    if x == 0:
        return 0.5
    c = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)
    pdf = lambda u: c * (1 + u * u / df) ** (-(df + 1) / 2)
    a, b = 0.0, abs(x)
    h = (b - a) / steps
    area = pdf(a) + pdf(b) + sum((4 if i % 2 else 2) * pdf(a + i * h) for i in range(1, steps))
    half = area * h / 3
    return 0.5 + half if x > 0 else 0.5 - half


def t_quantile(p: float, df: int) -> float:
    lo, hi = 0.0, 100.0
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if t_cdf(mid, df) < p else (lo, mid)
    return (lo + hi) / 2


def nearest_rank(sorted_values: list[float], p: float) -> float:
    return sorted_values[max(0, math.ceil(p * len(sorted_values)) - 1)]


def analyse(aggregate: dict) -> dict:
    if aggregate["primary_review_percent"] != 10:
        raise ValueError("Expected the 10% primary budget.")
    rows = [r for r in aggregate["primary_per_examination"] if r["difference"] is not None]
    diffs = [r["difference"] for r in rows]
    n = len(diffs)
    if n != aggregate["defined_primary_examinations"]:
        raise ValueError("Defined examination count does not match the aggregate.")
    mean = statistics.mean(diffs)
    if abs(mean - aggregate["mean_examination_level_score_bin_minus_uniform_run_recall"]) > 1e-8:
        raise ValueError("Mean difference does not match the saved aggregate.")
    better = sum(d > 0 for d in diffs)
    worse = sum(d < 0 for d in diffs)
    tied = n - better - worse
    if (better, worse, tied) != (aggregate["score_bin_better_at_primary"],
                                 aggregate["score_bin_worse_at_primary"],
                                 aggregate["score_bin_tied_at_primary"]):
        raise ValueError("Better/worse/tied split does not match the saved aggregate.")

    # Exact two-sided sign test, ties dropped.
    m, k = better + worse, min(better, worse)
    tail = sum(math.comb(m, i) for i in range(k + 1)) / 2 ** m
    sign_p = min(1.0, 2 * tail)

    # Exact sign-flip permutation test of the mean (all 2^n sign patterns).
    flips = [abs(sum(s * d for s, d in zip(signs, diffs))) / n
             for signs in itertools.product((1, -1), repeat=n)]
    perm_p = sum(f >= abs(mean) - 1e-12 for f in flips) / len(flips)

    # Paired t interval.
    sd = statistics.stdev(diffs)
    se = sd / math.sqrt(n)
    tq = t_quantile(0.975, n - 1)

    # Exact bootstrap over examinations (all n^n resamples, no random seed).
    boots = sorted(sum(c) / n for c in itertools.product(diffs, repeat=n))

    return {
        "source": str(AGGREGATE.relative_to(AGGREGATE.parents[3])),
        "examinations": [r["examination"] for r in rows],
        "differences_pp": [round(100 * d, 4) for d in diffs],
        "n": n,
        "better_worse_tied": [better, worse, tied],
        "mean_difference_pp": 100 * mean,
        "sd_pp": 100 * sd,
        "t_quantile_0975": tq,
        "t95_interval_pp": [100 * (mean - tq * se), 100 * (mean + tq * se)],
        "sign_test_two_sided_p": sign_p,
        "sign_flip_permutation_two_sided_p": perm_p,
        "exact_bootstrap_percentile95_pp": [100 * nearest_rank(boots, 0.025),
                                            100 * nearest_rank(boots, 0.975)],
    }


def main() -> None:
    print(json.dumps(analyse(json.loads(AGGREGATE.read_text(encoding="utf-8"))), indent=2))


if __name__ == "__main__":
    main()
