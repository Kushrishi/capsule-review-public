#!/usr/bin/env python3
"""Test one fixed warning for examinations where the gut position model is badly wrong.

Plan: research/docs/GUT_POSITION_WARNING_LOCK_20261216.md

    python scripts/rhode_island_position.py score --bundles DIR/001-025 --model final60.pt --out PROBS/001-025.json
    python scripts/position_warning.py warn --probs PROBS --out warnings.json
    python scripts/position_warning.py evaluate --bundles DIR --probs PROBS --warnings warnings.json --sha256 HASH --out out.json

`warn` decides from the predictions alone. Only `evaluate` reads the section labels.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
WINDOW = .05      # a large miss is a crossing more than this share of the recording off
CUTOFF = 2.2      # warn when the second choice costs less than this per image of one window
FLOOR = np.log(1e-6)
USED = ("s280", "s284", "s288")


def best(logp: np.ndarray, avoid: tuple[int, int, int] | None = None) -> tuple[int, int, float]:
    """Best ordered split and its score. `avoid` is (crossing, centre, width): that crossing must lie outside."""
    n = len(logp)
    total = np.vstack([np.zeros(3), np.cumsum(logp, axis=0)])
    value = [total[:, 0] - total[:, 1], total[:, 1] - total[:, 2]]
    if avoid:
        which, centre, width = avoid
        value[which] = np.where(np.abs(np.arange(n + 1) - centre) <= width, -np.inf, value[which])
    both = np.maximum.accumulate(value[0]) + value[1]
    b = int(np.argmax(both))
    return int(np.argmax(value[0][:b + 1])), b, float(both[b] + total[n, 2])


def certainty(logp: np.ndarray) -> float:
    """Log score lost, per image of one window, when a crossing is forced more than one window away. Low is unsure."""
    logp = np.maximum(logp, FLOOR)
    width = max(1, int(WINDOW * len(logp)))
    a, b, score = best(logp)
    return min(score - best(logp, (which, at, width))[2] for which, at in ((0, a), (1, b))) / width


def predictions(folder: Path) -> dict:
    out: dict = {}
    for path in sorted(folder.glob("*.json")):
        part = json.loads(path.read_text())
        if out.keys() & part.keys():
            raise SystemExit("An examination was scored twice.")
        out |= part
    return {name: out[name] for name in sorted(out) if name not in USED}


def warn(a) -> None:
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(a.probs.glob("*.json"))}
    rows = {}
    for name, v in predictions(a.probs).items():
        value = certainty(np.array(v["logp"]))
        rows[name] = {"certainty": round(value, 6), "warned": value < CUTOFF}
    with open(a.out, "x") as f:
        f.write(json.dumps({"cutoff": CUTOFF, "predictions_sha256": hashes, "by_examination": rows}, indent=1) + "\n")
    print(len(rows), "examinations,", sum(r["warned"] for r in rows.values()), "warned")
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


def wilson(k: int, n: int) -> list[float]:
    if not n:
        return [0., 1.]
    z, p = 1.959964, k / n
    mid, half = p + z * z / (2 * n), z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [float(max(0., (mid - half) / (1 + z * z / n))), float(min(1., (mid + half) / (1 + z * z / n)))]


def auroc(bad: np.ndarray, doubt: np.ndarray) -> float:
    """Chance that a large miss is more doubtful than another examination. Ties count half."""
    high, low = doubt[bad][:, None], doubt[~bad][None]
    return float(((high > low) + .5 * (high == low)).mean())


def summary(bad: np.ndarray, warned: np.ndarray, doubt: np.ndarray) -> dict:
    caught, false, misses, others = int((bad & warned).sum()), int((~bad & warned).sum()), int(bad.sum()), int((~bad).sum())
    rng, seen = np.random.default_rng(17), auroc(bad, doubt)
    p = (sum(auroc(rng.permutation(bad), doubt) >= seen for _ in range(9_999)) + 1) / 10_000
    missed = misses - caught
    quiet = int((~warned).sum())
    return {"large_misses": misses, "caught": caught, "caught_share": caught / misses, "caught_interval_95": wilson(caught, misses),
            "other_examinations": others, "false_warnings": false, "false_share": false / others,
            "false_interval_95": wilson(false, others),
            "decision": "passes" if 3 * caught >= 2 * misses and 3 * false <= others else "fails",
            "auroc": seen, "auroc_p_one_sided": p,
            "large_miss_rate": {"all": misses / len(bad), "warned": caught / max(1, caught + false), "not_warned": missed / max(1, quiet),
                                "not_warned_interval_95": wilson(missed, quiet)}}


def evaluate(a) -> None:
    from gut_position import crossings, reference
    from rhode_island_position import SECTION, images, studies

    if hashlib.sha256(a.warnings.read_bytes()).hexdigest() != a.sha256:
        raise SystemExit("Warnings differ from the recorded hash.")
    fixed = json.loads(a.warnings.read_text())
    if fixed["predictions_sha256"] != {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(a.probs.glob("*.json"))}:
        raise SystemExit("Predictions changed after the warnings were fixed.")
    probs, rows = predictions(a.probs), []
    for folder in sorted(p for p in a.bundles.iterdir() if p.is_dir()):
        for name, data in studies(folder):
            if name in USED:
                continue
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                found = images(archive)
            if [number for number, _, _ in found] != probs[name]["images"]:
                raise SystemExit(f"{name}: images and labels do not line up.")
            y, n = np.array([SECTION.get(section, -1) for _, _, section in found]), len(found)
            path, label, known = crossings(np.array(probs[name]["logp"])), reference(y.tolist()), y >= 0
            place = (np.arange(n) >= path[0]).astype(int) + (np.arange(n) >= path[1])
            rows.append({"exam": name, "images": n, "unknown_section": int((~known).sum()),
                         "agreement": float((place == y)[known].mean()),
                         "error_pct": [100 * abs(m - t) / n for m, t in zip(path, label)], **fixed["by_examination"][name]})
    if {r["exam"] for r in rows} != probs.keys():
        raise SystemExit("A scored examination has no labels.")
    error = np.array([r["error_pct"] for r in rows])
    agreement = np.array([r["agreement"] for r in rows])
    boots = np.random.default_rng(17).integers(0, len(rows), (10_000, len(rows)))
    out = {"schema_version": 1, "warnings_sha256": a.sha256, "cutoff": CUTOFF, "examinations": len(rows),
           "images": sum(r["images"] for r in rows),
           "warning": summary((error > 100 * WINDOW).any(1), np.array([r["warned"] for r in rows]),
                              -np.array([r["certainty"] for r in rows])),
           "position": {"mean_agreement": float(agreement.mean()), "lowest": float(agreement.min()),
                        "interval_95": np.percentile(agreement[boots].mean(1), [2.5, 97.5]).tolist(),
                        "large_misses_leaves_stomach": int((error[:, 0] > 100 * WINDOW).sum()),
                        "large_misses_enters_colon": int((error[:, 1] > 100 * WINDOW).sum())},
           "by_examination": rows}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "by_examination"}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    for name in ("warn", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--probs", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
    sub.choices["evaluate"].add_argument("--bundles", type=Path, required=True)
    sub.choices["evaluate"].add_argument("--warnings", type=Path, required=True)
    sub.choices["evaluate"].add_argument("--sha256", required=True)
    a = ap.parse_args()
    {"warn": warn, "evaluate": evaluate}[a.step](a)


if __name__ == "__main__":
    main()
