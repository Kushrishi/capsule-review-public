# Can extra training make the position model hold up when images change? Development plan

**1 January 2027. Written and pushed before any training or scoring below.** Development evidence only. The paper, its
model and its numbers do not change, whatever happens here.

## Why

On normal images the published model is level with the best published results, so a higher average is not the aim. It is
fragile when the images change. On simulated soft images it badly misplaced a crossing in 51 of 100 development
examinations, against 10 on the originals ([27 December](ADAPTIVE_CUTOFF_DEV_PLAN_20261227.md)), and it invented a colon
in 28 of 98 recordings cut at a random point, against 1 ([31 December](STOPPED_RECORDING_DEV_PLAN_20261231.md)).

Its training used crops, flips, quarter turns and brightness within 10%. It never saw blur, or a change of colour,
contrast or saturation, and no earlier experiment here tried them for this model.

## What changes

Code: [`sturdier_position_dev.py`](../../scripts/sturdier_position_dev.py). Every run starts from the published model
(SHA-256 814a30e8...b3) and trains 3,000 more steps of 66 images on the same German examinations, Galar 1 to 60, at a
peak learning rate of 3e-5. Everything else is as in the [first training](GUT_POSITION_LOCK_20261215.md).

| Run | Seeds | Training images |
| --- | --- | --- |
| **Sturdy** | 17 decides; 18 and 19 repeat it | As before, and three quarters also get a random mix of Gaussian blur, channel gain, gamma, contrast and saturation |
| **Control** | 17 | As before, with nothing added |

The control shows what more training does by itself. There is one recipe, with no search and no second version after
seeing results. Galar 61 to 80 is not used.

The copies of the German images on this machine are 224 pixels wide, not the 256 used in December. They are enlarged to
256 first, so they are slightly softer, and any that were not square were squeezed. The control shares this.

The computer is shared. A `PAUSE` file stops a job without saving, and the same command then starts that training run again
from its first step with the same seed. Scoring picks up at the next unscored examination. Neither shows a result.

## Judged on

The 100 Rhode Island **development** examinations, every 20th image: other hospitals, never used to train any version.
Their labels have been used for several decisions here, including the 2.2 warning cut-off, so this is development
evidence. **The other 321 examinations are not opened.**

| Images | Role |
| --- | --- |
| Original | Nothing may be lost here |
| Soft; other colour (exactly as on 27 December) | Related to the training changes, though not the same operations |
| **Sensor noise, heavy JPEG compression, uneven light, cloudy specks** | **Never used in training. These decide whether sturdiness carries over** |

The strength of each unseen change is set before the Rhode Island images are scored, with the published model only, on
Galar 1 to 60: the weakest of five listed levels at which mean agreement falls by at least 5 points, or the strongest level
if none does.

All changes are simulations. They are not other capsules, other hospitals or real debris.

## Pass marks, fixed now

A large error is a crossing more than 5% of the recording from its label. Intervals are 95%, resampling examinations.

* **A. Soft images:** at most half the published model's large errors, and at most half its invented colons at the
  random stops of 31 December.
* **B. Unseen changes:** over the four together, at least a quarter fewer large errors than the published model, with the
  interval of the change below zero, and no single change worse by more than 3 examinations. At least two of the four must
  hurt the published model (8 or more extra large errors). If not, B cannot be shown and counts as not passed.
* **C. Normal images:** the interval of the change in mean agreement stays above **minus 1 point**; at most 2 more large
  errors than the published model; at most 3 invented colons in 98.
* **D. The warning still works on normal images at 2.2:** at most one third of the other examinations flagged, and at least
  two thirds of large errors caught if there are 8 or more.
* **E. Not just more training:** fewer large errors than the control on soft images, and on the unseen changes together
  with the interval below zero.

**Pass:** seed 17 meets all five, and so does at least one of seeds 18 and 19. Anything else is a fail: it is recorded and
stops here, with no second recipe judged on these examinations.

