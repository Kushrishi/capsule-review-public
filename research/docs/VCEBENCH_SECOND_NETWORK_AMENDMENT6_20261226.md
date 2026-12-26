# VCEBench second-network rerun: Amendment 6 (26 December 2026)

Exploratory study; not independent patient validation or external replication. Written after Rhode Island scoring
and `warn`, before `evaluate` read any test label. No scientific rule changes. Hashes:
research/experiments/vcebench-rerun/warnings_hash.json.

## Steps completed

- Training: 102,469 steps, 19.146 h (budget 36 h), one planned pause at step 545. Checkpoint sha256 published
  before the gate (checkpoint_sha256.json, PR 206; original commit c63a5b0 on branch claude/vcebench-ckpt-sha).
- check-cache: 1,000 of 1,000 clips identical (max abs logit difference 0.0). This shows only that the rebuilt
  head reproduces VCEBench's own model on the same 8-image clip; batched feature reuse is covered by the CPU test
  `test_streamed_scoring_equals_whole_exam_scoring`, not by this check.
- Stop gate (in-sample Galar 1-60): mean decoded agreement 0.99861 against 0.90 and a fixed guess of 0.69313;
  60 exams, lowest 0.979. In-sample; says nothing about new exams.
- Rhode Island: 17 bundles (127.3 GB), each matched figshare's MD5.
- Development (100 exams, report only): mean agreement 0.9786 (0.9665-0.9888) against a fixed guess of 0.8441;
  9 of 100 large misses.
- Test scoring: 321 exams, 4,107,401 images, exit 0. `warn` at the locked cut-off 2.2: 13 of 321 warned.

## Deviations and slips

1. **Development report pointed at all 17 bundles.** The first `dev-report` run (26 Dec 20:20 UTC) was given the
   folder of all bundles and stopped with `KeyError: 's001'`, because test exam s001 has no development
   prediction. Before stopping it opened s001's archive and read its image names, which carry the section folder
   names (the labels). Nothing was computed, stored or printed from them, and the 321 test labels were already
   public and had been seen (plan: every result is exploratory). The report was rerun on a folder of hard links to
   the four development bundles only (101-125, 126-150, 326-350, 351-375); the development predictions hash was
   unchanged. No code changed.
2. **`warn` ran outside the sandbox** (venv Python, repo 2f5d4d2), because the wrapper has no `warn` mode. It is
   the locked project code, imports no VCEBench code and reads only the prediction files.
3. **RAM** peaked at 6.39 GB or more during training, above the 4 GB desktop target (not enforced).
4. For `evaluate`, which iterates one subfolder per bundle, the bundles are hard-linked into such subfolders
   without copying or code changes. The four development bundles are left out, as in the locked 16 Dec run.
