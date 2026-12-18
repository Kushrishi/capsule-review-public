# Baseline comparison: additions made before the signals were computed

**18 December 2026. Pushed while the Mac was still running `score`; before
`signals` or `compare` had been run on any test examination.**

An outside review of the paper draft asked for more measures. They are added
here as **secondary and descriptive**. The [frozen plan](POSITION_WARNING_BASELINES_LOCK_20261218.md)
is unchanged: the same three primary comparisons, the same test, the same Holm
correction and the same ensemble margin. `score` is unchanged and its output is
used as it is.

## Added

1. **A boundary-posterior baseline, `posterior_far`.** Every ordered path is
   given equal weight beforehand, image log scores are divided by the number of
   images in one window, and the signal is the posterior probability that a
   crossing lies more than one window from where the model put it, taking the
   larger of the two crossings. Dividing by the window keeps the posterior from
   being almost all-or-nothing, since neighbouring images are strongly correlated
   and are not independent evidence. This setting was chosen without looking at
   any test examination. It is reported beside the others and is not part of the
   Holm family.
2. **For every signal:** a 95% bootstrap interval for its AUROC; AUPRC (average
   precision), because large misses are about 11% of examinations; and the area
   under the risk-coverage curve (AURC), where examinations are sent for review
   from most to least doubtful and risk is the share of large misses among those
   not sent. Also the large-miss rate left after flagging the same number as the
   warning did.
3. **Cost of each signal:** forward passes of the image model and runs of the
   decoder per examination.
4. **The figure** has a second panel with risk-coverage curves.

## Not changed

The primary signals, their settings, the test, the decision rule and the models.
Nothing here can change which way a primary comparison comes out.

Code: [`position_warning_baselines.py`](../../scripts/position_warning_baselines.py).
