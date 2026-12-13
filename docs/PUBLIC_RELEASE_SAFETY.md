# Public release safety

The repository contains software, synthetic test fixtures, immutable protocols and non-identifying aggregate research results. Raw medical images, original per-frame annotations/identities, individual predictions, model checkpoints and private reproducibility packages must stay outside Git and public Actions artifacts. Existing dataset attribution and all negative research findings remain in place. The source code is released under the [MIT licence](../LICENSE); third-party and dataset terms are listed in [NOTICE](../NOTICE.md).

## Actions boundary

Ordinary Python 3.11/3.12/3.13 software tests, synthetic browser/local-model integration, native macOS checks and synthetic research integrity checks remain enabled. The two active research workflows, `galar-frozen-mobilenet.yml` and `galar-negative-expansion-cv.yml`, run generated-fixture tests and retained public-aggregate integrity checks on relevant pull requests; the latter also permits manual dispatch. Neither contains a medical-source acquisition job. Fourteen earlier research recipes are preserved outside the active workflow directory in [the archive](../archive/research-workflows/README.md); they are not executable workflows on current `main`. Use an independently controlled private environment for future real-data work; do not reactivate archived acquisition recipes to recover a public CI result.

Before changing visibility, disable the historical source workflows in repository Actions settings too, because old branches and reruns can retain earlier unguarded definitions. Remove sensitive retained artifacts only after matching their bytes and SHA-256 digests against durable private copies. Review historical logs and every reachable branch and PR, not just the current tree. Never rewrite history or delete workflow runs without the owner's explicit approval.

## Research integrity

Do not change frozen protocol files, aggregate outputs, held-out identities or study conclusions during release cleanup. Galar 11–20 is a completed, locked historical study. The authors' reserved 61–80 labels have not been interpreted or used for model development or evaluation. An earlier archive-wide CRC check did decompress their CSV bytes without interpreting those labels; the [source-run audit discloses that access and its correction](../research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed). The corrected implementation reads only explicitly permitted members. Do not claim the reserved files were never accessed.

Privacy auditing must not open either cohort's source labels or pixels, rerun the historical study or retune against its results. Public CI does not acquire medical source images; generated fixtures and retained public aggregate checks do not establish clinical validity. No clinical model is promoted by a successful CI run.

## Source history

This clean source snapshot incorporates the completed PR #35 implementation at original private commit `551af823b8821cec3cec80b7400ed8fa64f994ce`, plus public-execution workflow guards. The original private archive retains its history, private workflow artifacts and review discussion. The clean snapshot omits personal supervisor-planning prose from the draft research protocol. All frozen experiment specifications and original aggregate output bytes are preserved. No medical sources or pretrained weights are bundled. The source remains without a software licence until its owner selects one.
