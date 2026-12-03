"""Generated-only contract, counterexamples and independent accounting."""
from __future__ import annotations

from collections.abc import Sequence
import hashlib
from itertools import product
import json

import pytest

from capsule_review.candidate_consolidation import (
    ConsolidationPolicy, consolidate_candidates,
)
from capsule_review.priority import METHODS, select_positions, uniform_midpoints


def policy(**changes):
    return ConsolidationPolicy(**{
        "score_threshold": .75, "max_candidate_gap": 1,
        "max_span": 6, "context_radius": 0, **changes,
    })


def test_spans_are_budget_independent_and_distinct_from_score_diverse():
    scores = [.99, .98, .97, .96, .95, .94, 0, 0, 0, .8, 0, 0]
    result = consolidate_candidates(scores, range(12), 2, policy())
    assert result.selected_positions == (0, 9)
    assert select_positions(scores, 2, "score_diverse") == [0, 4]
    assert [span.candidate_positions for span in result.spans] == [tuple(range(6)), (9,)]
    for count in (1, 3, 12):
        assert consolidate_candidates(scores, range(12), count, policy()).spans == result.spans
    assert "candidate_consolidation" not in METHODS
    with pytest.raises(ValueError, match="Unrecognized"):
        select_positions(scores, 2, "candidate_consolidation")


def test_falsifier_consolidation_can_miss_a_distinct_constructed_event():
    scores = [.9, .88, .87, .86, 0, 0, 0, 0, 0, .8, 0, 0]
    result = consolidate_candidates(scores, range(12), 3, policy(max_span=4))
    diverse = select_positions(scores, 3, "score_diverse")
    assert result.selected_positions == (0, 9, 2)
    assert diverse == [0, 3, 9]
    # These constructed references never enter the selection function. One
    # proposal may contain two different events; its representative can miss one.
    events = ({0}, {3}, {9})
    assert sum(bool(event.intersection(result.selected_positions)) for event in events) == 2
    assert sum(bool(event.intersection(diverse)) for event in events) == 3


def test_inclusive_threshold_singletons_and_bounded_long_chains():
    result = consolidate_candidates([.75, 0, .8, 0, 1], range(10, 15), 3, policy())
    assert [span.candidate_positions for span in result.spans] == [(0,), (2,), (4,)]
    assert result.selected_positions == (4, 2, 0)
    scores = [.8 if i % 2 == 0 else .1 for i in range(13)]
    result = consolidate_candidates(scores, range(13), 3,
                                    policy(max_candidate_gap=2, max_span=5))
    assert [span.candidate_positions for span in result.spans] == [(0, 2, 4), (6, 8, 10), (12,)]
    assert [span.start_reason for span in result.spans] == ["first_candidate", "span_limit", "span_limit"]
    assert result.selected_positions == (0, 6, 12)


def test_representative_is_an_actual_maximum_with_earliest_maximum_ties():
    result = consolidate_candidates([.8, .95, .95, .79], range(4), 1, policy(max_span=4))
    assert result.spans[0].candidate_positions == (0, 1, 2, 3)
    assert result.spans[0].representative_score == .95
    assert result.selected_positions == (1,)


def test_missing_source_ordinal_splits_even_across_below_threshold_positions():
    result = consolidate_candidates([.8, .1, .1, .9], [0, 1, 3, 4], 2,
                                    policy(max_candidate_gap=10, max_span=10))
    assert [span.candidate_positions for span in result.spans] == [(0,), (3,)]
    assert result.spans[1].start_reason == "source_discontinuity"
    assert result.spans[1].start_source_ordinal == 4


def test_oversubscription_reports_dropped_spans_and_earliest_ties():
    result = consolidate_candidates([.9, 0, .9, 0, .8, 0], range(6), 2,
                                    policy(max_span=1, context_radius=100))
    assert result.selected_positions == (0, 2)
    assert result.admitted_span_ids == (0, 1)
    assert result.dropped_span_ids == (2,)
    assert result.spans[2].representative_position == 4
    assert all(item.reason == "representative" for item in result.selected)


