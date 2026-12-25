# VCEBench second-network rerun: Amendment 5 (25 December 2026)

Exploratory study; not independent patient validation or external replication. A named code defect, fixed before
any training step ran. No scientific rule changes.

## Defect

The first `train` start (25 Dec 19:35:05 UTC, repo 429fb19, after the shards ended with exit 0) stopped after
22 seconds, before step 1:

```
cap_gpu(dev) -> torch.cuda.set_per_process_memory_fraction(..., dev)
ValueError: Expected a torch.device with a specified index or an integer, but got:cuda
```

`cap_gpu` (the 14 GB GPU limit) passed `torch.device("cuda")`, which has no index; this PyTorch call needs one. The
sandbox tests run on the CPU, so they never reached the line. The same function is used by check-cache, the gate
and Rhode Island scoring, so those would have failed the same way.

## Fix

`cap_gpu` now passes `dev.index`, or `torch.cuda.current_device()` when the device has none. A test with a fake as
strict as PyTorch (it rejects anything but an integer) checks the call; with the old code that test fails.

## State when fixed

No optimiser step had run; `run/` held no checkpoint, log or `last.prev`, so training starts from step 0 as planned.
The shards are unchanged: 801 frame and 402 context shards, builder audit `ok` (60 exams, 3,278,984 frames and
targets). Before the long run, a short start-pause-resume on the GPU checks that the first checkpoint is written
and read back (the only safe pause, `touch RUN/PAUSE`), because the first automatic checkpoint comes only after
about 1.2 h.
