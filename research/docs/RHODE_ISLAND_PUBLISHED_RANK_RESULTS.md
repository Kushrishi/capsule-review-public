# Gut position against the published Rhode Island models

**19 December 2026. No difference shown against either model.** The
[plan](RHODE_ISLAND_PUBLISHED_RANK_LOCK_20261218.md) was fixed before the
esophagus labels were counted. Predictions were checked against their pushed
hashes, and nothing was scored again.

| 421 examinations, 5,234,009 images | Conservative (esophagus counted wrong) | Merged (esophagus with stomach) |
| --- | ---: | ---: |
| All images pooled | 97.0% (95.7 to 98.0) | 97.3% (96.0 to 98.2) |
| Mean over examinations | 97.2% (96.3 to 97.9) | 97.4% (96.6 to 98.1) |

Published figures: 97.1% (Charoen et al. 2022) and 98.04% (Werner et al. 2023).
Under the plan's rule, a model ranks above only if the conservative interval's
lower end is above the published number. It ranks below only if the merged
interval's upper end is below it. Neither happened, so the answer is "no
difference shown" for both.

- **Not "as good as".** Every point value here is below Werner et al.'s 98.04%.
- **Different test sets.** Their 85 test examinations are not named, and they
  differ from ours.
- **Different training.** They trained on this collection. Our model was trained
  only on German examinations.
- **Small esophagus share.** 13,694 images (0.26%) are labelled esophagus.

Result: [`result.json`](../experiments/rhode-island-published-rank/result.json)
(counts per examination only).
