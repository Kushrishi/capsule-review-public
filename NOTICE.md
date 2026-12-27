# Notice: what the MIT licence covers

The [MIT licence](LICENSE) covers the source code and documentation written by Kush Rishi in this repository. It does not cover the third-party material below, which keeps its own terms.

## Checked before licensing (December 2026)

The tracked files were searched for licence headers, copyright notices, NOTICE files, vendored or minified libraries and code copied from other projects. None was found. The browser code in `src/capsule_review/static/` was written for this project and loads no external scripts. The one addition since that check is the Inter typeface below.

## Third-party material not covered by the MIT licence

- Inter typeface: `src/capsule_review/static/inter-regular.woff2` and `interdisplay-semibold.woff2` are Latin subsets of Inter, copyright The Inter Project Authors, under the SIL Open Font License 1.1 ([licence text](licenses/Inter-OFL.txt)).
- Python dependencies (FastAPI, Uvicorn, Pillow, python-multipart and the optional `ml`, `spatial`, `dev` and `desktop` extras) are installed separately from PyPI under their own licences. None is copied into this repository. The optional Linux desktop extra uses PyQt6, which is licensed under GPL-3.0 or a commercial licence; anyone who builds and distributes a desktop bundle that includes it must follow those terms.
- SEE-AI / YOLOv5 detector: `scripts/run_seeai_detections.py` loads a historical detector implementation (derived from YOLOv5, GPL-3.0) and SEE-AI weights from a private bundle. Neither the implementation nor the weights is included here, and the rights to redistribute or use the weights beyond research are unresolved (see `research/docs/MULTI_ABNORMALITY_FOUNDATION.md`). The MIT licence applies only to the runner script in this repository.
- Datasets: no medical images, per-frame labels or model weights are distributed in this repository. The repository contains aggregate counts and summary statistics derived from public datasets, with attribution. Those datasets keep their own terms:
  - Galar: Le Floch et al., *Galar — a large multi-label video capsule endoscopy dataset*, *Scientific Data* 12, 828 (2025), [doi:10.1038/s41597-025-05112-7](https://doi.org/10.1038/s41597-025-05112-7); data [doi:10.25452/figshare.plus.25304616.v2](https://doi.org/10.25452/figshare.plus.25304616.v2), CC BY 4.0.
  - Other datasets named in `research/docs/` (for example Kvasir-Capsule, Rhode Island GI VCE, SEE-AI, Red Lesion and CAPTIV8) are not included. Kvasir-Capsule, for example, is offered for research and education only. Check each provider's terms before use.

## Older records

Dated research records under `research/` that say the repository has no software licence describe the state when they were written. They are kept unchanged as provenance.
