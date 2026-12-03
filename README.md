# Capsule Review

A local research viewer for capsule-endoscopy image sequences. Inspect images, compare review queues, record observations, and save a portable project to continue in another workspace.

![Capsule Review desktop viewer showing a synthetic frame, sequence navigation and human review controls.](docs/images/viewer-desktop.png)

*The working local viewer with synthetic demonstration images. Generated scores are software examples, not predictions from the evaluated blood CNN.*

## Try the viewer

Browse an image sequence, add notes/bookmarks/intervals, import model scores, and compare queues at the same selected-image count. Inspect omitted images and export saved evidence. Scores never automatically become human findings, and images outside a queue remain accessible.

The public demonstration uses **24 synthetic images and generated scores**, not predictions from the privately evaluated blood CNN. No medical images or trained pathology weights are distributed.

Requires **Python 3.11+**, Git and a browser. On macOS or Linux:

```bash
git clone https://github.com/Kushrishi/capsule-review-public.git
cd capsule-review-public
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
capsule-review --data-dir ./demo-workspace serve
```

Open `http://127.0.0.1:8765` and choose **Open test sequence**. Follow the [five-minute walkthrough](docs/SUPERVISOR_DEMO.md) for Windows instructions and the complete review task. The server is localhost-only; it has no multiuser authentication.

Choose **Save project** to download the imported images, saved observations/history, model outputs and built queue together. **Open project** verifies the ZIP before restoring an editable examination in a new workspace. The original workspace is not needed. Projects contain normalized imported images, not original compressed files or model weights. They are **unencrypted**, with limits of **25,000 images, 512 MiB compressed and 2 GiB expanded**. See the [portable-project walkthrough](docs/SUPERVISOR_DEMO.md#save-the-review-and-continue-in-a-clean-workspace).

![Synthetic demonstration comparing frame-selection policies at the same six-image budget.](docs/images/synthetic-policy-comparison.png)

*Six-image queues from generated scores on the synthetic sequence, separate from the research results below.*

## Research results

At an equal image budget, can model-guided selection reach more blood-positive **annotation runs** than evenly spaced (uniform) sampling? An annotation run is a sequence of consecutive positive labels at the dataset’s sampled image intervals; run recall measures the fraction reached by at least one selected image. Whether runs represent clinically distinct findings requires expert review.

Score-per-bin selection chooses the highest-scoring image in each chronological segment. Uniform selection chooses evenly spaced images; both use the same image count.

A locked retrospective study used **163,161 source-verified Galar images from ten examinations**. At a prespecified **10% image-review budget**, the score-per-chronological-bin policy reached **49.35%** of blood-positive annotation runs on average across the six positive-run examinations, versus **50.62%** for uniform selection (**−1.27 percentage points**). Uniform performed better at the primary budget. At the secondary 25% budget, score-per-bin was 9.51 percentage points higher, with results varying by examination.

At 10%, unrestricted highest-score ranking retrieved **305 blood-positive images but only 28 of 154 distinct positive annotation runs**; uniform sampling retrieved **170 positive images across 63 runs**. More positive *frames* did not mean more distinct positive *runs*. These runs are dataset annotations, **not independently adjudicated lesions**.

## Research boundaries

- **No clinical model was promoted.** This is **not a clinical decision-support device**; medical efficacy, patient-independent generalization, and clinician reading-time savings are unproven.
- Galar examination IDs have not been authenticated as unique patient IDs. The ten-examination 11–20 evaluation is already inspected. The authors' **61–80** labels have not been interpreted or used for model development or evaluation; an earlier archive-wide CRC check did decompress their CSV bytes, as [disclosed in the source-run audit](research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed). Do not describe those files as never accessed.
- Later examination-held-out short-event experiments did not establish reliable cross-examination improvement. A 137-image blinded expert-interpretation pilot is *prepared, not clinically reviewed*. No research collaborator has been sent the images.
- Private research inputs, original medical images, labels, scores, and weights are excluded from this public repository. The source is publicly visible but **has no software licence**; do not assume permission to redistribute it.

## Where to look

| Purpose | Location |
| --- | --- |
| Core viewer and selectors | `src/capsule_review/` |
| Demonstration and portable handoff | [Five-minute walkthrough](docs/SUPERVISOR_DEMO.md) |
| Scientific question, methods and main findings | [Research synthesis](docs/RESEARCH_COLLABORATION_BRIEF.md) |
| Primary outcome and frozen commitments | [Locked 11–20 report](research/docs/GALAR_UNSEEN_11_20_RESULTS.md) |
| Active scientific decision and next evidence gate | [Status](docs/PROJECT_STATUS.md) · [Plan](docs/ROADMAP.md) |
| Current installation and usage guides | `docs/` |
| Research protocols, methods and reports | [Research record](research/README.md) |
| Research utilities | `scripts/` |
| Application tests | `tests/product/` |
| Research tests and record checks | `tests/research/` |
| Browser and native desktop checks | `tests/browser/` · `tests/desktop/` |

Historical protocols, failed experiments and aggregate results are retained for auditability. They should not be mistaken for active model recommendations. Commands in dated reports and archived workflows refer to their recorded source revision.

For development checks, install `python -m pip install -e '.[dev]'` and run `python -m pytest -q`. Run the browser smoke check with `python -m tests.browser.browser_smoke`.
