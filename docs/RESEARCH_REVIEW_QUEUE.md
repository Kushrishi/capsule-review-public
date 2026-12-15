# Research review queue

The review queue is a navigation aid for research. It ranks imported images by one model score label and selects exactly K of them. It is not a validated AI model and does not detect disease.

**Evidence status.** In the [locked Galar 11–20 study](../research/docs/GALAR_UNSEEN_11_20_RESULTS.md) (163,161 eligible images), score per bin's mean annotation-run recall at the 10% workload was 1.27 percentage points below uniform. The default policy is a transparent coverage heuristic, not a demonstrated improvement. The authors' 61–80 labels have not been interpreted or used for development or evaluation; an earlier archive-wide CRC check decompressed their bytes, as [disclosed](../research/docs/GALAR_RUN_COVERAGE_RESULTS.md#technical-integrity-check-correction-disclosed).

## Using the queue

Import predictions or run an installed local model, choose one model run and one score label, then enter any K from 1 to N (the default is all N). The queue lists the selected positions with their raw scores, 20 per page.

- A label can be queued only when every imported image has a prediction for it. Missing predictions are never treated as negative.
- Only `(position, score)` rows for the chosen label are read: no reference labels, notes or other runs.
- Local anatomy models store one softmax score per class per image. They classify region, not lesions. Imported blood scores from research checkpoints are uncalibrated and are not lesion probabilities.
- Opening a queue image uses normal navigation. It never bookmarks, labels, annotates or hides anything, and saved human review stays separate from predictions.
- Incomplete labels, wrong-examination runs, unknown methods, impossible K, duplicate positions and invalid scores are rejected. A constant score stream is flagged as uninformative.

## Policies

All six policies select exactly K unique positions. The first four are the policies of the locked Galar study; `unseen_evaluation.LOCKED_METHODS` keeps exactly these four.

| Policy | Rule | Note |
| --- | --- | --- |
| `score` Highest scores | Sort by score, ties by position | Selections can cluster in one run |
| `score_diverse` Score + ordinal separation | Greedy by score, suppressing positions within floor(N/(2K)); backfill by score | Heuristic, not optimal |
| `score_bin` Top score per bin (default) | Split N positions into K consecutive bins; take each bin's top score | One image per equal segment |
| `uniform` Uniform baseline | Midpoints of K chronological bins | Label-blind reference |
| `score_guarded` (experimental) | Two coordinate sweeps from uniform midpoints, moving each anchor within its cell to a higher score only if no omitted span exceeds uniform's longest | Score sum ≥ uniform's |
| `score_guarded_optimal` (experimental) | Dynamic programming over the same cells and gap bound, maximising the raw score sum | Optimal only within that cell-constrained class |

Uniform and per-bin selections are recomputed at each K and need not be nested, so separate results are not cumulative retrieval curves.

### Guarded policies

Both guarded policies start from `uniform_midpoints(N, K)` and its longest omitted span G (head and tail included). Each anchor owns a cell whose boundaries are the integer midpoints between adjacent anchors, so cells never overlap and exact K holds.

- **`score_guarded`** examines, for each anchor in a forward then a backward sweep, positions in its cell that keep both adjacent gaps ≤ G, and moves only for a strictly higher score. Every accepted move keeps the gap bound and raises the score sum, so both invariants hold by induction. Flat scores leave uniform unchanged. Cost is O(N) per sweep.
- **`score_guarded_optimal`** fixes the case where a better selection needs one anchor to lose score while another gains more. It computes `D(i, p) = score[p] + max D(i-1, q)` over feasible `q ≥ p - G - 1`, with first-cell `p ≤ G` and last-cell `N - p - 1 ≤ G`, using suffix maxima for O(N) work. Scores are compared as exact binary ratios, so there is no floating-point tie noise. Ties prefer the smallest total distance from uniform anchors, then earlier positions.

Generated example (N = 20, K = 2, G = 9; scores 0.5/0.4/0.5/0.9 at positions 5/6/15/16, zero elsewhere):

| Policy | Positions | Score sum | Longest omitted span | Worst distance to a selection |
| --- | --- | ---: | ---: | ---: |
| Uniform and `score_guarded` | `[5, 15]` | 1.0 | 9 | 5 |
| `score_guarded_optimal` | `[6, 16]` | 1.3 | 9 | 6 |

If the only positive annotations were at 5 and 15, the joint policy would miss both. Tests keep this and a 24-frame counterexample on purpose: the guarantees are about imported positions and score sums, not pathology recall, timing or safety. Neither guarded policy is part of the locked Galar comparison or has been evaluated on its outcomes. No methodological novelty is claimed; this is standard dynamic programming.

A fair next test would use previously examined development examinations only, with saved original-CNN scores and a pre-analysis plan fixing K and run semantics. It must not use the Galar 11–20 outcomes to choose or promote a policy.

## Comparing omissions at equal K

The read-only `/api/studies/{study_id}/priority-comparison` endpoint runs all six policies at the same K. For each it reports the maximum and 95th-percentile distance to the nearest selected imported position, the raw score sum and the largest unselected span, which the viewer can open without selecting or annotating it. At K = N every span is empty. It reads no annotations, outcomes or notes.

Distances count imported positions, not capture time. A small ordinal gap does not imply clinical safety when the import itself is sparse. The [Galar 10 audit](../research/docs/GALAR10_FOUR_POLICY_SOURCE_RUN_RESULTS.md) shows why reviewers should be able to inspect gaps; the feature is not tuned on those cases.

## Retrospective check (3 November)

On 3,072 source-verified original-CNN scores from six previously inspected Galar cases, six workloads were compared and a second implementation rechecked all 144 case–budget–policy results. At K = 51, highest-score retained 95 positive reference images versus 27 for uniform, but its mean worst ordinal gap was 186.8 versus 5. This is exploratory, image-level and not clinical. [Full record](../research/docs/GALAR_PRIORITY_SCORE_REPLAY.md).

## Scale

Up to 200,000 prediction rows. Selection is O(N log N) at most, computed server-side for any K. The 250-image limit of the illustrated review ZIP is an export guard, not a queue limit. There is no network inference, upload, automatic report or diagnostic threshold.

## Candidate consolidation prototype (not in the viewer)

`capsule_review.candidate_consolidation` is a separate pure function on generated score vectors. Unlike `score_diverse`, it first groups candidate positions into inspectable spans independently of K, then admits at most K span representatives and records every dropped span.

Version 1 rules, fixed by `ConsolidationPolicy` (score threshold, maximum candidate gap, maximum span, context radius, all in source ordinals):

1. Scan candidates chronologically into maximal spans within the continuity, gap and span bounds. Missing ordinals always split a span.
2. Represent each span by its top-scoring candidate; rank spans by that score and admit at most K. Remaining span IDs are returned in priority order.
3. Add context frames within the radius around admitted representatives, each frame charged once.
4. Fill any remaining budget from the K uniform midpoints, skipping selected frames.

Each selection records its reason and span, and the result binds its inputs with a canonical-JSON SHA-256 (not authentication). Tests include a counterexample where it misses an event that `score_diverse` reaches. It accepts up to 200,000 positions with O(N) memory. Integration into the viewer and project format would need a new, versioned policy and is not planned unless it adds behaviour beyond `score_diverse`. A span is a model proposal, not a lesion.

## Verification

```bash
python -m pytest -q tests/product/test_priority.py tests/product/test_priority_comparison.py \
  tests/product/test_gap_guarded.py tests/product/test_optimal_gap_guarded.py \
  tests/product/test_candidate_consolidation.py tests/research/test_unseen_galar_synthetic_end_to_end.py
python -m tests.browser.browser_guarded_optimizer
```

The guarded tests cover all 4,560 workloads for N = 1..95, exhaustive enumeration for small cases, a 200,000-position sequence, label-blind API behaviour and project save and reopen. All use generated data; private images, labels and predictions stay outside the repository.
