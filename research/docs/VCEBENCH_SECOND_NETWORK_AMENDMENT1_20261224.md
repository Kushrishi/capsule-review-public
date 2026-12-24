# VCEBench second-network plan: Amendment 1 (24 Dec 2026)

Amends [VCEBENCH_SECOND_NETWORK_PLAN_20261224.md](VCEBENCH_SECOND_NETWORK_PLAN_20261224.md) (frozen in af473945c38c381ea514f3de3aa289d04e878d60). The frozen plan is left as it was written.

**When:** before any data download, before any VCEBench code was run, and before any training or scoring. Nothing had been downloaded and no result of any kind existed.

**Why:** an internal check of the sandbox and our code, read-only, found the code and safety defects below. That check was AI-assisted. It is not an independent audit. Every item is a defect in our wrapper or scripts. No malicious behaviour was found in the VCEBench code that we use.

**What does not change:** the questions, outcomes, readings, the 0.90 gate mark, the 2.2 cut-off, the bootstrap seeds and draws, the sampler, the clip offsets, the flip, the class weights, the optimiser, the learning-rate schedule, the step count, the checkpoint interval and the 36 h limit. Exploratory status stands. This is not independent patient validation or external replication.

## Defects fixed

| # | Kind | Defect | Fix |
|---|---|---|---|
| 1 | Safety | In the usage example, the code folders sat inside the writable work folder. Code, git hooks and the hash list could then be changed through /work. | The sandbox refuses any code folder inside the work folder, or a work folder inside a code folder. The example now keeps code beside the work folder. |
| 2 | Safety | The host environment reached the sandbox: GH_TOKEN could be read at /proc/1/environ despite `--unsetenv`. Inherited file descriptors stayed open. | `env -i` before bwrap, with only PATH and LANG kept. File descriptors above 2 are closed. Added `--disable-userns`. |
| 3 | Safety | `sha256sum -c` ignores added files, so a stray module such as `numpy.py` in /vce would load. | `--strict`, plus an exact comparison of the file list with the pinned list. |
| 4 | Safety | `--vcebench` was always passed, but prepare, dev-report and analyse reject it, which invites running them outside the sandbox. | It is passed only to the steps that import VCEBench. |
| 5 | Safety | Nothing stopped VCEBench code being imported outside the sandbox. There was no sandboxed way to run the four tests that need it. | `their()` refuses unless the path is /vce inside the sandbox (tmpfs home, no /mnt, no /run). New sandbox modes: `test` runs those tests inside it, and `probe` runs our own check of the sandbox (`scripts/vcebench_sandbox_probe.py`). The sandbox also refuses a code checkout with uncommitted files, and an interpreter that resolves outside /usr or the venv. |
| 6 | Code | No committed code built the shards, checked the archive MD5s, extracted the archives or checked the frame counts. | New `shards` step. It uses their builder, unchanged: their source index, frame and context-block shards, and audit, with `corrected_results_csv=None`. The label folder must hold exactly 1.csv to 60.csv. The index must be exactly Galar 1-60 with 3,278,984 frames, and every indexed frame must exist. New `scripts/vcebench_extract.sh` checks each .7z against its published MD5. It then extracts the archive in a bwrap sandbox that sees only that archive (read-only) and a new, empty folder, with no network. It refuses any link or other non-regular entry afterwards. |
| 7 | Code | The gate and RI scoring held whole exams in memory as float32: about 80 GB for the largest Galar exam and about 19 GB on the GPU for the largest RI exam. | Images are streamed one at a time, and only the 768-value features are kept, which is the same arithmetic. The full-clip fallback holds only the images the current clips need. A test checks that the streamed and whole-exam scores agree. |
| 8 | Safety | bwrap does not pass SIGTERM on, so a signal kills training with no checkpoint. | `touch RUN/PAUSE` is the only pause, as documented in the scripts. A hard kill loses at most one checkpoint interval (6,405 steps, about 1.2 h). Checkpoints are now fsynced, and the previous one is kept as `last.prev`. RI scoring resumes per exam; gate and check-cache restart from the beginning. |
| 9 | Code | Run order was not enforced. `score-ri --set test` did not need the development report, and `gate.json` did not record which checkpoint passed. | gate.json and the cache check record the checkpoint's sha256. Scoring needs a passed gate and a passed cache check (or `--full-clips`) for that same checkpoint. The 321 test exams also need the development report made with that checkpoint. Each scoring folder records its checkpoint beside it, not inside it, because warn hashes every file in the folder. |
| 10 | Code | Their `galar_tar_io.py` sets `ImageFile.LOAD_TRUNCATED_IMAGES = True` for the whole process, so a damaged image decodes silently. | Set back to False after their modules load. `prepare` fully decodes every frame. |
| 11 | Safety | Checkpoints were loaded with `weights_only=False`. | All loads use `weights_only=True`. The numpy RNG state is stored as plain values, and class weights as floats. |
| 12 | Limit | Nothing enforced the 14 GB GPU limit. | A per-process GPU memory cap of 14 GB. The 4 GB RAM target is not enforced, because an address-space limit breaks CUDA. Peak RAM and GPU memory are logged at every checkpoint. |
| 13 | Speed | Their dataset's default of 16 open archives is slow. | 700, their own `scripts/common.sh` value. This has no effect on results. |

