# When the warning fires, can it show where else to look? Development plan

**28 December 2026. Written and pushed before this was computed.** Development only: no
claim, viewer or paper change follows from it.

## Why this and not another warning score

Every score tried for "is this exam badly placed?" lands in the same place. On the 321
exams already scored: certainty 0.846, entropy 0.837, spread of an ensemble 0.827, and a second
network's certainty about 0.84 on its own misses, with 25 of its 29 misses shared with ours. On
the development exams, section lengths and fitted combinations did no better. Two cut-offs set
from unlabelled exams failed on 27 December. The misses look tied to the exam, not to one
network, so disagreement between networks has little left to add.

With 10 large misses here, a better score could not be told from luck either. So this asks a different
question. A warning says "check this exam", which is hours of video. **Can it name a few
places to check instead?**

## Data

The 100 Rhode Island **development** exams, scored on 27 December from every 20th image
([plan](ADAPTIVE_CUTOFF_DEV_PLAN_20261227.md)). Nothing is scored again. The 321 exams and Galar 61
to 80 are not opened.

## The rule, one version

For each crossing, take the network's own best ordered path when that crossing is forced to
each position. The first place is the network's answer. The second is the best position more than
5% of the recording away from the first. The third is the best position more than 5% away from
both. Three places for each crossing, no setting to choose.

A crossing is **found** if the labelled one lies within 5% of any of its three places. An
exam is found if both crossings are.

## Pass mark

Among large misses that the fixed 2.2 warning flags (8 expected), at least three quarters are
found, **and** more are found than by the same number of places put at the typical
positions of the other 99 exams (their 25th, 50th and 75th percentile of the labelled
crossing).

* **Passes:** the idea is worth one frozen test on exams from elsewhere. None is known, so it
  earns a plan, not a claim.
* **Fails:** stop. No second version (more places, wider windows) on these exams.

Also reported, deciding nothing: all large misses, the other exams, the shifted-image
conditions, and which place held the answer.

## Limits known now

About 8 exams decide it. Silent misses stay silent. The labels may be wrong in some
exams. A 5% window can still be tens of minutes of video.

## Result (28 December 2026)

**Passes the mark, by one exam. That is too thin to rely on.**

| Exams (original images) | Number | Found among our three places | Found at the typical positions |
| --- | ---: | ---: | ---: |
| **Large misses that were warned (decides)** | 8 | **6** | **5** |
| All large misses | 10 | 6 | 7 |
| Warned, not a large miss | 20 | 20 | 15 |

* The mark was three quarters found (6 of 8) and more than the typical positions (5). Both are met
  with nothing to spare. One exam the other way would have failed it.
* In five of the six, the second place held the answer. In one it was the third.
* The 20 warned exams that are not large misses are found by definition, because the first place is
  already right. They say nothing about the rule.
* The two silent misses are not found at any of the three places.
* **It fails where help is needed most.** With soft images, where half the exams are large
  misses, our places found 23 of 51 and the typical positions 40.

**What follows.** The plan allows one frozen test on exams from elsewhere. None is known, so nothing
starts. The viewer does not change. No second version is tried on these exams.

Aggregates: `research/experiments/other-places-dev/result.json`.
