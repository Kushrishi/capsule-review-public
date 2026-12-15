# Automatic gut position: result

**15 December 2026. One scoring run on Galar examinations 61–80, under the
[plan fixed beforehand](GUT_POSITION_LOCK_20261215.md).**

## Result: shown, with three large misses

From the images alone, the model placed **92.9%** of images in the labelled part
of the gut (upper tract, small intestine or colon), averaged over twenty
examinations. A fixed guess placed 72.7%. The mean gain is **+20.2 percentage
points**, exact one-sided **p = 0.0002**, so by the rule fixed in advance it is
**shown**. It was better in 18 examinations and worse in 2.

Beating a fixed guess is a low bar. These figures matter more:

| Measure, 20 examinations | Model | Fixed guess |
| --- | ---: | ---: |
| Mean agreement | 92.9% (95% interval 85.0 to 99.1) | 72.7% |
| Leaves the stomach: median error, share of the recording | 0.16% | 3.02% |
| Leaves the stomach: within 1% / within 5% | 15 / 19 | 3 / 16 |
| Enters the colon: median error, share of the recording | 0.01% | 20.67% |
| Enters the colon: within 1% / within 5% | 17 / 18 | 0 / 2 |

Without the ordering step, agreement falls to 89.8%. The best any ordered answer
could reach is 99.98%, because the labels are almost always in order.

## Where it failed

The usual case is very good (median agreement 99.8%), but misses are large and
the model gives no warning of them.

| Examination | Agreement | What happened |
| --- | ---: | --- |
| 62 | 41.1% | Never reaches the colon; the model placed the colon entry 43% of the way through |
| 76 | 60.8% | Colon entry placed far too early, 45% instead of 84% of the way through |
| 73 | 69.0% | Stomach exit not found; the answer put every image in the upper tract |

Calling small intestine "colon" too early also caused the worst development miss
(examination 15). A reader should treat the two crossings as suggestions to
confirm. Nothing was refitted after seeing this, and these examinations cannot
test a later version.

## Checks

- The prediction hash was [pushed](../experiments/gut-position/prediction_hash.json)
  before any section label of these examinations was read.
- All 234,555 images were scored, and none had an unknown section.
- A first attempt to score stopped at a guard that blocked examinations above
  60. It produced no output. The guard now allows 61–80 only for the checkpoint
  named in the plan.
- Separate code reproduced both crossings and the agreement in every
  examination, the fixed guess, the means and p.

## Limits

- The examinations come from the same dataset as the training data, and are not
  verified as distinct patients. Their images were scored once before, by the
  [blood detector](GALAR_61_80_SHORT_EVENT_RESULTS.md).
- Error is a share of the images kept in the recording, not minutes or distance.
- Section labels are the publisher's. This is not clinical validation.

Numbers: [`result.json`](../experiments/gut-position/result.json). Code:
[`gut_position.py`](../../scripts/gut_position.py). Data: Galar v2, Le Floch et
al., [doi:10.1038/s41597-025-05112-7](https://doi.org/10.1038/s41597-025-05112-7), CC BY 4.0.
