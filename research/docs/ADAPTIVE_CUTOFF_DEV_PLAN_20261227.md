# Can the warning set its own cut-off? Development plan

**27 December 2026. Written before any image below was scored for this plan.
Development only: no claim, viewer or paper changes from it.**

## Why

The locked 2.2 cut-off met its bar on this project's network (27 of 35 large misses
caught, 74 of 286 others flagged) and failed on a second network (8 of 29, 5 of
292), although certainty still ranked that network's misses (AUROC 0.84). Each
network has its own certainty scale. A cut-off set from unlabelled examinations
may travel where a fixed number does not.

## What it cannot fix

On the German development exams the first warning study recorded that catching 10
of the 15 large misses would also flag 18 of the other 45. That is 40%, above the
one-third limit, so no cut-off of any kind meets the bar there. Those exams need
a better signal or a clinician's check of the labels. This plan does not address it.

## Data

The 100 Rhode Island **development** exams (bundles 101-125, 126-150, 326-350 and
351-375), whose labels and results are already public here. The other 321 exams
are not opened, scored or read. Galar 61-80 is not used.

Every 20th image, the published checkpoint (SHA-256 814a30e8...b3), run through
ONNX Runtime from the same weights. Check first: at the 2.2 cut-off the original
images should give close to the recorded 10 large misses, 8 caught and 22 of 90
flagged. If the misses differ by more than 2 or the flags by more than 8, stop and
find the fault.

## Conditions: five stand-ins for a different hospital or network

1. Original images.
2. Another camera's colour: red x0.85, blue x1.2, gamma 1.2.
3. A softer image: shrunk to 96 pixels and enlarged again, contrast x0.8.
4. An overconfident network: log scores divided by a temperature of 0.5.
5. An underconfident network: temperature 2.

These are simulations. They are not other hospitals or other networks.

## Rules: two ideas, compared with the fixed 2.2

* **R1, share:** warn below the 30th percentile of certainty among N unlabelled
  exams from the same condition. 30% is the rounded share the fixed rule flagged on
  this development set (30 of 100).
* **R2, scale:** warn below 2.2 x (median certainty of N unlabelled exams) / (median
  certainty of the original development exams).

N unlabelled exams are drawn at random and the rule is judged on the rest; 2,000
draws, seed 20261227. N = 30 decides. N = 10, 20 and 50 are reported.

## Development gate

A rule passes if, at N = 30, averaged over draws, it catches at least two thirds of
the large misses and flags at most one third of the others in every condition that
has at least 8 large misses. The fixed 2.2 is judged the same way. The share of
single draws that meet both bars is reported beside it.

* **R1 passes:** R1 is the candidate, being simpler, whatever R2 does.
* **Only R2 passes:** R2 is the candidate.
* **Neither:** stop; the cut-off stays a stated limit.
* A candidate still needs one frozen test on exams never scored here, from another
  hospital or capsule. None is known to be available, so passing earns a plan and
  a data search, not a claim.

## Limits known now

About 10 large misses, two US hospitals, one capsule model. These exams also chose
the 2.2 cut-off, so the original condition flatters the fixed rule.

## Result (27 December 2026)

**Neither rule passes, so this stops as written.** The 2.2 cut-off stays a stated
limit. No fresh test is planned for either rule.

The check came first and passed: 10 large misses, 8 caught, 20 of 90 others flagged
(recorded: 10, 8 and 22).

At N = 30, mean share of large misses caught / share of others flagged:

| Condition | Large misses | Fixed 2.2 | R1, share | R2, scale |
| --- | ---: | --- | --- | --- |
| Original | 10 | 80% / 22% | 75% / 26% | 76% / 22% |
| Other colour | 9 | **55% / 34%** | **51% / 29%** | **43% / 24%** |
| Soft image | 51 | **100% / 78%** | **50% / 12%** | **57% / 14%** |
| Overconfident | 10 | **30% / 8%** | 75% / 26% | 76% / 22% |
| Underconfident | 10 | **100% / 100%** | 75% / 26% | 76% / 22% |

Bold misses the bar (at least two thirds caught, at most one third flagged).

* Both rules undo a change in the network's confidence. That is close to true by
  construction, because temperature mostly rescales the certainty.
* Neither handles a change in the images. With another colour, the certainty itself
  separates misses less well (AUROC 0.73 against 0.80). With soft images half the
  exams are large misses, so a rule that warns on a fixed share must miss many.
* Even where a rule passes on average, one draw of 30 exams often does not: 61% of
  draws for R1 and 83% for R2 met both bars on the original images.

Run notes: one scoring pass was cut off at a two-hour limit after 72 exams and
resumed; finished exams were kept and each exam was scored once. 100 of 100 scored.
Aggregates: `research/experiments/adaptive-cutoff-dev/result.json`. Per-exam scores
are not in Git.
