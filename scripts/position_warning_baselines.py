#!/usr/bin/env python3
"""Compare the position warning with standard uncertainty baselines on the same 321 examinations.

Plan: research/docs/POSITION_WARNING_BASELINES_LOCK_20261218.md
Amendment, before `signals` and `compare` were run: research/docs/POSITION_WARNING_BASELINES_AMENDMENT_20261218.md

    python scripts/position_warning_baselines.py score --bundles test2 --models runs/position --out PASSES
    python scripts/position_warning_baselines.py signals --passes PASSES --out signals.json
    python scripts/position_warning_baselines.py compare --signals signals.json --sha256 HASH --out out.json --figure roc.png

`score` and `signals` read no section label. Only `compare` reads which examinations were
badly wrong, from the result of the warning test.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from position_warning import FLOOR, USED, WINDOW, auroc, certainty  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "research/experiments/gut-position-warning-2/result.json"
# Checkpoint file and the start of its SHA-256. All were fitted on Galar 1-60 only, before this plan.
MODELS = {"final60.pt": "814a30e8c99c4a3a", "val.pt": "e28adf29", "fold_1-10.pt": "c88a33a3",
          "fold_21-30.pt": "2fe31680", "fold_31-40.pt": "6ee8e6b3", "fold_41-50.pt": "1979d50a",
          "fold_51-60.pt": "396743dd"}
VIEWS = ("identity", "flip_horizontal", "flip_vertical", "rotate_180")
PASSES = [("final60.pt", v) for v in VIEWS] + [(m, "identity") for m in MODELS if m != "final60.pt"]
TTA = [i for i, (m, _) in enumerate(PASSES) if m == "final60.pt"]
ENSEMBLE = [0] + [i for i, (m, _) in enumerate(PASSES) if m != "final60.pt"]
PRIMARY = ("entropy_near", "tta_spread", "ensemble_spread")
# Amendment: forward passes of the image model and runs of the decoder per examination, for each signal.
COST = {"warning": (1, 3), "entropy_near": (1, 1), "entropy_all": (1, 0), "max_probability_near": (1, 1),
        "posterior_far": (1, 1), "tta_spread": (4, 4), "tta_information_near": (4, 1), "tta_entropy_near": (4, 1),
        "tta_certainty": (4, 3), "ensemble_spread": (7, 7), "ensemble_information_near": (7, 1),
        "ensemble_entropy_near": (7, 1), "ensemble_certainty": (7, 3)}


def view(x, name: str):
    import torch
    return {"identity": x, "flip_horizontal": torch.flip(x, (3,)), "flip_vertical": torch.flip(x, (2,)),
            "rotate_180": torch.flip(x, (2, 3))}[name]


def score(a) -> None:
    import timm
    import torch
    import torch.nn.functional as F
    from gut_position import StoredImages, device
    from rhode_island_position import images, studies

    dev, nets, shas = device(), {}, {}
    for name, start in MODELS.items():
        path = a.models / name
        shas[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        if not shas[name].startswith(start):
            raise SystemExit(f"{name} is not the checkpoint named in the plan.")
        ck = torch.load(path, map_location="cpu")
        net = timm.create_model(ck["arch"], num_classes=3)
        net.load_state_dict(ck["state"])
        nets[name] = net.to(dev).eval().to(memory_format=torch.channels_last)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, data in studies(a.bundles):
        if name in USED or (a.out / f"{name}.npz").exists():
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            rows = images(archive)
            stored = [io.BytesIO(archive.read(member)) for _, member, _ in rows]
        parts = []
        with torch.no_grad():
            for x in torch.utils.data.DataLoader(StoredImages(stored), batch_size=256, num_workers=a.workers):
                x = x.to(dev).to(memory_format=torch.channels_last)
                parts.append(torch.stack([F.log_softmax(nets[m](view(x, v)), 1).float().cpu()
                                          for m, v in PASSES]))
        np.savez_compressed(a.out / f"{name}.npz", logp=torch.cat(parts, 1).numpy().astype(np.float32),
                            images=np.array([n for n, _, _ in rows]))
        print(f"{name}: {len(rows)}", flush=True)
    (a.out / "models.json").write_text(json.dumps({"sha256": shas, "passes": PASSES}, indent=1) + "\n")


def decode(logp: np.ndarray) -> tuple[int, int]:
    from position_warning import best
    a, b, _ = best(logp)
    return a, b


def entropy(logp: np.ndarray) -> np.ndarray:
    return -(np.exp(logp) * logp).sum(1)


def near(values: np.ndarray, at: tuple[int, int], width: int) -> float:
    """Largest mean of `values` within one window either side of either crossing."""
    return max(float(values[max(0, c - width):min(len(values), c + width)].mean()) for c in at)


def mix(logp: np.ndarray) -> np.ndarray:
    """Log of the mean probability over passes."""
    return np.log(np.maximum(np.exp(logp).mean(0), 1e-12))


def spread(logp: np.ndarray) -> float:
    """Largest range of a crossing across passes, as a share of the recording."""
    at = np.array([decode(np.maximum(p, FLOOR)) for p in logp])
    return float((at.max(0) - at.min(0)).max() / logp.shape[1])


def posterior_far(logp: np.ndarray, at: tuple[int, int], width: int) -> float:
    """Amendment: posterior mass of a crossing more than one window from the decoded one, larger of the two.
    Every path a <= b is equally likely beforehand and image log scores are divided by `width`."""
    total = np.vstack([np.zeros(3), np.cumsum(logp, axis=0)]) / width
    f, g = total[:, 0] - total[:, 1], total[:, 1] - total[:, 2]
    before = np.logaddexp.accumulate(f)                  # log sum over a <= b of exp f[a]
    after = np.logaddexp.accumulate(g[::-1])[::-1]       # log sum over b >= a of exp g[b]
    out = []
    for mass, centre in ((f + after, at[0]), (g + before, at[1])):
        p = np.exp(mass - np.logaddexp.reduce(mass))
        out.append(float(p[np.abs(np.arange(len(p)) - centre) > width].sum()))
    return max(out)


def exam_signals(logp: np.ndarray) -> dict:
    """Higher is more doubt for every signal."""
    base, n = np.maximum(logp[0], FLOOR), logp.shape[1]
    width, at = max(1, int(WINDOW * n)), decode(base)
    out = {"certainty_check": certainty(logp[0]),
           "entropy_near": near(entropy(base), at, width),
           "entropy_all": float(entropy(base).mean()),
           "max_probability_near": near(1 - np.exp(base).max(1), at, width),
           "posterior_far": posterior_far(base, at, width)}
    for name, idx in (("tta", TTA), ("ensemble", ENSEMBLE)):
        mean = mix(logp[idx])
        info = entropy(mean) - np.mean([entropy(p) for p in logp[idx]], 0)
        out |= {f"{name}_spread": spread(logp[idx]), f"{name}_information_near": near(info, at, width),
                f"{name}_entropy_near": near(entropy(np.maximum(mean, FLOOR)), at, width),
                f"{name}_certainty": -certainty(mean)}
    return out


def signals(a) -> None:
    files = sorted(a.passes.glob("s*.npz"))
    rows = {}
    for path in files:
        rows[path.stem] = {k: round(v, 6) for k, v in exam_signals(np.load(path)["logp"].astype(np.float64)).items()}
        print(path.stem, flush=True)
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with open(a.out, "x") as f:
        f.write(json.dumps({"passes_sha256": hashes, "by_examination": rows}, indent=1) + "\n")
    print(len(rows), "examinations")
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


def delong(bad: np.ndarray, x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Difference of two paired AUROCs and its two-sided DeLong p."""
    def parts(s):
        c = (s[bad][:, None] > s[~bad][None]) + .5 * (s[bad][:, None] == s[~bad][None])
        return c.mean(1), c.mean(0), c.mean()
    xp, xn, ax = parts(x)
    yp, yn, ay = parts(y)
    var = np.cov(xp, yp) / bad.sum() + np.cov(xn, yn) / (~bad).sum()
    se = math.sqrt(max(var[0, 0] + var[1, 1] - 2 * var[0, 1], 1e-18))
    return float(ax - ay), math.erfc(abs(ax - ay) / se / math.sqrt(2))


