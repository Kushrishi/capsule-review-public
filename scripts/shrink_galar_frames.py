"""Shrink extracted Galar PNG frames into a compact JPEG cache.

usage: shrink.py EXTRACT_DIR CACHE_DIR
Keeps each frame's path relative to its video folder, resizes the shorter side
to 256 px (aspect kept), saves JPEG quality 95, and appends one manifest line
per frame (video, frame file, original width/height/bytes, sha256 of original).
"""
import hashlib, json, os, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from PIL import Image

SIDE = 256


def video_of(rel: Path) -> str:
    for part in reversed(rel.parts):
        if part.isdigit():
            return str(int(part))
    return "_".join(rel.parts) or "unknown"


def work(args):
    src, dst, video = args
    data = Path(src).read_bytes()
    from io import BytesIO
    im = Image.open(BytesIO(data)).convert("RGB")
    w, h = im.size
    s = SIDE / min(w, h)
    im = im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.BILINEAR)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "JPEG", quality=95)
    return {"video": video, "file": Path(src).name, "w": w, "h": h,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main():
    ex, cache = Path(sys.argv[1]), Path(sys.argv[2])
    jobs = []
    for p in ex.rglob("*"):
        if p.suffix.lower() != ".png":
            continue
        rel = p.relative_to(ex)
        video = video_of(rel.parent) if len(rel.parts) > 1 else "unknown"
        jobs.append((str(p), str(cache / video / (p.stem + ".jpg")), video))
    print(f"{len(jobs)} frames", flush=True)
    with open(cache / "manifest.jsonl", "a") as out, ProcessPoolExecutor(12) as pool:
        for i, rec in enumerate(pool.map(work, jobs, chunksize=256)):
            out.write(json.dumps(rec) + "\n")
            if i % 50000 == 0:
                print(i, flush=True)


if __name__ == "__main__":
    main()
