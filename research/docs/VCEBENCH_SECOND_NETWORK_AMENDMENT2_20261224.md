# VCEBench second-network plan: Amendment 2 (24 Dec 2026)

Amends the [plan](VCEBENCH_SECOND_NETWORK_PLAN_20261224.md) and [Amendment 1](VCEBENCH_SECOND_NETWORK_AMENDMENT1_20261224.md). Written after the first Galar archive (exams 51-60) was downloaded, and before any frame, label or exam was extracted, opened or processed. Nothing about outcomes, thresholds, sampling, training or scoring changes.

## Changes (data preparation only)
- **Extract named members only.** scripts/vcebench_extract.sh takes optional member names, so the labels archive is extracted as Labels/1.csv to Labels/60.csv only. The 61-80 files stay inside the archive, never written to disk.
- **check-labels.** Our own count, before any frame work. It counts the unique annotated frames per exam in 1.csv-60.csv and compares them with VCEBench's split file. It reads the frame column only. This applies the label-set rule of Amendment 1 early. The shards step repeats the same check through their loader.
- **Parallel downscaling.** prepare takes --workers, so several processes share the same per-frame operation (RGB, 224 Lanczos, lossless PNG). It also refuses an exam with no extracted folder, and it checks that the prepared file names equal the extracted ones before writing the manifest. A test shows that 1 and 3 workers give byte-identical manifests.

## Order per archive
1. Check the MD5.
2. Extract in the sandbox.
3. Prepare in the sandbox, at low priority.
4. Check each exam's manifest count.
5. Delete the archive and the full-size frames.
6. Start the next archive. Free disk is checked before each step, against the 100 GB floor.