Reported, deciding nothing: agreement, large errors, warnings and invented colons for every run and condition, other
colour included.

## Order

1. Rehearse the code for a few steps and throw the result away.
2. Set the levels, train the four runs, and push the levels and the checkpoints' SHA-256 before scoring.
3. Score once, all models on the same pictures. Before judging, the published model must match the recorded checks: 10
   large errors with 8 caught and 20 of 90 others flagged (within 1, 1 and 2), and 51 large errors on soft images (within
   3). If it does not, stop.
4. Judge once. Aggregates go in Git whichever way it goes; images, labels, per-examination scores and weights do not.

## If it passes

A new version and model card are prepared, labelled development evidence, with the old version kept. It does not replace
the public default without a separate decision.

## Considered and left out: training on the American examinations

Adding these 100 examinations to training might help on that collection. It would also use up the only development
examinations from other hospitals, and any gain could only be checked on more examinations from the same two hospitals
with the same capsule. That is a different question from sturdiness, so it is not mixed in here and is not recommended now.

## Result (1 January 2027)

**Fail. The sturdier training fixed most errors on soft images, but the gain did not carry over to changes it had never
seen.** It stops here, with no second recipe. The published model stays as it is, and no new version is released.

Trained, scored and judged once at commit b2277ae. The levels and checkpoint hashes were pushed before scoring. The
published model matched every recorded check exactly (10, 8, 20 and 51). Numbers:
[`result.json`](../experiments/sturdier-training-dev/result.json).

| Mark | Seed 17 (decides) | Seed 18 | Seed 19 |
| --- | --- | --- | --- |
| A. Soft images | Pass | Pass | Pass |
| **B. Unseen changes** | **Fail:** 145 large errors became 149 (interval of the change -11 to +19) | **Fail:** 154 (-6 to +24) | **Fail:** 144 (-15 to +14) |
| C. Normal images | Pass | Pass | Pass |
| D. Warning on normal images | Pass: 8 of 10 caught, 18 of 90 others flagged | Pass: 8 and 17 | Pass: 8 and 18 |
| **E. Not just more training** | **Fail** | **Fail** | **Fail** |

Large errors in 100 examinations, with invented colons in 98 cut recordings in brackets:

| Images | Published | Control | Sturdy 17 | Sturdy 18 | Sturdy 19 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 10 (1) | 9 (2) | 10 (1) | 10 (1) | 10 (2) |
| Soft | 51 (28) | 48 (28) | 15 (2) | 14 (3) | 14 (4) |
| Other colour | 9 (2) | 9 (2) | 9 (1) | 9 (1) | 9 (1) |
| Noise, unseen | 35 (2) | 32 (1) | 37 (9) | 45 (16) | 28 (8) |
| JPEG, unseen | 81 (5) | 82 (4) | 79 (4) | 78 (6) | 81 (4) |
| Uneven light, unseen | 13 (1) | 12 (1) | 11 (1) | 10 (1) | 12 (1) |
| Cloudy specks, unseen | 16 (0) | 26 (0) | 22 (0) | 21 (0) | 23 (0) |

* The soft-image gain is large and was the same in all three runs. Soft images are related to the blur used in training, so
  this shows the model can learn a fault it is shown. It does not show that it would cope with another real capsule.
* Some things got worse. Under noise, invented colons rose from 2 to between 8 and 16. Specks caused 5 to 7 more large
  errors, over the limit of 3, but the control was also worse there (26), so blur and colour changes are not clearly the
  cause.
* E failed on the unseen changes only. Every sturdy run beat the control on soft images.
* The unseen changes were unequal. JPEG was set to an extreme level that broke about 80 examinations for every model, and
  uneven light hardly mattered even at its strongest. The levels were fixed beforehand and were not adjusted. Leaving JPEG
  out afterwards would not change the verdict: 64 large errors became 70, 76 and 63.

These are simulated changes on examinations that had been used before. This is development evidence, not a test of other
capsules or hospitals. The 321 test examinations were not opened.
