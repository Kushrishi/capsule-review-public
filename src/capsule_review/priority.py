"""Local, outcome-blind prioritization of complete imported prediction scores.

Scores are model outputs, NOT calibrated pathology probabilities. No source
annotations, reviewer notes, bookmarks, or original image pixels influence
selection. No database writes or automatic saved frames.
"""
from __future__ import annotations

import json
import math

from .store import Store

METHODS = ("score", "score_diverse", "score_bin", "uniform", "score_guarded",
           "score_guarded_optimal")
MAX_FRAMES = 200_000


def uniform_midpoints(length: int, selected_count: int) -> list[int]:
    """Select exactly K independently spaced ordinal imported positions."""
    if type(length) is not int or type(selected_count) is not int or not 1 <= selected_count <= length:
        raise ValueError("Review count must be within the imported image count.")
    selected = [(2 * i + 1) * length // (2 * selected_count) for i in range(selected_count)]
    if len(set(selected)) != selected_count:
        raise ValueError("Uniform midpoint selection yielded duplicate positions.")
    return selected


def gap_guarded_positions(scores: list[float], selected_count: int) -> list[int]:
    """Experimental score optimization with a *hard ordinal omission guard*.

    Start from the exactly-K uniform midpoint set. Reposition each anchor
    *within its anchor-derived disjoint chronological cell*, accepting a change
    only if its score strictly increases and its nearest selected neighbors
    would leave no skipped span longer than the uniform baseline's worst span.

    One left-to-right and one right-to-left coordinate sweep, with score and
    earliest-position tie breaks, are fixed in code (not tuned to outcomes).
    O(N) after score validation; no patient labels, notes or image pixels.

    Proof of guard: every update checks both affected adjacent gaps against
    the frozen uniform maximum, and all other gaps are unchanged. At the
    boundaries, sentinel positions -1 and N count the leading/trailing gap.
    Each accepted update strictly increases the sum of selected scores, so
    the final sum is at least that of deterministic uniform sampling.

    The guard is in *imported ordinal positions only*: it does not prove
    pathologic event coverage, elapsed time, or clinical sensitivity.
    """
    n = len(scores)
    anchors = uniform_midpoints(n, selected_count)
    if selected_count == n:
        return anchors
    bounds = [-1, *anchors, n]
    allowed_gap = max(bounds[i + 1] - bounds[i] - 1
                      for i in range(len(bounds) - 1))
    # Boundaries are derived from the *actual* uniform midpoints: for some
    # N/K ratios those midpoints do not lie in floor(i*N/K) bins. Voronoi
    # boundaries guarantee that every anchor starts inside its own cell.
    cuts = [0, *[(anchors[i - 1] + anchors[i] + 1) // 2
                 for i in range(1, selected_count)], n]
    selected = anchors.copy()
    for direction in (range(selected_count), range(selected_count - 1, -1, -1)):
        for i in direction:
            low = cuts[i]
            high = cuts[i + 1]  # exclusive
            left = selected[i - 1] if i else -1
            right = selected[i + 1] if i + 1 < selected_count else n
            # Never exceed the original uniform maximum skipped ordinal span.
            low = max(low, right - allowed_gap - 1)
            high = min(high, left + allowed_gap + 2)
            current = selected[i]
            if not low <= current < high:
                raise AssertionError("Uniform-gap-preserving swap interval is empty.")
            best = current
            for p in range(low, high):
                if scores[p] > scores[best] or (scores[p] == scores[best] and p < best):
                    best = p
            # Equal-score swaps are deliberately suppressed: on flat scores
            # the result must remain identical to the label-blind baseline.
            if scores[best] > scores[current]:
                selected[i] = best
    return sorted(selected, key=lambda p: (-scores[p], p))


def optimal_gap_guarded_positions(scores: list[float], selected_count: int) -> list[int]:
    """Maximize raw score within uniform-anchor cells and the uniform gap bound.

    Exactly one position is selected from each of the existing guard's disjoint
    cells. Dynamic programming jointly chooses all positions, including the
    leading/trailing omission constraints. This is optimal within those cells,
    NOT over every gap-constrained set and NOT for annotation or lesion recall.

    Binary float scores are scaled to exact integers with a shared power-of-two
    denominator: no quantization or floating-point accumulation changes the
    objective. Equal totals minimize summed distance from the uniform anchors;
    remaining ties choose earlier positions, from the last cell backwards.
    Flat scores therefore retain uniform. Suffix maxima give O(N) DP work and
    O(N) backpointers at fixed input precision; queue sorting is O(K log K).
    Call through select_positions for score/workload validation.
    """
    n = len(scores)
    anchors = uniform_midpoints(n, selected_count)
    if selected_count == n:
        return sorted(anchors, key=lambda p: (-scores[p], p))
    if all(score == scores[0] for score in scores):
        return anchors
    bounds = [-1, *anchors, n]
    allowed_gap = max(right - left - 1 for left, right in zip(bounds, bounds[1:]))
    cuts = [0, *[(anchors[i - 1] + anchors[i] + 1) // 2
                 for i in range(1, selected_count)], n]
    denominator = max(score.as_integer_ratio()[1] for score in scores)
    predecessor = [-1] * n
    previous = []
    for cell, anchor in enumerate(anchors):
        start, end = cuts[cell], cuts[cell + 1]
        if cell:
            # For p in this cell, its predecessor q must satisfy q >= p-G-1.
            # All previous-cell positions already satisfy q < p.
            suffix = [-1] * len(previous)
            best = -1
            for index in range(len(previous) - 1, -1, -1):
                if previous[index] is not None and (
                    best < 0 or previous[index] > previous[best]
                ):
                    best = index
                suffix[index] = best
        current = []
        for position in range(start, end):
            if cell == 0:
                prefix = (0, 0) if position <= allowed_gap else None
            else:
                low = max(cuts[cell - 1], position - allowed_gap - 1)
                index = low - cuts[cell - 1]
                best = suffix[index] if index < len(suffix) else -1
                prefix = previous[best] if best >= 0 else None
                if prefix is not None:
                    predecessor[position] = cuts[cell - 1] + best
            if prefix is None:
                current.append(None)
                continue
            numerator, divisor = scores[position].as_integer_ratio()
            current.append((prefix[0] + numerator * (denominator // divisor),
                            prefix[1] - abs(position - anchor), -position))
        previous = current
    # Uniform is feasible, so at least one reachable final state exists.
    last_start = cuts[-2]
    position = max((p for p in range(max(last_start, n - allowed_gap - 1), n)
                    if previous[p - last_start] is not None),
                   key=lambda p: previous[p - last_start])
    selected = []
    while position >= 0:
        selected.append(position)
        position = predecessor[position]
    return sorted(selected, key=lambda p: (-scores[p], p))


def select_positions(scores: list[float], selected_count: int, method: str) -> list[int]:
    """Deterministic exactly-K review queue using scores, not ground-truth.

    Score method: descending raw score. Diverse method: greedy score ranking
    suppressing nearby imported positions; fill any shortfall by score.
    Bin method: select highest score in each of K chronological bins.
    Guarded method: locally improve uniform score without increasing its
    maximum omitted imported-position span; *not evaluated on Galar*.
    Optimal guarded: jointly maximize raw score within the same anchor cells
    and gap bound. Neither guard guarantees annotation or pathology coverage.
    Uniform: independent midpoint sample, recomputed at each K.
    """
    n = len(scores)
    if not 1 <= n <= MAX_FRAMES or type(selected_count) is not int or not 1 <= selected_count <= n:
        raise ValueError("Requested review workload exceeds imported frames.")
    if method not in METHODS:
        raise ValueError("Unrecognized selection method.")
    if any(type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1
           for score in scores):
        raise ValueError("Prediction scores must be finite numbers from zero to one.")
    if method == "uniform":
        return uniform_midpoints(n, selected_count)
    if method == "score_guarded":
        return gap_guarded_positions(scores, selected_count)
    if method == "score_guarded_optimal":
        return optimal_gap_guarded_positions(scores, selected_count)

    ranked = sorted(range(n), key=lambda p: (-scores[p], p))
    if method == "score":
        return ranked[:selected_count]
    if method == "score_bin":
        result = []
        for bin_id in range(selected_count):
            start = bin_id * n // selected_count
            end = (bin_id + 1) * n // selected_count
            result.append(min(range(start, end), key=lambda p: (-scores[p], p)))
        return sorted(result, key=lambda p: (-scores[p], p))

    # Fixed and explainable, not optimized on pathology labels. Sorting
    # O(N log N), suppression O(N) total, exact K despite any score ties.
    radius = n // (2 * selected_count)
    blocked = bytearray(n)
    chosen: list[int] = []
    already = bytearray(n)
    for position in ranked:
        if not blocked[position]:
            chosen.append(position)
            already[position] = 1
            left = max(0, position - radius)
            right = min(n, position + radius + 1)
            blocked[left:right] = b"\x01" * (right - left)
        if len(chosen) == selected_count:
            return chosen
    for position in ranked:
        if not already[position]:
            chosen.append(position)
            if len(chosen) == selected_count:
                break
    if len(chosen) != selected_count or len(set(chosen)) != selected_count:
        raise ValueError("Selection did not retain the exact requested workload.")
    return chosen


def largest_unselected_span(length: int, selected: list[int]) -> dict | None:
    """Largest consecutive skipped span in imported ordinal positions, not video time.

    Returns a navigable *omission*, not evidence of pathology or original
    source-frame continuity. Ties choose the earliest skipped interval.
    """
    if (type(length) is not int or length < 1 or not selected
        or len(set(selected)) != len(selected)
        or any(type(position) is not int or position < 0 or position >= length
               for position in selected)):
        raise ValueError("Invalid review selection for omission inspection.")
    positions = [-1, *sorted(selected), length]
    best_length = 0
    best_start = 0
    best_end = -1
    for left, right in zip(positions, positions[1:]):
        count = right - left - 1
        if count > best_length:
            best_length, best_start, best_end = count, left + 1, right - 1
    if not best_length:
        return None
    return {
        "start_position": best_start,
        "end_position": best_end,
        "imported_images_not_in_queue": best_length,
        "inspect_position": best_start + (best_length - 1) // 2,
    }


def ordinal_coverage(length: int, selected: list[int]) -> dict:
    """Technical imported-position spacing; NOT source video elapsed time."""
    if (length < 1 or not selected or len(set(selected)) != len(selected)
        or not all(type(p) is int and 0 <= p < length for p in selected)):
        raise ValueError("Invalid imported-position coverage selection.")
    positions = sorted(selected)
    distances: list[int] = []
    j = 0
    for pos in range(length):
        while j + 1 < len(positions) and positions[j + 1] <= pos:
            j += 1
        distance = abs(pos - positions[j])
        if j + 1 < len(positions):
            distance = min(distance, positions[j + 1] - pos)
        distances.append(distance)
    sorted_distances = sorted(distances)
    return {
        "mean_nearest_selected_imported_positions": round(sum(distances) / length, 8),
        "p95_nearest_selected_imported_positions": sorted_distances[math.ceil(.95 * length) - 1],
        "maximum_nearest_selected_imported_positions": sorted_distances[-1],
    }


def list_prioritizable_runs(store: Store, study_id: str) -> list[dict]:
    """Only fully scored label streams are eligible for a complete queue."""
    with store.connect() as db:
        study = db.execute("SELECT frame_count FROM studies WHERE id=?", (study_id,)).fetchone()
        if study is None:
            raise LookupError("Examination not found.")
        runs = db.execute(
            "SELECT id,run_id,model_json,created_at FROM prediction_runs "
            "WHERE study_id=? ORDER BY id DESC", (study_id,)
        ).fetchall()
        result = []
        for run in runs:
            model = json.loads(run["model_json"])
            labels = [
                {
                    "name": item["label"],
                    "scored_images": item["scored_images"],
                    "complete": item["scored_images"] == study["frame_count"],
                } for item in db.execute(
                    "SELECT label, COUNT(*) AS scored_images FROM predictions "
                    "WHERE study_id=? AND run_id=? GROUP BY label ORDER BY label",
                    (study_id, run["id"])
                )
            ]
            result.append({
                "run": run["id"], "model_run_id": run["run_id"],
                "model_name": model["name"], "model_version": model["version"],
                "model_description": model.get("description", ""),
                "created_at": run["created_at"],
                "imported_images": study["frame_count"], "labels": labels,
            })
        return result


def priority_queue(store: Store, study_id: str, run: int, label: str,
                   selected_count: int, method: str, *, offset: int = 0,
                   page_size: int = 20) -> dict:
    if type(run) is not int or run <= 0 or type(label) is not str or not label or len(label) > 120:
        raise ValueError("Choose a valid installed prediction run and label.")
    if type(offset) is not int or offset < 0 or type(page_size) is not int or not 1 <= page_size <= 50:
        raise ValueError("Invalid review queue page.")
    with store.connect() as db:
        study = db.execute("SELECT frame_count FROM studies WHERE id=?", (study_id,)).fetchone()
        if study is None:
            raise LookupError("Examination not found.")
        found = db.execute(
            "SELECT id,model_json FROM prediction_runs WHERE study_id=? AND id=?",
            (study_id, run),
        ).fetchone()
        if found is None:
            raise LookupError("The selected prediction run is not part of this examination.")
        n = study["frame_count"]
        if not 1 <= n <= MAX_FRAMES or type(selected_count) is not int or not 1 <= selected_count <= n:
            raise ValueError("Review workload must be between 1 and every imported image.")
        values = db.execute(
            "SELECT position,score FROM predictions "
            "WHERE study_id=? AND run_id=? AND label=? ORDER BY position",
            (study_id, run, label),
        ).fetchall()
        if len(values) != n or any(row["position"] != position
                                   for position, row in enumerate(values)):
            raise ValueError("The prediction label lacks a score for every imported image; no gaps are treated as negative.")
        scores = [item["score"] for item in values]
    chosen = select_positions(scores, selected_count, method)
    uniform = uniform_midpoints(n, selected_count)
    return {
        "schema_version": 1, "run": run,
        "model_name": json.loads(found["model_json"])["name"],
        "label": label, "method": method, "selected_images": selected_count,
        "imported_images": n, "offset": offset,
        "items": [{"rank": rank + 1, "position": p, "score": scores[p]}
                  for rank, p in enumerate(chosen[offset:offset + page_size], start=offset)],
        "selected_score_sum": math.fsum(scores[p] for p in chosen),
        "selected_ordinal_coverage": ordinal_coverage(n, chosen),
        "largest_unselected_span": largest_unselected_span(n, chosen),
        "uniform_ordinal_coverage_at_equal_workload": ordinal_coverage(n, uniform),
        "scores_constant": min(scores) == max(scores),
        "no_reference_labels_read": True,
        "not_diagnostic": True,
        "reviewer_notes_and_selection_unchanged": True,
        "interpretation": (
            "This is a label-blind queue of previously imported model scores "
            "on imported image positions, not calibrated pathology probabilities. "
            "Chronological distance is imported-image order, not elapsed capture time. "
            "No source annotations, patient outcomes or original-video completeness "
            "are evaluated. All frames remain available; no review is saved automatically."
        ),
    }

def compare_priority_methods(store: Store, study_id: str, run: int,
                             label: str, selected_count: int) -> dict:
    """Same input/run/workload, original four plus exploratory guards, no writes.

    Deliberately reuses the public queue path so its validation, image-count
    requirements and coverage computations cannot diverge from the product.
    Aggregate raw-score sums, gaps and an optional navigable skipped ordinal
    span are returned; no reference labels, per-image predictions or saved reviews.
    """
    reports = {
        method: priority_queue(
            store, study_id, run, label, selected_count, method,
            offset=0, page_size=1
        )
        for method in METHODS
    }
    baseline = reports["uniform"]
    return {
        "schema_version": 1, "run": run, "label": label,
        "model_name": baseline["model_name"],
        "selected_images_per_method": selected_count,
        "imported_images": baseline["imported_images"],
        "methods": [
            {
                "method": method,
                "selected_score_sum": reports[method]["selected_score_sum"],
                "selected_ordinal_coverage": reports[method]["selected_ordinal_coverage"],
                "largest_unselected_span": reports[method]["largest_unselected_span"],
            }
            for method in METHODS
        ],
        "scores_constant": baseline["scores_constant"],
        "no_reference_labels_read": True,
        "not_diagnostic": True,
        "reviewer_notes_and_selection_unchanged": True,
        "interpretation": (
            "Technical omission analysis at equal imported-image workload. "
            "Distances and skipped spans refer ONLY to imported ordinal "
            "positions; not continuous-video time, pathology sensitivity or "
            "clinical risk. A skipped frame remains accessible for review."
        ),
    }
