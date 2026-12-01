"""Generated-only exact optimization and live review-workflow acceptance."""
from fractions import Fraction
from itertools import combinations
import io
import math
import random

from PIL import Image
import pytest

from capsule_review.importer import import_sources
from capsule_review.priority import select_positions, uniform_midpoints


METHOD = "score_guarded_optimal"


def gap(n, positions):
    ordered = [-1, *sorted(positions), n]
    return max(b - a - 1 for a, b in zip(ordered, ordered[1:]))


def exact_sum(scores, positions):
    return sum((Fraction(scores[p]) for p in positions), Fraction())


def exhaustive_oracle(scores, k):
    """Enumerate all subsets, independently of the DP transition algorithm."""
    n = len(scores)
    anchors = uniform_midpoints(n, k)
    cuts = [0, *[(a + b + 1) // 2 for a, b in zip(anchors, anchors[1:])], n]
    allowed = gap(n, anchors)
    feasible = [
        positions for positions in combinations(range(n), k)
        if all(cuts[i] <= p < cuts[i + 1] for i, p in enumerate(positions))
        and gap(n, positions) <= allowed
    ]
    chosen = max(feasible, key=lambda positions: (
        exact_sum(scores, positions),
        -sum(abs(p - a) for p, a in zip(positions, anchors)),
        tuple(-p for p in reversed(positions)),
    ))
    return sorted(chosen, key=lambda p: (-scores[p], p))


def test_exact_result_and_ties_match_exhaustive_subset_oracle():
    rng = random.Random(20261201)
    for n in range(1, 11):
        cases = [
            [0.5] * n,
            [rng.choice((0, 0.25, 0.5, 1)) for _ in range(n)],
            [rng.random() for _ in range(n)],
            [rng.choice((0.0, math.ulp(0.0), 2 ** -54, 1.0)) for _ in range(n)],
        ]
        for scores in cases:
            for k in range(1, n + 1):
                actual = select_positions(scores, k, METHOD)
                assert actual == exhaustive_oracle(scores, k)
                assert actual == select_positions(scores, k, METHOD)


def joint_move_scores():
    scores = [0.0] * 20
    for position, score in ((5, 0.5), (6, 0.4), (15, 0.5), (16, 0.9)):
        scores[position] = score
    return scores


def test_joint_move_escapes_the_existing_coordinate_local_optimum():
    scores = joint_move_scores()
    uniform = uniform_midpoints(20, 2)
    greedy = select_positions(scores, 2, "score_guarded")
    joint = select_positions(scores, 2, METHOD)
    assert uniform == greedy == [5, 15]
    assert joint == [16, 6]  # Output is ranked by unchanged raw scores.
    assert math.fsum(scores[p] for p in greedy) == 1.0
    assert math.fsum(scores[p] for p in joint) == 1.3
    assert gap(20, joint) == gap(20, uniform) == 9


def test_larger_score_objective_can_lose_every_generated_positive_annotation():
    scores = joint_move_scores()
    # These invented evaluation labels never enter either selector.
    positives = {5, 15}
    uniform = uniform_midpoints(20, 2)
    joint = select_positions(scores, 2, METHOD)
    assert positives == set(uniform)
    assert not positives.intersection(joint)
    assert exact_sum(scores, joint) > exact_sum(scores, uniform)
    assert gap(20, joint) == gap(20, uniform)


def test_optimum_is_only_within_anchor_cells_not_all_gap_constrained_sets():
    scores = [0.0] * 10
    scores[3], scores[5], scores[8] = 0.9, 0.8, 0.7
    actual = select_positions(scores, 3, METHOD)
    outside_cell_class = [3, 5, 8]
    assert gap(10, outside_cell_class) <= gap(10, uniform_midpoints(10, 3))
    assert exact_sum(scores, outside_cell_class) > exact_sum(scores, actual)
    assert sorted(actual) == [1, 5, 8]


def test_subnormal_score_gain_is_not_lost_to_float_accumulation():
    scores = [0.0] * 20
    scores[6], scores[15] = math.ulp(0.0), 1.0
    uniform = uniform_midpoints(20, 2)
    actual = select_positions(scores, 2, METHOD)
    assert actual == [15, 6]
    assert sum(scores[p] for p in uniform) == sum(scores[p] for p in actual)
    assert exact_sum(scores, actual) > exact_sum(scores, uniform)


def test_all_small_workloads_preserve_constraints_and_dominate_old_guard():
    rng = random.Random(117)
    for n in range(1, 96):
        scores = [rng.randrange(19) / 18 for _ in range(n)]
        for k in range(1, n + 1):
            uniform = uniform_midpoints(n, k)
            old = select_positions(scores, k, "score_guarded")
            actual = select_positions(scores, k, METHOD)
            assert len(actual) == len(set(actual)) == k
            assert gap(n, actual) <= gap(n, uniform)
            assert exact_sum(scores, actual) >= exact_sum(scores, uniform)
            assert exact_sum(scores, actual) >= exact_sum(scores, old)
            assert actual == sorted(actual, key=lambda p: (-scores[p], p))


@pytest.mark.parametrize("n,k", [(1, 1), (4, 3), (24, 6), (101, 51), (102, 101)])
def test_flat_scores_keep_the_uniform_anchors(n, k):
    assert select_positions([0.5] * n, k, METHOD) == uniform_midpoints(n, k)


@pytest.mark.parametrize("scores,k", [
    ([], 1), ([0.1, 0.2], 0), ([0.1, 0.2], 3), ([0.1, 0.2], True),
    ([0.1, float("nan")], 1), ([0.1, float("inf")], 1),
    ([-0.01, 0.3], 1), ([1.01, 0.3], 1), ([True, 0.5], 1), (["0.1"], 1),
])
def test_invalid_inputs_are_rejected(scores, k):
    with pytest.raises(ValueError):
        select_positions(scores, k, METHOD)


def test_two_hundred_thousand_position_sequence():
    n, k = 200_000, 20_000
    scores = [((p * 37) % 101) / 100 for p in range(n)]
    actual = select_positions(scores, k, METHOD)
    uniform = uniform_midpoints(n, k)
    old = select_positions(scores, k, "score_guarded")
    assert len(actual) == len(set(actual)) == k
    assert gap(n, actual) <= gap(n, uniform)
    assert math.fsum(scores[p] for p in actual) >= math.fsum(scores[p] for p in old)


def test_live_queue_comparison_and_portable_project_reproduce_joint_method(app, client, headers):
    sources = []
    for p in range(20):
        output = io.BytesIO()
        Image.new("RGB", (16, 16), (p * 10, 30, 60)).save(output, "PNG")
        sources.append((f"generated_{p:04d}.png", output.getvalue()))
    study = import_sources(app.state.store, sources, title="Generated joint-selection example",
                           source="Generated software fixture", synthetic=True)
    base = f"/api/studies/{study['id']}"
    frames = client.get(base + "/manifest").json()["frames"]
    scores = joint_move_scores()
    posted = client.post(base + "/predictions", headers=headers, json={
        "schema_version": 1, "study_id": study["id"],
        "model": {"name": "Generated joint-score fixture", "version": "1", "run_id": "joint-fixture"},
        "predictions": [{"position": p, "image_sha256": frame["source_sha256"],
                         "label": "generated", "score": scores[p]} for p, frame in enumerate(frames)],
    })
    assert posted.status_code == 201, posted.text
    recipe = {"run": posted.json()["run_id"], "label": "generated", "selected_count": 2, "method": METHOD}
    response = client.get(base + "/priority", params=recipe)
    assert response.status_code == 200, response.text
    queue = response.json()
    assert [item["position"] for item in queue["items"]] == [16, 6]
    assert queue["selected_score_sum"] == 1.3
    assert queue["no_reference_labels_read"] and queue["reviewer_notes_and_selection_unchanged"]
    with app.state.store.connect() as db:
        db.execute("UPDATE frames SET reference_labels=? WHERE study_id=? AND position=5",
                   ('{"generated-hidden-positive": "1"}', study["id"]))
    assert client.get(base + "/priority", params=recipe).json() == queue
    assert client.get(base + "/saved").json() == []
    comparison = client.get(base + "/priority-comparison", params={k: v for k, v in recipe.items() if k != "method"})
    assert comparison.status_code == 200, comparison.text
    methods = {row["method"]: row for row in comparison.json()["methods"]}
    assert methods[METHOD]["selected_score_sum"] == 1.3
    assert methods["score_guarded"]["selected_score_sum"] == 1.0
    assert methods[METHOD]["largest_unselected_span"]["imported_images_not_in_queue"] == 9
    saved = client.post(base + "/project", headers=headers, json={"queue": recipe})
    assert saved.status_code == 200, saved.text
    files = {"file": ("generated.capsule-project.zip", saved.content, "application/zip")}
    inspected = client.post("/api/projects/inspect", headers=headers, files=files)
    assert inspected.status_code == 200, inspected.text
    reopened = client.post("/api/projects/open", headers=headers, files=files,
                           data={"expected_sha256": inspected.json()["sha256"]})
    assert reopened.status_code == 201, reopened.text
    restored = reopened.json()
    assert restored["queue"]["method"] == METHOD
    assert restored["queue"]["run"] != recipe["run"]
    again = client.get(f"/api/studies/{restored['study']['id']}/priority", params=restored["queue"])
    assert again.status_code == 200, again.text
    assert [item["position"] for item in again.json()["items"]] == [16, 6]
    assert again.json()["selected_score_sum"] == 1.3
