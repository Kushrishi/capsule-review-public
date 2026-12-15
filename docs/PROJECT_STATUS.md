# Capsule Review — current status

**8 December 2026.** The viewer supports two portable project formats. The research results below cover studies through 13 November. The [research synthesis](RESEARCH_COLLABORATION_BRIEF.md) explains how to interpret them.

## What works

The local viewer imports image sequences, records notes/bookmarks/intervals, imports model scores, builds six deterministic review queues, exposes omitted images, and exports review evidence. Portable projects preserve normalized images, observations, model outputs and the saved queue for reopening in another workspace.

Portable projects are **unencrypted**. The default version 1 ZIP limit is **512 MiB**; opt-in version 2 supports up to **768 MiB** and requires a version 2 capable reader. Both formats allow up to **25,000 imported images, 2 GiB expanded and 32 MiB of metadata**. See the [save and reopen walkthrough](SUPERVISOR_DEMO.md#save-the-review-and-continue-in-a-clean-workspace) and [version 2 implementation and checks](https://github.com/Kushrishi/capsule-review-public/pull/134).

A version 1 project with 512 generated images reopened after its original workspace was removed. A separate 1,200-image example of incompressible noise images exceeded the compressed-size limit; that check exercised cleanup after a failed export.

**Practical capacity (13 December).** The [handoff profile](../tests/desktop/project_handoff_benchmark.py) now also generates smooth 336×336 JPEG images (about 27 KB each). Import stores each as a normalized PNG of about 180 KB, 6.7 times the source. At that size, version 1 holds about **2,980** images and version 2 about **4,470**; 3,500 images were rejected at the version 1 limit with the original review unchanged, and 4,000 images saved and reopened in version 2 with identical media and state (one Linux x86_64 host). Galar examinations 11–20 contain 4,056 to 29,384 eligible images each, so most complete examinations would not fit if their normalized images are this size. Generated images are not a validated stand-in for capsule frames; the per-image size of real normalized frames decides the actual limit.

**Format 3 (13 December).** Opt-in version 3 stores each eligible JPEG frame as its source file with metadata removed, instead of the PNG, and rebuilds the PNG on reopening; the rebuilt PNG must match its recorded SHA-256 or the project is rejected. With the same generated images, 8,000 frames saved to a 243 MiB archive (about 32 KB per frame), so the 768 MiB limit would hold the full 25,000-image maximum at that size. The 8,000-frame project reopened in a clean workspace with identical media, records and source files (import 411 s, save with verification 225 s, inspect 112 s, reopen 113 s, peak RSS 171 MiB; one Linux x86_64 host, four cores). PNG sources, EXIF-rotated and CMYK JPEGs keep the PNG path. A reader whose image libraries rebuild a different PNG rejects the project rather than altering it.

The [candidate-span prototype](RESEARCH_REVIEW_QUEUE.md#candidate-consolidation-prototype-not-in-the-viewer) is implemented separately from the viewer. Its tests use generated data and measure software behavior.

## What the models achieved

| Study | Observed result | Meaning |
| --- | --- | --- |
| [Pre-specified Galar 11–20 comparison](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) | **10% primary:** mean annotation-run recall **49.35%** for score-bin versus **50.62%** for uniform; paired difference **−1.2668765 percentage points** across six positive-run examinations (better in 2, worse in 2, tied in 2; paired 95% t interval −11.5 to +9.0 points) | The model-guided policy did not improve the primary endpoint. Six examinations cannot distinguish the two policies; this is not evidence of equal performance. Four examinations without positive runs have undefined positive-run recall. |
| [Secondary comparison, same study](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) | At a 25% image budget, the paired difference was **+9.5106442 percentage points** | A heterogeneous secondary finding, not confirmatory efficacy. |
| [Short-event representation comparison](../research/docs/FROZEN_REPRESENTATION_SHORT_EVENT_RESULTS_20261109.md) | Held-out pair ordering: compact CNN **72.29%** versus frozen MobileNet **49.08%**, on 69 pairs from four previously inspected examinations | A development diagnostic with different preprocessing and model packages; not whole-examination performance or an isolated encoder effect. |
| [Transfer-error replay](../research/docs/REPRESENTATION_TRANSFER_ERROR_PERSISTENCE_20261109.md) | MobileNet heads ordered **100% of training pairs** but transferred near chance across excluded examinations | Fitting the training examples did not solve generalization. |

The pre-specified study used **163,161 source-verified images**. At the same 10% budget, highest-score ranking found 305 positive images across only **28/154 runs**; uniform found 170 positive images across **63/154 runs**. Retrieving more positive images did not retain more distinct annotated runs. These are dataset-label runs, not independently adjudicated lesions, diagnostic accuracy or measured clinician time.

## What remains uncertain

- **Viewer use.** The review workflow has not yet been tested with new users or with representative whole examinations. Archive limits alone do not establish what fits in practice.
- **Reference meaning and independence.** Examination IDs are not authenticated unique patients. Blood, active bleeding and hematin annotations differ; unknown labels remain unknown. The [source audit](../research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md) verifies selected image identities, not complete event references or patient independence.
- **New evaluation data.** Examinations 11–20 are already inspected. The authors' **61–80** labels have not been interpreted or used for development/evaluation; a prior archive-wide CRC check decompressed their bytes, as [disclosed](../research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed). They must not be used for adaptive tuning.
- **Clinical evidence.** The [137-image expert-review packet](../research/docs/BLINDED_SHORT_EVENT_CLINICAL_REVIEW_PILOT_20261110.md) is prepared but undistributed and unreviewed. No pathology model is recommended for use; there is no independent clinical validation or measured reading-time benefit. Recruitment and packet distribution remain paused pending appropriate permissions and reviewer arrangements.

## Next work

The [development plan](ROADMAP.md) covers compatibility between both project formats, recovery after interrupted or failed saves, and the data and permissions needed to investigate transfer between examinations.

Historical protocols and reports remain in `research/docs/`; non-identifying aggregates remain in `research/experiments/`. [`scripts/project_status.py`](../scripts/project_status.py) independently checks a selected subset of those public aggregates.
