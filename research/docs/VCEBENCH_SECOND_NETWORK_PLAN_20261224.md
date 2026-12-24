# Frozen plan: does the Capsule warning rank a second network's large misses? (plus a same-data localisation comparison)

Status: frozen 24 Dec 2026 (drafts v1-v3 and the review notes are kept in project files). The plan is frozen when it is committed, with all code, to capsule-review-public, before any dataset download, any training and any Rhode Island (RI) scoring (run order step 1). Kush's standing safeguards apply.

This is a further exploratory use of the 321 RI test exams. Their 16 Dec lock said no second attempt at the locked question; this is a new question, not a retry, and every result is exploratory and post hoc (the RI labels have been seen).

## What is being tested
- Our training of VCEBench's Swin-Tiny TCN with its published recipe (Luo et al. 2026, arXiv 2612.21658; code github.com/Lottie-641/VCEBench, MIT, commit 7f55c35, zip sha256 67b54978...f9f7). It is trained on the same Galar exams 1-60 as our model and applied once to the 321 RI test exams. It is not their released model (those weights have no stated licence and are not used).
- Same exams, not the same images or sampling. Ours used only image numbers divisible by 5, with balanced sampling; theirs uses every released annotated image. So no difference can be put down to architecture alone.
- Both networks saw the same 60 exams. The result concerns a second network, not other training data, sites or new patients.
- One training run, so seed-to-seed variation is not shown.

