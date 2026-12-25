# VCEBench second-network rerun: Amendment 3 (25 December 2026)

Exploratory study; not independent patient validation or external replication. Plan and earlier amendments
unchanged; this note adds operations only and changes no scientific rule.

## Results recorded since Amendment 2

- **Label set.** `check-labels` on the original Galar labels (figshare 25304616 v2, `Galar_labels_and_metadata.7z`,
  MD5 450237ec...) matched VCEBench's split file: 60 exams, 3,278,984 frames. Per the label-set rule the original
  set is used; the 2025-12-15 updated label archive was never opened.
- **Archive layout.** `Galar_Frames_51_to_60.7z`: top-level folders `51`..`60`, each holding `frame_NNNNNN.PNG`
  (plus `Thumbs.db`, ignored), 1,275,628 PNGs.
- **Exams 51-60 prepared** (25 Dec 04:05 UTC): per-exam manifest line counts equal the extracted PNG counts
  (51: 131,823; 52: 131,573; 53: 131,036; 54: 125,264; 55: 121,488; 56: 130,217; 57: 115,309; 58: 130,689;
  59: 130,232; 60: 127,997; total 1,275,628). Originals deleted (re-downloadable, figshare file 44809828).

## Operations added

- `scripts/vcebench_galar_chain.sh` runs the remaining five archives largest first (41-50, 31-40, 11-20,
  21-29_2, 1-10; 11-20 is larger than 21-29_2, so it moves ahead of it), with the next download running while the
  current archive is extracted and prepared. Steps per archive are those of the 51-60 chain: MD5, sandboxed
  extraction, sandboxed downscale (3 workers), per-exam count check, deletion of the originals.
  - Which exams an archive holds is read from its folders, not assumed (no archive name mentions exam 30);
    any folder outside 1-60 halts the chain. Shards still require all 60 exams of the split file.
  - Integrity failures (MD5/extraction refusal, count mismatch, unexpected exam) write `HALTED`; the chain then
    refuses to start until a person removes it. They are never retried automatically.
  - `PAUSE` waits, `STOP` exits; below 100 GB free it stops; a download starts only with 300 GB free.
  - Rerunning resumes: finished archives are skipped, partial downloads resume, partial extractions are redone.
- `scripts/vcebench_resume_dl.sh` is the committed copy of the resumable downloader used since 24 Dec.
- `scripts/desktop_job_status.sh` prints one line per job from `~/claude-work/job-status/*.status` and marks a
  running job with no update for 15 minutes as STALLED. It sends no alerts, and it cannot see anything while the
  PC or WSL is off; after a restart a job must be rerun by hand (all steps above are safe to rerun).
