"""Generated-data candidate spans; no viewer integration or clinical claim.

Pure, outcome-blind prototype. Source ordinals are not timestamps. A bounded
span is a model proposal, not an independently identified event or lesion.
"""
from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import asdict, dataclass
import hashlib
import json
import math

MAX_INPUT_POSITIONS = 200_000
_RULES = {
    "partition": "maximal_chronological_prefix",
    "representative": "highest_score_then_earliest",
    "admission": "representative_score_then_earliest",
    "context": "nearest_then_span_priority_left_before_right",
    "fill": "uniform_midpoints_skip_selected",
}


def _unit_score(value: object) -> bool:
    # Range-check first so an arbitrarily large integer cannot overflow float.
    return type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value)


@dataclass(frozen=True, slots=True)
class ConsolidationPolicy:
    score_threshold: float
    max_candidate_gap: int
    max_span: int
    context_radius: int
    schema_version: int = 1

    def __post_init__(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("Unsupported consolidation policy version.")
        if not _unit_score(self.score_threshold):
            raise ValueError("Score threshold must be a finite number in [0, 1].")
        for name, minimum in (("max_candidate_gap", 1), ("max_span", 1),
                              ("context_radius", 0)):
            value = getattr(self, name)
            if type(value) is not int or not minimum <= value <= MAX_INPUT_POSITIONS:
                raise ValueError(f"{name} must be an integer in [{minimum}, {MAX_INPUT_POSITIONS}].")
        object.__setattr__(self, "score_threshold", float(self.score_threshold))

    def to_dict(self) -> dict:
        return {**asdict(self), **_RULES}

    @classmethod
    def from_dict(cls, value: dict) -> ConsolidationPolicy:
        fields = {"score_threshold", "max_candidate_gap", "max_span",
                  "context_radius", "schema_version"}
        if (type(value) is not dict or set(value) != fields | _RULES.keys()
            or any(value[name] != rule for name, rule in _RULES.items())):
            raise ValueError("Unknown consolidation policy fields or rules.")
        return cls(**{name: value[name] for name in fields})


@dataclass(frozen=True, slots=True)
class CandidateSpan:
    span_id: int
    candidate_positions: tuple[int, ...]
    start_source_ordinal: int
    end_source_ordinal: int
    representative_position: int
    representative_score: float
    start_reason: str


@dataclass(frozen=True, slots=True)
class SelectedPosition:
    position: int
    source_ordinal: int
    score: float
    reason: str
    span_id: int | None
    context_distance: int | None = None


@dataclass(frozen=True, slots=True)
class ConsolidationResult:
    policy: ConsolidationPolicy
    input_sha256: str
    input_count: int
    selected_count: int
    spans: tuple[CandidateSpan, ...]
    admitted_span_ids: tuple[int, ...]
    dropped_span_ids: tuple[int, ...]
    selected: tuple[SelectedPosition, ...]
    schema_version: int = 1

    @property
    def selected_positions(self) -> tuple[int, ...]:
        return tuple(item.position for item in self.selected)

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "policy": self.policy.to_dict(), "input_sha256": self.input_sha256,
            "input_count": self.input_count, "selected_count": self.selected_count,
            "spans": [{**asdict(span), "candidate_positions": list(span.candidate_positions)}
                      for span in self.spans],
            "admitted_span_ids": list(self.admitted_span_ids),
            "dropped_span_ids": list(self.dropped_span_ids),
            "selected": [asdict(item) for item in self.selected],
        }


