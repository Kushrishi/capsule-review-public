# CapsuleCompass

[![Tests](https://github.com/Kushrishi/capsulecompass/actions/workflows/tests.yml/badge.svg)](https://github.com/Kushrishi/capsulecompass/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**Which part of the gut does each capsule endoscopy picture show, and when is the answer badly wrong?**

A swallowed camera films the gut. CapsuleCompass is a research model that estimates which part each picture shows, tested on 321 US exams. It also warns when it may be badly wrong, with [many false alarms](#results). Not for clinical use.

[Write-up](https://kushrishi.com/research/capsulecompass) · [How far to trust this](trust/README.md) · [Model](https://huggingface.co/Kushrishi/capsule-gut-position) · [User guide](docs/USER_GUIDE.md) · [Methods](docs/METHODS.md) · [Results](docs/RESULTS.md)

![A drawing of a capsule camera: a white pill with a lens and small lights at one end.](docs/assets/overview.png)

*A drawing.*

## Try it

The viewer opens a generated test sequence. With Python 3.11 or newer and Git, on macOS or Linux ([Windows](docs/USER_GUIDE.md)):

```bash
git clone https://github.com/Kushrishi/capsulecompass.git
cd capsulecompass
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
capsule-review --data-dir ./demo-workspace serve
```

Open `http://127.0.0.1:8765` and choose **Open test sequence**.

![CapsuleCompass viewer on generated grey test frame 02](docs/images/viewer-desktop.png)

To find positions, import an examination and run the [model](https://huggingface.co/Kushrishi/capsule-gut-position) on it (PyTorch and timm):

```bash
python scripts/gut_position.py suggest --data-dir WORKSPACE --study ID --model final60.pt
```

Saved files are not encrypted; keep them on your own machine.

## Results

| Test | Result |
| --- | --- |
| Position: share of images placed in the labelled part of the gut, 321 examinations from two US hospitals | **97.3%**, mean over examinations (95% interval 96.3 to 98.2) |
| Warning: large errors caught, same 321 | **27 of 35** (77%, 95% interval 61 to 88); 26% of the other 286 flagged |
| Warning against standard uncertainty methods, same 321 | Beat the spread over flipped images; **not shown** better than softmax entropy or a seven-model ensemble |
| Position, 20 German examinations (Galar 61–80) | 92.9% (85.0 to 99.1) |

A large error is a section boundary more than 5% of the recording from the labels. The 321 examinations come from the same two hospitals and capsule model as 100 used to develop the warning, and the esophagus is counted with the stomach. The warning's main test was fixed in advance. The interval for errors caught reaches below the two-thirds bar, and eight large errors had no warning. No model from this work is recommended for clinical use.

Numbers: [position and warning](research/docs/GUT_POSITION_WARNING_2_RESULTS.md), [comparison](research/docs/POSITION_WARNING_BASELINES_RESULTS.md), [German examinations](research/docs/GUT_POSITION_RESULTS.md), [all results](docs/RESULTS.md).

## Earlier question: does model-guided review find more bleeding? Not shown

Two studies, each planned before the answers were opened, reviewed 10% of every examination with model-chosen images against evenly spaced ones. The first was inconclusive (−1.27 points, 95% interval −11.5 to +9.0). The second gained 9.9 points (4 of 6 examinations better, 2 tied) but missed its bar: p = 0.0625, and the plan required p < 0.05. A run is a stretch of positive dataset labels, not a confirmed lesion, and nothing here measures reading time. This is **not a clinical decision-support device**.

Numbers: [first study](research/docs/GALAR_UNSEEN_11_20_RESULTS.md), [second study](research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md), [outside detector check](research/docs/OUTSIDE_DETECTOR_CHECK_RESULTS.md).

## How it works

1. The model scores every image as upper tract, small intestine or colon.
2. A capsule passes these in order, so the program picks the two crossings that best fit the whole recording.
3. It looks for the next best crossing somewhere else. If that fits almost as well, it warns that the answer may be far off.
4. The viewer opens each suggested image. A person checks and marks the landmark.

More: [methods](docs/METHODS.md).

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/capsule_review/` | The viewer, crossing finder and warning |
| `tests/product/`, `tests/browser/`, `tests/desktop/` | Viewer and interface tests |
| `docs/` | [User guide](docs/USER_GUIDE.md), [methods](docs/METHODS.md) and [results](docs/RESULTS.md) |
| `research/` | Protocols, locked experiments and dated results ([guide](research/README.md)) |
| `scripts/`, `tests/research/` | Research utilities ([list](scripts/README.md)) and their tests |
| `archive/` | Retired research workflows, kept for reproduction |

Development: `python -m pip install -e '.[dev]'`, then `python -m pytest -q`. Private images, labels, scores and weights stay outside this repository.

## How I work

I set the question for each project, for most results fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Cite with [CITATION.cff](CITATION.cff) and the commit you used. Code and documentation are under the [MIT License](LICENSE). Datasets, optional dependencies and the separately licensed detector are not covered; see [NOTICE](NOTICE.md).

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/capsulecompass/issues/new/choose).
