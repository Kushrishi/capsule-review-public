# Research scripts

These scripts ran the studies in [research/docs/](../research/docs/README.md). The viewer doesn't need them; its code is in `src/capsule_review/`. Most need licensed images or private files that aren't in this repository.

Scripts for the main studies:

| Script | Study |
| --- | --- |
| `gut_position.py`, `rhode_island_position.py`, `rhode_island_published_rank.py` | Where the camera is |
| `position_warning.py`, `position_warning_baselines.py` | The warning for large misses |
| `vcebench_rerun.py` | The warning on a second network |
| `short_event_detector.py`, `galar_61_80_locked_test.py`, `outside_detector_check.py` | Finding blood |

For the others, the first word gives the step: `acquire_` and `import_` get data, `audit_`, `verify_` and `independent_` check it or recompute a result, `train_` and `run_` fit or apply a model, and `evaluate_` and `summarize_` report it.

`verify_public_source_boundary.py` is not a study. CI runs it to keep medical images, labels and private files out of this repository.