## Declared difference: clip edges
In training, their dataset clamps clip positions at continuity-segment edges (gaps of more than the sampling step plus 5 frames; galar_context_block.py:347-357). In the gate and in RI scoring, clips are clamped only at the ends of the exam's image list. The frozen plan says "clamped at the ends" for both. RI has no timestamps, so it has no segments, and scoring keeps the ends-only rule. This difference is stated, not corrected, and the gate is the check that it does no harm on Galar.

## Run order as enforced
shards → train → (publish checkpoint sha256) → check-cache → gate → score-ri dev → dev-report → score-ri test → warn → (publish hashes) → evaluate → analyse.

## Accepted residuals
- AF_VSOCK sockets can still be created inside the sandbox. /dev/dxg exposes the GPU driver. Nothing in the reviewed code uses vsock.
- torch, torchvision and the other installed packages were not reviewed.

## Desktop checks (our code only, before any VCEBench code runs)
Results are added below as they arrive, with dates.
- A: bubblewrap version, and a minimal sandbox start.
- B: where the venv's interpreter resolves to.
- C: the probe inside the sandbox shows no /run, no /mnt, no WSL_INTEROP and no host secrets.
- D: sklearn, pandas, PIL, torchvision and pytest import in the venv.
- E: no mm* or timm packages in the venv (otherwise more code runs at import).
- F: CUDA is available inside the sandbox.
- G: a 7z extractor is present under /usr, and its version.

### Results, 24 Dec 2026 (desktop DESKTOP-F338GKL, our code only, no VCEBench code run)
- A: bubblewrap 0.9.0; a minimal sandbox starts (ok).
- B: the venv interpreter resolves to /usr/bin/python3.12, which is visible in the sandbox.
- D: all five import (ok).
- E: timm 1.0.22 is installed and no mm* package is. VCEBench imports timm only inside functions for other backbones (UniFormerV2B, pathology_temporal.py:278; ConvNeXt V2 and others, train_galar_2d.py:1299-1422), which we never call. The `test` mode checks that timm is not loaded after their modules are imported.
- G: no 7z, 7zz or bsdtar. One install is needed before any archive is extracted: `sudo apt-get install -y 7zip`. Ubuntu 24.04's 7zip 23.01 package installs /usr/bin/7z, 7za and 7zr, not 7zz, as corrected after the re-check. The extract script accepts 7z or 7zz. The install waits for Kush.
- Source archive: the pinned zip hash in the plan and SECURITY_REVIEW.md (67b54978...df9f7) is the branch download (codeload .../zip/refs/heads/main, top folder VCEBench-main), taken while main pointed at 7f55c35. The commit-URL download (archive/7f55c35....zip) packs the same files under another top folder name and hashes to d113cc25...bf153. Both hold the same 128 files, which match vcebench_files.sha256 exactly (checked on the desktop without extracting, and here). The per-file list is the check the sandbox enforces, so either zip is accepted. Use the commit-URL zip, because it cannot move.
- Extracted source: the file check passes (128 files, none added).
- C: the probe exits 0 with all 11 safety checks true: no /run, no /mnt, empty home, no host secrets in the environment or /proc/1/environ, network blocked, /vce, /repo and /venv read-only, /work writable, no inherited file descriptors. The environment holds only HOME, LANG, LD_LIBRARY_PATH, MKL/OMP threads, PATH, PWD, PYTHONDONTWRITEBYTECODE, PYTHONNOUSERSITE and TORCH_HOME.
- F: CUDA is available inside the sandbox (torch 2.12.1+cu130, RTX 5080, a test matmul is finite).

