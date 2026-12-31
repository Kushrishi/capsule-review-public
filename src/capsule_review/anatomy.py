"""Reviewer-marked anatomical landmarks, section image counts and queue placement.

Capsule reading software normally records where the capsule enters the
stomach, small bowel and colon, because transit and small-bowel completeness
are standard report fields and small-bowel scores use tertiles. This module
derives the same structure from landmarks the *reviewer* saves, stored as
reserved reviewer labels. Using the existing label field means landmarks are
kept by every project format and review history with no format change.

Counts are imported-image positions, not acquisition time: capsules capture at
fixed or adaptive rates and imports may be subsampled. Nothing here marks a
landmark: an imported gut-position model can only suggest where to look, and
reference labels are read only when explicitly requested.
"""
from __future__ import annotations

import json
import math

from .priority import METHODS, select_positions
from .store import Store

# Ordered boundaries. Keys match the Galar annotation columns so a reviewer's
# landmark can be compared with the dataset reference when asked.
LANDMARKS = (
    ("z-line", "Landmark: Z-line"),
    ("pylorus", "Landmark: pylorus"),
    ("ileocecal valve", "Landmark: ileocaecal valve"),
)
LANDMARK_LABELS = {label: key for key, label in LANDMARKS}
# Section index i spans from boundary i-1 (inclusive) to boundary i (exclusive).
SECTIONS = ("before Z-line", "stomach", "small bowel", "colon")
REFERENCE_SECTIONS = ("esophagus", "stomach", "small intestine", "colon")
# Score labels written by scripts/gut_position.py, in the order a capsule passes them.
POSITION_LABELS = ("gut position: upper tract", "gut position: small intestine", "gut position: colon")
# The doubt warning was tested for these weights only, with this window and cut-off fixed first:
# research/docs/GUT_POSITION_WARNING_2_RESULTS.md
TESTED_POSITION_WEIGHTS = "814a30e8c99c4a3afd60289760bc19552845bbeaf23385ebcb0822da9cf6feb3"
DOUBT_WINDOW, DOUBT_CUTOFF = .05, 2.2
# Crossings a gut-position model can suggest, as indexes into its ordered pair.
CHECKED_CROSSINGS = {"pylorus": 0, "ileocecal valve": 1}


def reviewer_landmarks(store: Store, study_id: str) -> tuple[dict, list[str]]:
    """Saved landmark positions; duplicates and order errors are reported, not guessed."""
    found: dict[str, list[int]] = {key: [] for key, _ in LANDMARKS}
    with store.connect() as db:
        rows = db.execute(
            f"SELECT position,label FROM reviews WHERE study_id=? AND label IN "
            f"({','.join('?' * len(LANDMARK_LABELS))}) ORDER BY position",
            (study_id, *LANDMARK_LABELS),
        ).fetchall()
    for row in rows:
        found[LANDMARK_LABELS[row["label"]]].append(row["position"])
    problems = [f"{key} is marked on {len(v)} images; keep one."
                for key, v in found.items() if len(v) > 1]
    single = {key: v[0] for key, v in found.items() if len(v) == 1}
    marked = [single[key] for key, _ in LANDMARKS if key in single]
    if marked != sorted(marked):
        problems.append("Landmarks are out of anatomical order (Z-line, pylorus, ileocaecal valve).")
    return single, problems


def ordered_crossings(probabilities: list[tuple[float, float, float]]) -> tuple[int, int]:
    """First small-bowel and first colon position of the most probable ordered path.

    Either place may be missing: the small bowel can start at 0, and the colon at
    the end of the examination (never reached).
    """
    logs = [[math.log(max(p, 1e-6)) for p in row] for row in probabilities]
    enter = leave = 0.0            # gain so far from each crossing being later
    best_enter, first = 0.0, 0
    best, answer = 0.0, (0, 0)
    for position, (upper, small, colon) in enumerate(logs, 1):
        enter += upper - small
        leave += small - colon
        if enter > best_enter:
            best_enter, first = enter, position
        if best_enter + leave > best:
            best, answer = best_enter + leave, (first, position)
    return answer


