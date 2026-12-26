# VCEBench second-network rerun: Amendment 7 (26 December 2026)

Exploratory study; not independent patient validation or external replication. A named code defect in `analyse`,
found after the single `evaluate` run and before any analysis number was seen. No scientific rule changes.

## What happened

- `evaluate` ran once (26 Dec 22:51-22:52 UTC, exit 0) on the 13 test bundles, after the warnings hash was public
  (a415442, PR 211). `vce_evaluated.json` sha256 cc879c74b7e000dcc48ad960f7ac1884e21c1ad5191a499d43ff8c48d1787222.
  It is not rerun.
- `analyse` computed its results and then stopped while saving them: `TypeError: Object of type bool is not JSON
  serializable`. `secondary_cutoff_2_2.passed` was a NumPy bool. Nothing was written or printed, so no `analyse`
  value has been seen.
- `evaluate`'s own summary was read (its large-miss count, 2.2 catches and false warnings, AUROC and agreement).
  Those numbers come from the locked `position_warning.py evaluate`, not from `analyse`.

## Fix

- `passed` is wrapped in `bool(...)`, and the JSON writer converts any other NumPy scalar to Python (test added).
  No number changes.
- The plan's Q2 secondary "median absolute crossing error (% of recording)" was missing from `analyse`. It is
  added as written in the plan, per crossing (stomach exit, colon entry), for both networks, from `error_pct` in
  the evaluated files. It decides nothing.

`analyse` reads only the saved predictions and evaluated files, so it is rerun once on them. `evaluate` is not.
