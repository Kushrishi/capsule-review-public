# Results

**Updated 15 December 2026.** What the studies found, what the software can do, what is still uncertain and what comes next. Every number links to its dated record in [`research/`](../research/README.md); those records are not edited. Methods and definitions are in [METHODS.md](METHODS.md).

## Locked test of a second detector: Galar 61–80

The authors' reserved examinations were scored once, on 15 December 2026, with a detector fitted on 1–60. The question, endpoint, model and scores were all published before any 61–80 blood label was opened ([lock](../research/docs/GALAR_61_80_SHORT_EVENT_LOCK_20261215.md), [frozen model](../research/docs/GALAR_61_80_SHORT_EVENT_LOCK_STAGE_2.json), [seal](../research/experiments/galar-61-80/seal.json)).

| At the 10% budget, six examinations with blood | Result |
| --- | --- |
| **Primary:** `score_bin` vs `uniform` | Mean run recall **77.2%** vs **67.3%**; difference **+9.9 points** |
| Pre-specified test | One-sided p = **0.0625**; the bar was 0.05 |
| **Decision** | **Not shown** to be better than even spacing |
| By examination | Better in 4, tied in 2, worse in 0 |
| Detector on single images | Mean AUROC 0.864 (0.786 to 0.952), mean average precision 0.213 |

With two ties among six examinations, 0.0625 is the smallest p this test can give. That does not change the decision. [Full result](../research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md), including every examination, other budgets and limits.

## The same detector at other hospitals

The frozen detector was scored once, unchanged, on labelled images from outside Galar ([plan](../research/docs/OUTSIDE_DETECTOR_CHECK_LOCK_20261215.md), [result](../research/docs/OUTSIDE_DETECTOR_CHECK_RESULTS.md)).

| Source | Bleeding images / all | AUROC | Average precision |
| --- | ---: | ---: | ---: |
| SEE-AI, Japan (primary) | 788 / 18,357 | **0.968** (95% interval 0.962 to 0.973) | 0.698 |
| Kvasir-Capsule, Norway (two videos, descriptive, source used earlier for other models) | 424 and 22 / 47,229 | 0.998 and 0.997 | 0.927 and 0.156 |

The ranking of single images carried over. The interval is too narrow because the images are not linked to procedures. Both sources are selected still images, which are usually easier than full video, so this says nothing about whether model-guided review beats even spacing.

## Automatic gut position: Galar 61–80

A separate model finds where the capsule leaves the stomach and where it enters the colon ([plan](../research/docs/GUT_POSITION_LOCK_20261215.md), [result](../research/docs/GUT_POSITION_RESULTS.md)). It was tested once on twenty examinations.

| Measure | Model | Fixed guess |
| --- | ---: | ---: |
| Images placed in the labelled part of the gut (mean) | **92.9%** (95% interval 85.0 to 99.1) | 72.7% |
| Leaves the stomach: within 1% of the recording | 15 of 20 | 3 of 20 |
| Enters the colon: within 1% of the recording | 17 of 20 | 0 of 20 |

The gain of 20.2 points is shown by the rule fixed in advance (one-sided p = 0.0002). Three examinations went badly wrong (41%, 61% and 69% agreement) without any warning, so both crossings need a reader's check. The viewer can show them as suggestions and marks nothing by itself.

An automatic warning for such misses was tried on 1–60 and [did not work](../research/docs/GUT_POSITION_WARNING_RESULTS.md): a second model made the same misses. A later one, below, passed. The same study did not show this model to be better than a simpler ResNet-18 (93.6% against 92.4% agreement).

## The same gut position model at other hospitals

Unchanged, it was tested once on 100 complete examinations from two hospitals in Rhode Island, USA ([plan](../research/docs/RHODE_ISLAND_POSITION_LOCK_20261216.md), [result](../research/docs/RHODE_ISLAND_POSITION_RESULTS.md)).

| Measure | Model | Best fixed guess |
| --- | ---: | ---: |
| Images placed in the labelled part of the gut (mean) | **97.7%** (95% interval 96.5 to 98.7) | 84.4% |
| Leaves the stomach: within 1% of the recording | 82 of 100 | |
| Enters the colon: within 1% of the recording | 85 of 100 | |

The gain is shown by the rule fixed in advance. Ten examinations still had a crossing more than 5% of the recording off, without any warning.

## A warning for when the position model is badly wrong

