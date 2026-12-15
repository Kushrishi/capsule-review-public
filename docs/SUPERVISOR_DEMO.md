# Capsule Review — reproducible research demonstration

Use the local viewer to annotate a generated sequence, save it and reopen it in another workspace. The final step opens the published Galar study results. The 24 demonstration images and their scores are generated. The walkthrough requires no medical images, trained model or GPU.

## A. Run the complete synthetic workflow

Use a dedicated local workspace so real images, old data and clinical records never enter the demonstration. The command-line `demo` operation is repeatable; reopening the same built-in fixture does not create another sample study, overwrite human reviews or duplicate its example score run.

Requires Python **3.11+**, Git and a browser. From a fresh source clone:

**macOS / Linux**

```bash
git clone https://github.com/Kushrishi/capsule-review-public.git
cd capsule-review-public
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
capsule-review --data-dir ./demo-workspace demo
capsule-review --data-dir ./demo-workspace serve
```

**Windows PowerShell**

```powershell
git clone https://github.com/Kushrishi/capsule-review-public.git
cd capsule-review-public
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\capsule-review.exe --data-dir .\demo-workspace demo
.\.venv\Scripts\capsule-review.exe --data-dir .\demo-workspace serve
```

Open **http://127.0.0.1:8765** on the same computer. The server binds to `127.0.0.1`, stores the generated example under the explicitly chosen demo workspace, and makes no remote medical inference requests. **Keep this application localhost-only**; there is no multiuser authentication and workspace files are not encrypted. A new user can instead omit the CLI `demo` step and click **Open test sequence** in the browser.

### Five-minute guided walkthrough

| Step | In the viewer |
| --- | --- |
| 1 | Select **Test sequence** or **Open test sequence**. Browse the 24 numbered geometric frames. |
| 2 | Select **Compare six-image queues**. Compare the scores and the longest stretches each of the six policies omits. Every policy selects six of the same 24 images. |
| 3 | Under **Selection policy**, try **Highest model scores**, **Top score in each chronology bin**, **Experimental: score with uniform-gap guard** and **Uniform baseline**. Select **Build review queue** each time. Use **Inspect gap** to see frames outside the queue. |
| 4 | Bookmark a frame, enter a fictional note and select **Save review**. Use **Mark start**, navigate ahead and select **Save end** to mark an interval. |
| 5 | Select **Verify evidence**, then **Export review**. The review export includes interval boundaries and saved frames. **Export full spans** also includes the imported frames within marked intervals. |
| 6 | Select **Study results**, then **10% · primary** and **Highest score per chronology bin**. Compare the primary result with **25% · secondary** and look at the individual examinations. These are saved study results, separate from the generated sequence. |

If the button **Verify evidence** is unavailable, save at least one reviewer note or interval first. The local verification uses the actual saved selection and history. Exported demonstration ZIPs should be treated as test outputs, not medical documentation.

### Save the review and continue in a clean workspace

After saving a note and interval and building a review queue, choose **Save project**.
The viewer saves the current frame draft first, then shows preparation and
verification progress. Finish any unsaved interval first. **Cancel preparation**
stops an unfinished export while keeping the examination and saved review in the
workspace; cancellation becomes unavailable during the final preparation step.

Once verified, one `.capsule-project.zip` is offered through the browser or native
save dialog. Keep the application open until that download finishes. A download
request does not confirm that a file was saved to your chosen destination.
The visible **Download project** link retries the same prepared copy for ten
minutes, including after cancelling the save dialog or interrupting a transfer.
Later edits are not included in that copy. Starting another **Save project**
replaces the prepared copy after saving the current draft; an active transfer
must finish first. If a request is interrupted, use **Check status** to recover
the existing preparation before starting another one.

The file contains the complete imported examination and its saved review state.
Preparation failures do not remove the original examination. A failed draft save
leaves the draft available in the viewer and prevents a new export.

Stop the first server and launch a second workspace:

```bash
capsule-review --data-dir ./reopened-demo serve
```

Choose **Open project**, select the downloaded file, inspect the verified summary,
and choose **Open project** in the dialog. The new examination opens at the saved
frame. Its notes, bookmarks, review revisions/history, intervals/history, imported
scores/detections and saved queue remain editable. Edit the note and save it again.
The original workspace and source image folder are not needed to continue.

The project contains Capsule's normalized imported PNGs, thumbnails and original
source-identity records. It does not recover unimported video frames, original
compressed files or EXIF metadata. It carries existing model outputs and
provenance, not executable model weights. Each open creates a separate examination;
it does not synchronize or merge two people's edits. Files are unencrypted and
must be kept private when they contain private images or notes. The default version 1 ZIP limit is 512 MiB. Choose **Version 2** under
**Project format** for an archive up to 768 MiB, or pass `--format-version 2` to
`project save`. **Version 3** has the same 768 MiB limit but stores each eligible
JPEG frame as its source file with metadata (EXIF, XMP, comments) removed,
instead of a PNG several times larger, so much larger examinations fit. A frame
is stored this way only if normalizing the stripped file reproduces the saved PNG
exactly; on reopening, the PNG is rebuilt and must match its recorded SHA-256, or
the project is rejected. Recipients need a reader for the chosen version. All
formats permit up to 25,000 imported images, 2 GiB of expanded data and 32 MiB of
metadata.
An oversized examination is rejected before the output is published.

The same workflow can be verified without a browser:

