# Tie rerun: original verification failed, rule 4 amended after the result (23 December 2026)

**Status: post hoc and exploratory.** The frozen comparison
([result](POSITION_WARNING_BASELINES_RESULTS.md)) and the locked warning test are unchanged. This document
does not say that the rerun passed its original gate. It did not.

## What ran

The frozen model's four views were rescored on the 321 locked examinations with
`scripts/position_warning_tta_rerun.py` at commit 2ed28a1 (main ff2b56f, PR 190). It ran on an RTX 5080
with CUDA, timm 1.0.22 and torch 2.12.1, from 21:33 on 22 Dec to 01:21 on 23 Dec (Pacific). The gate
(PR 188, 22 Dec) was committed before the run, and so was a one-archive pilot. The pilot passed: 22
examinations, largest certainty difference 0.000001.

## Original verification: FAILED (kept as is)

| Rule | Result |
| --- | --- |
| 1. Same 321 examinations | passed |
| 2. Certainty within 1e-4, same warnings at 2.2 | passed. Largest difference 0.000003; all 321 warnings identical |
| 3. AUROC of each final60-only signal equal to the frozen value at 3 dp | passed for all 8, which match exactly (e.g. tta_spread 0.634965034965035) |
| 4. Exactly 91 examinations tied in augmentation spread | **failed: 138** |

Signals file sha256: `c27f24500d582c17ce5242c1315a43959550b0d5a669a812501dead1ad7c852e`. The per-image
passes and signals stay off Git, on the machine that ran them.

## Why rule 4 is judged mis-specified

The rule's intended definition was to match the frozen record's tie figure ("as found in the frozen
signals"). The evidence below predates the rerun:

- The frozen result document, merged 19 Dec 2026 in PR 181 (b17183f), says: "Spread over four views
  **takes the same value in 91 examinations**, and spread over seven models in up to 11." That is one value
  shared by 91 examinations, which is the size of a tied group.
- Rule 4 was implemented with `ties()` from `scripts/position_warning_ties.py` (PR 184). Its docstring is
  "Examinations that share their value with at least one other". That function counts every examination in
  any tied group, which is a different quantity from the one the record describes.
- In the rerun, augmentation spread has one group of 91 examinations, all at zero spread, plus 3 groups of
  3 and 19 groups of 2. So 91 + 9 + 38 = 138.

Supporting, but not proof: a read-only check on the rerun signals used the frozen functions. It reproduced
all 32 order-dependent frozen values exactly: AUPRC, AURC, catches at 101 flags, and risk after 101 flags,
for all 8 signals. It also reproduced all 321 points of the frozen risk-coverage curve for augmentation
spread, with 0 mismatches. These values depend on where the 35 large misses fall in the ranking, including
within ties broken by examination order. They would not reveal a difference between two tied examinations
with the same outcome.

What is not available: the computation that produced "91" on 19 Dec. The frozen per-examination signals are
on the original machine. The direct proof is to run `ties()` and the largest-group count on those signals.
That is listed in the recovery plan, and it must be done when the machine is back.

## The amendment

Rule 4 is replaced by: **the largest tied group in augmentation spread contains exactly 91 examinations.**
Rules 1 to 3 are unchanged and must already have passed. The amended check is `verify-amended`, which reads
the original verify.json and leaves it unchanged. Then `ties` runs on the same saved signals. There is no
new scoring.

Amendment approved by the author on 23 Dec 2026 at 08:36 UTC, after the failed result was known, with
these conditions: keep the original failure; document the amendment, its rationale and timing; label the
amended check and the recount as exploratory and post hoc; do not overwrite frozen results; check against
the original machine's artifacts when they are available.

## Reporting

- Report the tie-aware numbers as an exploratory, post hoc recount beside the frozen numbers, never in
  their place.
- Ensemble-spread values stay provisional, because its members are not public.
- Never write that the rerun passed its pre-stated gate. Write that it met rules 1 to 3 as stated, and
  that rule 4 was amended after the result.

## Result of the amended check and the recount (23 Dec 2026, CPU)

The amended rule 4 passed: the largest tied group is 91. The original verify.json was unchanged (its sha256
was the same before and after). One more check reproduced the frozen bootstrap interval for
augmentation-spread AURC exactly, 0.042042 to 0.075482, using the frozen code and draws on the rerun signals.
Resampling reorders examinations within ties, so this is stronger support than the point values. It is
still not a direct proof.

The tie-aware recount is exploratory and post hoc ([ties.json](../experiments/position-warning-tie-rerun/ties.json)).
Only augmentation spread changes materially.

| Signal | Exams in ties | AURC, frozen | AURC, tie-aware (95% interval) | Catches at 101, tie-aware |
| --- | ---: | ---: | --- | ---: |
| Warning κ (locked) | 0 | 2.8% | 2.8% (1.8 to 3.9) | 27 |
| Augmentation spread | 138 | 7.7% (interval 4.2 to 7.5, did not contain its own value) | **8.2% (5.4 to 11.2)** | 17.0 |
| Entropy near crossings | 0 | 3.0% | 3.0% (1.9 to 4.4) | 28 |
| Boundary posterior | 4 | 2.7% | 2.7% (1.7 to 3.9) | 29 |

The other final60-only signals have at most 4 examinations in ties. Their catches are unchanged, and their
AURC changes by less than 0.0001. Ensemble spread could not be recounted, because its members are not
public, so it stays provisional. The tie-aware McNemar test was not computed.
