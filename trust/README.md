# How far to trust CapsuleCompass

**Can a model locate a capsule in the gut and warn when it's badly wrong?**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [Can the gut position model warn when it is badly wrong?](#position-warning) | Criterion met | Level 3, held-out or reused data |
| [Is the position warning better than standard uncertainty methods?](#position-warning-baselines) | Criterion not met | Level 3, held-out or reused data |
| [Does the warning score also rank a second network's large errors?](#second-network-warning) | Criterion met | Level 3, held-out or reused data |
| [Can a model find which part of the gut each image comes from?](#gut-position) | Criterion met | Level 3, held-out or reused data |
| [Does the gut position model work at other hospitals?](#outside-position) | Criterion met | Level 4, independent data |
| [With a second, purpose-built detector, does model-guided selection reach more bleeding runs than evenly spaced images at a 10% budget?](#stronger-detector) | Criterion not met | Level 3, held-out or reused data |
| [Does the second detector still pick out bleeding images at another hospital?](#outside-detector) | Criterion met | Level 4, independent data |
| [With the first detector, does model-guided selection reach more bleeding runs than evenly spaced images at a 10% budget?](#primary-comparison) | Inconclusive | Level 3, held-out or reused data |
| [With the first detector, does simply taking the highest-scoring images reach more bleeding runs?](#top-scores) | Criterion not met | Level 3, held-out or reused data |

**Next check:** The position model and warning on complete examinations from a third site and capsule maker; a reader study only with a clinician.

<a id="position-warning"></a>

## Can the gut position model warn when it is badly wrong?

**Criterion met.** Yes, by the bar fixed in advance. It flagged 27 of 35 examinations with a large error and 74 of the other 286. Eight large errors had no warning.

| | |
| --- | --- |
| Number | 77 %: share of examinations with a large error that were flagged |
| Uncertainty | 95% interval: 61 to 88 % (Wilson interval over 35 examinations with a large error) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): 321 complete examinations (4,107,401 images) from the Rhode Island collection, scored once; 100 others from the same hospitals helped choose the rule. Plan fixed before the result was seen. |
| Does not show | Same two hospitals as part of the development data, and a patient may appear in both sets. The interval reaches below the two-thirds bar. An examination without a warning was still badly wrong 3.6% of the time. Not clinical validation. |
| Details | [research/docs/GUT_POSITION_WARNING_2_RESULTS.md](../research/docs/GUT_POSITION_WARNING_2_RESULTS.md) |

<a id="position-warning-baselines"></a>

## Is the position warning better than standard uncertainty methods?

**Criterion not met.** Only against one of three, in a follow-up planned after the warning result. It beat the spread over four flipped and rotated views, but no difference was shown from softmax entropy near the decoded crossings or from a seven-model ensemble.

| | |
| --- | --- |
| Number | 0.009: AUROC for a large error, warning minus entropy near a crossing |
| Uncertainty | 95% interval: −0.038 to 0.060 (stratified bootstrap over 321 examinations) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): The 321 Rhode Island examinations of the warning test, scored once more with four views and seven models; signals hashed before labels were compared. Plan fixed before the result was seen. |
| Does not show | Planned after the warning's result was known; the labels were already public. Same two hospitals and capsule model as the warning test. With 35 large errors only large differences can be shown. Ties in two baselines make their review-budget numbers depend on examination order. |
| Details | [research/docs/POSITION_WARNING_BASELINES_RESULTS.md](../research/docs/POSITION_WARNING_BASELINES_RESULTS.md) |

<a id="second-network-warning"></a>

## Does the warning score also rank a second network's large errors?

**Criterion met.** Better than chance, but probably because some examinations are simply hard: this project's own score ranks the second network's misses almost as well (0.831), and 25 of its 29 misses are shared. The locked cut-off failed for the second network.

| | |
| --- | --- |
| Number | 0.836: AUROC of low certainty for a large error of the VCEBench network |
| Uncertainty | 95% interval: 0.746 to 0.912 (stratified bootstrap over 321 examinations) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): The 321 Rhode Island examinations of the warning test, predictions and warnings hashed before evaluation; the second network trained here on the same Galar examinations. Plan fixed before the result was seen. |
| Does not show | Exploratory: labels already public, one training run, intervals by examination not patient. Not independent validation or external replication. At the locked cut-off only 8 of 29 large errors were caught. No gain over softmax entropy was shown. |
| Details | [research/docs/VCEBENCH_SECOND_NETWORK_RESULTS.md](../research/docs/VCEBENCH_SECOND_NETWORK_RESULTS.md) |

<a id="gut-position"></a>

## Can a model find which part of the gut each image comes from?

**Criterion met.** Yes on average, but not reliably in every examination. It beat a fixed guess in 18 of 20 examinations, and three examinations went badly wrong without any warning.

| | |
| --- | --- |
| Number | 92.9 %: mean share of images placed in the labelled part of the gut: upper tract, small intestine or colon |
| Uncertainty | 95% interval: 85.0 to 99.1 % (bootstrap over 20 examinations) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): Galar examinations 61 to 80 (234,555 images), not used for fitting; section labels were read once, after the predictions were fixed. Plan fixed before the result was seen. |
| Does not show | Same dataset as the training data, and examinations are not verified as distinct patients. The worst examination reached only 41% agreement. Not clinical validation. |
| Details | [research/docs/GUT_POSITION_RESULTS.md](../research/docs/GUT_POSITION_RESULTS.md) |

<a id="outside-position"></a>

## Does the gut position model work at other hospitals?

**Criterion met.** Yes on average. Trained only on German examinations, it beat the best fixed guess in 94 of 100 examinations from two US hospitals. Ten had a large error without any warning. This is the earlier 100-examination test; the 321 later ones averaged 97.3%.

| | |
| --- | --- |
| Number | 97.7 %: mean share of images placed in the labelled part of the gut: upper tract, small intestine or colon, in the earlier 100-examination test |
| Uncertainty | 95% interval: 96.5 to 98.7 % (bootstrap over 100 examinations) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): 100 complete examinations (1,126,608 images) from the Rhode Island collection, four bundles drawn at random and scored once. Plan fixed before the result was seen. |
| Does not show | One capsule model and two hospitals in one region, and some patients may appear more than once. The worst examination reached only 65% agreement. No lesions are labelled, so it says nothing about finding disease or bleeding. Not clinical validation. |
| Details | [research/docs/RHODE_ISLAND_POSITION_RESULTS.md](../research/docs/RHODE_ISLAND_POSITION_RESULTS.md) |

<a id="stronger-detector"></a>

## With a second, purpose-built detector, does model-guided selection reach more bleeding runs than evenly spaced images at a 10% budget?

**Criterion not met.** Not by the rule fixed in advance. The model method was better in 4 examinations, tied in 2 and worse in none, but p was 0.0625 and the plan required less than 0.05.

| | |
| --- | --- |
| Number | 9.9 points: mean difference in the share of annotated bleeding runs reached, model score per time bin minus evenly spaced |
| Uncertainty | 95% interval: −0.3 to 20.0 points (paired t interval over 6 examinations, added after the plan) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): Galar examinations 61 to 80 (234,555 images), reserved by the dataset's authors and scored once; six had blood-positive annotation runs. Plan fixed before the result was seen. |
| Does not show | An annotation run is a stretch of positive dataset labels, not a confirmed lesion. Nothing here measures diagnostic accuracy or reading time. Examination IDs are not verified as distinct patients. Only six examinations had blood labels, and with two ties 0.0625 is the smallest p the test could give. |
| Details | [research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md](../research/docs/GALAR_61_80_SHORT_EVENT_RESULTS.md) |

<a id="outside-detector"></a>

## Does the second detector still pick out bleeding images at another hospital?

**Criterion met.** Yes, on selected still images. Unchanged, it ranked bleeding images from a Japanese hospital well above the others. This does not test whether model-guided review beats even spacing.

| | |
| --- | --- |
| Number | 0.968: AUROC, the chance that a bleeding image scores above another image (0.5 is guessing) |
| Uncertainty | 95% interval: 0.962 to 0.973 (bootstrap over images; too narrow, because images from one procedure are not identified) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): SEE-AI, 18,357 labelled images from Kyushu University, Japan, 788 with bleeding. Plan fixed before the result was seen. |
| Does not show | Selected still images are usually easier than complete video. It does not test the review method. Not clinical validation. |
| Details | [research/docs/OUTSIDE_DETECTOR_CHECK_RESULTS.md](../research/docs/OUTSIDE_DETECTOR_CHECK_RESULTS.md) |

<a id="primary-comparison"></a>

## With the first detector, does model-guided selection reach more bleeding runs than evenly spaced images at a 10% budget?

**Inconclusive.** Cannot tell. Across six examinations the model method was better in 2, worse in 2 and tied in 2, and either method could be better by about 10 points.

| | |
| --- | --- |
| Number | −1.27 points: mean difference in the share of annotated bleeding runs reached, model score per time bin minus evenly spaced |
| Uncertainty | 95% interval: −11.5 to 9.0 points (paired t interval over 6 examinations) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): Galar examinations 11 to 20 (163,161 images), held out from development; six had blood-positive annotation runs. Plan fixed before the result was seen. |
| Does not show | An annotation run is a stretch of positive dataset labels, not a confirmed lesion. Nothing here measures diagnostic accuracy or reading time. Examination IDs are not verified as distinct patients. Examinations 11 to 20 have now been inspected and are no longer an untouched test set. |
| Details | [research/docs/GALAR_UNSEEN_11_20_RESULTS.md](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) |

<a id="top-scores"></a>

## With the first detector, does simply taking the highest-scoring images reach more bleeding runs?

**Criterion not met.** No. It found more positive images but far fewer distinct runs, because high scores cluster in a few runs.

| | |
| --- | --- |
| Number | 28: distinct annotated bleeding runs reached at a 10% budget by the highest-scoring images, out of 154 |
| Uncertainty | None given: this is a pooled count from one locked study; evenly spaced images reached 63 of the same runs |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): the same Galar examinations 11 to 20. Plan fixed before the result was seen. |
| Does not show | Counts runs pooled across examinations, so long examinations weigh more. |
| Details | [research/docs/GALAR_UNSEEN_11_20_RESULTS.md](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out or reused data:** real data kept aside until the method was fixed, or data an earlier test had already examined.
4. **Independent data:** real data from a different source that no earlier test had examined, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
