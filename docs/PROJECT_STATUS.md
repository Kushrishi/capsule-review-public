# Capsule Review — current status

**8 December 2026.** Software status reflects the integrated version 2 portable-project option; the scientific results below are retained findings through 13 November. See the [research synthesis](RESEARCH_COLLABORATION_BRIEF.md) for interpretation and the [development plan](ROADMAP.md) for the next work.

## What works

The local viewer imports image sequences, records notes/bookmarks/intervals, imports model scores, builds six deterministic review queues, exposes omitted images, and exports review evidence. Portable projects preserve normalized images, observations, model outputs and the saved queue for reopening in another workspace.

Portable projects are **unencrypted**. The default version 1 ZIP limit is **512 MiB**; opt-in version 2 supports up to **768 MiB** and requires a version 2 capable reader. Both formats allow up to **25,000 imported images, 2 GiB expanded and 32 MiB of metadata**. These are format limits, not a claim of whole-examination capacity. See the [walkthrough](SUPERVISOR_DEMO.md) and [integrated version 2 verification](https://github.com/Kushrishi/capsule-review-public/pull/134).

Earlier version 1 checks reopened a generated 512-image handoff after the original workspace was removed. A 1,200-image fixture exceeded that format’s compressed-size cap and exercised failure cleanup; that historical check did not qualify a larger handoff.

The [candidate-span prototype](CANDIDATE_CONSOLIDATION_PROTOTYPE.md) is implemented separately from the viewer. Its generated tests establish software behavior, not better medical performance. Independent human first use and whole-examination scale remain unqualified.

## What the models achieved

| Study | Observed result | Meaning |
| --- | --- | --- |
| [Locked Galar 11–20 comparison](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) | **10% primary:** mean annotation-run recall **49.35%** for score-bin versus **50.62%** for uniform; paired difference **−1.2668765 percentage points** across six positive-run examinations | The model-guided policy did not improve the primary endpoint. Four examinations without positive runs have undefined positive-run recall. |
| [Secondary locked comparison](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) | At a 25% image budget, the paired difference was **+9.5106442 percentage points** | A heterogeneous secondary finding, not confirmatory efficacy. |
| [Short-event representation comparison](../research/docs/FROZEN_REPRESENTATION_SHORT_EVENT_RESULTS_20261109.md) | Held-out pair ordering: compact CNN **72.29%** versus frozen MobileNet **49.08%**, on 69 pairs from four previously inspected examinations | A development diagnostic with different preprocessing and model packages; not whole-examination performance or an isolated encoder effect. |
| [Transfer-error replay](../research/docs/REPRESENTATION_TRANSFER_ERROR_PERSISTENCE_20261109.md) | MobileNet heads ordered **100% of training pairs** but transferred near chance across excluded examinations | Fitting the training examples did not solve generalization. |

The locked study used **163,161 source-verified images**. At the same 10% budget, highest-score ranking found 305 positive images across only **28/154 runs**; uniform found 170 positive images across **63/154 runs**. Retrieving more positive images did not retain more distinct annotated runs. These are dataset-label runs, not independently adjudicated lesions, diagnostic accuracy or measured clinician time.

## What remains uncertain

- **Reference meaning and independence.** Examination IDs are not authenticated unique patients. Blood, active bleeding and hematin annotations differ; unknown labels remain unknown. The [source audit](../research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md) verifies selected image identities, not complete event references or patient independence.
- **New evaluation data.** Examinations 11–20 are already inspected. The authors' **61–80** labels have not been interpreted or used for development/evaluation; a prior archive-wide CRC check decompressed their bytes, as [disclosed](../research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed). They must not be used for adaptive tuning.
- **Clinical evidence.** The [137-image expert-review packet](../research/docs/BLINDED_SHORT_EVENT_CLINICAL_REVIEW_PILOT_20261110.md) is prepared but undistributed and unreviewed. No pathology model is promoted; there is no independent clinical validation or measured reading-time benefit. Recruitment and packet distribution remain paused pending appropriate permissions and reviewer arrangements.

## Next work

Maintain version 1 and opt-in version 2 compatibility, including interruption, corruption and disk-failure recovery. Independent first use and representative whole-examination workflows remain to be qualified. For research, identify the permitted development data, available model weights and reference semantics for **one prospectively specified model-improvement experiment**. Preserve the locked findings and diagnose transfer failures before choosing another architecture. The [plan](ROADMAP.md) defines the acceptance checks.

Historical protocols and reports remain in `research/docs/`; non-identifying aggregates remain in `research/experiments/`. [`scripts/project_status.py`](../scripts/project_status.py) independently checks a selected subset of those public aggregates.
