# Galar 61–80 short-event detector: pre-registered locked test

**15 December 2026. Stage 1 of 2, committed before any Galar 61–80 image or
label is opened and before the new detector is trained.** Machine-readable
copy: [GALAR_61_80_SHORT_EVENT_LOCK_20261215.json](GALAR_61_80_SHORT_EVENT_LOCK_20261215.json).
Nothing in this stage may change after commit. Stage 2 adds only the frozen
model identity (see below) and must not alter any field here.

## Question

Does a new short-event blood detector, developed only on Galar examinations
1–60, keep more distinct blood annotation runs than uniform sampling at an
equal 10% review workload, on the authors' reserved examinations 61–80?

The locked 11–20 study answered this for the original CNN: no (−1.27 pp).
Most of the gap a detector can close is in short runs: 108 of 154 runs in
11–20 were 1–5 images long. The new detector is built for those runs.

## Data and roles

- Source: Le Floch et al., Galar v2, [doi:10.25452/figshare.plus.25304616.v2](https://doi.org/10.25452/figshare.plus.25304616.v2), CC BY 4.0. Corrected labels: `20251215_Labels_Updated.zip`, file 60383963, SHA-256 `2f5ba84c47d343d51952e78bf22183b9d04ba8c105f625af3cf9ffb20412e52f`.
- **Development: examinations 1–60 only.** Any training, validation, tuning,
  architecture choice, threshold or checkpoint selection uses these alone, with
  examination-grouped splits. The exact examinations used are recorded in stage 2.
  Examinations 11–20 may be used for training; they are no longer an untouched test.
- **Test: examinations 61–80** (frame archives 44724651 and 45257488). No image,
  label or derived statistic from 61–80 is used before stage 2 is committed.
  Their earlier CRC-only technical access is disclosed in
  [GALAR_RUN_COVERAGE_RESULTS.md](GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed).
- Unit of analysis: examination. Examination-disjoint is not verified
  patient-disjoint.
- Label: corrected publisher `blood` column. A run is a maximal stretch of
  `blood=1` at the published +5 index stride (`segment_positive_runs`), not a
  confirmed lesion. Run-length strata 1–5, 6–25, 26+.

## Test procedure (run exactly once)

1. Commit stage 2 (model checkpoint SHA-256, training-code commit, preprocessing,
   development examinations) to public Git. Model weights stay private.
2. Download 61–80 frame archives; verify publisher MD5 and each PNG decodes.
3. Eligibility: an image is eligible if its `blood` cell is `0` or `1`;
   blanks are unknown and excluded. Determined with the outcome-concealed
   procedure of [amendment A1](GALAR_ELIGIBILITY_AMENDMENT_20261104.md)
   (availability only, positives and negatives mapped identically).
4. Score every eligible image with the frozen model. Freeze queues with
   `capsule_review.unseen_evaluation.freeze_queues` (unchanged four policies,
   workloads 5/10/25/50/100%, exact-K half-up). Commit the master SHA-256 of
   all sealed score streams publicly **before** reading any 61–80 outcome.
5. Evaluate with `evaluate_frozen_queues`. Publish aggregate results only.

A run that fails a technical gate (corrupt archive, crash) may be repeated with
identical inputs and model, before any outcome is read. After outcomes are read,
nothing is rerun, retrained or rescored on 61–80.

## Primary endpoint and decision rule

- **Primary:** mean over examinations with at least one positive run of
  (score-per-bin run recall − uniform run recall) at 10% workload.
- **Test:** exact one-sided paired sign-flip permutation test on the
  per-examination differences (all 2^m sign assignments), α = 0.05.
- **Decision:** the detector is called better than uniform only if the mean
  difference is above zero **and** p < 0.05. Otherwise the result is reported
  as not shown, including a negative mean. Zero-positive examinations are
  reported as undefined and do not enter the mean.
- If fewer than 5 examinations have a positive run, the primary result is
  reported as underpowered and descriptive only.

## Secondary (descriptive, no claims of superiority)

1. Same difference in the 1–5 image run stratum (pooled hits / pooled runs, and per examination).
2. 5%, 25% and 50% workloads; the other three locked policies.
3. Image-level AUROC and average precision for `blood` on eligible images.
4. Leave-one-examination-out range of the primary mean.

## Limits stated in advance

Not clinical validation, not a reader study and not measured reading time.
Annotation runs are not lesions. Examinations may share patients. A positive
result applies to this dataset's 61–80 examinations, one site and one
capsule system. The ICPR 2026 RARE-VISION results use event-level temporal
mAP on different data and are not comparable.
