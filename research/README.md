# Research record

This directory holds Capsule Review's protocols, methods and reports. Each document retains its stated status: a proposal remains a proposal, and a negative or incomplete result remains visible. Current installation and usage guides are in [`docs/`](../docs/).

| Material | Location |
| --- | --- |
| Study protocols, methods, source qualification and reports | [`docs/`](docs/) |
| Non-identifying experiment aggregates and technical receipts | [`experiments/`](experiments/) |
| Exact historical source retained when a current verifier is hardened | [`frozen_code/`](frozen_code/) |

Start with the [research synthesis](../docs/RESEARCH_COLLABORATION_BRIEF.md), the [locked 11–20 report](docs/GALAR_UNSEEN_11_20_RESULTS.md), or the [current status and next decision](../docs/PROJECT_STATUS.md).

## Reproducing recorded work

Dated commands, commit-specific URLs and paths embedded in frozen JSON refer to the source revision recorded with that study. Check out that revision to reproduce its original directory layout. Current scripts and tests use the paths in this tree; navigation links have been updated without changing the scientific findings, protocol bytes or aggregate results. Archived workflow definitions retain their original bytes in [`archive/research-workflows/`](../archive/research-workflows/).

The [7 November matched-diversity replay source](frozen_code/independent_matched_diversity_replay_20261107.py.txt) retains the exact bytes named by its frozen protocol hash. The current [`scripts/independent_matched_diversity_replay.py`](../scripts/independent_matched_diversity_replay.py) adds an optimized-Python rejection guard. Tests verify both the original hash and that this guard is the only difference; the historical `.py.txt` file is a source record, not the current entry point.

Moving these records does not authorize new source acquisition, training or evaluation. The [repository instructions](../AGENTS.md) and [public-source boundary](../docs/PUBLIC_RELEASE_SAFETY.md) still apply.