def consolidate_candidates(
    scores: Sequence[float], source_ordinals: Sequence[int], selected_count: int,
    policy: ConsolidationPolicy,
) -> ConsolidationResult:
    """Return inspectable bounded proposals and exactly K unique selections.

    Gaps between supplied source ordinals split both spans and context. The
    threshold is inclusive; max_span counts both endpoints. Representatives
    precede deduplicated context, then uniform imported-position anchor fill.
    No outcome/reference input is accepted. O(N log N) work and O(N) memory.
    """
    if not isinstance(scores, Sequence) or not isinstance(source_ordinals, Sequence):
        raise ValueError("Scores and source ordinals must be sequences.")
    n = len(scores)
    if (not 1 <= n <= MAX_INPUT_POSITIONS or len(source_ordinals) != n
        or type(selected_count) is not int or not 1 <= selected_count <= n):
        raise ValueError("Input lengths and requested workload must be valid.")
    if type(policy) is not ConsolidationPolicy:
        raise ValueError("An explicit consolidation policy is required.")
    # Reject oversized/lazy sequences before allocation, then pin a snapshot.
    scores, ordinals = tuple(scores), tuple(source_ordinals)
    if len(scores) != n or len(ordinals) != n:
        raise ValueError("Input lengths changed while copying the sequences.")
    if any(not _unit_score(score) for score in scores):
        raise ValueError("Scores must be finite numbers in [0, 1].")
    if (any(type(value) is not int or value < 0 for value in ordinals)
        or any(right <= left for left, right in zip(ordinals, ordinals[1:]))):
        raise ValueError("Source ordinals must be nonnegative, unique and increasing integers.")
    values = tuple(float(score) for score in scores)
    input_bytes = json.dumps(
        {"schema_version": 1, "scores": values, "source_ordinals": ordinals},
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    input_sha256 = hashlib.sha256(input_bytes).hexdigest()
    segments = [0] * n
    for position in range(1, n):
        segments[position] = segments[position - 1] + (ordinals[position] != ordinals[position - 1] + 1)

    spans: list[CandidateSpan] = []
    members: list[int] = []
    start_reason = "first_candidate"

    def finish_span() -> None:
        representative = min(members, key=lambda p: (-values[p], p))
        spans.append(CandidateSpan(
            len(spans), tuple(members), ordinals[members[0]], ordinals[members[-1]],
            representative, values[representative], start_reason,
        ))

    for position, score in enumerate(values):
        if score < policy.score_threshold:
            continue
        reason = None
        if members:
            if segments[position] != segments[members[-1]]:
                reason = "source_discontinuity"
            elif ordinals[position] - ordinals[members[-1]] > policy.max_candidate_gap:
                reason = "candidate_gap"
            elif ordinals[position] - ordinals[members[0]] + 1 > policy.max_span:
                reason = "span_limit"
        if reason:
            finish_span()
            members = []
            start_reason = reason
        members.append(position)
    if members:
        finish_span()

    ranked = sorted(spans, key=lambda span: (-span.representative_score,
                                           span.representative_position))
    admitted = ranked[:selected_count]
    selected = [SelectedPosition(span.representative_position,
                                 ordinals[span.representative_position],
                                 span.representative_score, "representative", span.span_id)
                for span in admitted]
    chosen = {item.position for item in selected}
    if len(chosen) < selected_count and policy.context_radius:
        rank_by_position = {span.representative_position: rank for rank, span in enumerate(admitted)}
        by_segment: dict[int, list[int]] = {}
        for position in sorted(rank_by_position):
            by_segment.setdefault(segments[position], []).append(position)
        contexts = []
        for position in range(n):
            representatives = by_segment.get(segments[position], [])
            if position in chosen or not representatives:
                continue
            index = bisect_left(representatives, position)
            neighbors = representatives[max(0, index - 1):index + 1]
            representative = min(neighbors, key=lambda p: (
                abs(ordinals[p] - ordinals[position]), rank_by_position[p],
            ))
            distance = abs(ordinals[position] - ordinals[representative])
            if distance <= policy.context_radius:
                rank = rank_by_position[representative]
                contexts.append((distance, rank, int(position > representative), position))
        for distance, rank, _, position in sorted(contexts):
            if len(selected) == selected_count:
                break
            selected.append(SelectedPosition(position, ordinals[position], values[position],
                                             "context", admitted[rank].span_id, distance))
            chosen.add(position)

    for index in range(selected_count):
        if len(selected) == selected_count:
            break
        position = (2 * index + 1) * n // (2 * selected_count)
        if position not in chosen:
            selected.append(SelectedPosition(position, ordinals[position], values[position],
                                             "uniform_fill", None))
            chosen.add(position)
    if len(chosen) != selected_count or len(selected) != selected_count:
        raise AssertionError("Candidate selection did not retain exactly K unique positions.")
    return ConsolidationResult(
        policy, input_sha256, n, selected_count, tuple(spans),
        tuple(span.span_id for span in admitted),
        tuple(span.span_id for span in ranked[selected_count:]), tuple(selected),
    )
