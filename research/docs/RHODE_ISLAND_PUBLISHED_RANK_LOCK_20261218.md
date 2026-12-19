# Gut position against the published Rhode Island models: plan

**Fixed 18 December 2026, before the esophagus labels are counted.** Code:
[`scripts/rhode_island_published_rank.py`](../../scripts/rhode_island_published_rank.py).

## Why

Two models published on the Rhode Island collection report accuracy on it: 97.1%
for the dataset authors' model ([Charoen et al. 2022](https://doi.org/10.1038/s41597-022-01726-3),
Inception-ResNet-v2, accuracy over all test images) and 98.04% for a network with
ordered decoding ([Werner et al. 2023](https://arxiv.org/abs/2310.07895),
MobileNetV3 with a hidden Markov model). Our results so far call these "context,
not a ranking", for three reasons: they name four sections (esophagus apart from
stomach) where our model names three, they tested 85 examinations whose IDs are not
published, and they trained on the collection while our model did not. This plan
removes the first reason and states a rank under a rule fixed now. The other two
stay as limits.

## What is already known

Our model's predictions on 421 of the 424 examinations were fixed and scored in two
earlier tests, with esophagus and stomach counted as one place: 97.7% mean agreement
on 100 examinations ([result](RHODE_ISLAND_POSITION_RESULTS.md); 97.9% over all
images pooled) and 97.3% on 321 more ([result](GUT_POSITION_WARNING_2_RESULTS.md)).
Those numbers are an upper bound for a four-section score. What is not yet known is
how many images are labelled esophagus, which the model cannot name. Nothing in this
plan was chosen after counting them. From the known upper bound, the likely outcome
is "no difference shown" against both models; the plan is worth running because it
replaces a sentence of context with a rank under a fixed rule.

## Data and predictions

- The 100 examinations of the first test (bundles 101–125, 126–150, 326–350,
  351–375) and the 321 of the warning test (every other bundle, without 280, 284
  and 288). The same archives, with their MD5s checked at download.
- Predictions: the first test's file, checked against
  [its pushed hash](../experiments/rhode-island-position/prediction_hash.json), and
  the warning test's 13 files, checked against
  [theirs](../experiments/gut-position-warning-2/warnings_hash.json). No image is
  scored again and nothing is refit.
- The model's three sections come from its ordered decoder, as in both tests.

## Measures

For every image with a known section:

- **Conservative (primary):** correct only if the model's section is the labelled
  one, with stomach images needing "upper tract" and every esophagus image counted
  wrong. This is a lower bound for any four-section score the model could get.
- **Merged:** esophagus and stomach as one place, as in the earlier tests. An upper
  bound.

Each is given two ways: over all images pooled (Charoen et al.'s form) and as the
mean over examinations. Werner et al. do not say which form their 98.04% is, and
their per-patient tables suggest the mean. Intervals: 95% bootstrap over
examinations, 10,000 draws, seed 17.

## Rank rule

For each published number and each form:

- **Above** if the conservative interval's lower end is above it.
- **Below** if the merged interval's upper end is below it.
- Otherwise **no difference shown**.

Charoen et al. are ranked on the pooled form. Werner et al. are ranked only where
the two forms agree; if they disagree, the answer is "no difference shown". The
published numbers come from 85 examinations each and carry their own uncertainty,
which this rule does not include, so "above" or "below" would be weaker than it
looks; the write-up says so.

## What this cannot show

- The test examinations differ: theirs are an unnamed 85 of the 424, ours are 421
  of them, so at least 82 of their 85 are among ours.
- They trained on this collection and tested within it; we trained only on German
  examinations. A tie is therefore not "as good as in-domain training on equal
  terms"; it is a model from another hospital system reaching the same range.
- One capsule model (PillCam SB3), two hospitals, labels from the publisher. Some
  patients had more than one examination and cannot be linked, so intervals may be
  too narrow. This says nothing about finding disease.

## Run

On the Mac, where the archives are, after the uncertainty baseline run ends so the
two do not compete for the disk:

    python scripts/rhode_island_published_rank.py evaluate \
        --bundles RHODE_FIRST_DIR RHODE_SECOND_DIR \
        --first-probs PROBS_FIRST.json --second-probs PROBS_SECOND_DIR \
        --out research/experiments/rhode-island-published-rank/result.json

One run. The result goes in the same folder with a short results page.
