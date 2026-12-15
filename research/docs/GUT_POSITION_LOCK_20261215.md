# Automatic gut position: plan fixed before testing

**15 December 2026. Committed before any model output exists for Galar
examinations 61–80 and before their `section` column is read.**

## Question

Can a model find, from the images alone, where the capsule leaves the stomach
and where it enters the colon? The answer gives every image one of three places:
upper tract (mouth, esophagus or stomach), small intestine, or colon.

## Method, now frozen

- **Image model:** `convnext_tiny.fb_in22k_ft_in1k`, three classes, fitted on
  examinations 1–60 at every fifth image, for 3,000 steps of 66 images. AdamW,
  learning rate 1e-4, weight decay 0.05, label smoothing 0.05, seed 17.
- **Ordering step:** the capsule passes the three places in order. The two
  crossing points are the pair that gives the whole recording the highest total
  log-probability. A place may be missing at either end.
- **Checkpoint SHA-256:** `814a30e8c99c4a3afd60289760bc19552845bbeaf23385ebcb0822da9cf6feb3`
- **Code:** [`scripts/gut_position.py`](../../scripts/gut_position.py).

## Development result, not a test

The same recipe fitted on examinations 1–10 and 21–60 was run once on 11–20. It
placed 97.4% of images correctly on average (lowest examination 88.6%), against
68.3% for the fixed guess below and 91.0% without the ordering step. The median
error was 0.04% of the recording for leaving the stomach and 0.14% for entering
the colon. No setting was changed after seeing this.

## Data for the test

All twenty examinations 61–80, every fifth image. Their images and blood labels
were used once in the [blood test](GALAR_61_80_SHORT_EVENT_RESULTS.md). Their
section labels have not been read, and nothing was fitted on these examinations.

## Primary test

- **Measure:** for each examination, the share of images placed in the labelled
  section. Images with an unknown section are left out and counted.
- **Comparator:** a fixed guess that puts both crossings at the median share of
  the recording seen in examinations 1–60.
- **Test:** mean paired difference, exact one-sided sign-flip over all
  2^20 assignments, α = 0.05.
- **Decision:** "shown" only if the mean difference is above zero and p < 0.05.
  Otherwise "not shown".
- **Power, checked first:** in a rough simulation that resampled the ten
  development differences to twenty examinations, the test passed in about 100%
  of runs at the development gain, 92% at half of it and 50% at a quarter. With
  twenty examinations, ties alone cannot block a pass as they did in the blood test.

Beating a fixed guess is a low bar, so the result will always be given with the
absolute agreement.

## Secondary, descriptive

- Mean agreement with a 95% bootstrap interval over examinations (10,000
  resamples, seed 17), and the lowest examination.
- Error of each crossing as a share of the recording: median, and how many
  examinations are within 1% and within 5%.
- Agreement without the ordering step, and the best any ordered answer could
  reach given the labels.

## Rules

1. Every cached image is scored once, without a label file, and the SHA-256 of
   the predictions is pushed before section labels are read.
2. One scoring run. No refit, new threshold or second attempt.
3. Aggregates only in Git, whichever way it goes. An examination that fails to
   run is reported, not dropped in silence.

## Limits known now

- Section labels are the publisher's. Examinations come from the same dataset as
  the training data and are not verified as distinct patients.
- Error is a share of the images kept in the recording, not minutes or distance.
- Capsules that move back, or are retained, break the ordering assumption.
- Not clinical validation.
