# Galar 61–80 locked test: result

**15 December 2026. The single evaluation allowed by the [lock](GALAR_61_80_SHORT_EVENT_LOCK_20261215.md).**

## Decision: not shown

At a 10% review budget, choosing images by the new detector's score reached
**77.2%** of blood annotation runs on average, against **67.3%** for evenly
spaced images. The mean difference is **+9.9 percentage points**, with an exact
one-sided sign-flip **p = 0.0625**. The rule fixed in advance required
p < 0.05. **The detector is therefore not shown to be better than even spacing.**

The detector was better in four examinations, tied in two and worse in none.
With two ties among six examinations, 0.0625 is the smallest p this test can
give. That is a limit of the test on this few examinations. It does not change
the decision, and it is not evidence that a larger test would pass.

A paired 95% t interval, which was not pre-registered, is −0.3 to +20.0 points.
Leaving out one examination at a time gives means from +6.8 to +11.8 points.

## Every examination

All 20 examinations passed the technical gates: 234,555 images, none missing,
no unknown labels. Fourteen have no blood label, so run recall is undefined and
they do not enter the mean: 61, 63, 64, 66–73, 76, 77 and 80.

| Exam | Images | Positive images | Runs reached at 10%: `score_bin` / `uniform` / total | Difference | AUROC | Average precision (prevalence) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 62 | 4,604 | 57 | 6 / 4 / 8 | +25.0 | 0.886 | 0.057 (0.012) |
| 65 | 14,380 | 451 | 36 / 29 / 52 | +13.5 | 0.818 | 0.121 (0.031) |
| 74 | 20,018 | 840 | 38 / 35 / 47 | +6.4 | 0.799 | 0.251 (0.042) |
| 75 | 9,303 | 178 | 2 / 2 / 3 | 0.0 | 0.952 | 0.785 (0.019) |
| 78 | 16,210 | 45 | 5 / 4 / 7 | +14.3 | 0.945 | 0.040 (0.003) |
| 79 | 7,674 | 35 | 3 / 3 / 3 | 0.0 | 0.786 | 0.022 (0.005) |
| Mean | | | 77.2% / 67.3% | +9.9 | 0.864 | 0.213 |

Pooled AUROC is 0.902 and pooled average precision 0.174. In the fourteen
examinations without blood labels, 0.08% to 1.41% of images score 0.5 or more.

## Secondary results (descriptive, no claim of superiority)

**Short runs (1–5 images), pooled at 10%:** 27 of 55 reached, against 15 of 55
for even spacing. All 16 runs of 26 images or more were reached by both.

Mean run recall by budget, in percent:

| Budget | `score` | `score_diverse` | `score_bin` | `uniform` | `score_bin` − `uniform` |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5% | 71.2 | 72.8 | 66.4 | 42.9 | +23.4 |
| 10% | 83.2 | 81.0 | 77.2 | 67.3 | +9.9 |
| 25% | 94.1 | 92.2 | 89.4 | 82.9 | +6.5 |
| 50% | 94.4 | 94.1 | 93.8 | 93.8 | 0.0 |

The largest gap is at 5%. Simply taking the highest scores did best in this
table at 10% and 25%, unlike in the [11–20 study](GALAR_UNSEEN_11_20_RESULTS.md).
Neither was a primary endpoint. They are ideas to test on new examinations, not findings.

## What this does not show

- An annotation run is a stretch of positive dataset labels, not a confirmed lesion.
- This is not clinical validation, a reader study or measured reading time.
- **The test was weak by design.** With six examinations it could pass only if at
  least five favoured the detector (best possible p = 0.016 with six, 0.031 with
  five). No power calculation was made before the plan was fixed.
  Any later locked test should have one first.
- Examinations are not verified as distinct patients, and they come from the
  same source as the development data.
- Examinations 61–80 are now used. They cannot serve as an untouched test of
  blood detection again. Their section and landmark
  columns sit in the same files but were not used or looked at.

## Record

- Model: checkpoint frozen in [stage 2](GALAR_61_80_SHORT_EVENT_LOCK_STAGE_2.json) before the frame archives were downloaded.
- Seal: master SHA-256 `5dadb4da19eee32cdcd0c590fcf5b6ea6689c64a5593d0df69597176a259ea3c`,
  [public](../experiments/galar-61-80/seal.json) at 19:56:51 UTC, before the labels were opened.
- Before this study, a file-integrity check had decompressed the 61–80 label bytes without interpreting them ([disclosure](GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed)).
- Both archives match the publisher's MD5. For 71–80, figshare gives only the
  value supplied by the authors. An automatic check first compared against the
  blank computed value and stopped; nothing had been extracted or scored.
- Separate code recomputed the runs, both queues, all primary counts, the p
  value, AUROC and average precision from the scores and labels. All matched.
- Public numbers: [`aggregate.json`](../experiments/galar-61-80/aggregate.json). Recheck: `python scripts/paired_uncertainty_galar_61_80.py`.
