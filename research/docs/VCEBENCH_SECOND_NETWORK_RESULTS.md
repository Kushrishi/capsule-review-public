# Second network: does the warning carry over? (VCEBench rerun, exploratory)

**Exploratory.** Not independent patient validation and not external replication. Same 321 Rhode Island
examinations as the warning test, whose labels were already public; one training run; intervals are by
examination, not by patient. Plan: [VCEBENCH_SECOND_NETWORK_PLAN_20261224.md](VCEBENCH_SECOND_NETWORK_PLAN_20261224.md)
and Amendments 1-7 in this folder. Aggregates: [result.json](../experiments/vcebench-rerun/result.json).

## What was done

The VCEBench Swin-Tiny temporal network (pinned commit 7f55c35, MIT) was trained here with its published
recipe on Galar 1-60, the same exams as this project's network, inside a sandbox. It passed its in-sample gate
(0.9986 against 0.90). On the 100 Rhode Island development exams it placed 97.9% of images correctly against
84.4% for a fixed guess. Its 321 test predictions and the warnings from the locked 2.2 cut-off were hashed and
published (PR 211) before `evaluate` ran once.

## Q1: does the warning score rank this network's large misses?

| Measure | Result |
| --- | --- |
| Large misses | 29 of 321 |
| AUROC of low certainty for a large miss | **0.836** (95% interval 0.746 to 0.912) |
| Plan's reading | better than chance on these exams |
| Our network's certainty for the same misses | 0.831 |
| Misses shared with our network | 25 of 29 (4 new only; 10 ours only) |
| Softmax entropy near a crossing | 0.825; difference 0.011 (-0.050 to 0.071) |
| Locked 2.2 cut-off | **fails**: 8 of 29 caught (15 to 46%; bar 67%), 5 of 292 flagged (0.7 to 3.9%) |

The plan says that if our own network's certainty ranks the new misses about as well, the result may reflect
which examinations are hard rather than the warning reading the new network. It does (0.831 against 0.836), so
that is the reading here. Without the shared misses the AUROC is 0.994, but on only 4 misses, so it is
descriptive. No gain over entropy is shown. The cut-off chosen for our network does not transfer.

## Q2: is either network better at locating the capsule?

Ours 97.3%, new network 97.8% (mean over examinations). Difference -0.44 points (-0.95 to 0.08): no meaningful
difference (within 1 point). Large misses: 35 ours, 29 new. Median absolute crossing error, % of recording:
stomach exit 0.13 ours, 0.05 new; colon entry 0.02 ours, 0.04 new (added in Amendment 7; decides nothing).

## Process notes

`evaluate` ran once. `analyse` stopped on saving a NumPy value before any number was shown; the fix changed no
number (Amendment 7). The development report opened one exam's image names when pointed at the wrong folder,
nothing computed (Amendment 6). Training RAM peaked at 6.4 GB against a 4 GB target (recorded).
