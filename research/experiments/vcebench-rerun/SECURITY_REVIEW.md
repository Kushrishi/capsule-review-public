# VCEBench code: security and data review before any execution (24 Dec 2026)

Scope: github.com/Lottie-641/VCEBench at commit 7f55c3518497076917efb88f1dac2e734af318e7 (zip sha256 67b5497807e8df54520daaed51cf2014851238f42475a44aa42e081efefdf9f7, MIT). Read as text only (grep plus an AST scan of module-level statements); nothing was imported or run. This is an internal AI-assisted review, not an independent security audit.

## What we execute
Only these modules, imported by scripts/vcebench_rerun.py:
- vcebench/models/pathology_temporal.py (SwinTinyTCN)
- vcebench/datasets/galar_context_block.py and pathology_samplers.py, plus the vcebench/datasets package __init__, which imports the dataset modules and mmengine_galar_samplers
- tools/pipeline/train_galar_2d.py: imported only for _auto_multiclass_class_weight and, in one test, _build_optimizer_and_scheduler
- tools/data/galar_wds_builder.py and build_anchors.py, to build the training shards

Their main(), mmengine runner, eval scripts, 3-D trainer and every other model are not run.

## Findings
- **Import-time side effects:** none beyond sys.path inserts. The other module-level code is constants, optional try-imports of mmengine/mmcv/mmaction/mmpretrain (absent on the desktop, so they fall back), and registry decorators guarded by those imports. No module-level I/O or network.
- **Network:**
  - train_galar_2d.py can fetch checkpoints (torch.hub load_state_dict_from_url, huggingface_hub), but only inside functions for other backbones (Vim, timm hf_hub_id) that we never call.
  - SwinTinyTCN(pretrained=True) calls torchvision swin_t(weights=DEFAULT), which reads download.pytorch.org. The file is already cached and verified (sha256 704ceda3...147b), so the run needs no network. Training and scoring are run with the network off; see Isolation.
- **Subprocess / exec:** none in the code we run. ast.literal_eval appears only in metrics we don't call. importlib appears only in VideoMamba/Vim loaders (not used).
- **Deserialisation:**
  - torch.load with weights_only=False exists only in their own checkpoint and eval paths, which we don't call.
  - np.load runs on the shard data: allow_pickle=False explicitly in the builder, and the numpy default (False) in galar_context_block.py:316.
  - Our own resume uses torch.load(weights_only=False) only on our checkpoints, written by our loop in the run folder.
- **Filesystem writes:**
  - The builder writes only under its output_root, using temporary files then rename. build_anchors writes, and unlinks stale files, only in its out_dir.
  - Tar files are read member by member (extractfile). There is no extractall, so no path traversal.
- **Credentials and environment:** no reads of tokens, SSH, git or gh config, or home paths in the code we run. os.environ is read only for RANK/LOCAL_RANK (train_common.py:20) and for VideoMamba vendor paths (not used).
- **Dependencies:** none beyond what the existing abdomen-good env has (torch 2.12.1+cu130, torchvision 0.27.1, numpy, pandas, PIL, sklearn). Nothing is installed. Their pinned requirements (torch 2.6, mmengine and the rest) are NOT installed.

Verdict: proportionate risk for running the listed modules in an isolated, network-off process with no access to personal files or credentials.

## Data permissions, splits and leakage
- **Galar** (figshare+ article 25304616 v2): CC BY 4.0. Exams 1-60 come in six .7z files: 1-10 31.2 GB, 11-20 40.0 GB, 21-29 32.0 GB, 31-40 69.2 GB, 41-50 173.9 GB, 51-60 202.7 GB, 549.0 GB in total, each with an MD5. Labels and metadata are 0.0 GB.
  - Galar 61-80 is not downloaded, and its section labels stay unused.
  - "Noise corrected Galar dataset splits" (figshare 31065262) has no stated licence and is not used. Their builder needs it only for anomaly labels, and we call its functions with corrected_results_csv=None.
- **Rhode Island** (figshare collection 6071216): all 18 articles CC0. The data paper says CC BY 4.0, so we follow CC BY 4.0. About 94 GB.
- **Splits:** training uses Galar 1-60 only. This is enforced in code: train refuses anchors outside 1-60, and split drops 61-80.
  - Test: the 321 RI exams of the 16 Dec lock. The gate report uses the 100 RI development exams.
  - Different hospitals and different patients between Galar and RI, so no cross-dataset patient overlap route.
  - Within RI, patients can't be linked (stated limit).
- **Leakage control:** score-ri reads image order only; section folder names are read only by the unchanged evaluate step after the prediction hashes are published.

## Smallest honest download
- 549.0 GB of Galar (all of 1-60 is needed). The archives appear to hold only annotated frames: exams 1-38 are numbered in steps of 5 and 39-60 in steps of 1. So partial reads would not shrink the training set without dropping exams, and the plan keeps all 60. This is to confirm on the first archive's listing.
- Plus about 94 GB of RI, so about 643 GB in total (not 700).
- Peak disk, processing one archive at a time, largest first:
  - download, MD5, extract, then downscale every frame to 224 px with PIL Lanczos and save it as lossless PNG. Their builder then skips its resize (galar_wds_builder.py:365), so its 224-px JPEG q90 output is byte-identical to building from the originals.
  - Delete the archive and the full-size frames, then the next archive.
  - Peak is about 2 x 203 GB, plus roughly 0.45 x the earlier archives as small PNGs: about 440 GB of 813 GB free.
  - The shard build (~66 GB) then runs, and the small PNGs are deleted. RI is fetched only after training.
  - Stop if free disk falls below 100 GB.

## Corrections (Amendment 1, 24 Dec 2026)
An internal read-only check of this review found the errors below. The text above is kept as it was written. See research/docs/VCEBENCH_SECOND_NETWORK_AMENDMENT1_20261224.md for the fixes.
- **"What we execute" was incomplete.** Importing the four entry points runs 23 VCEBench modules at import time (a static import-graph count, re-checked). The list above misses:
  - vcebench/datasets/mmpretrain_galar_transforms, galar_2d, galar_base, galar_tasks and pathology_coarse_anchor;
  - every vcebench/metrics module (galar_binary_metrics, galar_multilabel_metrics, galar_video_metrics, io);
  - every vcebench/utils module (galar_schema, galar_tar_io, runtime_data, train_common).
  At module level these hold constants, loggers, optional try-imports and guarded registry decorators, apart from the side effect below.
- **"No side effects beyond sys.path inserts" was wrong.** vcebench/utils/galar_tar_io.py:16 sets `ImageFile.LOAD_TRUNCATED_IMAGES = True` for the whole process, so a damaged image would decode silently. Our code now sets it back to False after the import.
- **Environment reads were under-reported.** train_galar_2d.py also reads os.environ for checkpoint-path variables (lines 128, 165, 188, 197, 259) and for WORLD_SIZE/LOCAL_RANK (1101, 1142, 3092, 3857-3858). All of these are in functions we don't call. No credential variable is read. The sandbox now starts from an empty environment (`env -i`), so there is nothing to read anyway.
- **The .7z extraction step was not covered.** 7z handles untrusted archives. It now runs in its own sandbox (scripts/vcebench_extract.sh) after an MD5 check, and links are refused.
- **The isolation described in the plan had defects.** Code inside the writable folder, host environment visible at /proc/1/environ, added files passing the hash check, no guard against importing outside the sandbox, and SIGTERM not reaching Python. All are fixed in Amendment 1.
- **Our checkpoint loads used weights_only=False.** They now use weights_only=True.
