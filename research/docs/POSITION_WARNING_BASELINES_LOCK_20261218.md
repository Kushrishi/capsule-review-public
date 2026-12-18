# Is the position warning better than standard uncertainty methods? Plan fixed before testing

**18 December 2026. Pushed before any baseline below has been computed on the
test examinations.**

## Question

The [position warning](GUT_POSITION_WARNING_2_RESULTS.md) passed its locked test
on 321 Rhode Island examinations: AUROC 0.846 for a large miss. Would a standard
way of measuring a model's uncertainty have done as well, or better? The usual
choices are the entropy of each image's prediction, test-time augmentation and an
ensemble of models. Each is scored here on the same 321 examinations, against the
same large misses.

## What is already known, and what is not

The large misses of these 321 examinations are public in the
[warning result](../experiments/gut-position-warning-2/result.json), so this test
cannot be blind to them. What protects it is order: every baseline and its
settings are fixed here, and the code that computes them reads no label. No
baseline has been computed on any of these examinations. The warning's own
numbers are those of the locked test and are not rerun.

## Baselines, frozen

Every signal is computed per examination from image predictions alone, and a
higher value means more doubt. A window is 5% of the recording, the same unit as a
large miss. "Near a crossing" means within one window either side of a crossing
that the frozen model's path found, taking the larger of the two crossings.

| Family | Primary signal | What it measures |
| --- | --- | --- |
| Softmax entropy | `entropy_near` | Mean entropy of the frozen model's image predictions near a crossing |
| Test-time augmentation | `tta_spread` | Each of 4 views of every image (as is, flipped left-right, flipped up-down, turned 180°) gives its own path; the largest range of a crossing across the 4 paths, as a share of the recording |
| Ensemble | `ensemble_spread` | The same, across 7 ConvNeXt-Tiny models: the frozen model and the six fitted for the first warning study, each on 50 of Galar examinations 1–60 |

Secondary signals, reported but not tested: entropy over the whole recording; one
minus the mean top probability near a crossing; for both TTA and the ensemble,
the mutual information near a crossing, the entropy of the averaged prediction
near a crossing, and the warning's own certainty computed on the averaged
prediction.

**MC dropout is not possible here.** The frozen model was fitted without dropout
or stochastic depth, so switching dropout on at test time changes nothing. Adding
it would mean a different model. Test-time augmentation is the usual substitute
when a model has no dropout.

**Why these settings.** Entropy and the spread of an ensemble's answers are the
standard forms in the uncertainty literature. Spread is used for TTA and the
ensemble because a large miss is a crossing in the wrong place, which is what
spread measures directly. Rotations by 90° and colour changes are left out to keep
the run within a day; capsule images have no fixed orientation, so flips keep the
label. The six extra models already exist and were fitted on Galar only, so no
model is trained for this test. They are not a seed ensemble: each saw a different
50 of the 60 examinations.

### Checkpoints

| File | SHA-256 starts with |
| --- | --- |
| final60.pt (the frozen model) | 814a30e8c99c4a3a |
| val.pt (fitted on 1–10, 21–60) | e28adf29 |
| fold_1-10.pt | c88a33a3 |
| fold_21-30.pt | 2fe31680 |
| fold_31-40.pt | 6ee8e6b3 |
| fold_41-50.pt | 1979d50a |
| fold_51-60.pt | 396743dd |

The run records each full hash.

## Primary test

- **Measure:** AUROC for a large miss, the same definition as the warning test (a
  crossing more than 5% of the recording from the split that best fits the labels).
- **Comparisons:** the warning against each of the three primary signals. The
  difference of paired AUROCs, with a two-sided DeLong p and a 95% interval from
  10,000 stratified bootstrap resamples of examinations (seed 17). Holm correction
  over the three.
- **Decision for each:** "warning better" if the difference is above zero and the
  Holm p is below 0.05; "baseline better" if below zero and p below 0.05;
  otherwise "no difference shown".
- **Ensemble margin:** the ensemble costs seven times the computing. If the
  lower end of the interval for warning minus `ensemble_spread` is above −0.05,
  the result is reported as "not worse than the ensemble by more than 0.05".
- **Chance of a clear result, checked first:** in a simulation with 35 large
  misses in 321 and the warning at AUROC 0.846, the test finds the warning better
  in more than 99% of runs if a baseline is at 0.55 (entropy scored 0.535 on Galar
  in the first study), 92–99% at 0.65, 58–80% at 0.72 and 17–29% at 0.78, the
  ranges covering a correlation of 0.3 to 0.6 between signals. So against a strong
  ensemble, "no difference shown" is the likely outcome even if the warning is
  somewhat better.

## Secondary, descriptive

- AUROC of every signal.
- Large misses caught when each signal flags the same number of examinations as
  the warning did (101), with an exact McNemar p against the warning.
- Forward passes per image: warning 1, TTA 4, ensemble 7.
- The largest difference between the warning's certainty recomputed in this run
  and the value in the locked test, as a check that the run used the same images
  and model.

## Rules

1. `score` and `signals` read no label. The SHA-256 of the signals is pushed
   before `compare` is run.
2. One run. No new baseline, setting or view is added after `compare`.
3. Reported whichever way it goes, in the paper too. An examination that fails to
   run is reported, not dropped.
4. Images, per-examination scores and checkpoints stay out of Git.

## Limits known now

- Same two hospitals and capsule model as the warning test; the warning's
  cut-off was chosen on development data that included 100 other examinations
  from this collection. The baselines had no such tuning, which favours the
  warning on its threshold but not on AUROC, which needs no threshold.
- The ensemble is 7 models of one design, six of them fitted on less data than
  the frozen model. A seed ensemble of full-data models might do better.
- 35 large misses are few, so small differences cannot be resolved.

Code: [`position_warning_baselines.py`](../../scripts/position_warning_baselines.py).