def holm(p: list[float]) -> list[float]:
    order, out, top = np.argsort(p), [0.] * len(p), 0.
    for rank, i in enumerate(order):
        top = max(top, min(1., (len(p) - rank) * p[i]))
        out[i] = top
    return out


def auprc(bad: np.ndarray, doubt: np.ndarray) -> float:
    """Amendment: average precision, ties broken by examination order."""
    hit = bad[np.argsort(-doubt, kind="stable")]
    return float((np.cumsum(hit) / np.arange(1, len(hit) + 1))[hit].mean())


def risk_coverage(bad: np.ndarray, doubt: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Amendment: send the most doubtful examinations for review first. Coverage is the share not sent;
    risk is the large-miss rate among them."""
    left = bad[np.argsort(-doubt, kind="stable")][::-1].cumsum()[::-1]
    kept = len(bad) - np.arange(len(bad))
    return kept / len(bad), left / kept


def top(doubt: np.ndarray, k: int) -> np.ndarray:
    flagged = np.zeros(len(doubt), bool)
    flagged[np.argsort(-doubt, kind="stable")[:k]] = True
    return flagged


def mcnemar(a: np.ndarray, b: np.ndarray) -> float:
    """Exact two-sided McNemar p for catches of the same misses."""
    only_a, only_b = int((a & ~b).sum()), int((~a & b).sum())
    n, k = only_a + only_b, min(only_a, only_b)
    return min(1., 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.


def compare(a) -> None:
    if hashlib.sha256(a.signals.read_bytes()).hexdigest() != a.sha256:
        raise SystemExit("Signals differ from the recorded hash.")
    fixed = json.loads(a.signals.read_text())["by_examination"]
    rows = json.loads(RESULT.read_text())["by_examination"]
    if sorted(fixed) != sorted(r["exam"] for r in rows):
        raise SystemExit("Signals and the warning test cover different examinations.")
    rows.sort(key=lambda r: r["exam"])
    drift = max(abs(fixed[r["exam"]]["certainty_check"] - r["certainty"]) for r in rows)
    bad = np.array([max(r["error_pct"]) > 100 * WINDOW for r in rows])
    doubt = {"warning": -np.array([r["certainty"] for r in rows])}
    doubt |= {k: np.array([fixed[r["exam"]][k] for r in rows]) for k in fixed[rows[0]["exam"]] if k != "certainty_check"}
    k = int(sum(r["warned"] for r in rows))
    flagged = {name: top(v, k) for name, v in doubt.items()}
    rng = np.random.default_rng(17)
    pos, neg = np.flatnonzero(bad), np.flatnonzero(~bad)
    draws = [np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))]) for _ in range(10_000)]
    table = {}
    for name, v in doubt.items():
        diff = [auroc(bad[i], doubt["warning"][i]) - auroc(bad[i], v[i]) for i in draws] if name != "warning" else [0.]
        d, p = delong(bad, doubt["warning"], v) if name != "warning" else (0., 1.)
        table[name] = {"auroc": auroc(bad, v), "warning_minus_this": d, "interval_95": np.percentile(diff, [2.5, 97.5]).tolist(),
                       "auroc_interval_95": np.percentile([auroc(bad[i], v[i]) for i in draws], [2.5, 97.5]).tolist(),
                       "auprc": auprc(bad, v), "aurc": float(risk_coverage(bad, v)[1].mean()),
                       "aurc_interval_95": np.percentile([risk_coverage(bad[i], v[i])[1].mean() for i in draws],
                                                         [2.5, 97.5]).tolist(),
                       "risk_after_same_flag_count": float(risk_coverage(bad, v)[1][k]),
                       "forward_passes": COST[name][0], "decodes": COST[name][1],
                       "p_delong": p, "caught_at_same_flag_rate": int((flagged[name] & bad).sum()),
                       "mcnemar_p_vs_warning": mcnemar(flagged["warning"][bad], flagged[name][bad])}
    adjusted = holm([table[n]["p_delong"] for n in PRIMARY])
    for name, p in zip(PRIMARY, adjusted):
        d = table[name]["warning_minus_this"]
        table[name] |= {"p_holm": p, "decision": "warning better" if d > 0 and p < .05 else
                        "baseline better" if d < 0 and p < .05 else "no difference shown"}
    low = table["ensemble_spread"]["interval_95"][0]
    out = {"schema_version": 1, "signals_sha256": a.sha256, "examinations": len(rows), "large_misses": int(bad.sum()),
           "flag_count": k, "certainty_largest_difference": drift, "primary": {n: table[n] for n in PRIMARY},
           "ensemble_margin_0_05": "within" if low > -.05 else "not within", "all": table,
           "risk_coverage": {n: np.round(risk_coverage(bad, doubt[n])[1], 5).tolist() for n in LABEL}}
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k not in ("all", "risk_coverage")}, indent=1))
    for name, v in sorted(table.items(), key=lambda kv: -kv[1]["auroc"]):
        print(f"{name:28s} AUROC {v['auroc']:.3f}  caught {v['caught_at_same_flag_rate']}/{int(bad.sum())}")
    if a.figure:
        figure(a.figure, bad, doubt, table, k)


LABEL = {"warning": "Warning (1 pass)", "entropy_near": "Entropy near a crossing (1 pass)",
         "tta_spread": "Augmentation spread (4 passes)", "ensemble_spread": "Ensemble spread (7 models)"}


def figure(path: Path, bad: np.ndarray, doubt: dict, table: dict, k: int) -> None:
    """(a) ROC curves; (b) risk-coverage curves (amendment). The shared flag count is marked."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "font.family": "DejaVu Sans"})
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(6.8, 2.7), dpi=300)
    colours = {"warning": "#1f4e79", "entropy_near": "#9a9a9a", "tta_spread": "#d08c2f", "ensemble_spread": "#5a9e6f"}
    for name in LABEL:
        order = np.argsort(-doubt[name], kind="stable")
        tpr = np.r_[0, np.cumsum(bad[order]) / bad.sum()]
        fpr = np.r_[0, np.cumsum(~bad[order]) / (~bad).sum()]
        w = 1.6 if name == "warning" else 1.1
        ax.plot(fpr, tpr, color=colours[name], lw=w, label=f"{LABEL[name]}: {table[name]['auroc']:.2f} / {100 * table[name]['aurc']:.1f}%")
        ax.plot(fpr[k], tpr[k], "o", ms=3, color=colours[name])
        cov, risk = risk_coverage(bad, doubt[name])
        bx.plot(cov, 100 * risk, color=colours[name], lw=w)
        bx.plot(cov[k], 100 * risk[k], "o", ms=3, color=colours[name])
    ax.plot([0, 1], [0, 1], ":", color="#888", lw=.8)
    ax.set(xlabel="Other examinations flagged", ylabel="Large misses caught", xlim=(0, 1), ylim=(0, 1.01))
    bx.set(xlabel="Share of examinations not sent for review", ylabel="Large misses among them (%)", xlim=(0, 1.0),
           ylim=(0, None))
    ax.legend(loc="lower right", frameon=False, fontsize=6, title="AUROC / AURC", title_fontsize=6)
    for a, letter in ((ax, "a"), (bx, "b")):
        a.spines[["top", "right"]].set_visible(False)
        a.set_title(letter, loc="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    s = sub.add_parser("score")
    s.add_argument("--bundles", type=Path, required=True)
    s.add_argument("--models", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--workers", type=int, default=0)
    g = sub.add_parser("signals")
    g.add_argument("--passes", type=Path, required=True)
    g.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compare")
    c.add_argument("--signals", type=Path, required=True)
    c.add_argument("--sha256", required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--figure", type=Path)
    a = ap.parse_args()
    {"score": score, "signals": signals, "compare": compare}[a.step](a)


if __name__ == "__main__":
    main()
