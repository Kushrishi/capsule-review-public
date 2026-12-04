"""Independent transfer-input checks using generated score ZIPs only."""
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from independent_representation_transfer_audit import extract_rows, verify


def generated_archives(tmp_path, changed_model=None, changed_logits=None, complete=False):
    pairs = [{"exam": exam, "run_id": 0, "run_length": 1,
              "positive_index": 1, "negative_index": 0} for exam in (23, 25, 29, 30)]
    if complete:
        pairs = []
        for exam, count in zip((23, 25, 29, 30), (23, 20, 11, 15)):
            for run_id in range(count):
                index = len(pairs)
                pairs.append({"exam": exam, "run_id": run_id, "run_length": 1 if index < 21 else 2,
                              "positive_index": 2 * index + 1, "negative_index": 2 * index})
    indices = sorted({p[k] for p in pairs for k in ("positive_index", "negative_index")})
    nested = io.BytesIO()
    modern_path = tmp_path / "generated-predictions.zip"
    with zipfile.ZipFile(nested, "w") as old, zipfile.ZipFile(modern_path, "w") as modern:
        for model, archive in (("cnn", old), ("mobilenet", modern)):
            for exam in (23, 25, 29, 30):
                for seed in (17, 29, 43):
                    for arm in ("classification", "ranking"):
                        logits = [[0.0, float(i % 2)] for i in indices]
                        if (model, exam, seed, arm) == (changed_model, 23, 17, "classification"):
                            logits = changed_logits
                        if model == "cnn":
                            label = "local_ranking" if arm == "ranking" else arm
                            name = f"fits/{exam}/{label}-seed{seed}-logits.json"
                        else:
                            name = f"predictions/fold{exam}-seed{seed}-{arm}-scores.json"
                        archive.writestr(name, json.dumps({"endpoint_indices": indices, "logits": logits}))
    foundation = tmp_path / "generated-foundation.zip"
    with zipfile.ZipFile(foundation, "w") as archive:
        archive.writestr("foundation/support-manifest-private.json", json.dumps({"pairs": pairs}))
        archive.writestr("frozen-packages/Short_Event_Support_Preoutcome_Evidence_20261109.zip",
                         nested.getvalue())
    return foundation, modern_path


def test_finite_inputs_replay_each_generated_model_cell(tmp_path):
    rows = extract_rows(*generated_archives(tmp_path))
    assert len(rows) == 48 * 4
    assert all(row["success"] for row in rows)
    assert {row["model"] for row in rows} == {"cnn", "mobilenet"}


@pytest.mark.parametrize("model", ["cnn", "mobilenet"])
@pytest.mark.parametrize("logits", [
    [[0.0, 0.0], [0.0, float("nan")]],
    [[0.0, 0.0], [0.0, float("inf")]],
    [[0.0, 0.0], [0.0, float("-inf")]],
    [[0.0, 0.0], [-1e308, 1e308]],  # finite inputs, overflowing class margin
    [[0.0, -1e308], [0.0, 1e308]],  # finite margins, overflowing pair difference
], ids=["nan", "infinity", "negative-infinity", "margin-overflow", "pair-overflow"])
def test_nonfinite_scores_never_become_ordering_decisions(tmp_path, model, logits):
    with pytest.raises(ValueError, match="finite"):
        extract_rows(*generated_archives(tmp_path, model, logits))


def generated_published_counts(run_count):
    published = {"objective_results": {}, "seed_consensus": {}, "objective_decision_agreement": {}}
    for model in ("cnn", "mobilenet"):
        for arm in ("classification", "ranking"):
            tag = model + "_" + arm
            published["objective_results"][tag] = {
                "training_in_sample_pair_ordering_pct": 100,
                "heldout_run_weighted_ordering_pct": 100,
                "heldout_equal_exam_seed_macro_pct": 100,
            }
            published["seed_consensus"][tag] = {
                "all_three_correct": run_count, "all_three_wrong": 0, "mixed_seed_decisions": 0,
            }
        published["objective_decision_agreement"][model] = {
            "identical_decisions": 3 * run_count, "ranking_only_correct": 0,
            "classification_only_correct": 0, "decisions_compared": 3 * run_count,
        }
    return published


def test_complete_generated_population_has_measured_coverage(tmp_path):
    rows = extract_rows(*generated_archives(tmp_path, complete=True))
    report = verify(rows, generated_published_counts(69))
    assert len(rows) == 48 * 69
    assert report["verified"] is True
    assert report["distinct_short_runs"] == len({r["run_key"] for r in rows}) == 69
    assert report["replayed_model_pair_cells"] == 48


def test_matching_aggregates_for_four_runs_cannot_claim_sixty_nine(tmp_path):
    rows = extract_rows(*generated_archives(tmp_path))
    with pytest.raises(ValueError, match="frozen 69-run population"):
        verify(rows, generated_published_counts(4))


@pytest.mark.parametrize("case,message", (
    ("missing_training", "Incomplete.*coverage"),
    ("missing_heldout", "Incomplete.*coverage"),
    ("missing_cell", "Incomplete.*coverage"),
    ("duplicate_training", "Duplicate source run"),
    ("duplicate_heldout", "Duplicate source run"),
    ("wrong_exam_counts", "frozen 69-run population"),
    ("wrong_seed", "Invalid replay record schema"),
    ("wrong_run_key", "Invalid replay record schema"),
    ("numeric_success", "Invalid replay record schema"),
    ("inconsistent_singleton", "Inconsistent source run length"),
    ("wrong_singleton_count", "frozen 21-singleton population"),
))
def test_incomplete_or_invalid_replay_roster_is_rejected(tmp_path, case, message):
    rows = extract_rows(*generated_archives(tmp_path, complete=True))
    training = next(i for i, row in enumerate(rows) if row["exam"] != row["pair_exam"])
    heldout = next(i for i, row in enumerate(rows) if row["exam"] == row["pair_exam"])
    if case in ("missing_training", "missing_heldout"):
        rows.pop(training if case == "missing_training" else heldout)
    elif case == "missing_cell":
        rows = [r for r in rows if (r["model"], r["arm"], r["exam"], r["seed"])
                != ("cnn", "classification", 23, 17)]
    elif case in ("duplicate_training", "duplicate_heldout"):
        rows.append(dict(rows[training if case == "duplicate_training" else heldout]))
    elif case == "wrong_exam_counts":
        for row in rows:
            if row["run_key"] == (23, 22):
                row.update(pair_exam=25, run_key=(25, 99))
    elif case == "wrong_seed":
        rows[0]["seed"] = 99
    elif case == "wrong_run_key":
        rows[0]["run_key"] = (25, 0)
    elif case == "numeric_success":
        rows[0]["success"] = 1
    elif case == "inconsistent_singleton":
        rows[0]["singleton"] = not rows[0]["singleton"]
    else:
        for row in rows:
            row["singleton"] = False
    with pytest.raises(ValueError, match=message):
        verify(rows, generated_published_counts(69))
