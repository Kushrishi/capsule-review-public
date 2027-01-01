# Did the capsule reach the colon? Development plan

**31 December 2026. Written and pushed before anything below was computed.** Development only: no
claim, viewer or paper change follows from it.

## Why

A small-bowel examination is complete only if the capsule reaches the colon. In pooled studies
[10.4% do not](https://pmc.ncbi.nlm.nih.gov/articles/PMC9139699/), and the Galar authors quote
[16.5%](https://pmc.ncbi.nlm.nih.gov/articles/PMC12092661/). If software marks a colon entry that never happened, an
unfinished examination looks finished.

* Every examination in the Rhode Island collection used here has a labelled colon, so results on it, ours included,
  have never tested a recording that stops early.
* The closest study found ([Nam 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11351118/), private data) had 14 such
  recordings and was wrong on 2; it missed the colon in 1 of 58 finished ones.
* In our own test on Galar 61 to 80, four recordings never reach the colon. The model invented a colon entry in one
  (examination 62). It also missed a short stretch of real colon in one that did (examination 70). This was known before
  this plan and is part of the reason for it.

## Data

The 100 Rhode Island **development** examinations, using the image scores saved on 27 December (every 20th image,
[plan](ADAPTIVE_CUTOFF_DEV_PLAN_20261227.md)). Nothing is scored again. The other 321 examinations are not opened.

From each examination, recordings are made by cutting its end off:

| Recording | Where it stops | Truth |
| --- | --- | --- |
| **Stopped, random (decides)** | A random point of the labelled small intestine, seed 20261231 | Not reached |
| Stopped, hardest | The last small-intestine image | Not reached |
| **Finished (decides)** | Not cut | Reached |
| Finished, short colon | After the first 5% of its colon images, at least 5 scored images | Reached |

A cut recording is a stand-in. Real unfinished ones may differ: slower, dirtier, or blocked by a narrowing.

## Answers compared

1. **Present tool:** reached if the best ordered path has any colon.
2. **Smoothing:** the closest study's idea on our scores. Smooth each class with a Gaussian of standard deviation 128
   images; reached if any smoothed image is colon. This is our reading of their description, not their code.
3. **Three answers: reached, not reached, can't tell.** Evidence E is the log score of the best path that has colon
   minus the best path that has none, per image of 5% of the recording. Reached if E is above a high mark, not reached if
   below a low mark. For each held-out examination the marks come from the other 99: the high mark is the lowest that
   lets at most 2% of their random stops through, and the low mark the highest that calls at most 1% of their finished
   recordings "not reached". If the low mark is above the high mark, both become their midpoint.

## Rules fixed now

* **Is there a problem?** The present tool or smoothing says "reached" on at least 5 of the 100 random stops. **If
  neither does, stop:** the question is already answered well enough, and that is the result.
* **Does the three-answer rule earn a locked test?** All of: at most 3 of 100 random stops called reached; at most 2 of
  100 finished called not reached; "can't tell" on at most 10 of 100 of each; and at most 10 of 100 hardest stops called
  reached. Miss one and it does not go forward. There is no second rule on these data.
* If it passes, marks from all 100 are fixed and one locked test on the 321 is written, with its own bar, before those are
  opened for this question. Their images and labels have been used for other questions, so that test would be new for the
  question, not for the data.

Also reported, deciding nothing: the same with the changed-colour and soft images.

## Second part: can a reader settle each crossing in a few looks?

This does not depend on the first part. For each crossing the reader is shown one image and says stomach, small
intestine or colon. The labels play the reader, so **a perfect reader is assumed** and this counts looks, not accuracy.

* **With the model:** show the scored images just before and just after the proposed crossing. If both are as proposed,
  finish. Otherwise keep the part that must hold the crossing and show the middle of what the model thinks is left:
  half its own belief (path score per image of 5% of the recording), half the typical positions in the other 99.
* **Without the model:** the same search from the typical positions only.
* A crossing is settled when neighbouring scored images are on either side of it. Images are 20 apart here, so the last
  20 images (up to 5 looks more for each crossing) are left out of both counts.
* **Pass:** at least 40% fewer looks on average, and 95 of 100 examinations settled within 14 looks for both crossings.
  Miss it, and ship plain halving.

## Amendment 1 (31 December 2026, before anything was computed)

The scores saved on 27 December are not on the machine this runs on. They are remade with
[`stopped_recording_score.py`](../../scripts/stopped_recording_score.py): the same 100 development examinations, every
20th image, the same checkpoint and preparation, run with PyTorch instead of ONNX Runtime. Before judging, they must
match the recorded check at the 2.2 cut-off (10 large misses, 8 caught, 20 of 90 others flagged) to within 1, 1 and 2.
If they do not, stop. "Nothing is scored again" above no longer holds; no other rule changes.

## Amendment 2 (31 December 2026, before any result was seen)

The remade scores match the recorded check exactly: 10 large misses, 8 caught, 20 of 90 others flagged. Judging then
stopped with an error and wrote nothing. Examinations 349 and 352 have only 16 and 11 colon images, and taking every 20th
image skips all of them, so their "finished" recordings hold no colon to find. This was found from the labels alone.

Both are left out of both parts, which leaves 98. The limits written as counts stay the same counts, now out of 98; "95 of
100 within 14 looks" becomes at least 95%. Leaving out the two shortest colons makes the finished recordings slightly
easier. A locked test must score every image, so that a short colon is not skipped.

## Result (31 December 2026)

Run once at commit 9e6470b. Numbers: [`result.json`](../experiments/stopped-recording-dev/result.json).

**First part: stop. On these exams the present tool rarely invents a colon, so there is no locked test.**

| Said "reached", of 98 | Present tool | Smoothing | Three-answer rule |
| --- | ---: | ---: | ---: |
| **Stopped at a random point (decides)** | **1** (95% interval 0.2% to 5.6%) | **1** | 1 |
| Stopped at the last small-intestine image | 33 | 22 | 23 |
| Finished | 98 | 97 | 98 |
| Finished, short colon | 98 | 96 | 96 |

* The plan needed 5 of the random stops to be wrong before calling this a problem. There was 1.
* The three-answer rule also missed its own bar: 23 of the hardest stops were called reached, and 10 were allowed. On the
  original images it never said "can't tell", so it added nothing.
* Reported, deciding nothing: on soft images the present tool said "reached" on 28 of the random stops and smoothing on 50.
  With the other colour it was 2 and 3. These are simulations.
* A cut recording is not a real unfinished one. In our German test the tool was wrong on 1 of 4 real ones, which is too few
  to say whether real ones are harder.

**Second part: passes, narrowly on one of its two marks.**

| Looks to settle both crossings | With the model | Typical positions only |
| --- | ---: | ---: |
| Mean | **7.9** | 15.1 |
| Median | 7.5 | 15 |
| Most | 18 | 20 |

That is 48% fewer looks (bar 40%), and 95 of 98 exams were settled within 14 looks (96.9%, bar 95%). Going from 20 images
down to the exact one could take up to 5 more looks for each crossing, with or without the model. The reader is assumed to be perfect, so this is a reason to
offer the check in the viewer, not evidence that the position is more accurate or that reading is faster.

## Amendment 3 (31 December 2026, before the viewer's version was counted)

The viewer now has the reader check. It differs from the version counted above in one way: where that one used the typical
positions of the other development exams, the viewer uses an even spread, so no position taken from labels is shipped.
It also takes "can't tell", which moves on to an image further away.

[`reader_check_eval.py`](../../scripts/reader_check_eval.py) runs the viewer's own code once on the same 98 exams, against
the same search without the model and with the same two marks: at least 40% fewer looks, and at least 95% of exams within
14. If it misses either, no number of looks is quoted for the viewer. Reported, deciding nothing: the same with one image
in ten answered "can't tell" at random.

### Result of amendment 3

Run once at commit c0e5ec9. **The viewer's version passes both marks, the second with no exam to spare.** Numbers:
[`reader_check.json`](../experiments/stopped-recording-dev/reader_check.json).

| Looks to settle both crossings, 98 exams | Viewer | Without the model |
| --- | ---: | ---: |
| Mean | **7.8** | 15.1 |
| Most | 19 | 20 |
| Settled within 14 | 94 | 37 |

With one image in ten answered "can't tell", the mean was 8.5 looks, 90 exams were settled within 14, and 24 were left
with one or two places open. All of this assumes a reader who is never wrong and stops at the nearest scored image, one in
every 20. Finding the exact image can take up to 5 more looks for each crossing.
