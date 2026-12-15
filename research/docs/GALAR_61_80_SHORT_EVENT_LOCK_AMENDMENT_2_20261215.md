# Amendment 2 to the Galar 61–80 short-event lock: detector quality per examination

**15 December 2026. Committed before any Galar 61–80 image, filename or label
is opened, and before the final model is frozen.** It makes one secondary
measure of the [stage 1 lock](GALAR_61_80_SHORT_EVENT_LOCK_20261215.md) precise.
The primary endpoint, its test, its decision rule and
[amendment 1](GALAR_61_80_SHORT_EVENT_LOCK_AMENDMENT_1_20261215.md) are unchanged.

## Why

Stage 1 lists image-level AUROC and average precision but does not say whether
they are pooled or per examination. The 11–20 study reported neither, so a
reader could not tell whether its flat result came from the detector or from
the selection rule. Development results on 11–20 had been seen when this was
written. No 61–80 information had.

## Secondary measure 3, in full

On the sealed score streams, over the same eligible images as the primary
endpoint (after amendment 1's stride rule):

1. **Per examination with at least one positive image:** AUROC (ties count
   half), average precision (step-wise, no interpolation), the share of images
   that are positive, and, in the same table, runs reached at 10% by
   score-per-bin and uniform out of the total.
2. **Summary:** the equal-weight mean over those examinations, with the lowest
   and highest value. The pooled value is also given, labelled as pooled.
3. **Examinations without positives:** AUROC and average precision are
   undefined, not zero. The share of images scoring 0.5 or more is reported.

Every examination that passes the technical gates appears in the table. These
measures are descriptive. They have no test or threshold and cannot change the
primary decision in either direction.