## Follow-up fixes after the sandbox re-check (24 Dec 2026, still before any download, training or scoring)
The internal re-check at 821a30d cleared the sandbox for the `test` mode. It found these further defects, all now fixed:
- M1: save() moved last.pt to last.prev before putting the new file in place. A crash between the two moves left no last.pt, and train would then restart at step 0 with the 36 h count at zero. The previous file is now hard-linked to last.prev and last.pt is replaced in one move. train also refuses to start from step 0 if a run log or last.prev exists without last.pt.
- M2: the clean-checkout check passed when git itself failed. A git failure now refuses.
- M3: the timm test's `startswith("mm")` also matched Python's mmap module. It now checks the exact package names.
- The gate needs exactly the 60 exams of Galar 1-60, not a subset.
- score-ri refuses an existing output folder that was started with another set or cache setting.
- vcebench_extract.sh closes inherited file descriptors, as the sandbox script does.
- peak_rss_gb() misses running data workers. It is a lower bound and is not cited as evidence for the 4 GB target.
- The shards step is now one function (build_pack) with the exam list and frame count as inputs. A sandbox-only test runs it end to end on a tiny synthetic Galar (2 exams, 40 frames each). The test then passes one clip through their dataset and draws batches from their sampler, all before any real data.

## First sandbox test run (24 Dec 2026, desktop, repo a0057eb, after Kush's yes in the thread)
21 passed, 2 failed, 1 skipped (the outside-sandbox guard test, by design).
- Both failures had one cause in our sandbox. torchvision imports torch._dynamo, which calls getpass.getuser(). The sandbox has no /etc/passwd and set no USER, so the call failed with `KeyError: getpwuid(): uid not found: 1000`. The second failure (`Artifact of type=precompile already registered`) is a knock-on: the torch module was left half-imported in the same process.
- The fix is in the bwrap line: `--setenv USER sandbox --setenv LOGNAME sandbox`. getpass reads these before it reads passwd. No other change.
- No VCEBench code was edited. Afterwards, the work folder held only the copied weights, and the source files still matched the pinned list.

## Rhode Island licence and size check (24 Dec 2026, figshare API, metadata only)
- Collection 6071216 holds 18 articles, all version 1, all CC0: 17 study bundles (Study 001-025 to Study 401-424) and the authors' pre-trained model, which is not used. The data paper states CC BY 4.0, so we credit it as CC BY 4.0, which is the stricter of the two.
- Correction to the storage figure: the 17 study bundles total 127.3 GB, not about 94 GB. The 94 GB was the earlier rescoring's download of the test bundles only. This study scores the 100 development exams and the 321 test exams, which between them span all 17 bundles, so the whole 127.3 GB is needed. The total download is about 676 GB (549.0 Galar + 127.3 RI). Peak disk is unchanged at about 440 GB: RI is fetched only after training, once the Galar frames and archives are deleted.

## Which Galar labels (decided 24 Dec 2026, before any label file was opened)
Figshare v2 holds the original labels (Galar_labels_and_metadata.7z, Labels/1.csv-80.csv) and a later 20251215_Labels_Updated.zip. VCEBench's README builds from `source_labels/Labels`. Rule, fixed now: use the label set whose per-exam frame counts for exams 1-60 equal those in their split file (splits/galar_split_64_16.csv, 3,278,984 in total). The shards step now checks every exam, not only the total. Check the original set first. If it matches, it is used and the updated set is not opened. If it doesn't, the updated set's exam 1-60 files are tried, and the outcome is recorded here. Only Labels/1.csv-60.csv are ever extracted. The 61-80 files stay inside the archive.

## Sandbox test rerun (24 Dec 2026, desktop, repo fb2f6e3, Kush's "Rerun once")
23 passed, 0 failed, 1 skipped (the outside-sandbox guard test, by design), in 6.8 s. Both earlier failures pass: cached features equal full clips in FP32, and our learning-rate schedule matches theirs. The VCEBench files still match the pinned list, and the tests left nothing in the work folder.