def test_context_is_deduplicated_charged_and_has_deterministic_ownership():
    result = consolidate_candidates([0, 0, .9, 0, .8, 0, 0], range(7), 5,
                                    policy(max_span=1, context_radius=2))
    assert result.selected_positions == (2, 4, 1, 3, 5)
    assert [(item.span_id, item.context_distance) for item in result.selected[2:]] == [
        (0, 1), (0, 1), (1, 1),
    ]
    assert len({item.position for item in result.selected}) == result.selected_count
    # Equal-distance context belongs to the higher-priority span, which need
    # not be the chronologically earlier span.
    reversed_scores = consolidate_candidates([0, 0, .8, 0, .9, 0, 0], range(7), 5,
                                             policy(max_span=1, context_radius=2))
    assert reversed_scores.selected_positions == (4, 2, 3, 5, 1)
    assert reversed_scores.selected[2].span_id == 1


def test_context_does_not_cross_a_source_break_and_fill_is_explicit():
    result = consolidate_candidates([0, .9, 0, 0, 0], [10, 11, 20, 21, 22], 3,
                                    policy(context_radius=100))
    assert result.selected_positions == (1, 0, 2)
    assert [item.reason for item in result.selected] == ["representative", "context", "uniform_fill"]
    assert result.selected[-1].span_id is None
    assert result.selected[-1].context_distance is None


