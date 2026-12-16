# Can the gut position finder warn when it is wrong? Not yet

**16 December 2026.** No automatic warning passed, so the viewer does not offer
one. It shows the same caution on every suggestion and marks nothing by itself.

## What was tested

The [position finder](GUT_POSITION_RESULTS.md) was refitted six times on
examinations 1–60, each time leaving out ten and predicting those. Examinations
61–80 were not used. An examination counts as a **large miss** when either
crossing is more than 5% of the recording from the split that best fits the
labels. There were **15 in 60**; 13 of them are at the entry to the colon and
3 at the stomach exit, with one examination in both.

| Signal | AUROC for a large miss |
| --- | ---: |
| Score lost when a crossing is forced to move by more than 5% | 0.717 |
| Second model: largest distance between the two models' crossings | 0.642 |
| Single images that disagree with the path, near a crossing | 0.596 |
| Single images that disagree with the path, overall | 0.573 |
| Mean entropy of the single-image scores | 0.535 |
| A crossing was not found | 0.522 |

The first row is the best of five tried, so it is probably flattering. Catching
10 of the 15 with it would also warn on 18 of the other 45.

The second-model test had its [rule](../experiments/gut-position-warning/rule.txt)
written before the second model's predictions existed: warn when the models differ
by more than 5%, and ship only if that catches at least two thirds of the large
misses and warns on at most one third of the rest. It caught **1 of 15** and
warned on 2 of 45. **It failed.**

## Why it failed

Two models of different design, fitted separately, make the same misses. Of the
15, the second model also misses 13, and in nine both crossings match to within
1% of the recording (3, 7, 22, 24, 30, 46, 47, 49 and 55).

There are two explanations, and this study cannot separate them. The models may
share a blind spot learned from the same data. Or some section labels may be
misplaced: in examinations 30 and 55, the images looked closer to the models'
answer than to the label. That was an informal look by a non-clinician, after the
result, at nine of the 15. It needs a gastroenterologist who is shown the images
without either answer. No label was changed and no earlier result is rescored.

## The simpler model does almost as well

The second model is a ResNet-18 with the same decoder, close to a
[published design](https://doi.org/10.1055/a-2884-1351). Mean agreement on 1–60
is 92.4%, against 93.6% for the ConvNeXt-Tiny: a difference of 1.2 points (95%
interval −0.4 to 3.6). The larger model is not shown to be better.

## Limits

- The examinations are from one dataset and are not verified as distinct patients.
- The 5% definition was first coded as the first labelled image of each section.
  Stray labels distorted it, so it was corrected to the best-fitting split used in
  the locked test. This was before the second-model rule was written.
- 15 large misses are few. A useful warning could still exist.

Code: [`signals.py`](../experiments/gut-position-warning/signals.py),
[`second_opinion.py`](../experiments/gut-position-warning/second_opinion.py).
