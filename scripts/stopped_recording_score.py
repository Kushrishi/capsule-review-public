#!/usr/bin/env python3
"""Remake the 27 December development scores with PyTorch, on the CPU.

Amendment 1 of research/docs/STOPPED_RECORDING_DEV_PLAN_20261231.md. Same images, steps and file format as
`adaptive_cutoff_dev.py score`; only the 100 Rhode Island development exams are ever read.

    python scripts/stopped_recording_score.py --bundles DIR --model final60.pt --out SCORES --threads 6
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_cutoff_dev import ALLOWED, PIXELS, STRIDE, logp, prepared, reference  # noqa: E402
from position_warning import CUTOFF, FLOOR, WINDOW, best, certainty  # noqa: E402
from rhode_island_position import MODEL, SECTION, images  # noqa: E402


def check(folder: Path) -> dict:
    """The 27 December check: 10 large misses, 8 caught, 20 of 90 others flagged."""
    paths = sorted(folder.glob("s*.npz"))
    if [int(p.stem[1:]) for p in paths] != ALLOWED:
        raise SystemExit(f"Expected the 100 development examinations, found {len(paths)}.")
    bad, warned = [], []
    for p in paths:
        d = np.load(p)
        lp = np.maximum(logp(d["original"], 1.), FLOOR)
        bad.append(max(abs(u - v) for u, v in zip(best(lp)[:2], reference(d["section"]))) > WINDOW * len(lp))
        warned.append(certainty(lp) < CUTOFF)
    bad, warned = np.array(bad), np.array(warned)
    out = {"large_misses": int(bad.sum()), "caught": int((bad & warned).sum()), "others_flagged": int((~bad & warned).sum())}
    out["matches"] = abs(out["large_misses"] - 10) <= 1 and abs(out["caught"] - 8) <= 1 and abs(out["others_flagged"] - 20) <= 2
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bundles", type=Path, required=True)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()
    import timm
    import torch
    if hashlib.sha256(a.model.read_bytes()).hexdigest() != MODEL:
        raise SystemExit("This is not the frozen model.")
    ck = torch.load(a.model, map_location="cpu")
    net = timm.create_model(ck["arch"], num_classes=3)
    net.load_state_dict(ck["state"])
    net.eval()
    torch.set_num_threads(a.threads)
    a.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(a.threads) as pool, torch.inference_mode():
        for bundle in sorted(a.bundles.glob("*.zip")):
            with zipfile.ZipFile(bundle) as outer:
                for item in sorted(outer.namelist()):
                    m = re.search(r"(?:^|/)s(\d+)\.zip$", item)
                    if not m or int(m[1]) not in ALLOWED or (a.out / f"s{m[1]}.npz").exists():
                        continue
                    with zipfile.ZipFile(io.BytesIO(outer.read(item))) as archive:
                        rows = images(archive)
                        kept = rows[::STRIDE]
                        stored = [archive.read(member) for _, member, _ in kept]
                    out = {how: np.concatenate([
                        net(torch.from_numpy(np.stack(list(pool.map(lambda d, how=how: prepared(d, how), stored[i:i + 32]))).astype(np.float32))).numpy()
                        for i in range(0, len(stored), 32)]) for how in PIXELS}
                    tmp = a.out / f"partial-{m[1]}.npz"
                    np.savez(tmp, section=np.array([SECTION.get(s, -1) for _, _, s in kept]), total=len(rows), **out)
                    tmp.rename(a.out / f"s{m[1]}.npz")
                    print(m[1], len(rows), len(kept), flush=True)
    result = check(a.out)
    print(json.dumps(result))
    if not result["matches"]:
        raise SystemExit("The remade scores do not match the recorded check. Stop; do not judge.")


if __name__ == "__main__":
    main()
