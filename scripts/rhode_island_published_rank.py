#!/usr/bin/env python3
"""Rank the gut position model against the two published models on the Rhode Island collection.

Plan: research/docs/RHODE_ISLAND_PUBLISHED_RANK_LOCK_20261218.md. Uses the predictions already
fixed for the two earlier tests (100 and 321 examinations), checked against their pushed hashes.

    python scripts/rhode_island_published_rank.py evaluate --bundles DIR [DIR ...] \
        --first-probs probs.json --second-probs PROBS_DIR --out out.json

Each DIR holds bundle zips or study zips, directly or one folder down. Only this step reads the
esophagus label, which the earlier tests merged with the stomach.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent / "research" / "experiments"
FOUR = {"1_esophagus": 0, "2_stomach": 1, "3_small_bowel": 2, "4_colon": 3}
# Where each labelled section must be placed by the model's three sections (upper, small bowel, colon).
# Esophagus has no place: the model cannot name it, so the conservative count scores it wrong.
TARGET = np.array([-1, 0, 1, 2])
PUBLISHED = {"charoen_2022": 0.971, "werner_2023": 0.9804}
USED = ("s280", "s284", "s288")


def placements(n: int, path: tuple[int, int]) -> np.ndarray:
    return (np.arange(n) >= path[0]).astype(int) + (np.arange(n) >= path[1])


def score_exam(y4: np.ndarray, place: np.ndarray) -> dict:
    """Correct counts for one examination; y4 is -1 where the section is unknown."""
    known = y4 >= 0
    y, p = y4[known], place[known]
    upper = np.where(y <= 1, 0, y - 1)
    return {"images": int(known.sum()), "esophagus": int((y == 0).sum()),
            "correct_conservative": int((TARGET[y] == p).sum()),
            "correct_merged": int((upper == p).sum())}


def rank(low: float, high: float, value: float) -> str:
    """'above' if the conservative lower bound clears it, 'below' if the merged upper bound misses it."""
    if low > value:
        return "above"
    if high < value:
        return "below"
    return "no difference shown"


def summarize(rows: list[dict], seed: int = 17, draws: int = 10_000) -> dict:
    n = np.array([r["images"] for r in rows], float)
    cons = np.array([r["correct_conservative"] for r in rows], float)
    merged = np.array([r["correct_merged"] for r in rows], float)
    boots = np.random.default_rng(seed).integers(0, len(rows), (draws, len(rows)))

    def pooled(c):
        return c.sum() / n.sum(), np.percentile(c[boots].sum(1) / n[boots].sum(1), [2.5, 97.5]).tolist()

    def per_exam(c):
        share = c / n
        return share.mean(), np.percentile(share[boots].mean(1), [2.5, 97.5]).tolist()

    out = {}
    for form, fn in (("pooled_images", pooled), ("mean_over_examinations", per_exam)):
        (cv, ci_c), (mv, ci_m) = fn(cons), fn(merged)
        out[form] = {"conservative": {"value": float(cv), "interval_95": ci_c},
                     "merged_upper_tract": {"value": float(mv), "interval_95": ci_m},
                     "rank": {k: rank(ci_c[0], ci_m[1], v) for k, v in PUBLISHED.items()}}
    return out


def decision(summary: dict) -> dict:
    """Charoen reports pooled accuracy. Werner's form is unclear, so both forms must agree."""
    werner = {summary[f]["rank"]["werner_2023"] for f in ("pooled_images", "mean_over_examinations")}
    return {"charoen_2022": summary["pooled_images"]["rank"]["charoen_2022"],
            "werner_2023": werner.pop() if len(werner) == 1 else "no difference shown"}


def exams(folder: Path):
    """(name, bytes) of every study archive in folder or one level down, bundled or on its own."""
    for path in sorted(folder.glob("*.zip")) + sorted(folder.glob("*/*.zip")):
        if re.fullmatch(r"s\d+\.zip", path.name):
            yield path.stem, path.read_bytes()
            continue
        with zipfile.ZipFile(path) as outer:
            for item in sorted(outer.namelist()):
                if re.search(r"(?:^|/)s\d+\.zip$", item):
                    yield Path(item).stem, outer.read(item)


def evaluate(a) -> None:
    from gut_position import crossings
    from position_warning import predictions
    from rhode_island_position import images

    first = json.loads((ROOT / "rhode-island-position" / "prediction_hash.json").read_text())
    second = json.loads((ROOT / "gut-position-warning-2" / "warnings_hash.json").read_text())
    if hashlib.sha256(a.first_probs.read_bytes()).hexdigest() != first["predictions_sha256"]:
        raise SystemExit("First-test predictions differ from the pushed hash.")
    if {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(a.second_probs.glob("*.json"))} != second["predictions_sha256"]:
        raise SystemExit("Second-test predictions differ from the pushed hashes.")
    probs = json.loads(a.first_probs.read_text())
    later = predictions(a.second_probs)
    if probs.keys() & later.keys():
        raise SystemExit("An examination is in both tests.")
    probs |= later
    rows, seen = [], set()
    for folder in a.bundles:
        for name, data in exams(folder):
            if name in USED or name in seen or name not in probs:
                continue
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                found = images(archive)
            if [number for number, _, _ in found] != probs[name]["images"]:
                raise SystemExit(f"{name}: images and labels do not line up.")
            y4 = np.array([FOUR.get(section, -1) for _, _, section in found])
            place = placements(len(found), crossings(np.array(probs[name]["logp"])))
            rows.append({"exam": name, **score_exam(y4, place)})
            seen.add(name)
    if seen != set(probs):
        raise SystemExit(f"{len(set(probs) - seen)} scored examinations have no labels.")
    summary = summarize(rows)
    out = {"schema_version": 1, "examinations": len(rows), "images": sum(r["images"] for r in rows),
           "esophagus_images": sum(r["esophagus"] for r in rows), "published": PUBLISHED,
           **summary, "decision": decision(summary), "by_examination": rows}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "by_examination"}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("evaluate")
    p.add_argument("--bundles", type=Path, nargs="+", required=True)
    p.add_argument("--first-probs", type=Path, required=True)
    p.add_argument("--second-probs", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    evaluate(a)


if __name__ == "__main__":
    main()
