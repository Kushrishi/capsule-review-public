# Is the position warning better than standard uncertainty methods?

**19 December 2026. Only against one of three.** On the 321 Rhode Island
examinations of the [warning test](GUT_POSITION_WARNING_2_RESULTS.md), the warning
ranked badly wrong examinations better than the spread over four flipped and
rotated views. No difference was shown from softmax entropy near the decoded
crossings, which needs the same single pass, or from a seven-model ensemble.
The [plan](POSITION_WARNING_BASELINES_LOCK_20261218.md) and its
[amendment](POSITION_WARNING_BASELINES_AMENDMENT_20261218.md) were pushed before
any baseline was computed, and the
[signals' hash](../experiments/position-warning-baselines/signals_hash.json)
before they were compared with labels. The comparison was run once.

| AUROC for a large miss (35 of 321) | AUROC | Warning minus this (95% interval) | Holm p | Caught at 101 flags | Forward passes per image |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Warning** | **0.846** | | | 27 | 1 |
| Entropy near a crossing | 0.837 | 0.009 (−0.038 to 0.060) | 1.0 | 28 | 1 |
| Spread over four views | 0.635 | **0.211 (0.103 to 0.321)** | **0.0005** | 17* | 4 |
| Spread over seven models | 0.827 | 0.019 (−0.048 to 0.088) | 1.0 | 29* | 7 |

*Ties broken by examination order; see below.

- **Ensemble margin.** The plan set a margin of 0.05 for the ensemble. The
  interval's lower end, −0.048, is above −0.05, so the warning is not worse than
  the ensemble by more than 0.05. It clears the margin by 0.002.
- **Other signals** (secondary, all in the
  [result](../experiments/position-warning-baselines/result.json)). The boundary
  posterior scored 0.857. Certainty computed from the four views scored 0.848, and
  from the seven models 0.853. Each is slightly above the warning, and each
  interval for the difference includes zero. Entropy over the whole recording
  scored 0.799.
- **Reproduction.** The certainties recomputed in this run match the locked test
  to within 0.000001.

## What this changes

The warning still passed its [locked test](GUT_POSITION_WARNING_2_RESULTS.md). It is
not shown to be better than a simple entropy score taken where the decoder put the
boundaries. Where uncertainty is measured mattered more than how: entropy near the
crossings did better than entropy over the whole recording.

## Faults found after the run (not corrected, to keep the run single)

- **Ties.** Spread over four views takes the same value in 91 examinations, and
  spread over seven models in up to 11. The code breaks ties by examination order.
  That affects their risk-coverage curves, AURC, AUPRC and catches at 101 flags.
  AUROC gives half credit to ties, so the primary decisions are unaffected. The
  bootstrap also tends to put misses first within ties. As a result, the AURC
  interval for spread over four views (4.2 to 7.5%) does not contain its own
  value (7.7%), and it should not be used.
- **Folders.** `score` looks for archives only at the top level of a folder. The
  13 archives sat in subfolders, so `score` was run once per subfolder into the
  same output. No examination failed (321 of 321).

## Limits

- The comparison was planned after the warning's result was known, and the
  labels were already public. Only the order of plan, hash and result protects it.
- These are the same two hospitals and capsule model as the warning test.
- With 35 misses, only large gaps can be shown. A power check before the run gave
  a clear result as likely against a baseline near 0.65 and unlikely against one
  near 0.78.
