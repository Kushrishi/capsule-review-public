#!/usr/bin/env python3
"""Verification rerun of the frozen model's four views, so the augmentation-spread ties can be corrected
without the original machine.

The saved per-image passes of the baseline comparison exist on one machine only. The frozen model
(final60.pt) is public, so its four views can be scored again on the same 321 examinations. The six
other ensemble members are not public, so ensemble signals are left out and stay provisional.

Exploratory, after the compare run. The locked result, the 2.2 cut-off and every frozen number stay as
they are. The rerun's numbers are used only if `verify` passes, and `verify` was committed before the
rerun. Its gate:

1. The same 321 examinations as the locked warning test.
2. Every examination's certainty within 1e-4 of the locked value, and the same warning at 2.2.
3. Every final60-only signal's AUROC equal, to three decimals, to the frozen comparison.
4. Exactly 91 examinations tied in augmentation spread, as found in the frozen signals.

The tolerance is fixed here, before any rerun, and is not loosened afterwards. The locked certainties are
stored to 6 decimals. An earlier rerun on the same machine agreed to within 1e-6. A different GPU in full
float32 is expected to differ by well under 1e-4, because each certainty averages many images. A pass is a rescoring that met this tolerance, not an exact reproduction: the frozen
signals' hash cannot be matched on other hardware. The timm version used for the locked scoring was not
recorded; the gate is what shows whether the version on the new machine gives the same model.

Pilot first: score one archive, then `verify --partial`, which checks only rules 1-2 for the exams present
and stops everything if any of them fail.

    python scripts/position_warning_tta_rerun.py score --bundles BUNDLES --model final60.pt --out PASSES
    python scripts/position_warning_tta_rerun.py signals --passes PASSES --out signals_final60.json
    python scripts/position_warning_tta_rerun.py verify --signals signals_final60.json --out verify.json
    (pilot: score one archive, signals, then verify --signals pilot.json --partial)
    python scripts/position_warning_tta_rerun.py ties --signals signals_final60.json --verify verify.json --out ties.json

Post hoc amendment (23 Dec 2026, after the rerun's verify FAILED on rule 4 only; see
research/docs/POSITION_WARNING_TIE_RERUN_AMENDMENT_20261223.md). Rule 4 counted every exam sharing a value
(`ties()`), while the frozen record's "91" describes one value shared by 91 exams. The original failed
verify.json is kept unchanged. `verify-amended` re-checks rule 4 as the largest tied group and is exploratory:

    python scripts/position_warning_tta_rerun.py verify-amended --signals signals_final60.json --verify verify.json --out verify_amended.json
    python scripts/position_warning_tta_rerun.py ties --signals signals_final60.json --verify verify_amended.json --out ties.json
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
from position_warning import FLOOR, USED, WINDOW, auroc, certainty  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "research/experiments/gut-position-warning-2/result.json"
FROZEN = ROOT / "research/experiments/position-warning-baselines/result.json"
FINAL60 = "814a30e8c99c4a3afd60289760bc19552845bbeaf23385ebcb0822da9cf6feb3"
CUTOFF = 2.2
CERTAINTY_TOLERANCE = 1e-4
TTA_TIES = 91
SIGNALS = ("entropy_near", "entropy_all", "max_probability_near", "posterior_far",
           "tta_spread", "tta_information_near", "tta_entropy_near", "tta_certainty")


def score(a) -> None:
    import timm
    import torch
    import torch.nn.functional as F
    from gut_position import StoredImages, device
    from position_warning_baselines import VIEWS, view
    from rhode_island_position import images, studies

    sha = hashlib.sha256(a.model.read_bytes()).hexdigest()
    if sha != FINAL60:
        raise SystemExit("This is not the frozen model.")
    ck = torch.load(a.model, map_location="cpu")
    net = timm.create_model(ck["arch"], num_classes=3)
    net.load_state_dict(ck["state"])
    dev = torch.device("cuda") if torch.cuda.is_available() else device()   # the shared helper knows only MPS/CPU
    # Full float32 on CUDA: TF32 would change logits by about 1e-3 and could not meet the tolerance.
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    net = net.to(dev).eval().to(memory_format=torch.channels_last)
    torch.set_num_threads(a.threads)
    wanted = {r["exam"] for r in json.loads(RESULT.read_text())["by_examination"]}   # the 321 locked exams only
    a.out.mkdir(parents=True, exist_ok=True)
    for name, data in studies(a.bundles):
        if name in USED or name not in wanted or (a.out / f"{name}.npz").exists():
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rows = images(archive)
            stored = [io.BytesIO(archive.read(member)) for _, member, _ in rows]
        parts = []
        with torch.no_grad():
            for x in torch.utils.data.DataLoader(StoredImages(stored), batch_size=a.batch, num_workers=a.workers):
                x = x.to(dev).to(memory_format=torch.channels_last)
                parts.append(torch.stack([F.log_softmax(net(view(x, v)), 1).float().cpu() for v in VIEWS]))
        tmp = a.out / f"{name}.partial.npz"
        np.savez_compressed(tmp, logp=torch.cat(parts, 1).numpy().astype(np.float32),
                            images=np.array([n for n, _, _ in rows]))
        tmp.rename(a.out / f"{name}.npz")                 # a crash never leaves a half-written exam behind
        print(f"{name}: {len(rows)}", flush=True)
    (a.out / "models.json").write_text(json.dumps({"sha256": {"final60.pt": sha}, "views": list(VIEWS),
                                                   "device": str(dev)}, indent=1) + "\n")


def exam_signals(logp: np.ndarray) -> dict:
    """The frozen step's signals that need only final60 (passes 0-3 are its four views, as there)."""
    from position_warning_baselines import decode, entropy, mix, near, posterior_far, spread
    base, n = np.maximum(logp[0], FLOOR), logp.shape[1]
    width, at = max(1, int(WINDOW * n)), decode(base)
    mean = mix(logp)
    info = entropy(mean) - np.mean([entropy(p) for p in logp], 0)
    return {"certainty_check": certainty(logp[0]),
            "entropy_near": near(entropy(base), at, width),
            "entropy_all": float(entropy(base).mean()),
            "max_probability_near": near(1 - np.exp(base).max(1), at, width),
            "posterior_far": posterior_far(base, at, width),
            "tta_spread": spread(logp), "tta_information_near": near(info, at, width),
            "tta_entropy_near": near(entropy(np.maximum(mean, FLOOR)), at, width),
            "tta_certainty": -certainty(mean)}


