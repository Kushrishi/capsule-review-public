# Gut position at other hospitals: shown

**16 December 2026.** The model was trained only on German examinations. On 100
complete examinations from two hospitals in Rhode Island, USA, it placed **97.7%**
of images in the labelled part of the gut. The [plan](RHODE_ISLAND_POSITION_LOCK_20261216.md)
was merged before any of them was downloaded, and they were scored once.

| Measure, 100 examinations, 1,126,608 images | Model | Best fixed guess |
| --- | ---: | ---: |
| **Primary:** images in the labelled section, mean over examinations | **97.7%** (95% interval 96.5 to 98.7) | 84.4% |
| Better than the fixed guess | 94 | 6 |

The gain is **13.3 points**, one-sided p = 0.000001, the smallest value the test
can give. By the rule fixed in advance the answer is **shown**. The fixed guess
was set from the answers of these same examinations, which makes it as hard to
beat as a fixed guess can be.

## The crossings

| | Leaves the stomach | Enters the colon |
| --- | ---: | ---: |
| Median error | 12.5 images | 3.5 images |
| Within 1% of the recording | 82 of 100 | 85 of 100 |
| Within 5% of the recording | 94 of 100 | 96 of 100 |

**Ten of the 100 have a large miss**, a crossing more than 5% of the recording
off, and the model gives no sign of which ten. The lowest three:

| Examination | Images placed correctly | What went wrong |
| --- | ---: | --- |
| 326 | 64.7% | Stomach exit placed 32% of the recording too late |
| 138 | 68.8% | Colon entry placed 31% of the recording too early |
| 109 | 74.5% | Stomach exit placed 25% of the recording too late |

Every large miss at the stomach exit was too late, and every one at the colon was
too early. A reader still has to check both crossings.

## Beside published work

Pooled over all images, accuracy is 97.9%, and F1 is 0.95 for the upper tract,
0.99 for the small intestine and 0.96 for the colon. Two published models report
[97.1%](https://doi.org/10.1038/s41597-022-01726-3) and
[98.04%](https://arxiv.org/abs/2310.07895) on this collection. Both were trained
on it and tested on other examinations from it, and they separate the esophagus
from the stomach. So this is similar accuracy without training on the collection,
not a ranking.

Without the ordered decoder, the model places 96.0% of images correctly.

## Checks

- The prediction hash was [pushed](../experiments/rhode-island-position/prediction_hash.json)
  before any folder name was read for evaluation. Scoring handles archive members
  whose names contain the section, but it orders them by number and keeps no name.
- All four downloads matched the publisher's MD5. No image was missing a section.
- Separate code with its own decoder reproduced every examination's agreement,
  both crossings, the fixed guess, the means and the number of large misses.

## Limits

- One capsule model, PillCam SB3, and two hospitals in one region. The publisher
  says some patients had more than one examination and cannot be linked, so the
  interval may be too narrow.
- The labels are the publisher's and mark one continuous stretch per organ.
- No lesions are labelled here. This says nothing about finding disease or
  bleeding. It is not clinical validation.

Numbers: [`result.json`](../experiments/rhode-island-position/result.json). Code:
[`rhode_island_position.py`](../../scripts/rhode_island_position.py). Data: Charoen et
al., [collection](https://doi.org/10.6084/m9.figshare.c.6071216.v1), CC0;
[paper](https://doi.org/10.1038/s41597-022-01726-3), CC BY 4.0.
