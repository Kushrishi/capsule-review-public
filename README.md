# Capsule Review

[![Tests](https://github.com/Kushrishi/capsule-review-public/actions/workflows/tests.yml/badge.svg)](https://github.com/Kushrishi/capsule-review-public/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Can a model pick which capsule-camera images a reviewer should see first?**

A capsule endoscope is a pill-sized camera that takes tens of thousands of images in the gut, which a clinician must review. Capsule Review is an offline viewer for that review: notes, bookmarks, intervals and landmarks, saved as a portable project. Its study asks whether **letting a model choose which images to review finds more bleeding than evenly spaced images**.

[Study write-up](https://kushrishi.com/research/capsule-review) · [How far to trust this](trust/README.md) · [Walkthrough](docs/SUPERVISOR_DEMO.md) · [Research summary](docs/RESEARCH_COLLABORATION_BRIEF.md) · [Status](docs/PROJECT_STATUS.md)

![Paired dot chart for six examinations. Each line joins the share of bleeding episodes reached by evenly spaced images and by model-chosen images. Two lines rise, two fall and two are flat.](docs/images/results-overview.png)

*Share of blood-positive annotation runs that at least one chosen image landed in, for each of the six Galar examinations that had any. Means: 50.6% evenly spaced, 49.4% by model score.*

## Result: inconclusive

In a pre-specified study on Galar examinations 11–20 (163,161 images), each method reviewed 10% of every examination. Across the six examinations with blood-positive annotation runs:

| Method | Runs reached (mean) |
| --- | ---: |
| Model score, best image per time bin | 49.4% |
| Evenly spaced images | 50.6% |
| Difference | −1.27 points (95% interval −11.5 to +9.0) |

The model method did better in 2 examinations, worse in 2 and tied in 2 (sign test p = 1.0). **Six examinations cannot tell the two methods apart**; either could be better by about 10 points.

Taking the highest-scoring images found more positive images (305 against 170) but reached far fewer distinct annotated runs (28 against 63 of 154). High scores cluster in a few runs.

**Limits.** An annotation run is a stretch of consecutive positive dataset labels, not a confirmed lesion; nothing here measures diagnostic accuracy or reading time. Examination IDs are not verified as distinct patients. Examinations 11–20 are no longer untouched. The Galar authors' reserved 61–80 labels have not been interpreted or used, though an earlier file-integrity check decompressed their bytes ([disclosure](research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed)). No model from this work is recommended for clinical use. This is **not a clinical decision-support device**.

Numbers: [`aggregate.json`](research/experiments/galar-unseen-11-20-20261104/aggregate.json); interval and sign test: [`paired_uncertainty_galar_11_20.py`](scripts/paired_uncertainty_galar_11_20.py); methods: [study report](research/docs/GALAR_UNSEEN_11_20_RESULTS.md).

## Try it

Python 3.11 or newer, Git and a browser. On macOS or Linux:

```bash
git clone https://github.com/Kushrishi/capsule-review-public.git
cd capsule-review-public
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
capsule-review --data-dir ./demo-workspace serve
```

Open `http://127.0.0.1:8765` and choose **Open test sequence**: 24 generated images with synthetic scores (no medical images or models are distributed). Compare review queues at the same image count and see what each leaves out. The [walkthrough](docs/SUPERVISOR_DEMO.md) covers Windows; [desktop setup](docs/DESKTOP.md) the optional native app.

Saved projects are unencrypted ZIP files (up to 768 MiB); run the viewer on your own machine only.

![Capsule Review displaying a generated test frame beside the frame navigation and annotation controls](docs/images/viewer-desktop.png)

## How it works

1. **Import** an image sequence; each frame is checked and stored with its hash.
2. **Review** frame by frame, recording notes, bookmarks, intervals and landmarks (Z-line, pylorus, ileocaecal valve).
3. **Compare queues.** Six fixed rules, such as evenly spaced and highest score, each pick the same number of images, and the viewer shows what each one omits.
4. **Save** a portable project that reopens with identical images and records.

![Six-image queues from generated scores, showing which frames each selection rule picks](docs/images/synthetic-policy-comparison.png)

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/capsule_review/` | The viewer: import, queues, annotation, export |
| `tests/product/`, `tests/browser/`, `tests/desktop/` | Viewer and interface tests |
| `docs/` | User guides, [status](docs/PROJECT_STATUS.md) and [plan](docs/ROADMAP.md) |
| `research/` | Protocols, locked experiments and dated results ([guide](research/README.md)) |
| `scripts/`, `tests/research/` | Research utilities and their tests |
| `archive/` | Retired research workflows, kept for reproduction |

Development: `python -m pip install -e '.[dev]'`, then `python -m pytest -q`. Private images, labels, scores and weights stay outside this repository.

## How I work

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. I use AI coding assistants to help write and fix code, improve the documentation and suggest ideas; the commit history shows where, I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Cite with [CITATION.cff](CITATION.cff), including the commit and the dated study record you relied on. Code and documentation are under the [MIT License](LICENSE). Datasets, optional dependencies and the separately licensed detector are not covered; see [NOTICE](NOTICE.md).
