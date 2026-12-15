# Capsule Review

[![Tests](https://github.com/Kushrishi/capsule-review-public/actions/workflows/tests.yml/badge.svg)](https://github.com/Kushrishi/capsule-review-public/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Can a model pick which capsule-camera images a reviewer should see first?**

A capsule endoscope is a pill-sized camera that takes tens of thousands of images in the gut, which a clinician must review. Capsule Review is an offline viewer for that review: notes, bookmarks, intervals and landmarks, saved as a portable project. Its study asks whether **letting a model choose which images to review finds more bleeding than evenly spaced images**.

[Study write-up](https://kushrishi.com/research/capsule-review) · [How far to trust this](trust/README.md) · [User guide](docs/USER_GUIDE.md) · [Methods](docs/METHODS.md) · [Results](docs/RESULTS.md)

![Two paired dot charts of six examinations each. Each line joins the share of bleeding runs reached by evenly spaced images and by model-chosen images. In the first test two lines rise, two fall and two are flat. In the locked test four rise and two are flat.](docs/images/results-overview.png)

*First study, six examinations.*

## Result: not shown

Two studies, each planned before opening the answers, reviewed 10% of every examination.

| Share of bleeding runs reached (mean) | First detector, exams 11–20 | Second detector, exams 61–80 |
| --- | ---: | ---: |
| Model score, best image per time bin | 49.4% | 77.2% |
| Evenly spaced images | 50.6% | 67.3% |
| Difference | −1.27 points | **+9.9 points** |
| Better / tied / worse | 2 / 2 / 2 | 4 / 2 / 0 |

The second test missed its bar: p = 0.0625, and the plan required p < 0.05. Only six of the twenty examinations had blood labels, and with two ties that is the smallest p possible.

The detector did carry over: AUROC 0.97 on selected stills from a Japanese hospital ([outside check](research/docs/OUTSIDE_DETECTOR_CHECK_RESULTS.md)). That does not test the review method.

A separate model, not yet in the viewer, finds where the capsule leaves the stomach and enters the colon. In 20 test examinations it placed 92.9% of images correctly, with three large misses ([result](research/docs/GUT_POSITION_RESULTS.md)).

The first study was inconclusive (95% interval −11.5 to +9.0 points).

A run is a stretch of positive dataset labels, not a confirmed lesion. Nothing here measures diagnostic accuracy or reading time. Examination IDs are not verified as distinct patients. No model from this work is recommended for clinical use. This is **not a clinical decision-support device**.

Numbers: [first study](research/docs/GALAR_UNSEEN_11_20_RESULTS.md), [second study](research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md), [all results](docs/RESULTS.md).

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

Open `http://127.0.0.1:8765` and choose **Open test sequence**: 24 generated images with synthetic scores (no medical images or models are distributed). Compare review queues at the same image count and see what each leaves out. The [user guide](docs/USER_GUIDE.md) covers Windows and the optional desktop app.

Saved projects are unencrypted ZIP files (up to 768 MiB); run the viewer on your own machine only.

![Capsule Review displaying a generated test frame beside the frame navigation and annotation controls](docs/images/viewer-desktop.png)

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

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. I use AI coding assistants to help write and fix code, improve the documentation and suggest ideas; the commit history shows where, I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Cite with [CITATION.cff](CITATION.cff), including the commit and the dated study record you relied on. Code and documentation are under the [MIT License](LICENSE). Datasets, optional dependencies and the separately licensed detector are not covered; see [NOTICE](NOTICE.md).
