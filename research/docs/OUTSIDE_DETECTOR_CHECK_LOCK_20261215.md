# Outside check of the frozen blood detector: plan fixed before opening data

**15 December 2026. Committed before any SEE-AI or Kvasir-Capsule image is
downloaded for this check or scored by this model.**

## Question

Does the detector frozen for the [Galar 61–80 test](GALAR_61_80_SHORT_EVENT_LOCK_STAGE_2.json)
(checkpoint SHA-256 `fd0afec6c6be72b292f28449ae89e80914210fcd59508b7f71e1a043ea9f317c`,
fitted on Galar 1–60) still rank images with blood above other images when the
images come from other hospitals, with other annotators?

This measures the detector alone. Both sources are selected labelled images,
not complete examinations, so neither can test a review queue, run recall or
the sampling rule. The outcome of the Galar 61–80 test does not change this plan.

## Model and scoring

No fitting, calibration, threshold choice or preprocessing change on either
source. Images get the resize of `scripts/shrink_galar_frames.py` (RGB, shorter
side 256 px, bilinear, JPEG quality 95) and then the scoring path of
`scripts/short_event_detector.py`, as for Galar. The score is the mean
sigmoid output on the image and its horizontal flip. If an image cannot be
decoded it is listed and left out. Nothing else is left out except exact
duplicates (rule below).

## Primary: SEE-AI

- Source: Yokote et al., [doi:10.1002/deo2.258](https://doi.org/10.1002/deo2.258);
  Kaggle `capsuleyolo/kyucapsule`, version 8, CC BY 4.0. 18,481 selected small
  bowel images from 523 procedures, Kyushu University, Japan, PillCam SB 3.
- **Positive:** at least one published box of the class `bleeding`.
  **Negative:** every other image, including normal mucosa and all other findings.
  The class index is read from the publisher's class list, not inferred from scores.
- **Primary endpoint:** AUROC (ties count half). Average precision is reported
  beside it with the share of positive images.
- **Interval:** 95% percentile bootstrap, 10,000 resamples, seed 17. If the
  publisher's files identify the procedure of each image, whole procedures are
  resampled. If not, images are resampled within each class, and the result
  states that the interval is too narrow because images from one procedure are
  not independent.
- **Wording, fixed now, by the AUROC point estimate:** 0.80 or more, "ranking
  carried over"; 0.65 to below 0.80, "ranking carried over in part"; below 0.65,
  "ranking did not carry over". If the interval includes 0.5, the result is
  "not distinguishable from chance" whatever the point estimate.

Secondary, descriptive: AUROC of `bleeding` against normal images only, and
against images with another finding only; AUROC against each other class with
at least 50 images; sensitivity, specificity and precision at score 0.5.

## Secondary: Kvasir-Capsule, descriptive only

- Source: Smedsrud et al., [doi:10.1038/s41597-021-00920-z](https://doi.org/10.1038/s41597-021-00920-z),
  [doi:10.17605/OSF.IO/DV2AG](https://doi.org/10.17605/OSF.IO/DV2AG). OSF lists
  CC BY 4.0; the [publisher page](https://datasets.simula.no/kvasir-capsule/) asks
  for permission for competition or commercial use. Labelled images only.
- **Known limit:** our [catalogue audit](KVASIR_OFFICIAL_SPLIT_AUDIT_20261105.md)
  found that the 446 fresh-blood rows come from two videos, with 22 and 424.
  No interval, test or general claim can rest on two videos.
- **Positive:** the fresh-blood class. **Left out of negatives:** the hematin
  class, reported by itself. **Negative:** all other labelled images. An image
  with both a positive and another label is positive.
- **Reported:** AUROC and average precision for each of the two videos
  separately against all negatives, and the pooled value labelled as dominated
  by one video. Where a positive video also has negatives, the AUROC inside
  that video is given.

## Rules

1. Exact duplicates (same decoded RGB hash) are counted once within a source.
   If copies carry conflicting labels, all copies are removed and counted.
   Overlap with Galar is not checked by hash, because the file formats differ.
   The three sources come from hospitals in different countries.
2. Scores are written and their SHA-256 is recorded before labels are joined.
3. One scoring run per source. A technical failure may be repeated with the
   same inputs before labels are joined. Nothing is rescored after that.
4. Aggregate results only are published, whichever way they go. No images,
   file names, individual scores or weights.

## What was already known

The SEE-AI authors' own detectors and class names were used in earlier
[software work](MULTI_ABNORMALITY_FOUNDATION.md). A published challenge that
reused part of SEE-AI reports 742 bleeding images. Kvasir class and video counts
were audited earlier, and some Kvasir angiectasia, erosion and normal images were
used to fit unrelated models. This detector has not seen either source.

Selected still images are usually easier than consecutive video. A good result
here is not evidence of clinical performance. SEE-AI and Galar both include
PillCam images, so this is a change of hospital and annotators more than of device.
