# The gut position finder can now warn when it may be badly wrong

**16 December 2026.** The second warning passed. On 321 complete examinations from
two US hospitals, it flagged **27 of the 35** that were badly wrong and 74 of the
other 286. The [plan](GUT_POSITION_WARNING_LOCK_20261216.md) was pushed before any
of them was downloaded, and they were scored once.

| 321 examinations, 4,107,401 images | Result | 95% interval | Bar set first |
| --- | ---: | ---: | ---: |
| **Large misses caught** | **77%** (27 of 35) | 61 to 88% | at least 67% |
| **Other examinations flagged** | **26%** (74 of 286) | 21 to 31% | at most 33% |

A large miss is a crossing more than 5% of the recording from the labels. The bar
is the same one the [first attempt](GUT_POSITION_WARNING_RESULTS.md) failed. The
interval for misses caught reaches below the bar, so the true rate could be lower
than two thirds.

## What a warning means

| | Badly wrong |
| --- | ---: |
| All examinations | 10.9% (35 of 321) |
| With a warning | 26.7% (27 of 101) |
| Without a warning | 3.6% (8 of 220; 95% interval 1.9 to 7.0%) |

Most flagged examinations are fine, and some unflagged ones are not. The warning
says where to look harder. It does not say that an unflagged suggestion is right.

How the rule works: the model's path is compared with the best path that moves a
crossing by more than 5% of the recording. If the second path scores nearly as
well, the model is unsure. AUROC for a large miss is 0.85 (one-sided permutation
p = 0.0001, the smallest value the test can give).

## What it missed

Eight large misses had no warning. The worst is examination 193, where the model
took most of the stomach for colon, put both crossings at the start and placed
only 6% of images correctly. Examinations 191 and 23 put the stomach exit 49% and
39% of the recording too late. When the model is wrong and sure of it, this
warning cannot help.

## The position finder on these examinations

It placed **97.3%** of images correctly on average (95% interval 96.3 to 98.2),
close to the 97.7% on the [first 100](RHODE_ISLAND_POSITION_RESULTS.md). There were
18 large misses at the stomach exit and 19 at the colon, with two examinations in
both.

## In the viewer

The viewer shows the warning only for the exact model tested here. Any other
model gets the fixed caution alone. Nothing is marked automatically.

## Checks

- The hash of the warnings and of the predictions behind them was
  [pushed](../experiments/gut-position-warning-2/warnings_hash.json) before any
  section label was read.
- All 13 downloads matched the publisher's MD5. No image was missing a section.
- Separate code reproduced every certainty, warning and large miss.
- The viewer's own code gave the same certainty on the 49 examinations compared.

## Limits

- Same two hospitals, capsule model and publisher as part of the development data.
  Some patients had more than one examination and cannot be linked, so a patient
  may be in both sets. This does not show that the warning works elsewhere. On the
  German development data it was weaker: 8 of 15 caught, with 13 of 45 flagged.
- It was tested on complete examinations with every image. An import that keeps
  only some images was not tested.
- The labels are the publisher's, and no lesions are labelled. This is not clinical
  validation.

Numbers: [`result.json`](../experiments/gut-position-warning-2/result.json). Code:
[`position_warning.py`](../../scripts/position_warning.py). Data: Charoen et al.,
[collection](https://doi.org/10.6084/m9.figshare.c.6071216.v1), CC0;
[paper](https://doi.org/10.1038/s41597-022-01726-3), CC BY 4.0.