```bash
capsule-review project inspect review.capsule-project.zip
capsule-review --data-dir ./reopened-demo project open review.capsule-project.zip
capsule-review --data-dir ./reopened-demo serve
```

`capsule-review --data-dir ./demo-workspace studies` lists examination IDs. To save
one from the command line, use `capsule-review --data-dir ./demo-workspace project
save STUDY_ID review.capsule-project.zip`. The destination must be new. The optional
`project open --expected-sha256 CHECKSUM` argument binds opening to an earlier
inspection. File hashes verify internal integrity and the inspected bytes; they
do not authenticate an author or establish medical validity.

The generated acceptance walkthrough exercises the real browser download and a
second localhost server with the original workspace removed:

```bash
python -m tests.browser.browser_project_roundtrip
```

The generated project, screenshots and result are saved under `test-results/project-roundtrip`.

<a id="b-scientific-discussion--what-to-say-and-what-to-show"></a>

## B. What the research results show

The Galar study compared frame-selection policies on **163,161 images from ten examinations**. Its primary comparison gave each policy the same budget of **10% of the images**. Across the six examinations with positive runs, picking the top score in each time bin reached **49.35%** of blood-positive annotation runs on average. Uniform sampling reached **50.62%**, a difference of **−1.27 percentage points**. At 25%, the score-based policy led by **9.51 points** in a secondary comparison that varied by examination.

Simply picking the highest scores illustrates why the outcome matters. At 10%, that policy retrieved 305 positive images from 28 distinct runs. Uniform sampling retrieved 170 positive images from 63 runs.

An annotation run is a consecutive series of corrected `blood=1` labels at Galar's native +5 source-frame stride. The study did not independently establish lesion identity, unique patients or physician reading time. Four examinations had no positive runs, so their positive-run recall is undefined. The original complete image archive was not durably retained. The [project status](PROJECT_STATUS.md) explains limits on further evaluation, including the authors’ reserved 61–80 labels and the prior CRC inspection.

Source evidence:
- [Completed pre-specified Galar 11–20 study](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) and [nonidentifying aggregate](../research/experiments/galar-unseen-11-20-20261104/aggregate.json).
- [Original pre-specified evaluation plan](../research/docs/GALAR_UNSEEN_11_20_EVALUATION_LOCK.json), [research commitment issue #24](https://github.com/Kushrishi/capsule-review-public/issues/24).
- [Project scientific/software maturity audit](../research/docs/PROJECT_MATURITY_AUDIT_20261104.md), including model variability and failure modes.
- [External dataset screening](../research/docs/EXTERNAL_COHORT_QUALIFICATION_20261104.md) and [conditional replication design](../research/docs/EXTERNAL_REPLICATION_DESIGN_DRAFT_20261104.md).

<a id="c-verify-the-demonstration-instead-of-trusting-screenshots"></a>

## C. Verify the software

Passing these checks does not establish diagnostic accuracy, patient independence, clinical sensitivity or time saved. With Python 3.11–3.13:

```bash
python -m pip install -e '.[dev]' 'filelock>=3.20,<4' 'platformdirs>=4,<5'
python -m pytest -q
python scripts/verify_public_source_boundary.py
```

Optional model, spatial and desktop extras enable more tests; missing extras show as skips, and a core-only pass does not qualify those paths. The source-boundary guard checks tracked files, not history or external artifacts.

Browser checks against a real local server (on Linux CI use `install --with-deps`):

```bash
python -m playwright install chromium
python -m tests.browser.browser_smoke --transport localhost --output test-results/supervisor-demo
python -m tests.browser.browser_close_recovery
python -m tests.browser.browser_project_roundtrip
python -m tests.browser.browser_guarded_optimizer
python -m tests.browser.browser_anatomy
```

These write generated screenshots locally under `test-results/`. `--with-test-model` on the smoke trains a geometric test CNN, which is not a medical model. Desktop checks are in [DESKTOP.md](DESKTOP.md#tests). The [Tests](../.github/workflows/tests.yml) and [macOS](../.github/workflows/macos-desktop.yml) workflows are the executable definitions; inspect the [run for the exact revision](https://github.com/Kushrishi/capsule-review-public/actions), including skips.

To replay research, start from the [research record](../research/README.md) and the study's own instructions, at its recorded source revision. [`scripts/project_status.py`](../scripts/project_status.py) checks selected public aggregates without fitting. Real-image checks need the original permitted private inputs; do not acquire data or open reserved outcomes just to make an old command pass. The [November 1–3 verification log](https://github.com/Kushrishi/capsule-review-public/blob/19aa320924f27bdab52f838f6e1e8bbe3da33abf/docs/VERIFICATION.md) keeps the historical measurements.

When sharing screenshots, use only generated images and public aggregates: no private paths, source records, checkpoints, clinical pixels, real reviewer notes or patient identifiers.

<a id="d-criteria-for-an-honest-demonstration"></a>

## D. Interpreting the example

The fixture has 24 generated images, one generated score per frame and no medical labels. Repeating `capsule-review --data-dir ./demo-workspace demo` returns the same study ID. Selecting or omitting a frame never changes a review note. The [guarded policies section](RESEARCH_REVIEW_QUEUE.md#guarded-policies) explains how the experimental policies limit gaps.

A saved note records what the reviewer entered. A selection count records how many images the policy retained. Neither measures diagnostic performance or reading time.

The source is released under the [MIT licence](../LICENSE). Dataset licences and other third-party terms apply separately; see [NOTICE](../NOTICE.md).
