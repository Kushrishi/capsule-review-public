# Outside check of the blood detector: result

**15 December 2026. One scoring run per source, under the [plan fixed beforehand](OUTSIDE_DETECTOR_CHECK_LOCK_20261215.md).**

The detector frozen for the [Galar 61–80 test](GALAR_61_80_SHORT_EVENT_RESULTS.md)
was fitted only on German examinations. It was scored unchanged on labelled
images from a Japanese hospital and a Norwegian one.

## Primary: SEE-AI (Kyushu University, Japan)

**Ranking carried over.** AUROC **0.968** for bleeding against all other images
(95% interval 0.962 to 0.973). Average precision is **0.698**, where 4.3% of
images are positive (interval 0.666 to 0.730).

- 18,357 images, of which 788 show bleeding. 118 exact copies were counted once,
  and 6 copies with conflicting labels were removed. Every image decoded.
- **The intervals are too narrow.** The files do not say which images come from
  the same procedure, so images were resampled as if independent.

| Bleeding against | Images | AUROC |
| --- | ---: | ---: |
| Normal mucosa (no annotation) | 6,151 | 0.983 |
| Any other finding | 11,418 | 0.960 |
| Angiodysplasia | 815 | 0.912 |
| Redness | 892 | 0.922 |
| Venous | 723 | 0.928 |

These are the three hardest classes. The other seven with at least 50 images are
between 0.956 and 0.982. An image can carry more than one finding.

At a score of 0.5, the detector marks 76.4% of bleeding images and 2.6% of the
others, and 56.8% of marked images show bleeding. No threshold was tuned.

## Secondary: Kvasir-Capsule (Bærum Hospital, Norway), descriptive only

All fresh-blood images come from **two videos**, so there is no interval and no
general claim. 47,229 images from 43 videos were scored.

| Fresh-blood video | Positive images | AUROC against all negatives | AUROC inside that video | Average precision against all negatives |
| --- | ---: | ---: | ---: | ---: |
| First | 424 | 0.998 | 0.997 | 0.927 |
| Second | 22 | 0.997 | 0.942 | 0.156 |

**This is not a fresh source for the project.** Some of its angiectasia, erosion
and normal images were used in [CR-MA-01](CR_MA_01_RESULTS.md) to fit unrelated
models, as the plan stated. This detector was not fitted on any of them, and no
fresh-blood image was used there. The headline result is SEE-AI only.

At a score of 0.5, 5.7% of the 46,771 negatives are marked, about twice the
SEE-AI rate. The 12 hematin images, left out above, score AUROC 0.997.

## What this does and does not show

- It shows that the detector's ranking of single images is not specific to Galar.
- It does **not** show that model-guided review beats even spacing. Both sources
  are selected still images, not complete examinations. The test that asked that
  question ended as [not shown](GALAR_61_80_SHORT_EVENT_RESULTS.md).
- Selected stills are usually easier than consecutive video. On complete Galar
  examinations the same detector averaged AUROC 0.864.
- This is not clinical validation. Labels are the publishers' annotations, and
  images are not linked to patients.

## Record

- Score hashes were [pushed](../experiments/outside-detector-check/score_hashes.json) before any label was joined. The bleeding class index comes from the publisher's class list.
- Separate code reproduced the main values with all copies left in: AUROC 0.968 and average precision 0.696 for SEE-AI, 0.998 and 0.997 for the two Kvasir videos.
- Public numbers: [`see_ai.json`](../experiments/outside-detector-check/see_ai.json), [`kvasir_capsule.json`](../experiments/outside-detector-check/kvasir_capsule.json). Code: [`outside_detector_check.py`](../../scripts/outside_detector_check.py).

## Sources

- Yokote et al., The SEE-AI project, [doi:10.1002/deo2.258](https://doi.org/10.1002/deo2.258), Kaggle `capsuleyolo/kyucapsule` version 8, CC BY 4.0.
- Smedsrud et al., Kvasir-Capsule, [doi:10.1038/s41597-021-00920-z](https://doi.org/10.1038/s41597-021-00920-z), [OSF](https://doi.org/10.17605/OSF.IO/DV2AG), CC BY 4.0. The [publisher page](https://datasets.simula.no/kvasir-capsule/) asks for permission for competition or commercial use.
