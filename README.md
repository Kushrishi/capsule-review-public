# Capsule Review

Capsule Review is a local, offline viewer for reviewing capsule-endoscopy image sequences. It runs on your own machine, records notes, bookmarks and intervals, and shows which images each frame-selection policy leaves out. The accompanying study asks: **at the same image budget, does choosing frames with a model reach more blood-annotated episodes than evenly spaced sampling?**

![Capsule Review displaying a generated test frame beside the frame navigation and annotation controls](docs/images/viewer-desktop.png)

*The desktop viewer with a generated test sequence.*

## Key finding: inconclusive at n = 6

In a pre-specified study on Galar examinations 11–20 (163,161 images), each policy reviewed 10% of every examination. Across the six examinations that contained blood-positive annotation runs:

- **Score per bin** (highest model score in each chronological bin) reached **49.35%** of runs on average; **uniform** sampling reached **50.62%**. The difference is **−1.27 percentage points**.
- Per examination, score per bin did **better in 2, worse in 2 and tied in 2**.
- Paired 95% t interval for the mean difference: **−11.5 to +9.0 points**. Exact sign test (ties dropped, 2 vs 2): **p = 1.0**.

**Six examinations cannot tell these two policies apart.** The data are compatible with either policy being better by roughly 10 points. This is not evidence that the policies perform the same.

One contrast is clearer. Ranking purely by highest score found more positive images (**305** vs **170** for uniform) but far fewer distinct runs (**28** vs **63** of 154). Concentrating on high-scoring images clustered the selections into relatively few episodes.

A run counts as reached when at least one selected image falls inside it. Numbers come from [`aggregate.json`](research/experiments/galar-unseen-11-20-20261104/aggregate.json) (`primary_per_examination`, `budget_summary`). The interval and sign test are computed by [`scripts/paired_uncertainty_galar_11_20.py`](scripts/paired_uncertainty_galar_11_20.py). The t interval assumes roughly normal per-examination differences, which is a weak assumption for six discrete values. Examination 20 holds 116 of the 154 runs but, as pre-specified, each examination counts equally. Full methods: [study report](research/docs/GALAR_UNSEEN_11_20_RESULTS.md).

### Limitations

- An annotation run is a stretch of consecutive positive dataset labels, not an independently confirmed lesion. The result is not diagnostic accuracy or measured clinician reading time.
- At a 25% budget, score per bin led by 9.51 points. That was a secondary comparison and varied by examination. Later development experiments showed poor transfer between examinations.
- Examination IDs are not verified as unique patients. Examinations 11–20 have now been inspected and are no longer an untouched test set. The Galar authors' reserved **61–80** labels were not interpreted or used for development or evaluation, but an earlier file-integrity check decompressed their bytes ([disclosure](research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed)).
- No model from this work is recommended for clinical use. This is **not a clinical decision-support device**.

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

Open `http://127.0.0.1:8765` and choose **Open test sequence**. The demo has **24 generated images** with synthetic scores; no medical images or trained pathology models are distributed. Add notes, bookmarks or intervals, compare queues at the same image count, and inspect omitted images.

**Save project** writes an unencrypted ZIP you can reopen in another workspace (version 1 up to 512 MiB; versions 2 and 3 up to 768 MiB, and version 3 stores JPEG frames as metadata-stripped source files so far more images fit; each needs a reader that supports it). Run the viewer on localhost only; it has no multi-user authentication. The [walkthrough](docs/SUPERVISOR_DEMO.md) covers Windows setup and moving a saved review. [Desktop setup](docs/DESKTOP.md) covers the optional native app.

![Synthetic demonstration comparing frame-selection policies at the same six-image budget.](docs/images/synthetic-policy-comparison.png)

*Six-image queues from generated scores, separate from the research findings above.*

## Documentation and source

| Task | Start here |
| --- | --- |
| Use the viewer and move a saved review | [Walkthrough](docs/SUPERVISOR_DEMO.md) |
| Read the scientific summary | [Research summary](docs/RESEARCH_COLLABORATION_BRIEF.md) |
| Current results and next work | [Status](docs/PROJECT_STATUS.md) · [Plan](docs/ROADMAP.md) |
| Protocols and saved results | [Research record](research/README.md) |
| Work on the application | `src/capsule_review/` · `tests/product/` |
| Historical research utilities | `scripts/` · `tests/research/` |
| Interface checks | `tests/browser/` · `tests/desktop/` |

For development: `python -m pip install -e '.[dev]'`, then `python -m pytest -q`. For the browser check, run `python -m playwright install chromium` and `python -m tests.browser.browser_smoke`.

Each dated research record names the source revision it used. Private inputs, labels, scores and weights stay outside this repository.

## Licence and citation

The code and documentation are released under the [MIT licence](LICENSE). Datasets, optional dependencies and the separately licensed detector are not covered; see [NOTICE](NOTICE.md). To cite, use [CITATION.cff](CITATION.cff) and include the commit (`git rev-parse HEAD`) and the dated study record you relied on.
