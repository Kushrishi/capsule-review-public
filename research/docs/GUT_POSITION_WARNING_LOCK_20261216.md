# A second try at warning when the gut position model is wrong: plan fixed before testing

**16 December 2026. Pushed before any of the test examinations below was
downloaded.**

## Question

Can the model's own uncertainty about where each crossing is warn a reader that
its suggestion is badly wrong? The [first attempt](GUT_POSITION_WARNING_RESULTS.md),
which compared two models, failed.

## The warning, frozen

- **Model:** unchanged, SHA-256
  `814a30e8c99c4a3afd60289760bc19552845bbeaf23385ebcb0822da9cf6feb3`.
- **Certainty:** force a crossing more than 5% of the recording away from where
  the model put it, find the best remaining path, and measure how much log score
  is lost, divided by the number of images in 5% of the recording. Take the lower
  of the two crossings. Image log scores are floored at log(0.000001).
- **Rule:** warn when certainty is **below 2.2**.
- **Code:** [`scripts/position_warning.py`](../../scripts/position_warning.py).

## How it was chosen

Development used examinations whose answers were already known: Galar 1–60, each
predicted by a model not trained on it, and the 100 Rhode Island examinations
from the [last test](RHODE_ISLAND_POSITION_RESULTS.md). The plan for that test
ruled out a second attempt at its own question. It is closed, and its result
stands.

| Signal | AUROC, Galar (15 large misses in 60) | AUROC, Rhode Island (10 in 100) |
| --- | ---: | ---: |
| **Certainty, as above** | 0.72 | **0.81** |
| Probability more than 5% away from each crossing, best of nine settings | 0.73 | 0.82 |
| Width of the crossing distribution, best of nine settings | 0.68 | 0.80 |
| Certainty of an average of six models | not possible | 0.84 |
| Spread of the crossings of 12 models, best of seven measures | not possible | 0.72 |

Certainty was tried in the first attempt on Galar, where it was the best of five
signals but was not put to a test. The other signals here are the same idea in
another form, weaker, or need six times the computing for a difference that 10
misses cannot establish. Signals based on how long each section lasts, and
combinations fitted on one dataset and checked on the other, did not do better on
both. The six models were trained on parts of Galar 1–60, so their spread cannot
be judged there.

At the cut-off of 2.2 the rule catches 8 of 10 large misses on Rhode Island and
warns on 22 of the other 90. On Galar it catches 8 of 15 and warns on 13 of 45.
These are the numbers it was chosen on, so they flatter it.

## Data

Every examination in the [Rhode Island collection](https://doi.org/10.6084/m9.figshare.c.6071216.v1)
that this project has not opened: 13 bundles, 100,362,725,800 bytes. Examinations
280, 284 and 288 were used before and are left out, which leaves 321.

| Examinations | Figshare file | Bytes | MD5 |
| --- | ---: | ---: | --- |
| 001–025 | 37559167 | 7,021,672,810 | `21976cfa17a205101a18066c4ced8158` |
| 026–050 | 37559275 | 7,898,870,535 | `b7f6f988d1ccb97615ab5a296c310455` |
| 051–075 | 37559419 | 7,464,294,383 | `7d75b3e02c58c478ba595ec5df136010` |
| 076–100 | 37559506 | 8,671,121,448 | `cbe34b2e42de0c87555566027af5bc72` |
| 151–175 | 37559077 | 7,027,989,007 | `72e13144bbb7fa752bd7b18a787b069a` |
| 176–200 | 37559968 | 7,942,508,516 | `f67ee7cf6652007dc6702d3b19054ad7` |
| 201–225 | 37559962 | 8,787,967,855 | `651dec53fc9e457d712d30b45619ba95` |
| 226–250 | 37559974 | 8,209,247,667 | `9f6b2606989871face5b0e9ee035c613` |
| 251–275 | 37559989 | 7,105,941,005 | `b2344d63a4a90ea6f9201fe2461b9a1f` |
| 276–300 | 37560007 | 5,987,150,542 | `aa6bf53186ad5a5637494912e04185fa` |
| 301–325 | 37562854 | 7,464,133,996 | `dde164f24206dafae627fdf82a62a7de` |
| 376–400 | 37560019 | 7,714,168,580 | `d17bf06965a8191d250663ae0113a545` |
| 401–424 | 37560046 | 9,067,659,456 | `ae7c27024548ededef7bcbac03976f08` |

## Primary test

- **Large miss:** either crossing more than 5% of the recording from the split
  that best fits the labels. This is the same definition as before.
- **Bar, unchanged from the first attempt:** the warning passes only if it catches
  **at least two thirds** of the large misses and warns on **at most one third**
  of the other examinations.
- **Chance of passing, checked first:** about 32 large misses are expected. If the
  Rhode Island development rates hold, the warning passes in 96% of simulated
  tests, or in 76% once the uncertainty in those rates is included. If it catches
  misses at the rate seen in both datasets together, that falls to 36% and 41%.
  A rule that warns on a random third passes in fewer than 1 in 10,000. A pass
  would therefore mean something, and a fail is a real possibility.
- **Precision:** with 32 misses, the share caught is known to within about 16
  points either way, and the share of false warnings to within about 5.

## Secondary, descriptive

- AUROC of certainty for a large miss, with a one-sided permutation p.
- The rate of large misses with and without a warning. If there is no warning, how
  often is the model still badly wrong?
- 95% Wilson intervals for every share.
- Mean agreement and large misses at each crossing on these 321 examinations.

## Rules

1. The warnings are computed from the predictions alone. Their SHA-256, which
   covers the predictions, is pushed before any section label is read.
2. One run, with no new cut-off or second attempt on these examinations.
3. Reported whichever way it goes. An examination that cannot be read is reported
   and not dropped in silence. Images, labels and scores stay out of Git.
4. If it passes, the viewer may show the warning, worded as a prompt to check and
   never as a sign that an unflagged suggestion is right. If it fails, the viewer
   keeps its fixed caution and no warning ships.

## Limits known now

- The test has the same two hospitals, capsule model and publisher as part of the
  development data. Some patients had more than one examination and cannot be
  linked, so a patient could be in both sets. Passing would not show that the
  warning works elsewhere, and the Galar numbers suggest it may be weaker there.
- The labels are the publisher's. No lesions are labelled, and nothing here is
  clinical validation.
