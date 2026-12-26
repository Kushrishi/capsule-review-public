# Capsule Review

[![Tests](https://github.com/Kushrishi/capsule-review-public/actions/workflows/tests.yml/badge.svg)](https://github.com/Kushrishi/capsule-review-public/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Can a model locate a capsule in the gut and warn when it's badly wrong?**

A capsule endoscope takes tens of thousands of gut images. Capsule Review suggests where the capsule leaves the stomach and enters the colon, and warns when that may be far off. The warning's main test was fixed in advance; later comparisons are follow-ups. Research software, not for clinical use.

[Write-up](https://kushrishi.com/research/capsule-review) · [Model](https://huggingface.co/Kushrishi/capsule-gut-position) · [How far to trust this](trust/README.md) · [User guide](docs/USER_GUIDE.md) · [Methods](docs/METHODS.md) · [Results](docs/RESULTS.md)

![321 squares, one per held-out US capsule exam. 286 are pale: no large position error, and 74 of those carry a dot because the warning flagged them anyway. 27 are filled orange: a large error the warning flagged. 8 are orange outlines: a large error with no warning.](docs/assets/overview.png)

*Every one of the 321 held-out Rhode Island exams (CC BY 4.0) as one square: 27 of 35 large position misses were flagged, 8 were not, and 74 flags had no large miss. No exam images are shown.*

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

Open `http://127.0.0.1:8765` and choose **Open test sequence**: 24 generated images with synthetic scores (the demo contains no medical images or model). The [user guide](docs/USER_GUIDE.md) covers Windows and the optional desktop app.

Saved projects are unencrypted ZIP files (up to 768 MiB); run the viewer on your own machine only.

![Capsule Review displaying a generated test frame beside the frame navigation and annotation controls](docs/images/viewer-desktop.png)

## Results

| Test | Result |
| --- | --- |
| Position: share of images placed in the labelled part of the gut, 321 examinations from two US hospitals | **97.3%**, mean over examinations (95% interval 96.3 to 98.2) |
| Warning: large misses caught, same 321 | **27 of 35** (77%, 95% interval 61 to 88); 26% of the other 286 flagged |
| Warning against standard uncertainty methods, same 321 | Beat the spread over flipped images; **not shown** better than softmax entropy or a seven-model ensemble |
| Position, 20 German examinations (Galar 61–80) | 92.9%, mean over examinations (85.0 to 99.1) |

A large miss is a crossing more than 5% of the recording from the labels. The 321 examinations come from the same two hospitals and capsule model as 100 used to develop the warning, and the esophagus is counted with the stomach. The interval for misses caught reaches below the two-thirds bar, and eight large misses had no warning. No model from this work is recommended for clinical use.

Numbers: [position and warning](research/docs/GUT_POSITION_WARNING_2_RESULTS.md), [comparison](research/docs/POSITION_WARNING_BASELINES_RESULTS.md), [German examinations](research/docs/GUT_POSITION_RESULTS.md), [all results](docs/RESULTS.md).

## Earlier question: does model-guided review find more bleeding? Not shown

Two studies, each planned before the answers were opened, reviewed 10% of every examination with model-chosen images against evenly spaced ones. The first was inconclusive (−1.27 points, 95% interval −11.5 to +9.0). The second gained 9.9 points (4 of 6 examinations better, 2 tied) but missed its bar: p = 0.0625, and the plan required p < 0.05. A run is a stretch of positive dataset labels, not a confirmed lesion, and nothing here measures reading time. This is **not a clinical decision-support device**.

Numbers: [first study](research/docs/GALAR_UNSEEN_11_20_RESULTS.md), [second study](research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md), [outside detector check](research/docs/OUTSIDE_DETECTOR_CHECK_RESULTS.md).

## How it works

1. Import an image sequence; each frame is checked and stored with its hash.
2. Review frame by frame, recording notes, bookmarks, intervals and landmarks (Z-line, pylorus, ileocaecal valve).
3. Compare queues: six fixed rules, such as evenly spaced and highest score, each pick the same number of images, and the viewer shows what each one omits.
4. Save a portable project that reopens with identical images and records.

![Six-image queues from generated scores, showing which frames each selection rule picks](docs/images/synthetic-policy-comparison.png)

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/capsule_review/` | The viewer: import, queues, annotation, export |
| `tests/product/`, `tests/browser/`, `tests/desktop/` | Viewer and interface tests |
| `docs/` | [User guide](docs/USER_GUIDE.md), [methods](docs/METHODS.md) and [results](docs/RESULTS.md) |
| `research/` | Protocols, locked experiments and dated results ([guide](research/README.md)) |
| `scripts/`, `tests/research/` | Research utilities and their tests |
| `archive/` | Retired research workflows, kept for reproduction |

Development: `python -m pip install -e '.[dev]'`, then `python -m pytest -q`. Private images, labels, scores and weights stay outside this repository.

## How I work

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Cite with [CITATION.cff](CITATION.cff), including the commit and the dated study record you relied on. Code and documentation are under the [MIT License](LICENSE). Datasets, optional dependencies and the separately licensed detector are not covered; see [NOTICE](NOTICE.md).
