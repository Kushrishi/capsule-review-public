# Gut position at other hospitals: plan fixed before testing

**16 December 2026. Committed before any of the test examinations below was
downloaded.**

## Question

Does the gut position model, trained only on German examinations, work on
complete examinations from two hospitals in Rhode Island, USA?

## Method, frozen

- **Model:** the checkpoint from the [first test](GUT_POSITION_RESULTS.md), with
  the same image preparation and the same ordered decoder. Nothing is refitted.
  SHA-256 `814a30e8c99c4a3afd60289760bc19552845bbeaf23385ebcb0822da9cf6feb3`.
- **Code:** [`scripts/rhode_island_position.py`](../../scripts/rhode_island_position.py).

## Data

The [Rhode Island collection](https://doi.org/10.6084/m9.figshare.c.6071216.v1)
([paper](https://doi.org/10.1038/s41597-022-01726-3)) holds 424 complete PillCam
SB3 examinations. Each image is labelled esophagus, stomach, small bowel or colon.
It comes in 17 bundles. Bundle 276–300 is left out because three of its
examinations (280, 284 and 288) were used here before. Four of the other 16 were
drawn with seed 17, and every examination in them is used, with every image:

| Examinations | Figshare file | Bytes | MD5 |
| --- | ---: | ---: | --- |
| 101-125 | 37559623 | 6,780,698,587 | `5d53400429b46d3aaea886248fd0af94` |
| 126-150 | 37559785 | 6,940,359,810 | `0375e4023e86fa31320949155fa32a9c` |
| 326-350 | 37560010 | 6,650,311,087 | `a8946c0858ee055a492276b062a7fd2d` |
| 351-375 | 37560088 | 6,584,643,946 | `6f8d6ebd9ef6ab7daec8b19ec75726b9` |

## Rehearsal, not a test

The code was tried on 280, 284 and 288. The model placed 99.9% of images in the
labelled section, and all six crossings were within 6 images. These are the
three smallest files in their bundle, so they may be easier than most. Nothing
was changed after seeing this.

## Primary test

- **Measure:** for each examination, the share of images placed in the labelled
  section, with esophagus and stomach counted as one place.
- **Comparator:** a fixed guess that puts both crossings at the median share of
  the recording **in these same test examinations**. It is set from the answers,
  so it is the hardest fixed guess to beat, and harder than the one used on Galar.
- **Test:** mean paired difference, one-sided sign-flip with 1,000,000 random
  assignments, seed 17, α = 0.05.
- **Decision:** "shown" only if the mean difference is above zero and p < 0.05.
- **Power, checked first:** misses resampled from the 60 development examinations,
  against a fixed guess with a spread of 10 points. With about 100 examinations
  the test passes in 100% of runs if the model scores 94% and the guess 85%, in
  87% at 94% against 90%, in 86% at 90% against 85%, and in 66% at 88% against 85%.

Beating a fixed guess is a low bar, so the absolute agreement is always given
with it.

## Secondary, descriptive

- Mean agreement with a 95% bootstrap interval over examinations, and the lowest.
- Large misses: examinations with a crossing more than 5% of the recording off.
- Error of each crossing in images and as a share of the recording.
- Agreement without the ordered decoder; accuracy and F1 over all images pooled.
- Published accuracy on this collection is 97.1% for the [authors' model](https://doi.org/10.1038/s41597-022-01726-3)
  and 98.04% for a [network with ordered decoding](https://arxiv.org/abs/2310.07895).
  Both were trained on this collection and tested on other examinations from it,
  so they give context and not a ranking.

## Rules

1. Sections are the folder names inside the archives. Scoring orders images by
   number and records no folder name. The SHA-256 of the predictions is pushed
   before any folder name is read for evaluation.
2. One scoring run, with no refit, new threshold or second attempt.
3. Reported whichever way it goes. An examination that cannot be read is
   reported and not dropped in silence. Images, labels and scores stay out of Git.

## Limits known now

- One capsule model, two hospitals in one region. The publisher says some patients
  had more than one examination and cannot be linked.
- The labels mark one continuous stretch per organ, set by the publisher. No
  lesions are labelled, so this says nothing about finding disease or bleeding.
- Not clinical validation.