The first attempt failed. A second one uses the model's own uncertainty about each crossing. Its rule and bar were fixed first, then tested once on the other 321 unused examinations from the same collection ([plan](../research/docs/GUT_POSITION_WARNING_LOCK_20261216.md), [result](../research/docs/GUT_POSITION_WARNING_2_RESULTS.md)).

| Measure | Result | Bar |
| --- | ---: | ---: |
| Large errors caught ("large misses" in the plan) | **77%** (27 of 35; 95% interval 61 to 88) | at least 67% |
| Other examinations flagged | 26% (74 of 286; 21 to 31) | at most 33% |
| Badly wrong without a warning | 3.6% (8 of 220) | |

It passed. The model placed 97.3% of images correctly on these examinations (mean over examinations, esophagus counted with stomach). The hospitals are the same two as in part of the development data, so this does not show that the warning works elsewhere. A third collection, Kvasir-Capsule (Norway, Olympus capsule), was checked before any scoring: 24 videos had both landmark labels against a minimum of 30 set beforehand, so it was not tested.

## Same-data comparisons

**Warning against standard uncertainty methods** (same 321 examinations, every method run here; [result](../research/docs/POSITION_WARNING_BASELINES_RESULTS.md)). The warning (AUROC 0.846) beat the spread over four flipped and rotated views (0.635). No difference was shown from softmax entropy near the decoded crossings (0.837), which needs the same single pass, or from a seven-model ensemble (0.827). AUROC does not depend on how tied scores are ordered. Catches at a fixed review budget, risk-coverage and AUPRC do, and two baselines have many ties, so no claim rests on those numbers. An exploratory recount, made after a disclosed post hoc amendment ([details](../research/docs/POSITION_WARNING_TIE_RERUN_AMENDMENT_20261223.md)), gives augmentation spread an AURC of 8.2% (5.4 to 11.2) with 17 of 35 caught at the warning's budget. The ensemble could not be recounted and stays provisional.

**A second network** (exploratory; same 321 examinations, labels already public; [result](../research/docs/VCEBENCH_SECOND_NETWORK_RESULTS.md)). The VCEBench Swin-Tiny temporal network was trained here on the same Galar examinations and scored once. The warning score ranked its 29 large errors better than chance (AUROC 0.836, 0.746 to 0.912), but this project's own score ranks the same misses almost as well (0.831) and 25 of the 29 are shared, so this probably reflects which examinations are hard. The locked cut-off failed for it (8 of 29 caught), and no gain over entropy was shown. The two networks placed images about equally well: 97.3% and 97.8%, difference within 1 point (-0.95 to 0.08).

**Position against the dataset authors' baseline** (same test examinations, their published numbers). Checked on 15 December 2026, after the locked tests, so this table is descriptive. The Galar authors published a ResNet-50 baseline ([paper](https://doi.org/10.1038/s41597-025-05112-7)). Their [split file](https://doi.org/10.25452/figshare.plus.25304616.v2) lists the same test examinations, 61–80.

| Galar 61–80, all images pooled | Authors' ResNet-50 | This project |
| --- | ---: | ---: |
| Small intestine, F1 | 0.93 | 0.95 one image at a time; **0.96** with the order rule |
| Colon, F1 | 0.75 | 0.84 one image at a time; **0.90** with the order rule |
| Small intestine, AUROC | 0.95 | 0.96 |
| Colon, AUROC | 0.96 | 0.97 |
| Blood, AUROC | 0.87 | 0.90 |

The match is close but not exact. The authors separate five sections where this model has three, average the models from their cross-validation folds, and published before the December 2025 label update. The position scores here use every fifth image.

## Cross-study context (not a ranking)

These use other examinations or other test sets, so they place the results beside published work but do not rank them. Neither model here is the best published:

