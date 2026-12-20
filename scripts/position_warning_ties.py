"""Correction to the baseline comparison: secondary measures that do not depend on examination order.

The frozen `compare` step (position_warning_baselines.py) breaks tied values by examination order. Two
baselines have many ties, so their risk-coverage curve, AURC, AUPRC and catches at the warning's flag
count depended on that order, and the bootstrap tended to put misses first within ties. This step
recomputes those measures for every signal as their expected value over a random order within ties.
AUROC already gives half credit to ties and is not recomputed. Found and written after the one compare
run (19 December 2026): exploratory, reported beside the frozen numbers, not in place of them.

    python scripts/position_warning_ties.py --signals signals.json --sha256 HASH --out ties.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "research/experiments/gut-position-warning-2/result.json"
WINDOW = .05


def groups(doubt: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Distinct values, most doubtful first, and the group index of each examination."""
    values, inverse = np.unique(-doubt, return_inverse=True)
    return values, inverse


def expected_flagged_misses(bad: np.ndarray, doubt: np.ndarray) -> np.ndarray:
    """Expected misses among the j most doubtful examinations, j = 0..n, with ties in random order."""
    _, g = groups(doubt)
    size, miss = np.bincount(g), np.bincount(g, weights=bad.astype(float))
    out, done, total = np.zeros(len(bad) + 1), 0, 0.
    for s, m in zip(size, miss):
        out[done + 1:done + s + 1] = total + m * np.arange(1, s + 1) / s
        done, total = done + s, total + m
    return out


def risk_coverage(bad: np.ndarray, doubt: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Same axes as the frozen step: j = 0..n-1 sent for review; risk = expected miss rate among the rest."""
    n = len(bad)
    kept = n - np.arange(n)
    left = bad.sum() - expected_flagged_misses(bad, doubt)[:n]
    return kept / n, left / kept


def aurc(bad: np.ndarray, doubt: np.ndarray) -> float:
    return float(risk_coverage(bad, doubt)[1].mean())


def caught(bad: np.ndarray, doubt: np.ndarray, k: int) -> float:
    return float(expected_flagged_misses(bad, doubt)[k])


def auprc(bad: np.ndarray, doubt: np.ndarray) -> float:
    """Average precision with each tied group treated as one threshold (as in scikit-learn)."""
    _, g = groups(doubt)
    tp, fp = np.cumsum(np.bincount(g, weights=bad.astype(float))), np.cumsum(np.bincount(g, weights=(~bad).astype(float)))
    recall, precision = tp / bad.sum(), tp / (tp + fp)
    return float(np.sum(np.diff(np.r_[0., recall]) * precision))


def ties(doubt: np.ndarray) -> int:
    """Examinations that share their value with at least one other."""
    _, g = groups(doubt)
    size = np.bincount(g)
    return int(size[size > 1].sum())


def run(a) -> None:
    if hashlib.sha256(a.signals.read_bytes()).hexdigest() != a.sha256:
        raise SystemExit("Signals differ from the recorded hash.")
    fixed = json.loads(a.signals.read_text())["by_examination"]
    rows = sorted(json.loads(RESULT.read_text())["by_examination"], key=lambda r: r["exam"])
    if sorted(fixed) != [r["exam"] for r in rows]:
        raise SystemExit("Signals and the warning test cover different examinations.")
    bad = np.array([max(r["error_pct"]) > 100 * WINDOW for r in rows])
    doubt = {"warning": -np.array([r["certainty"] for r in rows])}
    doubt |= {k: np.array([fixed[r["exam"]][k] for r in rows]) for k in fixed[rows[0]["exam"]] if k != "certainty_check"}
    k = int(sum(r["warned"] for r in rows))
    rng = np.random.default_rng(17)                          # the same draws as the frozen step
    pos, neg = np.flatnonzero(bad), np.flatnonzero(~bad)
    draws = [np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))]) for _ in range(10_000)]
    table = {}
    for name, v in doubt.items():
        table[name] = {"examinations_in_ties": ties(v), "auprc": auprc(bad, v), "aurc": aurc(bad, v),
                       "aurc_interval_95": np.percentile([aurc(bad[i], v[i]) for i in draws], [2.5, 97.5]).tolist(),
                       "risk_after_same_flag_count": float(risk_coverage(bad, v)[1][k]),
                       "caught_at_same_flag_count": caught(bad, v, k)}
    out = {"schema_version": 1, "signals_sha256": a.sha256, "status": "exploratory correction, after the compare run",
           "examinations": len(rows), "large_misses": int(bad.sum()), "flag_count": k, "all": table,
           "risk_coverage": {n: np.round(risk_coverage(bad, doubt[n])[1], 5).tolist()
                             for n in ("warning", "entropy_near", "tta_spread", "ensemble_spread")}}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    for name, v in table.items():
        print(f"{name:28s} ties {v['examinations_in_ties']:3d}  AURC {v['aurc']:.4f} "
              f"({v['aurc_interval_95'][0]:.4f}-{v['aurc_interval_95'][1]:.4f})  caught {v['caught_at_same_flag_count']:.1f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--signals", type=Path, required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--out", type=Path, required=True)
    run(ap.parse_args())


if __name__ == "__main__":
    main()
