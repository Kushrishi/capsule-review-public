# Methods

How CapsuleCompass chooses images for review, how model scores get into it, and how a study is locked before its outcomes are seen. Results are in [RESULTS.md](RESULTS.md); using the viewer is in [USER_GUIDE.md](USER_GUIDE.md).

## Question and endpoint

A capsule examination produces tens of thousands of images. A queue that takes the highest model scores can spend its whole budget on one long, obvious bleed and miss several short ones. It then finds many positive *images* but few distinct positive *episodes*.

The question: **with the same number of images reviewed in each examination, does a model-guided selection reach more distinct blood-positive annotation runs than evenly spaced images?**

- **Annotation run:** a stretch of consecutive `blood=1` dataset labels at Galar's native +5 source-frame stride. It is not a confirmed lesion or a separate patient event.
- **Run recall:** the share of an examination's runs that at least one selected image lands in. It is undefined for examinations with no positive runs.
- **Budget:** a fixed share of each examination's annotated images (10% primary, 25% secondary), rounded half up to an exact count K.
- **Primary comparison:** mean paired difference between `score_bin` and `uniform` across examinations with positive runs, each examination weighted equally.

Frame selection and event-focused capsule review are established problems. [FIAS3](https://doi.org/10.1109/ACCESS.2023.3240999) combines frame importance with sparse selection, [SUM UP](https://doi.org/10.1016/j.clinre.2024.102509) picks representative vascular-lesion images, [CE Reporter](https://doi.org/10.1038/s41746-026-03079-2) generates reports with keyframe evidence and [DiCE](https://arxiv.org/abs/2604.21814) builds diagnosis-driven summaries. Their populations and endpoints differ, so their numbers are not comparable to run recall. The contribution here is a pre-specified fixed-budget comparison with explicit analysis of missed runs, not a new summarization model.

## Gut position and its warning

`scripts/gut_position.py` finds where the capsule leaves the stomach and where it enters the colon.

- **Scores.** An image model (ConvNeXt-Tiny, trained on Galar examinations 1–60) scores each image as upper tract, small intestine or colon.
- **Order.** A capsule passes these in order, so the two crossings are the pair that makes the whole sequence most probable. Either end may be missing from a recording.
- **Warning.** For each crossing, find the best alternative more than 5% of the recording away. If it costs less than 2.2 in log-probability per image of one 5% window, warn. Both numbers were fixed before the [test](../research/docs/GUT_POSITION_WARNING_2_RESULTS.md), and apply only to the [published weights](https://huggingface.co/Kushrishi/capsule-gut-position). For any other model the viewer gives no warning.

No warning does not mean a suggestion is right: 8 of 35 large errors in that test had none.

**Checking a suggestion.** **Check it** in the viewer shows one image at a time and asks which part of the gut it is. It starts with the images either side of the suggestion. If they do not agree with it, each answer cuts what is left roughly in half, guided by the model. "Can't tell" moves to an image further away. Only the reader's answers decide the place, and nothing is saved until the reader marks it. On 98 development examinations it took 7.8 looks on average to bring both crossings to within about 20 images, against 15.1 without the model ([count](../research/docs/STOPPED_RECORDING_DEV_PLAN_20261231.md)). That assumes a reader who is never wrong. It counts looks and does not show better accuracy or faster reading.

## Review queues

A queue ranks imported images by one score label and selects exactly K unique positions. It is a navigation aid, not a disease detector.

| Policy | Rule |
| --- | --- |
| `score` | Highest scores, ties by position. Selections can cluster in one run. |
| `score_diverse` | Greedy by score, suppressing positions within floor(N/(2K)); backfill by score. |
| `score_bin` (default) | Split the N positions into K consecutive bins; take each bin's top score. |
| `uniform` | Midpoints of K chronological bins. Label-blind reference. |
| `score_guarded` (experimental) | Start at uniform midpoints and move each anchor within its cell to a higher score only if no omitted span grows past uniform's longest. |
| `score_guarded_optimal` (experimental) | Dynamic programming over the same cells and gap bound, maximising the score sum. |

The first four are the locked Galar study policies (`unseen_evaluation.LOCKED_METHODS`). The guarded policies have not been evaluated on study outcomes. Their guarantees cover imported positions and score sums only; tests keep counterexamples where they miss events that uniform reaches.

Rules the queue enforces:

- A label can be queued only when every imported image has a score for it. Missing scores are never treated as negative.
- The queue reads only `(position, score)` rows for the chosen label: no reference labels, notes or other runs.
- Opening a queued image never bookmarks, labels or hides anything.
- Uniform and per-bin selections are recomputed at each K, so results at different K are not cumulative curves.

`/api/studies/{id}/priority-comparison` runs all six policies at the same K and reports, for each, the largest and 95th-percentile distance to the nearest selected image, the score sum and the largest skipped span, which the viewer can open. Distances count imported positions, not capture time.

![Six-image queues from generated scores, showing which frames each selection rule picks](images/synthetic-policy-comparison.png)

`capsule_review.candidate_consolidation` is a separate prototype, not in the viewer. It groups candidate positions into spans before admitting at most K span representatives and records every dropped span. It would join the viewer only if it adds behaviour beyond `score_diverse`.

## Model scores

This repository holds no model weights. Those of the gut position model are on [Hugging Face](https://huggingface.co/Kushrishi/capsule-gut-position). None of these models detects disease.

**External predictions.** Read study ID, positions and `source_sha256` values from `/api/studies/STUDY_ID/manifest`, then import through **Model suggestions → Import**:

```json
{
  "schema_version": 1,
  "study_id": "COPY_THE_ACTUAL_STUDY_ID",
  "model": {"name": "Model actually run", "version": "version-or-commit",
            "run_id": "unique-run-identifier", "description": "Split and preprocessing used"},
  "predictions": [
    {"position": 0, "image_sha256": "COPY_THE_64_CHARACTER_SOURCE_HASH",
     "label": "model output label", "score": 0.72}
  ]
}
```

Scores must be finite and in [0, 1]; that does not make them calibrated. A run ID imports once per examination. Suggestions stay separate from human review entries. The API checks positions and hashes, not whether the model metadata is truthful.

**Local anatomy baseline.** A three-block CNN that classifies region (mouth, oesophagus, stomach, small intestine, colon), trained on your own permitted Galar examinations:

```bash
python -m pip install -e ".[ml,dev]"
capsule-review baseline prepare --images data/images --annotations data/labels \
  --validation-exams 3 --output development.json --max-frames-per-exam 512
capsule-review baseline train --manifest development.json --images data/images --output runs/anatomy-01
capsule-review baseline install runs/anatomy-01
```

The manifest hashes every image and annotation file, never turns unknown rows into negatives, never opens examinations 61–80 and rejects exact image overlap between training and validation. Grouping is by examination, which is not verified patient independence. Validation metrics choose the checkpoint, so they are development results. The archived real-data baseline and its failures are in [REAL_DATA.md](../research/docs/REAL_DATA.md); data setup is in [DATA.md](../research/docs/DATA.md).

**Historical Galar blood-CNN scores.** `scripts/import_private_galar_original_scores.py` attaches already verified scores from private archives (examinations 21, 23, 25, 27, 29, 30) to a local study of the same 512 reference images. Archives must match pinned SHA-256s, annotation columns are never read, and examinations 11–20 and 61–80 are refused. [Replay record](../research/docs/GALAR_PRIORITY_SCORE_REPLAY.md).

## Locking a study

Each study follows the same order, and the dated records in [`research/`](../research/README.md) keep every step:

1. **Lock** the question, data, policies, budgets, endpoint and analysis in a dated protocol before any outcome is opened. Changes after that are numbered amendments with a stated reason.
2. **Seal** scores before outcomes. `scripts/run_frozen_sequence.py run` scores a complete, hash-listed sequence with a reviewed adapter and writes a bundle whose `seal.json` commits the source manifest, method manifest, scores, selections and receipt. Missing, reordered or changed frames stop the run, and a failure leaves no seal.
3. **Verify** independently. `run_frozen_sequence.py verify --seal-sha256 ...` re-hashes every artifact and recomputes the selections from the sealed scores. The seal hash should be timestamped outside the repository before outcomes are opened; a hash inside the bundle is not a timestamp.
4. **Report** every pre-specified endpoint, including negative ones, and keep exploratory results labelled as such.

The sealed runner accepts only `roster_status: "provisional"`; an approved external study would need a reviewed schema change that binds the study contract. Tests: `python -m pytest -q tests/research/test_sequence_pipeline.py`.

## Data and limits

- [Galar](https://doi.org/10.1038/s41597-025-05112-7) (CC BY 4.0, [data](https://doi.org/10.25452/figshare.plus.25304616.v2)): 80 examinations. [VCEBench](https://arxiv.org/abs/2612.21658) (Luo et al., AAAI-27) benchmarks 18 visual models on Galar for anomaly recognition and anatomical section classification under its own split, so its numbers are not comparable to those here. Examinations 11–20 are now inspected. Examinations 61–80 were used once, for a [pre-specified](../research/docs/GALAR_61_80_SHORT_EVENT_LOCK_20261215.md) blood test ([result](../research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md)). An earlier file-integrity check had decompressed their label bytes ([disclosure](../research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed)).
- Examination IDs are not authenticated unique patients. A `blood=1` label is not a diagnosis, and unknown labels stay unknown.
- Images, labels, scores and weights stay outside public Git and CI ([public release safety](PUBLIC_RELEASE_SAFETY.md)).

## Checks

```bash
python -m pytest -q tests/product/test_priority.py tests/product/test_priority_comparison.py \
  tests/product/test_gap_guarded.py tests/product/test_optimal_gap_guarded.py \
  tests/product/test_candidate_consolidation.py tests/research/test_unseen_galar_synthetic_end_to_end.py
```

All use generated data. They test software behaviour, not medical performance.
