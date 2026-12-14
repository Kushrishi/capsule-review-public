# How far to trust Capsule Review

**Can a model pick which capsule-camera images a reviewer should see first?**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [At a 10% review budget, does model-guided selection reach more bleeding runs than evenly spaced images?](#primary-comparison) | Unclear | Level 3, held-out data |
| [Does simply taking the highest-scoring images reach more bleeding runs?](#top-scores) | Not shown | Level 3, held-out data |

**Next check:** Run the single pre-registered test on the Galar authors' reserved examinations 61 to 80 with a stronger short-event detector, then a reader study with clinicians.

<a id="primary-comparison"></a>

## At a 10% review budget, does model-guided selection reach more bleeding runs than evenly spaced images?

**Unclear.** Cannot tell. Across six examinations the model method was better in 2, worse in 2 and tied in 2, and either method could be better by about 10 points.

| | |
| --- | --- |
| Number | −1.27 points: mean difference in the share of annotated bleeding runs reached, model score per time bin minus evenly spaced |
| Uncertainty | 95% interval: −11.5 to 9.0 points (paired t interval over 6 examinations) |
| Checked on | Level 3 of 5, held-out data (real data from the same source, kept aside until the method was fixed): Galar examinations 11 to 20 (163,161 images), held out from development; six had blood-positive annotation runs. Plan fixed before the result was seen. |
| Does not show | An annotation run is a stretch of positive dataset labels, not a confirmed lesion. Nothing here measures diagnostic accuracy or reading time. Examination IDs are not verified as distinct patients. Examinations 11 to 20 have now been inspected and are no longer an untouched test set. |
| Details | [research/docs/GALAR_UNSEEN_11_20_RESULTS.md](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) |

<a id="top-scores"></a>

## Does simply taking the highest-scoring images reach more bleeding runs?

**Not shown.** No. It found more positive images but far fewer distinct runs, because high scores cluster in a few runs.

| | |
| --- | --- |
| Number | 28: distinct annotated bleeding runs reached at a 10% budget by the highest-scoring images, out of 154 |
| Uncertainty | None given: this is a pooled count from one locked study; evenly spaced images reached 63 of the same runs |
| Checked on | Level 3 of 5, held-out data (real data from the same source, kept aside until the method was fixed): the same Galar examinations 11 to 20. Plan fixed before the result was seen. |
| Does not show | Counts runs pooled across examinations, so long examinations weigh more. |
| Details | [research/docs/GALAR_UNSEEN_11_20_RESULTS.md](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out data:** real data from the same source, kept aside until the method was fixed.
4. **Independent data:** real data from a different source, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