def crossing_certainty(probabilities: list[tuple[float, float, float]]) -> float:
    """Log score lost, per image of one window, when a crossing must move by more than a window. Low is unsure."""
    enter, leave = _cumulative(probabilities)
    width = max(1, int(DOUBT_WINDOW * len(probabilities)))

    def best(avoid: int | None = None, centre: int = 0) -> float:
        top = answer = -math.inf
        for position, (first, second) in enumerate(zip(enter, leave)):
            near = abs(position - centre) <= width
            if not (avoid == 0 and near):
                top = max(top, first)
            if not (avoid == 1 and near):
                answer = max(answer, top + second)
        return answer

    found = ordered_crossings(probabilities)
    return (best() - max(best(which, centre) for which, centre in enumerate(found))) / width


def _cumulative(probabilities: list[tuple[float, float, float]]) -> tuple[list[float], list[float]]:
    """Gain of each crossing being at every place from 0 to the end of the examination."""
    enter, leave = [0.0], [0.0]
    for row in probabilities:
        upper, small, colon = (math.log(max(p, 1e-6)) for p in row)
        enter.append(enter[-1] + upper - small)
        leave.append(leave[-1] + small - colon)
    return enter, leave


def crossing_belief(probabilities: list[tuple[float, float, float]], which: int) -> list[float]:
    """How likely each place 0..n is for one crossing: half the model's view, half an even spread.

    The even half keeps a confident wrong model from hiding the true place.
    """
    n = len(probabilities)
    enter, leave = _cumulative(probabilities)
    if which == 0:
        value, best = leave, -math.inf
        for position in range(n, -1, -1):
            best = max(best, leave[position])
            value[position] = enter[position] + best
    else:
        value, best = leave, -math.inf
        for position in range(n + 1):
            best = max(best, enter[position])
            value[position] = leave[position] + best
    width, top = max(1, int(DOUBT_WINDOW * n)), max(value)
    belief = [math.exp((v - top) / width) for v in value]
    total = sum(belief)
    return [.5 * b / total + .5 / (n + 1) for b in belief]