def signals(a) -> None:
    files = sorted(p for p in a.passes.glob("s*.npz") if not p.name.endswith(".partial.npz"))
    rows = {p.stem: {k: round(v, 6) for k, v in exam_signals(np.load(p)["logp"].astype(np.float64)).items()}
            for p in files}
    with open(a.out, "x") as f:
        f.write(json.dumps({"status": "verification rerun, final60 only",
                            "passes_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                            "by_examination": rows}, indent=1) + "\n")
    print(len(rows), "examinations; sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


def check(fixed: dict, locked: list[dict], frozen: dict) -> dict:
    """The equivalence gate. Returns every check and whether all passed."""
    from position_warning_ties import ties
    out = {"same_examinations": sorted(fixed) == sorted(r["exam"] for r in locked)}
    if not out["same_examinations"]:
        return out | {"passed": False}
    rows = sorted(locked, key=lambda r: r["exam"])
    drift = [abs(fixed[r["exam"]]["certainty_check"] - r["certainty"]) for r in rows]
    out["largest_certainty_difference"] = max(drift)
    out["certainty_within_tolerance"] = max(drift) <= CERTAINTY_TOLERANCE
    out["warnings_identical"] = all((fixed[r["exam"]]["certainty_check"] < CUTOFF) == r["warned"] for r in rows)
    bad = np.array([max(r["error_pct"]) > 100 * WINDOW for r in rows])
    out["auroc"] = {}
    for name in SIGNALS:
        got = auroc(bad, np.array([fixed[r["exam"]][name] for r in rows]))
        out["auroc"][name] = {"rerun": got, "frozen": frozen[name]["auroc"],
                              "match_3dp": round(got, 3) == round(frozen[name]["auroc"], 3)}
    out["tta_spread_ties"] = ties(np.array([fixed[r["exam"]]["tta_spread"] for r in rows]))
    out["passed"] = bool(out["certainty_within_tolerance"] and out["warnings_identical"]
                         and all(v["match_3dp"] for v in out["auroc"].values()) and out["tta_spread_ties"] == TTA_TIES)
    return out


def partial(fixed: dict, locked: list[dict]) -> dict:
    """Pilot gate on a subset: every scored exam is in the locked test, within tolerance, same warning."""
    by = {r["exam"]: r for r in locked}
    drift = {e: abs(v["certainty_check"] - by[e]["certainty"]) for e, v in fixed.items() if e in by}
    out = {"exams": len(fixed), "all_in_locked_test": len(drift) == len(fixed),
           "largest_certainty_difference": max(drift.values(), default=None),
           "warnings_identical": all((fixed[e]["certainty_check"] < CUTOFF) == by[e]["warned"] for e in drift)}
    out["passed"] = bool(fixed and out["all_in_locked_test"] and out["warnings_identical"]
                         and out["largest_certainty_difference"] <= CERTAINTY_TOLERANCE)
    return out


def verify(a) -> None:
    fixed = json.loads(a.signals.read_text())["by_examination"]
    if a.partial:
        result = partial(fixed, json.loads(RESULT.read_text())["by_examination"])
        print("PILOT PASSED" if result["passed"] else "PILOT FAILED: stop", json.dumps(result, indent=1))
        sys.exit(0 if result["passed"] else 1)
    if a.out is None:
        raise SystemExit("--out is required for the full check.")
    result = check(fixed, json.loads(RESULT.read_text())["by_examination"], json.loads(FROZEN.read_text())["all"])
    result["signals_sha256"] = hashlib.sha256(a.signals.read_bytes()).hexdigest()
    with open(a.out, "x") as f:
        f.write(json.dumps(result, indent=1) + "\n")
    print("PASSED" if result["passed"] else "FAILED: the rerun is not used", json.dumps(result, indent=1))
    sys.exit(0 if result["passed"] else 1)


def largest_group(doubt: np.ndarray) -> int:
    return int(np.unique(doubt, return_counts=True)[1].max())


def amended(original: dict, fixed: dict, locked: list[dict]) -> dict:
    """Post hoc rule 4: the largest tied group in augmentation spread is 91. Rules 1-3 must already have passed."""
    rules_1_3 = bool(original.get("same_examinations") and original.get("certainty_within_tolerance")
                     and original.get("warnings_identical") and all(v["match_3dp"] for v in original["auroc"].values()))
    rows = sorted(locked, key=lambda r: r["exam"])
    group = largest_group(np.array([fixed[r["exam"]]["tta_spread"] for r in rows]))
    return {"status": "post hoc amendment of rule 4, exploratory; the original verification failed and is kept",
            "original_passed": bool(original.get("passed")), "rules_1_to_3_passed": rules_1_3,
            "original_rule_4_examinations_in_ties": original.get("tta_spread_ties"),
            "amended_rule_4_largest_tied_group": group, "amended_rule_4_expected": TTA_TIES,
            "passed": rules_1_3 and group == TTA_TIES}


def verify_amended(a) -> None:
    original = json.loads(a.verify.read_text())
    sha = hashlib.sha256(a.signals.read_bytes()).hexdigest()
    if original.get("signals_sha256") != sha:
        raise SystemExit("The original verification was for other signals.")
    result = amended(original, json.loads(a.signals.read_text())["by_examination"],
                     json.loads(RESULT.read_text())["by_examination"])
    result["signals_sha256"] = sha
    with open(a.out, "x") as f:
        f.write(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))
    sys.exit(0 if result["passed"] else 1)


def tie_aware(a) -> None:
    import position_warning_ties as t
    gate = json.loads(a.verify.read_text())
    sha = hashlib.sha256(a.signals.read_bytes()).hexdigest()
    if not gate.get("passed") or gate.get("signals_sha256") != sha:
        raise SystemExit("The equivalence check did not pass for these signals.")
    fixed = json.loads(a.signals.read_text())["by_examination"]
    rows = sorted(json.loads(RESULT.read_text())["by_examination"], key=lambda r: r["exam"])
    bad = np.array([max(r["error_pct"]) > 100 * WINDOW for r in rows])
    doubt = {"warning": -np.array([r["certainty"] for r in rows])}
    doubt |= {k: np.array([fixed[r["exam"]][k] for r in rows]) for k in SIGNALS}
    k = int(sum(r["warned"] for r in rows))
    rng = np.random.default_rng(17)                          # the same draws as the frozen step
    pos, neg = np.flatnonzero(bad), np.flatnonzero(~bad)
    draws = [np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))]) for _ in range(10_000)]
    table = {name: {"examinations_in_ties": t.ties(v), "auprc": t.auprc(bad, v), "aurc": t.aurc(bad, v),
                    "aurc_interval_95": np.percentile([t.aurc(bad[i], v[i]) for i in draws], [2.5, 97.5]).tolist(),
                    "caught_at_same_flag_count": t.caught(bad, v, k)} for name, v in doubt.items()}
    status = ("exploratory and post hoc: tie-aware recount after an amended rule 4 (the original verification failed)"
              if "amended_rule_4_largest_tied_group" in gate else
              "exploratory: tie-aware recount on a verified rerun of final60")
    out = {"schema_version": 1, "signals_sha256": sha, "status": status + "; ensemble signals not included",
           "examinations": len(rows), "large_misses": int(bad.sum()), "flag_count": k, "all": table}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    for name, v in table.items():
        print(f"{name:22s} ties {v['examinations_in_ties']:3d}  AURC {v['aurc']:.4f}  caught {v['caught_at_same_flag_count']:.1f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    s = sub.add_parser("score")
    s.add_argument("--bundles", type=Path, required=True)
    s.add_argument("--model", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--workers", type=int, default=0)
    s.add_argument("--batch", type=int, default=128)
    s.add_argument("--threads", type=int, default=4)
    g = sub.add_parser("signals")
    g.add_argument("--passes", type=Path, required=True)
    g.add_argument("--out", type=Path, required=True)
    v = sub.add_parser("verify")
    v.add_argument("--signals", type=Path, required=True)
    v.add_argument("--out", type=Path)
    v.add_argument("--partial", action="store_true", help="pilot on a few exams; checks rules 1-2 only")
    t = sub.add_parser("ties")
    t.add_argument("--signals", type=Path, required=True)
    t.add_argument("--verify", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True)
    m = sub.add_parser("verify-amended")
    m.add_argument("--signals", type=Path, required=True)
    m.add_argument("--verify", type=Path, required=True, help="the original verify.json, unchanged")
    m.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    {"score": score, "signals": signals, "verify": verify, "verify-amended": verify_amended,
     "ties": tie_aware}[a.step](a)


if __name__ == "__main__":
    main()
