# Candidate consolidation: generated-data core, version 1

`capsule_review.candidate_consolidation` is an experimental pure function for
generated score/ordinal vectors. It is **not a viewer selector, portable-project
format extension, clinical method, or evaluated improvement**. It reads no
images, reference labels, reviewer decisions, database, or files. Existing
selectors and frozen research pipelines are unchanged.

## What differs from `score_diverse`

`score_diverse` ranks every frame and suppresses a neighborhood whose radius
depends on N/K, then fills by score. This prototype first partitions eligible
model positions into inspectable spans **independently of K**. It records every
span, why it starts, its actual candidate members, its representative, and
whether the image budget admits that representative. A span is a model proposal,
not evidence of a unique lesion. Neither method guarantees event retention.

## Versioned contract

`ConsolidationPolicy` requires an inclusive score threshold, maximum distance
between consecutive candidate source ordinals, maximum inclusive span length,
and context radius. Distances are source ordinals, **not seconds**. Supplied
ordinals must be nonnegative, unique and increasing; every supplied position
must have a finite score in [0, 1]. Missing ordinals split continuity, even when
the configured candidate gap would otherwise permit a join. Below-threshold
positions present in the source may be bridged within the configured bounds.

Version 1 fixes these rules; changing them requires a new version:

1. Scan candidates chronologically into maximal prefixes satisfying continuity,
   candidate-gap and inclusive-span bounds. A singleton is eligible. If several
   bounds fail, the recorded start reason prefers source discontinuity, then
   candidate gap, then span limit.
2. Represent each span by its highest-scoring candidate, with earliest-position
   ties. Rank spans by that representative score, then earliest representative.
   Admit at most K representatives. Return the remaining span IDs explicitly in
   priority order; no context or fill can hide this oversubscription.
3. Assign each remaining frame to its nearest admitted representative in the
   same continuous source segment, with span-priority ties. Within the radius,
   consider context by distance, then span priority, then left before right.
   A frame is charged once, including when context neighborhoods overlap.
4. Fill any residual budget from the K uniform midpoint anchors over **imported
   positions**, in chronological order, skipping already selected frames.
   There are K distinct anchors, so they always suffice. This fill order does
   not make the combined queue uniform or give it a maximum-omission guarantee.

All representatives precede context and fill in the returned queue. Every
selection records its position, source ordinal, score, reason, and owning span
where applicable. The result has its own schema version, includes the complete
policy, and binds the supplied vectors with a canonical-JSON SHA-256. That hash
is not authentication of a model, image source, patient identity, or timestamp.
`policy.to_dict()` / `from_dict()` reject unknown versions/rules/fields. The
result's `to_dict()` produces JSON-compatible output; there is no result import
endpoint or integration with project format version 1 in this milestone.

```python
from capsule_review.candidate_consolidation import (
    ConsolidationPolicy, consolidate_candidates,
)

result = consolidate_candidates(
    [.99, .98, .97, .96, .95, .94, 0, 0, 0, .8, 0, 0],
    list(range(12)),
    selected_count=2,
    policy=ConsolidationPolicy(
        score_threshold=.75, max_candidate_gap=1,
        max_span=6, context_radius=0,
    ),
)
assert result.selected_positions == (0, 9)
```

## Verification and limits

Tests use only generated numbers. They include a distinguishing case and a
counterexample where this prototype misses a constructed event that
`score_diverse` reaches. Independent accounting checks exact K, candidate
partitioning, admission/drop completeness, context provenance, source breaks,
and policy bounds across generated inputs and budgets. The tests establish
software behavior, **not clinical sensitivity, novelty, or reader-time savings**.

The implementation accepts at most 200,000 supplied positions, uses O(N) memory,
and O(N log N) worst-case work. This is a vector-core limit, not a claim that the
viewer or project packaging supports complete recordings of that size. Model
identity verification, persisted project configuration, viewer explanations,
external reference qualification and clinical evaluation remain separate work.