## Q1 (lead): does the locked κ rank the new network's large misses better than chance on these exams?
- κ is computed exactly as locked from the new model's 3-class log-probabilities. Softmax is taken over their 5 classes, the first three (mouth, esophagus, stomach) are summed, and the log is taken with the locked floor. It then goes through our frozen ordered decoder. A large miss is defined against the new model's own crossings (more than 5% of the recording from the labels' best split).
- Primary: AUROC of low κ for the new model's large misses. 95% percentile interval from 10,000 exam-level bootstrap draws, stratified by miss, seed 20261224.
  - Lower bound > 0.5: "ranked this second network's large misses better than chance on these exams".
  - Interval includes 0.5: "not shown".
  - Upper bound < 0.5: "worse than chance".
  - A pass does NOT show transfer to new patients, sites or training data. With about 35 misses, an AUROC near 0.60 can pass.
- Secondary: the frozen cut-off 2.2 against the locked bars (catch ≥ 2/3, flag ≤ 1/3 of others), with Wilson intervals. 2.2 was chosen on Galar 1-60 and 100 other RI exams for our network. No cause is pre-assigned if it fails.
- Always reported beside the primary:
  - (a) entropy near the crossings on the new model, computed by the frozen entropy() and near() of scripts/position_warning_baselines.py unchanged, on the new model's 3-class log-probabilities and its own crossings, with the paired DeLong AUROC difference against κ (two-sided 95% interval);
  - (b) overlap between its large misses and our 35;
  - (c) the AUROC of OUR locked κ for the new model's misses;
  - (d) descriptively, the new κ's AUROC without the exams where both networks miss.
  - If (c) is about as high as the primary, say the result may reflect exam difficulty rather than the warning reading the new network.
- Miss counts:
  - Fewer than 15: counts only, with neither the AUROC verdict nor the 2.2 pass/fail.
  - 15-24: the verdict is given, labelled low precision.
  - The 15 threshold was set from Galar figures, not from our RI rate (35/321), which was already known.
- Prediction: our Galar out-of-fold rate was 15/60 (25%). VCEBench's Swin-Tiny TCN had 78% of matched boundary segments within 100 frames on Galar. At ≥ 12.5% (about 40 expected), P(<15) < 0.001 (Poisson).

## Q2: same-data localisation
- Primary metric: per-exam share of images placed correctly (esophagus with stomach), mean over the 321 exams. Difference = ours (97.3%) minus theirs; paired exam-level percentile bootstrap, 10,000 draws, seed 20261225.
- Rules, applied in this order:
  1. CI excludes 0 and its far end is beyond 1 point: "ours higher" or "theirs higher".
  2. CI wholly within ±1.0 point: "no meaningful difference (within 1 point)".
  3. Otherwise: "no difference shown".
- Secondary: large-miss counts and median absolute crossing error (% of recording). B-Acc@100 is dropped (not defined for RI's variable rate).

## Interval unit
RI patients cannot be linked, so a patient-level interval is impossible. Intervals are by exam, with the paper's caveat that they may be too narrow.

## Method (fixed)
- Model: Swin-Tiny TCN (config galar_section_class2_swin_tiny_tcn_8x4_224_ce). TCN hidden 512, dropout 0.2.
- Starting weights: torchvision Swin_T_Weights.IMAGENET1K_V1 (swin_t-704ceda3.pth, sha256 704ceda373461b0a224fcdddd75cd2a5e9f8064512ed47adbddef7f343fd147b). Torchvision is BSD-3; ImageNet terms may apply to the weights. The trained weights will not be released without a separate licence check.
- Excluded: DINOv3 (custom Meta licence) and ConvNeXt V2 FCMAE (CC BY-NC).
- Training data: every released annotated image of Galar 1-60 (3,278,984). Exams 1-38 are numbered in steps of 5, a numbering gap; exams 39-60 are step 1 and give 83.9% of clips. Images are resized to 224 (Lanczos) and saved as JPEG q90 4:2:0, as in their builder.
- Clips: 8 positions at offsets [-16,-12,-8,-4,0,4,8,12] in the list of released images, clamped at the ends (their RELATIVE_OFFSETS, galar_wds_builder.py:46).
- Recipe: cross-entropy with automatic class weights (0.1-20); AdamW lr 1e-4, betas (0.9, 0.999), weight decay 0.05. Augmentation: random horizontal flip p=0.5, drawn ONCE PER CLIP and applied to all 8 images (galar_context_block.py:424-429, training split with pre-resized input), then ImageNet normalisation; no crop. Used unchanged.
- Schedule: two passes = 102,469 optimiser steps at effective batch 64; 4,465 warm-up steps, then cosine to 0; seed 0.
- Final checkpoint, declared: they select on best validation macro-F1; we use the final checkpoint so that no data is used for selection.
- Deviations, all declared:
  - (a) Micro-batch 16 with 4-step gradient accumulation, each micro-batch loss divided by 4. BatchNorm then sees 16 clips, as in their four-GPU runs (no SyncBatchNorm); only running statistics differ.
  - (b) bf16 autocast. Their trainer runs FP32 and has no autocast. The 98 clips/s timing was in bf16, and FP32 would likely exceed the 36 h budget. The fidelity gate below is the check on this.
  - (c) Our own single-GPU loop, because their main() and config loading require mmengine (train_galar_2d.py:3757-3763, 490-492) and they have no accumulation. The loop imports their model, dataset, sampler and loss unchanged, with config values in a committed file. Unit tests cover class weights, learning rate at steps 0, 4,465 and the last step, and sample order.
  - (d) Our own resume, saving model, optimiser, scheduler, sampler position and all RNG states every 6,405 steps (1/16). A test checks that an interrupted run gives the same sample order. Every restart is logged. (Their AUTO_RESUME restarts the permutation.)
  - (e) RI inference: the same offsets in RI's image list, clamped. RI has a variable frame rate and no timestamps. RI images get the same resize and JPEG step. Inference precision is FP32 (TF32 off) for the fidelity gate and for RI scoring alike. Backbone features are cached once per image, after an FP32 equality check on 1,000 Galar 1-60 clips (max abs logit difference < 1e-3, same argmax). The check runs on Galar 1-60 clips. If it fails, full clips are scored without the cache (about 8x the backbone work, roughly 10-12 h).
- Dependency: (c) imports their code. If that step stays blocked by auto mode, the code is not copied in to work around it; the question goes to Kush.

## Run order
1. Commit the plan and all code, tested on synthetic data.
2. Train (Galar 1-60).
3. Publish the checkpoint sha256.
4. Stop gate (implementation defects only). The final checkpoint, in eval mode through the full scoring path (FP32, cached features), is run on Galar 1-60, the exams it was trained on. This is in-sample and says nothing about accuracy on new exams. Pass = mean decoded 3-class agreement ≥ 0.90 AND above the fixed guess computed on the same 60 exams. Galar's fixed guess was 68.3% (exams 11-20) and 72.7% (the 20-exam test) in the GUT_POSITION records, so 0.90 is well above a fixed guess, and a working network should be far higher in-sample. Fail = Rhode Island is not scored (the scorer refuses), and the failure is reported. Retraining is allowed only for a named, recorded code defect. Galar 61-80 is NOT used: its section labels have never been used or looked at (AGENTS.md; GALAR_61_80_SHORT_EVENT_RESULTS.md).
4b. The 100 RI development exams (research/experiments/rhode-island-position; already inspected, disjoint from the 321) are scored and evaluated by the unchanged rhode_island_position.py evaluate. They run before the 321 and are always reported, but they set no pass mark. If the model is not above that script's fixed guess there (0.844 on these exams; our model 0.977), first look for a defect in the RI input path and fix only a named, recorded defect. If none is found, score the 321 anyway and report both.
5. Score RI without reading the section labels.
6. Publish the sha256 of the predictions and κ.
7. Evaluate once, using the existing warn/evaluate split.
- Interrupted scoring resumes only unfinished archives.
- Nothing is retrained, rescored or re-specified after step 7; later errors are reported beside the original.
- If training passes 36 h summed over restarts: stop, do not score RI, and report it.

## Cost (measured on random tensors, bf16, data loading excluded)
- Training: 98.4 clips/s at micro-batch 16, 9.6 GB. 102,469 x 64 = 6.56M clips, about 18.5 h of GPU time; budget 18-26 h.
- RI inference: backbone at 2,264 images/s, about 1-4 h end to end.
- Galar download time: measured on the first archive and added before step 2.

## Approval, security review and isolation
- Kush approved the study in principle on 24 Dec 2026, limited to commit 7f55c35 and this objective, with safeguards: respect safety checks; a proportionate security review; isolated least-privilege execution; dataset permissions, splits and leakage verified; the smallest download; TrueMargin priority; checkpoint and resume; exploratory status.
- Security review (text only, before any execution): research/experiments/vcebench-rerun/SECURITY_REVIEW.md. Findings: no import-time side effects, no subprocess, no network on the paths we run, no unsafe deserialisation of downloaded data, writes confined to output folders. No new packages.
- Every step that imports their code runs through scripts/vcebench_sandbox.sh, a bubblewrap sandbox:
  - no network namespace interface (loopback only, down);
  - no home directory (tmpfs), no /mnt (Windows drives hidden), no ~/.config/gh or ~/.claude;
  - read-only venv, VCEBench copy and our repo; read-write work folder only;
  - GPU through /dev/dxg and /usr/lib/wsl;
  - the VCEBench files are checked against research/experiments/vcebench-rerun/vcebench_files.sha256, and the Swin-T weights against their sha256, before each run.
- The three unit tests that import their code run in an equivalent sandbox (or in the cloud container) only after the review is checked.
- Pause and resume: create PAUSE in the run folder, or send SIGTERM. The current optimiser step finishes, a full checkpoint (model, optimiser, scheduler, step, RNG) is written, and the run exits. The same command resumes with the identical sample order (tested). Paused time is not counted toward the 36 h limit.
- Resources: one GPU job at ≤14 GB, 4 CPU threads, ≤4 GB RAM target. TrueMargin's pancreas work keeps priority for GPU, network and disk. Slots are agreed with that thread before the download and before training.

## Storage (smallest honest figures)
- Download: Galar 1-60 = six .7z files, 549.0 GB (all 60 exams are needed; the archives appear to hold only annotated frames, to confirm on the first listing). Plus RI about 94 GB, so about 643 GB. Galar 61-80 is not downloaded.
- Processing: one archive at a time, largest first.
  - Download, check the MD5, extract, and check image counts against the labels.
  - Downscale every frame to 224 px with PIL Lanczos (after RGB conversion) and save it as lossless PNG (`vcebench_rerun.py prepare`, with a sha256 manifest per exam). Their builder then skips its own resize (galar_wds_builder.py:365), so its JPEG q90 4:2:0 output is identical to building from the originals.
  - Delete the archive and the full-size frames, then the next archive.
- Peak disk: about 440 GB of 810 GB free. The 224-px PNGs (~0.45 of the archive size) are deleted after the shard build (~66 GB). RI is fetched after training. Stop if free disk falls below 100 GB.
- Extraction needs a 7z reader. If none is on the workstation, that one tool is asked for before the download.
- Only aggregates and checksums leave the workstation for project files and public Git; no images, labels or per-exam scores.
- Licences: Galar CC BY 4.0. RI: all 18 figshare articles of collection 6071216 state CC0, while the data paper (PMC9537421) states CC BY 4.0, so CC BY 4.0 is followed. The "Noise corrected Galar dataset splits" (figshare 31065262, no stated licence) are not used.
