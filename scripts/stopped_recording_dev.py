#!/usr/bin/env python3
"""Development check: did the capsule reach the colon, and how many looks settle a crossing?

Plan: research/docs/STOPPED_RECORDING_DEV_PLAN_20261231.md. Only the 100 Rhode Island development exams.

    python scripts/stopped_recording_dev.py --scores DIR --out result.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_cutoff_dev import ALLOWED, PIXELS, STRIDE, logp, reference  # noqa: E402
from other_places_dev import forced  # noqa: E402
from position_warning import FLOOR, WINDOW, best, wilson  # noqa: E402

SEED, SMOOTH, SHORT = 20261231, 128, .05
NO_SCORED_COLON = {"s349", "s352"}            # amendment 2
KINDS = ("random_stop", "hardest_stop", "finished", "short_colon")


def lengths(y: np.ndarray, u: float) -> dict[str, int]:
    """How many scored images each made recording keeps. u in [0, 1) places the random stop."""
    a, b = reference(y)
    if not a < b < len(y):
        raise SystemExit("An examination has no small intestine or no colon.")
    return {"random_stop": a + 1 + int(u * (b - a)), "hardest_stop": b, "finished": len(y),
            "short_colon": min(len(y), b + max(5, round(SHORT * (len(y) - b))))}


def evidence(lp: np.ndarray) -> float:
    """Best path with colon minus best path without, per image of one window. Positive means reached."""
    second = forced(lp)[1]                       # value of the best path entering the colon at each place
    return float((second[:-1].max() - second[-1]) / max(1, int(WINDOW * len(lp))))


def smoothed_reached(lp: np.ndarray) -> bool:
    sigma = SMOOTH / STRIDE
    r = int(4 * sigma)
    k = np.exp(-.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    p = np.stack([np.convolve(np.pad(np.exp(lp[:, c]), r, mode="edge"), k / k.sum(), "valid") for c in range(3)], 1)
    return bool((p.argmax(1) == 2).any())


def marks(stops: np.ndarray, done: np.ndarray) -> tuple[float, float]:
    """(low, high) from other examinations. Reached is E > high; not reached is E < low."""
    high = float(np.sort(stops)[::-1][int(.02 * len(stops))])
    low = float(np.sort(done)[int(.01 * len(done))])
    return (low, high) if low <= high else ((low + high) / 2,) * 2


def answer(e: float, low: float, high: float) -> str:
    return "reached" if e > high else "not_reached" if e < low else "cant_tell"


def belief(value: np.ndarray, width: int) -> np.ndarray:
    v = np.exp((value - value.max()) / width)
    return v / v.sum()


def typical(shares: np.ndarray, n: int) -> np.ndarray:
    """Belief over places 0..n from the other examinations' labelled places."""
    x = np.arange(n + 1)[:, None] / n
    p = np.exp(-.5 * ((x - shares[None]) / .05) ** 2).sum(1)
    return .9 * p / p.sum() + .1 / (n + 1)


def looks(truth: int, n: int, p: np.ndarray, first: int | None) -> int:
    """Images shown until the crossing `truth` lies between neighbours. Image i is before it when i < truth."""
    low, high, seen = 0, n, 0                    # the crossing is one of low..high

    def show(i: int) -> None:
        nonlocal low, high, seen
        if low <= i < high:                      # otherwise its answer is already known
            seen += 1
            low, high = (i + 1, high) if i < truth else (low, i)

    if first is not None:
        show(first - 1)
        show(first)
    while low < high:
        c = np.cumsum(p[low:high + 1])
        show(low + min(int(np.searchsorted(c, c[-1] / 2)), high - low - 1))
    return seen


def judge_colon(exams: list, pixels: str) -> dict:
    u = np.random.default_rng(SEED).random(len(exams))
    e, now, smooth = ({k: [] for k in KINDS} for _ in range(3))
    for d, v in zip(exams, u):
        z, y = d[pixels], d["section"]
        for kind, m in lengths(y, v).items():
            lp = np.maximum(logp(z[:m], 1.), FLOOR)
            e[kind].append(evidence(lp))
            now[kind].append(best(lp)[1] < m)
            smooth[kind].append(smoothed_reached(lp))
    e = {k: np.array(v) for k, v in e.items()}
    three = {k: [] for k in KINDS}
    for i in range(len(exams)):
        rest = np.arange(len(exams)) != i
        low, high = marks(e["random_stop"][rest], e["finished"][rest])
        for k in KINDS:
            three[k].append(answer(e[k][i], low, high))
    out = {"said_reached": {}, "three_answers": {}}
    for k in KINDS:
        out["said_reached"][k] = {"present_tool": int(sum(now[k])), "smoothing": int(sum(smooth[k])),
                                  "present_tool_interval_95": wilson(int(sum(now[k])), len(exams))}
        out["three_answers"][k] = {s: three[k].count(s) for s in ("reached", "not_reached", "cant_tell")}
    out["marks_all"] = marks(e["random_stop"], e["finished"])
    t, r = out["three_answers"], out["said_reached"]["random_stop"]
    out["problem"] = max(r["present_tool"], r["smoothing"]) >= 5
    out["rule_passes"] = (t["random_stop"]["reached"] <= 3 and t["finished"]["not_reached"] <= 2
                          and max(t["random_stop"]["cant_tell"], t["finished"]["cant_tell"]) <= 10
                          and t["hardest_stop"]["reached"] <= 10)
    return out


def judge_looks(exams: list) -> dict:
    truth = [reference(d["section"]) for d in exams]
    share = np.array([[t / len(d["section"]) for t in at] for at, d in zip(truth, exams)])
    model, plain = [], []
    for i, d in enumerate(exams):
        lp = np.maximum(logp(d["original"], 1.), FLOOR)
        n, width, path = len(lp), max(1, int(WINDOW * len(lp))), best(lp)[:2]
        rest = np.arange(len(exams)) != i
        with_, without = 0, 0
        for c, value in enumerate(forced(lp)):
            usual = typical(share[rest, c], n)
            with_ += looks(truth[i][c], n, .5 * belief(value, width) + .5 * usual, path[c])
            without += looks(truth[i][c], n, usual, None)
        model.append(with_)
        plain.append(without)
    m, q = np.array(model), np.array(plain)
    saved = float(1 - m.mean() / q.mean())
    within = int((m <= 14).sum())
    return {"looks_with_model": {"mean": float(m.mean()), "median": float(np.median(m)), "most": int(m.max())},
            "looks_without": {"mean": float(q.mean()), "median": float(np.median(q)), "most": int(q.max())},
            "saved": saved, "within_14": within, "passes": bool(saved >= .40 and within >= .95 * len(exams))}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    paths = sorted(a.scores.glob("s*.npz"))
    if [int(p.stem[1:]) for p in paths] != ALLOWED:
        raise SystemExit(f"Expected the 100 development examinations, found {len(paths)}.")
    exams = {p.stem: dict(np.load(p)) for p in paths}
    empty = {name for name, d in exams.items() if not (d["section"] == 2).any()}
    if empty != NO_SCORED_COLON:
        raise SystemExit(f"Expected {sorted(NO_SCORED_COLON)} to have no scored colon image, found {sorted(empty)}.")
    exams = [d for name, d in exams.items() if name not in empty]
    out = {"plan": "STOPPED_RECORDING_DEV_PLAN_20261231.md", "note": "Development only. Cut recordings, perfect reader.",
           "examinations": len(exams), "left_out": sorted(empty),
           "colon": {p: judge_colon(exams, p) for p in PIXELS}, "looks": judge_looks(exams)}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
