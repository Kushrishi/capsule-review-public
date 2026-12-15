# Amendment 1 to the Galar 61–80 short-event lock: frame stride

**15 December 2026. Committed before any Galar 61–80 image, filename or label
is opened.** It adds one rule to the [stage 1 lock](GALAR_61_80_SHORT_EVENT_LOCK_20261215.md)
and changes nothing else in it.

## Why

The development labels show two publication strides. Examinations 1–38 list
every fifth video frame (frame numbers divisible by 5). Examinations 39–60 list
every frame: in `39.csv` through `60.csv` at least 99.99% of consecutive frame
differences are 1. The locked evaluation code (`parse_corrected_source_rows`)
accepts only the +5 stride and would refuse a stride-1 examination. Run lengths
in images would also mean five times less time at stride 1, so the 1–5 run
stratum would not be comparable across examinations.

This was found from development labels only. The stride of 61–80 is not known.

## Rule

For each test examination, before scoring, from the frame identifiers alone
(the amendment A1 eligibility step already reads them, without outcomes):

1. If at least 95% of consecutive published frame differences are 5, the
   examination is used unchanged.
2. If at least 95% are 1, only frames whose number is divisible by 5 are kept.
   This reproduces the convention of examinations 1–38. The unchanged locked
   code is then applied to that stream.
3. Otherwise the examination fails a technical gate. It is reported, with its
   stride counts, and left out of every endpoint.

The same rule is applied to development examinations 39–60 when they are used
to estimate run-level performance during development.
