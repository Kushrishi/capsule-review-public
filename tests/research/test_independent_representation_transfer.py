"""Independent transfer-input checks using generated score ZIPs only."""
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from independent_representation_transfer_audit import extract_rows


def generated_archives(tmp_path, changed_model=None, changed_logits=None):
    pairs = [{"exam": exam, "run_id": 0, "run_length": 1,
              "positive_index": 1, "negative_index": 0} for exam in (23, 25, 29, 30)]
    nested = io.BytesIO()
    modern_path = tmp_path / "generated-predictions.zip"
    with zipfile.ZipFile(nested, "w") as old, zipfile.ZipFile(modern_path, "w") as modern:
        for model, archive in (("cnn", old), ("mobilenet", modern)):
            for exam in (23, 25, 29, 30):
                for seed in (17, 29, 43):
                    for arm in ("classification", "ranking"):
                        logits = [[0.0, 0.0], [0.0, 1.0]]
                        if (model, exam, seed, arm) == (changed_model, 23, 17, "classification"):
                            logits = changed_logits
                        if model == "cnn":
                            label = "local_ranking" if arm == "ranking" else arm
                            name = f"fits/{exam}/{label}-seed{seed}-logits.json"
                        else:
                            name = f"predictions/fold{exam}-seed{seed}-{arm}-scores.json"
                        archive.writestr(name, json.dumps({"endpoint_indices": [0, 1], "logits": logits}))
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