def test_no_candidates_is_uniform_and_input_hash_binds_ordered_vectors():
    scores, ordinals = [0, .1, .2, .3, .4], [3, 4, 5, 10, 11]
    result = consolidate_candidates(scores, ordinals, 3, policy())
    assert result.selected_positions == tuple(uniform_midpoints(5, 3))
    assert not result.spans and not result.admitted_span_ids and not result.dropped_span_ids
    expected = json.dumps({"schema_version": 1, "scores": [float(s) for s in scores],
                           "source_ordinals": ordinals},
                          separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
    assert result.input_sha256 == hashlib.sha256(expected).hexdigest()
    shifted = consolidate_candidates(scores, [p + 1 for p in ordinals], 3, policy())
    changed = consolidate_candidates([0, .1, .2, .3, .5], ordinals, 3, policy())
    assert len({result.input_sha256, shifted.input_sha256, changed.input_sha256}) == 3
    assert scores == [0, .1, .2, .3, .4] and ordinals == [3, 4, 5, 10, 11]


def test_policy_roundtrip_and_result_are_explicit_json_contracts():
    config = policy(max_candidate_gap=3, context_radius=2)
    serialized = json.loads(json.dumps(config.to_dict(), allow_nan=False))
    assert ConsolidationPolicy.from_dict(serialized) == config
    result = consolidate_candidates([.9, 0, .8], [5, 6, 7], 2, config)
    payload = result.to_dict()
    assert json.loads(json.dumps(payload, allow_nan=False)) == payload
    assert payload["schema_version"] == payload["policy"]["schema_version"] == 1
    assert payload["policy"]["fill"] == "uniform_midpoints_skip_selected"
    assert payload["selected_count"] == len(payload["selected"]) == 2
    for invalid in ({**serialized, "schema_version": 2},
                    {**serialized, "schema_version": True},
                    {**serialized, "fill": "score"},
                    {**serialized, "unknown": 1},
                    {key: value for key, value in serialized.items() if key != "context"}):
        with pytest.raises(ValueError):
            ConsolidationPolicy.from_dict(invalid)


@pytest.mark.parametrize("changes", [
    {"score_threshold": value} for value in (True, "0.5", float("nan"), float("inf"), -1, 10**1000)
] + [
    {"max_candidate_gap": 0}, {"max_span": False}, {"max_span": 200_001},
    {"context_radius": -1}, {"context_radius": 1.0}, {"schema_version": 2},
])
def test_invalid_configuration_fails_closed(changes):
    with pytest.raises(ValueError):
        policy(**changes)


@pytest.mark.parametrize("scores,ordinals,count", [
    ([], [], 1), ([.9], [], 1), ([.9], [0], 0), ([.9], [0], 2),
    ([.9], [0], True), ([.9], [0], 1.0), ([.9], [-1], 1),
    ([.9], [True], 1), ([.9], [0.0], 1), ([.9, .8], [1, 1], 1),
    ([.9, .8], [1, 0], 1), ([float("nan")], [0], 1),
    ([float("inf")], [0], 1), ([True], [0], 1), ([".5"], [0], 1),
    ([10**1000], [0], 1), (None, [0], 1), ([.9], None, 1),
])
def test_invalid_vectors_or_workload_fail_closed(scores, ordinals, count):
    with pytest.raises(ValueError):
        consolidate_candidates(scores, ordinals, count, policy())


def test_invalid_shapes_or_policy_are_rejected_before_sequence_materialization():
    class LengthOnlySequence(Sequence):
        def __init__(self, length):
            self.length = length

        def __len__(self):
            return self.length

        def __getitem__(self, index):
            raise AssertionError("Rejected input must not be traversed or allocated.")

    for score_count, ordinal_count, count, config in (
        (200_001, 200_001, 1, policy()),
        (1, 2, 1, policy()),
        (1, 1, 2, policy()),
        (1, 1, 1, None),
    ):
        with pytest.raises(ValueError):
            consolidate_candidates(LengthOnlySequence(score_count),
                                   LengthOnlySequence(ordinal_count), count, config)


def test_independent_accounting_across_generated_vectors_and_all_budgets():
    """Check partition/admission bounds and brute-force all context claims.

    The context oracle enumerates every admitted-span/frame pair; it does not
    use the implementation's nearest-neighbor search or segment identifiers.
    """
    configs = (policy(max_span=1), policy(max_candidate_gap=2, max_span=3, context_radius=2))
    for n in range(1, 7):
        for scores in product((0, .8), repeat=n):
            for split in (False, True):
                ordinals = [i + (4 if split and i >= n // 2 else 0) for i in range(n)]
                for config in configs:
                    for count in range(1, n + 1):
                        result = consolidate_candidates(scores, ordinals, count, config)
                        selected = result.selected_positions
                        assert len(selected) == len(set(selected)) == count
                        assert all(0 <= p < n for p in selected)
                        eligible = [p for p, score in enumerate(scores) if score >= config.score_threshold]
                        assert [p for span in result.spans for p in span.candidate_positions] == eligible
                        for span in result.spans:
                            members = span.candidate_positions
                            assert span.end_source_ordinal - span.start_source_ordinal + 1 <= config.max_span
                            assert all(ordinals[b] - ordinals[a] <= config.max_candidate_gap
                                       for a, b in zip(members, members[1:]))
                            assert all(ordinals[p + 1] == ordinals[p] + 1
                                       for p in range(members[0], members[-1]))
                            assert span.representative_position == min(members)
                        for left, right in zip(result.spans, result.spans[1:]):
                            first, last, next_first = (left.candidate_positions[0],
                                                       left.candidate_positions[-1],
                                                       right.candidate_positions[0])
                            # The previous span cannot accept the next eligible
                            # candidate without breaking at least one bound.
                            assert (
                                any(ordinals[p + 1] != ordinals[p] + 1 for p in range(last, next_first))
                                or ordinals[next_first] - ordinals[last] > config.max_candidate_gap
                                or ordinals[next_first] - ordinals[first] + 1 > config.max_span
                            )
                        expected_rank = tuple(sorted(range(len(result.spans)), key=lambda s: (
                            -result.spans[s].representative_score,
                            result.spans[s].representative_position,
                        )))
                        assert result.admitted_span_ids == expected_rank[:count]
                        assert result.dropped_span_ids == expected_rank[count:]
                        expected = [result.spans[s].representative_position for s in expected_rank[:count]]
                        claims = []
                        for rank, span_id in enumerate(result.admitted_span_ids):
                            representative = result.spans[span_id].representative_position
                            for position in range(n):
                                low, high = sorted((position, representative))
                                distance = abs(ordinals[position] - ordinals[representative])
                                if (0 < distance <= config.context_radius
                                    and all(ordinals[p + 1] == ordinals[p] + 1 for p in range(low, high))):
                                    claims.append((distance, rank, int(position > representative), position, span_id))
                        expected_context = []
                        for distance, _, _, position, span_id in sorted(claims):
                            if len(expected) < count and position not in expected:
                                expected.append(position)
                                expected_context.append((position, span_id, distance))
                        assert [(s.position, s.span_id, s.context_distance) for s in result.selected
                                if s.reason == "context"] == expected_context
                        for anchor in uniform_midpoints(n, count):
                            if len(expected) < count and anchor not in expected:
                                expected.append(anchor)
                        assert selected == tuple(expected)
                        assert all(s.source_ordinal == ordinals[s.position] and s.score == scores[s.position]
                                   for s in result.selected)
