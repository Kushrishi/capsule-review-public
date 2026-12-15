# GPU device diagnostics (generated data only)

Two utilities check that the CR-SP-01 spatial models (a ResNet-50 two-output classifier and a Faster R-CNN ResNet-50-FPN-v2 three-class detector) build, train for one step, and reload identically on a GPU. They use generated images only, take no data arguments, and cannot authorise or start the scientific six-fit study. Study seeds (19, 37, 73), data and selection protocol are unchanged; diagnostic seed 19 is generated-only.

No device has been qualified yet. The development host had no NVIDIA device, a CPU-only Torch build and no bubblewrap network namespace; those are recorded failures, not measurements. No Mac runner has measured MPS memory, throughput or operator support.

## What each run checks

Both diagnostics use the production `build_pair`, `make_optimizer`, `update` and uncensored `frame_scores`, with generated 576² float32 images, physical microbatch 1 and effective batch 16. Targets include positive, empty, dual-class and repeated boxes. Encoder BatchNorm stays frozen.

A run passes only if every gradient and parameter is finite, both optimizer groups change, evaluation repeats, and a fresh checkpoint reload matches. A nonzero exit means failed or incomplete. No weights are downloaded: the default encoder is randomly initialised, which checks architecture and operators, not ImageNet initialisation. To check that too, pass `--encoder` with the preserved official checkpoint; `load_pair` accepts only SHA-256 `11ad3fa62ca79e40addfd354a8ec4b7c75143b3038b8d2a807fbc68deab379ca`. Temporary checkpoints are deleted; JSON reports and logs remain.

## Linux CUDA (`capsule_review.cuda_qualification`)

Before any model work, the wrapper checks isolation with the same NVIDIA device bindings as the workers: forbidden-file reads, output overlap, symlinks, parent stdin and a live host-local HTTP canary. An isolation failure stops the run; there is no unisolated fallback. CI runs the no-GPU canary, which proves CPU-host isolation only.

Each arm runs in two fresh isolated processes, one warm-up plus one timed update each (8 generated updates across 4 workers). Tensor hashes, losses and scores must agree exactly across replicas. Workers require `CUBLAS_WORKSPACE_CONFIG=:4096:8`, strict deterministic algorithms, cuDNN benchmarking off and TF32 off, and record GPU, driver, library versions, timings and allocator peaks.

Run on one dedicated Linux GPU VM with public code only, after compute is approved. No private archive or cloud drive is mounted. The VM needs NVIDIA devices, bubblewrap and unprivileged namespaces; a container that denies namespaces fails. Candidate runtime: Ubuntu 24.04, Python 3.12, Torch 2.14.1 and Torchvision 0.29.1 CUDA 12.6 wheels, one 48 GB A40 or A6000.

```sh
sudo apt-get install -y bubblewrap python3.12-venv git
python3.12 -m venv /opt/capsule-venv && . /opt/capsule-venv/bin/activate
python -m pip install torch==2.14.1 torchvision==0.29.1 --index-url https://download.pytorch.org/whl/cu126
git clone https://github.com/Kushrishi/capsule-review-public.git /opt/capsule-review && cd /opt/capsule-review
git rev-parse HEAD > /tmp/capsule-cuda-revision.txt
python -m pip install -e '.[dev,spatial]' && python -m pip freeze > /tmp/capsule-cuda-environment.txt
CAPSULE_REQUIRE_ISOLATION=1 python -m pytest -q tests/research/test_spatial_executor_security.py tests/research/test_cuda_qualification.py
python -m capsule_review.cuda_qualification --output /tmp/capsule-cuda-qualification --timeout 1800
```

The total limit is 1,800 seconds with no retries. Set a provider-side termination watchdog before starting, since shell shutdown does not stop billing, and export reports and hashes before destroying the instance. Provider options and prices checked on 16 November 2026 are in this file's Git history; nothing was purchased.

## Apple Silicon MPS (`capsule_review.mps_diagnostic`)

Use native arm64 Python 3.12 in a fresh virtual environment:

```sh
git clone https://github.com/Kushrishi/capsule-review-public.git && cd capsule-review-public
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install torch==2.14.1 torchvision==0.29.1 && python -m pip install -e '.[spatial]'
python -m capsule_review.mps_diagnostic --output /tmp/capsule-mps-check
```

The default is one effective update per arm, with reload tolerance rtol 1e-4 and atol 1e-5. The launcher forces `PYTORCH_ENABLE_MPS_FALLBACK=0` and fast math off, so unsupported operations fail instead of silently running on CPU; NMS and ROIAlign backward are probed separately.

After compatibility passes, a bounded benchmark on AC power:

```sh
python -m capsule_review.mps_diagnostic --benchmark --warmup 1 --updates 2 --timeout 900 --output /tmp/capsule-mps-benchmark
```

It runs one excluded warm-up and two measured updates per arm, with a 900-second limit per arm (at most 2 warm-ups, 4 updates and 1,800 seconds). Metal memory is sampled every 20 ms and process RSS comes from the OS; these overlap in unified memory and must not be added. Timings include diagnostic checks and exclude image decoding, so no six-fit duration is inferred.

`--device cpu` runs the same harness on Linux, labelled CPU; it cannot establish MPS compatibility. A real macOS executor would also need isolation equivalent to Linux bubblewrap, which this diagnostic does not provide.

References: [PyTorch wheel pairs](https://pytorch.org/get-started/previous-versions/), [MPS environment controls](https://docs.pytorch.org/docs/2.15/mps_environment_variables.html), [MPS timing and memory](https://docs.pytorch.org/docs/2.15/mps.html).
