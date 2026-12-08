# Capsule Review

A local research viewer for capsule-endoscopy image sequences. Inspect images, compare review queues, record observations, and save a portable project to continue in another workspace.

![Capsule Review desktop viewer showing a synthetic frame, sequence navigation and human review controls.](docs/images/viewer-desktop.png)

*The working viewer with synthetic demonstration images.*

[Run the generated-image walkthrough](docs/SUPERVISOR_DEMO.md) · [Read the locked evaluation](research/docs/GALAR_UNSEEN_11_20_RESULTS.md)

## Try it

Requires **Python 3.11+**, Git and a browser. On macOS or Linux:

```bash
git clone https://github.com/Kushrishi/capsule-review-public.git
cd capsule-review-public
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
capsule-review --data-dir ./demo-workspace serve
```

Open `http://127.0.0.1:8765` and choose **Open test sequence**. Add notes, bookmarks or intervals; compare queues at the same image count; inspect omitted images. The demo contains **24 synthetic images and generated scores**, not trained-model predictions. No medical images or pathology weights are distributed.

Choose **Save project**, then use **Open project** in a fresh workspace to continue the review. Projects include normalized imported images, observations/history, model outputs and the built queue; they exclude original compressed files and model weights. Projects are **unencrypted**. The default v1 ZIP limit is **512 MiB**. Select **Save as version 2** for a ZIP up to **768 MiB**. Recipients need a v2-capable reader. Both formats allow up to 25,000 imported images, 2 GiB expanded and 32 MiB of metadata. These limits describe what the reader accepts. The server is localhost-only and has no multiuser authentication.

The [five-minute walkthrough](docs/SUPERVISOR_DEMO.md) includes Windows setup and the complete save/move/reopen task. [Desktop setup](docs/DESKTOP.md) covers the optional native application.

![Synthetic demonstration comparing frame-selection policies at the same six-image budget.](docs/images/synthetic-policy-comparison.png)

*Six-image queues from generated scores, separate from the research findings below.*

## Research finding

At the same selected-image budget, does model-guided selection reach more blood-positive annotation runs than evenly spaced sampling?

The locked Galar 11–20 study used **163,161 verified images from ten examinations**. At its **10% primary budget**, score-per-chronological-bin selection reached **49.35%** of positive annotation runs on average across six positive-run examinations; uniform sampling reached **50.62%** (**−1.27 percentage points**). The model-guided policy did not improve the primary endpoint. Later development experiments also exposed poor transfer between examinations.

An annotation run is a sequence of consecutive positive dataset labels, not an independently adjudicated lesion. This result is not diagnostic accuracy or measured clinician time. See the [scientific synthesis](docs/RESEARCH_COLLABORATION_BRIEF.md) and [original report](research/docs/GALAR_UNSEEN_11_20_RESULTS.md) for methods, secondary findings and failures.

**No clinical model was promoted.** This is **not a clinical decision-support device**. Examination IDs are not authenticated unique patients. Examinations 11–20 have already been inspected. The authors' reserved **61–80** labels were not interpreted or used for development/evaluation; a prior CRC check decompressed their bytes, as [disclosed](research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed).

## Documentation and source

| Task | Start here |
| --- | --- |
| Use the viewer and move a saved review | [Walkthrough](docs/SUPERVISOR_DEMO.md) |
| Understand current results and next work | [Status](docs/PROJECT_STATUS.md) · [Plan](docs/ROADMAP.md) |
| Inspect protocols and retained results | [Research record](research/README.md) |
| Work on the application | `src/capsule_review/` · `tests/product/` |
| Inspect historical research utilities | `scripts/` · `tests/research/` |
| Run interface checks | `tests/browser/` · `tests/desktop/` |

For development, install `python -m pip install -e '.[dev]'`, run `python -m pytest -q`, and run the browser smoke check after installing its Chromium engine with `python -m playwright install chromium`. Run `python -m tests.browser.browser_smoke`.

Dated research records retain their original results and source revisions. They are not active model recommendations. Private inputs, labels, scores and weights stay outside this repository. The publicly visible source **has no software licence**; unrestricted redistribution is not granted.

To cite this work, include the repository URL, the revision from `git rev-parse HEAD` and the dated evaluation record you used.