- **SEE-AI bleeding.** The dataset's own [detector](https://doi.org/10.1002/deo2.258) found 88% of bleeding images at 99.0% specificity on 1,396 of its images. At that specificity the detector here finds 58%, on 18,357 images. Theirs was trained on that source and its threshold was the best one for its test images; the detector here had never seen the source.
- **Crossing error.** A ResNet-18 with ordered decoding, tested on [60 examinations with Crohn's disease](https://doi.org/10.1055/a-2884-1351), had a median error of 2 images at the stomach exit and 118.5 at the colon. Here the medians are 65 and 7.5. The recordings differ, so these do not rank the methods.
- **Rhode Island.** Two models trained on that collection reported [98.04%](https://arxiv.org/abs/2310.07895) and [97.1%](https://doi.org/10.1038/s41597-022-01726-3) accuracy on 85 test examinations each, not named (their published figures; their models were not rerun here). Over 421 examinations of the same collection, with every esophagus image counted wrong and all images pooled, the model here placed 97.0% correctly (95% interval 95.7 to 98.0) without being trained on it. Under a rule fixed beforehand no difference was shown from either ([result](../research/docs/RHODE_ISLAND_PUBLISHED_RANK_RESULTS.md)); its point value is below 98.04%.

Ordered decoding is an established method, not a new one. One closely related [2023 study](https://doi.org/10.1016/j.compmedimag.2023.102243) could not be opened, and others may have been missed.

## First study: Galar 11–20

The [pre-specified study](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) used **163,161 source-verified images in ten examinations**. Six had blood-positive annotation runs (1,742 positive images in 154 runs); four had none, so their run recall is undefined. The original compact blood CNN and four policies were fixed before outcomes were opened ([lock](../research/docs/GALAR_UNSEEN_11_20_EVALUATION_LOCK.json)).

| Comparison | Result |
| --- | --- |
| **10% primary:** `score_bin` vs `uniform` | Mean run recall **49.35%** vs **50.62%**; paired difference **−1.2668765 percentage points** (95% t interval −11.5 to +9.0; better in 2, worse in 2, tied in 2; sign test p = 1.0) |
| 25% secondary | **+9.5106442 percentage points**, varying widely by examination |
| 10% highest score vs uniform | **305** positive images in **28/154** runs vs **170** in **63/154** runs |

**The model-guided policy did not improve the primary endpoint.** Six examinations cannot tell the two policies apart; either could be better by about 10 points. The 25% result is secondary and not evidence of benefit. The highest-score contrast shows the mechanism: high scores cluster in a few long runs. Interval and sign test: [`paired_uncertainty_galar_11_20.py`](../scripts/paired_uncertainty_galar_11_20.py); public numbers: [`aggregate.json`](../research/experiments/galar-unseen-11-20-20261104/aggregate.json).

## Later development

These used examinations that had already been inspected, so they are diagnostics, not new tests.

| Analysis | Result | Limit |
| --- | --- | --- |
| [Matched training diversity](../research/docs/MATCHED_DIVERSITY_ABLATION_RESULTS_20261107.md) | No mean 10% run-recall gain across six paired models | Same inspected data |
| [Short-run support](../research/docs/SHORT_EVENT_FOUNDATION_RESULTS_20261109.md) | 69 positive–negative boundary pairs across four examinations, 21 single-image runs | Pair ordering, not run recall |
| [Compact CNN vs frozen MobileNet](../research/docs/FROZEN_REPRESENTATION_SHORT_EVENT_RESULTS_20261109.md) | Held-out pair ordering **72.29%** vs **49.08%** | Different preprocessing and capacity; not an isolated encoder effect |
| [Error persistence](../research/docs/REPRESENTATION_TRANSFER_ERROR_PERSISTENCE_20261109.md) | MobileNet heads ordered **100%** of training pairs but transferred near chance; 31/69 pairs missed by all three seeds | Small development population |

### A second detector on 11–20 (post hoc, development)

Added 15 December 2026. The 11–20 study did not report how well its detector ranks single images, so its flat result could come from the detector or from the selection rule. The original model's checkpoint and scores were not available for this check, so its own image-level quality is still unreported.

What could be checked is the same selection rule on the same examinations with a second detector (its image-level quality could not be compared with the original's): an ImageNet-pretrained ConvNeXt-Tiny fitted on Galar 1–10 and 21–40 ([script](../scripts/short_event_detector.py)). Runs reached are at the 10% budget.

| Exam | Positive images | AUROC | Average precision (prevalence) | Runs reached: `score_bin` / `uniform` / total |
| --- | ---: | ---: | ---: | ---: |
| 11 | 34 | 0.682 | 0.003 (0.001) | 4 / 4 / 9 |
| 12 | 30 | 0.592 | 0.003 (0.002) | 2 / 1 / 3 |
| 15 | 196 | 0.744 | 0.109 (0.017) | 6 / 3 / 7 |
| 17 | 150 | 0.927 | 0.074 (0.005) | 6 / 6 / 8 |
| 19 | 601 | 0.941 | 0.142 (0.020) | 8 / 8 / 11 |
| 20 | 731 | 0.816 | 0.328 (0.054) | 63 / 41 / 116 |
| Mean of exams | | 0.784 | 0.110 | 66.5% vs 50.6% recall |

Examinations 13, 14, 16 and 18 have no positive images, so these measures are undefined there. With this detector the rule reached 15.9 points more runs than uniform, against 1.3 points fewer with the original one. That suggests the detector was a limit in the first study. It is not a test: these examinations were already inspected, only six have positives, three of the six are tied, and the exact one-sided sign-flip p is 0.125. Ranking is close to chance in examination 12 and average precision is low throughout.

Adding examinations 41–60 to the fit, with every other setting unchanged, gave on the same 11–20:

| Exam | AUROC | Average precision | Runs reached: `score_bin` / `uniform` / total |
| --- | ---: | ---: | ---: |
| 11 | 0.787 | 0.013 | 5 / 4 / 9 |
| 12 | 0.703 | 0.003 | 2 / 1 / 3 |
| 15 | 0.701 | 0.140 | 6 / 3 / 7 |
| 17 | 0.939 | 0.155 | 6 / 6 / 8 |
| 19 | 0.932 | 0.128 | 8 / 8 / 11 |
| 20 | 0.853 | 0.438 | 62 / 41 / 116 |
| Mean of exams | 0.819 | 0.146 | 68.2% vs 50.6% recall |

The gain over uniform is 17.6 points (one-sided p 0.0625), from four better and two tied examinations. The change from the smaller fit is one run more in examination 11 and one fewer in examination 20, too small to call an improvement in runs reached.

The 11,147-image [16-examination source audit](../research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md) found positives concentrated in a few examinations. Another same-cohort sweep would add little. Most of the gap a better detector could close is in short runs: 108 of the 154 runs were 1–5 images long.

## What the software does

The local viewer imports image sequences, records notes, bookmarks, intervals and anatomical landmarks, imports model scores, builds the six queues, shows what each one omits, and exports verifiable evidence. Portable projects reopen in another workspace with identical images and records.

| Format | Archive limit | Measured capacity (generated 336×336 JPEGs) |
| --- | ---: | --- |
| Version 1 (default) | 512 MiB | about 2,980 images (stored as PNG, 6.7× the JPEG) |
| Version 2 (opt-in) | 768 MiB | about 4,470 images; 4,000 saved and reopened identically |
| Version 3 (opt-in) | 768 MiB | 8,000 images in 243 MiB; the 25,000-image maximum would fit at that size |

All formats allow 25,000 images, 2 GiB expanded and 32 MiB of metadata. Version 3 stores metadata-stripped source JPEGs and rebuilds each PNG on opening, rejecting the project if any hash differs. Galar examinations 11–20 have 4,056 to 29,384 images each, so most full examinations need version 3, and the largest is over the 25,000-image limit. Generated images are not a validated stand-in for capsule frames. Details: [project format 3](https://github.com/Kushrishi/capsule-review-public/pull/141), [capacity profile](https://github.com/Kushrishi/capsule-review-public/pull/140).

## What is still uncertain

- **Viewer use.** No new user has yet reviewed a full real examination with it.
- **Reference meaning.** Examination IDs are not authenticated patients. Blood, active bleeding and hematin labels differ; unknown labels stay unknown. The [source audit](../research/docs/GALAR_DEVELOPMENT_SOURCE_AUDIT_20261105.md) verifies selected image identities, not complete event references.
- **Fresh test data.** Examinations 11–20 are inspected. Examinations 61–80 were used once for the locked blood test, and once for the gut-position test, so no Galar examination is now untouched for either. A further test needs a new source.
- **Clinical evidence.** A [137-image blinded expert-review packet](../research/docs/BLINDED_SHORT_EVENT_CLINICAL_REVIEW_PILOT_20261110.md) is prepared but not distributed or reviewed. There is no reader study, lesion-level sensitivity or measured reading time. No model from this work is recommended for clinical use.

## Next

1. **A first outside user.** Have someone new install, import, review, save, move and reopen an examination, and fix what they trip on before adding features.
2. **Expert label review.** Distribute the blinded packet only with appropriate permissions and qualified reviewers.

Earlier plans and status notes are in this repository's Git history.