def next_look(belief: list[float], suggested: int, answers: dict[int, bool | None]) -> dict:
    """The next image to show, from the reader's answers so far.

    An answer is True when the image is before the crossing, False when it is past it and None for
    "can't tell". The two images either side of the suggestion come first. If they do not settle it,
    each look splits what is left in half by belief. "Can't tell" moves on to an image further away.
    Only answers move the ends, so a wrong suggestion costs looks and cannot decide the result.
    """
    low = max((p + 1 for p, before in answers.items() if before is True), default=0)
    high = min((p for p, before in answers.items() if before is False), default=len(belief) - 1)
    if low > high:
        raise ValueError("The answers are out of order: an image past the crossing comes before one ahead of it.")
    state = {"look": None, "settled": low == high, "low": low, "high": high}
    if low == high:
        return state
    for position in (suggested - 1, suggested):
        if low <= position < high and position not in answers:
            return state | {"look": position}
    half, target = sum(belief[low:high + 1]) / 2, low
    for target in range(low, high):
        half -= belief[target]
        if half <= 0:
            break
    unclear = [p for p, before in answers.items() if before is None and low <= p < high]
    for apart in ((high - low) // 20, 0):
        for step in range(high - low):
            for position in (target - step, target + step):
                if low <= position < high and all(abs(position - p) > apart for p in unclear):
                    return state | {"look": position}
    return state                                   # every image left was "can't tell"


def crossing_check(store: Store, study_id: str, landmark: str, answers: list[tuple[int, str]]) -> dict:
    """One step of the reader's check of a suggested crossing. Reads scores and saves nothing."""
    which = CHECKED_CROSSINGS[landmark]
    found = _position_scores(store, study_id)
    if found is None:
        raise LookupError("No gut position scores for this examination.")
    rows = found[1]
    if any(position >= len(rows) for position, _ in answers):
        raise ValueError("An answer is for an image outside this examination.")
    before = ("upper",) if which == 0 else ("upper", "small")
    known = {p: None if place == "unclear" else place in before for p, place in answers}
    return {"landmark": landmark, "imported_images": len(rows), "looks": len(known),
            **next_look(crossing_belief(rows, which), ordered_crossings(rows)[which], known)}


def _position_scores(store: Store, study_id: str) -> tuple[dict, list[tuple[float, float, float]]] | None:
    """The newest run that scores all three places on every image, with its scores in order."""
    with store.connect() as db:
        n = db.execute("SELECT frame_count FROM studies WHERE id=?", (study_id,)).fetchone()["frame_count"]
        marks = ",".join("?" * len(POSITION_LABELS))
        run = db.execute(
            f"SELECT r.id,r.model_json FROM prediction_runs r WHERE r.study_id=? AND "
            f"(SELECT COUNT(*) FROM predictions p WHERE p.run_id=r.id AND p.label IN ({marks}))=? "
            "ORDER BY r.id DESC LIMIT 1", (study_id, *POSITION_LABELS, 3 * n)).fetchone()
        if run is None:
            return None
        scores = {label: [r["score"] for r in db.execute(
            "SELECT score FROM predictions WHERE run_id=? AND label=? ORDER BY position",
            (run["id"], label))] for label in POSITION_LABELS}
    return run, list(zip(*(scores[label] for label in POSITION_LABELS)))


def suggested_landmarks(store: Store, study_id: str) -> dict | None:
    """Crossings from the newest run that scores all three places on every image."""
    scored = _position_scores(store, study_id)
    if scored is None:
        return None
    run, rows = scored
    n, (pylorus, valve) = len(rows), ordered_crossings(rows)
    with store.connect() as db:
        index = {r["position"]: r["source_index"] for r in db.execute(
            "SELECT position,source_index FROM frames WHERE study_id=? AND position IN (?,?)",
            (study_id, pylorus, valve))}
    model = json.loads(run["model_json"])
    # A crossing at either end of the examination is no crossing.
    found = {"pylorus": pylorus if 0 < pylorus < n else None,
             "ileocecal valve": valve if 0 < valve < n else None}
    tested = model.get("weights_sha256") == TESTED_POSITION_WEIGHTS
    return {"run": run["id"], "model": model["name"], "version": model["version"],
            # None: no tested warning exists for this model. False never means the suggestions are right.
            "unsure": crossing_certainty(rows) < DOUBT_CUTOFF if tested else None,
            "suggestions": [{"landmark": key, "position": position, "source_index": index.get(position)}
                            for key, position in found.items()],
            "interpretation": "Model suggestions for where to look. They can be badly wrong. "
                              "Only a landmark the reviewer marks is used in counts."}


def section_of(position: int, boundaries: list[int | None]) -> int | None:
    """Section index for a position, or None when unmarked boundaries leave it ambiguous."""
    low, high = 0, len(boundaries)
    for index, boundary in enumerate(boundaries):
        if boundary is None:
            continue
        if position < boundary:
            high = min(high, index)
        else:
            low = max(low, index + 1)
    return low if low == high else None


def _sections(n: int, boundaries: list[int | None]) -> list[dict]:
    result = []
    for index, name in enumerate(SECTIONS):
        start = 0 if index == 0 else boundaries[index - 1]
        end = n if index == len(boundaries) else boundaries[index]
        if start is None or end is None:
            result.append({"section": name, "start_position": start, "end_position": end,
                           "imported_images": None})
        else:
            result.append({"section": name, "start_position": start, "end_position": end,
                           "imported_images": end - start, "fraction": round((end - start) / n, 6)})
    return result


def small_bowel_tertiles(boundaries: list[int | None]) -> list[dict] | None:
    pylorus, valve = boundaries[1], boundaries[2]
    if pylorus is None or valve is None or valve - pylorus < 3:
        return None
    length = valve - pylorus
    cuts = [pylorus + length * k // 3 for k in range(4)]
    return [{"tertile": k + 1, "start_position": cuts[k], "end_position": cuts[k + 1]}
            for k in range(3)]


def _reference(store: Store, study_id: str) -> dict:
    """First reference-positive image per landmark and positive counts per section."""
    first: dict[str, int | None] = {key: None for key, _ in LANDMARKS}
    counts = {name: 0 for name in REFERENCE_SECTIONS}
    labelled = False
    with store.connect() as db:
        for row in db.execute("SELECT position,reference_labels FROM frames WHERE study_id=? "
                              "ORDER BY position", (study_id,)):
            labels = json.loads(row["reference_labels"])
            if labels:
                labelled = True
            for key in first:
                if first[key] is None and labels.get(key) == "1":
                    first[key] = row["position"]
            for name in counts:
                if labels.get(name) == "1":
                    counts[name] += 1
    return {"reference_labels_present": labelled, "first_positive_position": first,
            "section_positive_images": counts,
            "interpretation": "Dataset source annotations, not a verified anatomical truth."}


def anatomy_summary(store: Store, study_id: str, *, run: int | None = None,
                    label: str | None = None, selected_count: int | None = None,
                    include_reference: bool = False) -> dict:
    study = store.study(study_id)
    if study is None:
        raise LookupError("Examination not found.")
    n = study["frame_count"]
    marks, problems = reviewer_landmarks(store, study_id)
    boundaries = [marks.get(key) for key, _ in LANDMARKS]
    with store.connect() as db:
        index = {r["position"]: r["source_index"] for r in db.execute(
            "SELECT position,source_index FROM frames WHERE study_id=? AND position IN "
            f"({','.join('?' * len(marks))})", (study_id, *marks.values()))} if marks else {}
    landmarks = [{"landmark": key, "label": text, "position": marks.get(key),
                  "source_index": index.get(marks.get(key))} for key, text in LANDMARKS]
    valid = not problems
    pylorus, valve = boundaries[1], boundaries[2]
    result = {
        "schema_version": 1,
        "imported_images": n,
        "landmarks": landmarks,
        "problems": problems,
        "sections": _sections(n, boundaries) if valid else [],
        "gastric_images": (pylorus - boundaries[0]) if valid and None not in boundaries[:2] else None,
        "small_bowel_images": (valve - pylorus) if valid and None not in (pylorus, valve) else None,
        "colon_reached_by_reviewer": valve is not None if valid else None,
        "small_bowel_tertiles": small_bowel_tertiles(boundaries) if valid else None,
        "interpretation": (
            "Reviewer-marked landmarks. Counts are imported images, not minutes: "
            "capture rates vary and imports may be subsampled. Tertiles split "
            "small-bowel images equally, which matches time thirds only at a fixed frame rate."
        ),
    }
    suggested = suggested_landmarks(store, study_id)
    if suggested is not None:
        result["suggested"] = suggested
    if run is not None and label is not None and selected_count is not None:
        result["queue_placement"] = queue_placement(
            store, study_id, run, label, selected_count, boundaries if valid else None)
    if include_reference:
        result["reference"] = _reference(store, study_id)
    return result


def queue_placement(store: Store, study_id: str, run: int, label: str,
                    selected_count: int, boundaries: list[int | None] | None) -> dict:
    """Where each equal-size queue spends its images, by reviewer-marked section."""
    with store.connect() as db:
        frame_count = db.execute("SELECT frame_count FROM studies WHERE id=?",
                                 (study_id,)).fetchone()["frame_count"]
        scores = {r["position"]: r["score"] for r in db.execute(
            "SELECT position,score FROM predictions WHERE study_id=? AND run_id=? AND label=?",
            (study_id, run, label))}
    if len(scores) != frame_count:
        raise ValueError("Queue placement needs a score for every imported image.")
    if not 1 <= selected_count <= frame_count:
        raise ValueError("Requested review workload exceeds imported frames.")
    ordered = [scores[p] for p in range(frame_count)]
    methods = []
    for method in METHODS:
        chosen = sorted(select_positions(ordered, selected_count, method))
        counts: dict[str, int] = {name: 0 for name in SECTIONS}
        unplaced = 0
        for position in chosen:
            section = section_of(position, boundaries) if boundaries else None
            if section is None:
                unplaced += 1
            else:
                counts[SECTIONS[section]] += 1
        entry = {"method": method, "selected_by_section": counts, "unplaced": unplaced}
        if boundaries and boundaries[1] is not None and boundaries[2] is not None:
            entry["largest_unselected_small_bowel_span"] = _largest_gap(
                boundaries[1], boundaries[2], chosen)
        methods.append(entry)
    return {"run": run, "label": label, "selected_images_per_method": selected_count,
            "methods": methods,
            "interpretation": "Images selected per reviewer-marked section; "
                              "not pathology coverage or clinical completeness."}


def _largest_gap(start: int, end: int, chosen: list[int]) -> int:
    """Longest run of small-bowel positions [start, end) without a selected image."""
    inside = [p for p in chosen if start <= p < end]
    edges = [start - 1, *inside, end]
    return max(b - a - 1 for a, b in zip(edges, edges[1:]))
