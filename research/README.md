# Research record

This directory holds the study protocols, aggregate findings and source revisions. Start with the [results summary](../docs/RESULTS.md) or the [primary comparison on examinations 11–20](docs/GALAR_UNSEEN_11_20_RESULTS.md). The [user guide](../docs/USER_GUIDE.md) uses generated images.

| Material | Location |
| --- | --- |
| Study protocols, methods, source qualification and reports | [`docs/`](docs/README.md) |
| Non-identifying experiment aggregates and technical receipts | [`experiments/`](experiments/) |
| Exact historical source retained when a current verifier is hardened | [`frozen_code/`](frozen_code/) |
| Saved software checks from the first public release, November 2026 | [`docs/verification/`](../docs/verification/) |

[Methods](../docs/METHODS.md) defines the endpoint and how each study is locked.

## Reproducing recorded work

Dated commands, commit-specific URLs and paths embedded in frozen JSON refer to the source revision recorded with that study. Check out that revision to reproduce its original directory layout. Current scripts and tests use the paths in this tree; navigation links have been updated without changing the scientific findings, protocol bytes or aggregate results. Archived workflow definitions retain their original bytes in [`archive/research-workflows/`](../archive/research-workflows/).

The [7 November matched-diversity replay source](frozen_code/independent_matched_diversity_replay_20261107.py.txt) retains the exact bytes named by its frozen protocol hash. The current [`scripts/independent_matched_diversity_replay.py`](../scripts/independent_matched_diversity_replay.py) adds an optimized-Python rejection guard. Tests verify both the original hash and that this guard is the only difference; the historical `.py.txt` file is a source record, not the current entry point.

Some records link to `github.com/Kushrishi/capsule-review`, the private development repository where the original commits were made. Those links do not open for outside readers; the dated protocol and result documents they point to are kept in [`docs/`](docs/) and [`experiments/`](experiments/).

Moving these records does not authorize new source acquisition, training or evaluation. The [repository instructions](../AGENTS.md) and [public-source boundary](../docs/PUBLIC_RELEASE_SAFETY.md) still apply.
