# Models and scores

The viewer shows model scores in three ways: a local anatomy baseline you train yourself, a JSON import for any external model, and a private bridge for the historical Galar blood-CNN scores. No weights trained on real endoscopy images are distributed. None of these models detects disease.

## Local anatomy baseline

A compact anatomical-region classifier. The archived real-data baseline used 4,095 training and 1,024 development frames from verified Galar images; its failures and limits are in [REAL_DATA.md](../research/docs/REAL_DATA.md).

```bash
python -m pip install -e ".[ml,dev]"
```

CPU is the default; CUDA or Apple MPS is used only when requested. The viewer runs without the ML extra.

### Prepare development data

Get the corrected Galar annotations and a manageable set of development examinations ([DATA.md](../research/docs/DATA.md)). Keep images and annotations outside the repository:

```text
data/images/001/frame_000000.PNG ...
data/labels/1.csv ...
```

Choose validation examinations before training. The IDs below are an example, not an evaluated split:

```bash
capsule-review baseline prepare --images data/images --annotations data/labels \
  --validation-exams 3 --output development.json --max-frames-per-exam 512
```

- Default classes are mouth, esophagus, stomach, small intestine and colon; `--classes` narrows the task. Every class must occur in training.
- The manifest records every image with file and decoded-pixel hashes, annotation-file hashes, examination roles, sampling and exclusions. It is never silently overwritten. Unknown or all-zero rows are not turned into negatives.
- Examinations 61–80, reserved by the authors, are not opened. Grouping is by examination unless `--patient-groups` supplies a de-identified map, which is not verified; without it, do not claim patient independence.
- Exact decoded-image overlap between training and validation is rejected. Near-duplicates and shared patients are not detected.

### Train

```bash
capsule-review baseline train --manifest development.json --images data/images \
  --output runs/anatomy-01 --epochs 10 --batch-size 32
```

Three convolution blocks with group normalisation; images padded to 96×96 and scaled to [0, 1]; no pretrained downloads. Loss weights come from training-class counts and the checkpoint is chosen by validation loss, so its metrics are development results, not a test. Outputs: `weights.pt`, `model.json`, `status.json`, `dataset.json`, `history.json` and `metrics.json` (confusion matrix, per-class support, per-examination accuracy, majority baseline). An absent validation class gets null recall, not a fabricated score. Scores are uncalibrated forced choices.

### Run in the viewer

```bash
capsule-review baseline install runs/anatomy-01
capsule-review serve
```

Import a permitted examination not used for fitting, reload, choose the model under **Model suggestions** and click **Run local model**. Or from the CLI:

```bash
capsule-review baseline predict runs/anatomy-01 --study ACTUAL_STUDY_ID
```

The predictor checks image and model hashes and rejects training-image overlap unless `--allow-training-overlap` labels an in-sample demonstration. Loading is tensor-only with architecture, shape and finiteness checks. Generated-fixture models need an explicit test flag and cannot run on examinations marked real.

## Importing external predictions

Read `/api/studies/STUDY_ID/manifest` from the running app for the study ID, zero-based positions and `source_sha256` values, then import JSON through **Model suggestions → Import**:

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

The placeholders are deliberately invalid. Scores must be finite and in [0, 1], which does not make them calibrated; `weights_sha256` is optional. A run ID imports once per examination, and duplicate frame and label pairs are rejected. Suggestions stay separate from dataset annotations and saved findings; **Use as reviewer label** only copies text into the editable field. The API checks position and hash consistency, not whether the model or its metadata is truthful.

## Private historical Galar blood-CNN scores

`scripts/import_private_galar_original_scores.py` attaches already verified, uncalibrated blood-CNN scores to a local study of the same 512 original reference images, so the [review queue](RESEARCH_REVIEW_QUEUE.md) can use them. It does not run the CNN, bundle checkpoints or publish images, and every examination involved was already inspected.

| Source | Examinations | Score stream | Column |
| --- | --- | --- | --- |
| frozen-transfer | 21, 23, 30 | `private/source-scores.csv` (`reference_uniform=1` rows only) | `cnn_score` |
| appearance-audit | 25, 27, 29 | `PRIVATE/private-per-image-features.csv` (512 chronological images per exam) | `original_checkpoint` |

The whole archive and the named CSV must match pinned SHA-256s; only that member's CRC is checked. Only exam, source frame ID, image SHA-256, reference role and score are read; annotation columns are never used. It refuses examinations 11–20 and 61–80.

```bash
python scripts/import_private_galar_original_scores.py \
  --data-dir /private/capsule-review-workspace --study-id YOUR_LOCAL_STUDY_ID \
  --source frozen-transfer --examination 23 \
  --private-archive /private/capsule-galar-frozen-transfer-private-repro.zip \
  --receipt /private/new-galar-score-import-receipt.json
```

It rejects mismatched image IDs or hashes, modified display PNGs, synthetic studies, incomplete CSVs and repeat imports, and never changes notes, bookmarks, intervals or reference labels. The optional receipt holds aggregate facts only and is never overwritten.

On 3 November a private replay re-hashed all 512 original Galar 23 reference PNGs and matched them to the frozen CNN score CSV and the saved importer manifest; the zero positive hits at K = 51 reproduced. That confirmed image-to-score linkage but was not a run of this command on the real workspace. Public CI exercises the command on generated images. Results and negative findings: [GALAR_PRIORITY_SCORE_REPLAY.md](../research/docs/GALAR_PRIORITY_SCORE_REPLAY.md).

## Verification without clinical data

```bash
python -m pytest -q
python -m tests.browser.browser_smoke --with-test-model
```

The model tests optimise real network weights on geometric fixtures and exercise prediction storage. They do not measure endoscopy accuracy.
