"""Replay generated sealed score vectors; never open a retained study archive."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "independent_ensemble_robustness.py"
EXAMS = (23, 25, 29, 30)
ARMS = ("classification", "local_ranking")


def generated_case(tmp_path):
    pairs = []
    for exam, count in zip(EXAMS, (23, 20, 11, 15)):
        for run_id in range(count):
            index = len(pairs)
            pairs.append({"exam": exam, "run_id": run_id, "run_length": 1 if index < 21 else 2,
                          "positive_index": 2 * index + 1, "negative_index": 2 * index})
    nested = io.BytesIO()
    seals = []
    with zipfile.ZipFile(nested, "w") as archive:
        for exam in EXAMS:
            for arm in ARMS:
                for seed in (17, 29, 43):
                    name = f"fits/{exam}/{arm}-seed{seed}-logits.json"
                    raw = json.dumps({"exam": exam, "arm": arm, "seed": seed,
                                      "endpoint_indices": list(range(138)),
                                      "logits": [[0.0, float(i % 2)] for i in range(138)]}).encode()
                    archive.writestr(name, raw)
                    seals.append({"path": name, "sha256": hashlib.sha256(raw).hexdigest()})
        archive.writestr("preoutcome-seal.json", json.dumps({"files": seals}))
    foundation = tmp_path / "generated-scores.zip"
    with zipfile.ZipFile(foundation, "w") as archive:
        archive.writestr("foundation/support-manifest-private.json", json.dumps({"pairs": pairs}))
        archive.writestr("frozen-packages/Short_Event_Support_Preoutcome_Evidence_20261109.zip", nested.getvalue())
    old, new = {"rows": []}, {"methods": {}}
    for arm in ARMS:
        new["methods"][arm] = {key: {"rows": []} for key in
                               ("raw_mean_margin", "three_seed_majority", "train_rms_normalized_mean")}
        for exam in EXAMS:
            selected = [p for p in pairs if p["exam"] == exam]
            count, singletons = len(selected), sum(p["run_length"] == 1 for p in selected)
            old["rows"].append({"exam": exam, "arm": arm, "mean_margin_correct": count,
                                "majority_correct": count, "singleton_mean_margin_correct": singletons,
                                "singleton_majority_correct": singletons})
            for method in new["methods"][arm].values():
                method["rows"].append({"exam": exam, "correct": count, "singleton_correct": singletons})
    return foundation, old, new


def run_verifier(tmp_path, foundation, old, new):
    old_path, new_path = tmp_path / "old-aggregate.json", tmp_path / "new-aggregate.json"
    old_path.write_text(json.dumps(old))
    new_path.write_text(json.dumps(new))
    return subprocess.run([sys.executable, str(SCRIPT), str(foundation), str(new_path), str(old_path)],
                          capture_output=True, text=True, timeout=20)


def test_all_generated_overall_and_singleton_counts_match(tmp_path):
    result = run_verifier(tmp_path, *generated_case(tmp_path))
    assert result.returncode == 0, result.stderr
    assert "singleton matches" in result.stdout


@pytest.mark.parametrize("source,method", [
    ("old", "singleton_mean_margin_correct"),
    ("old", "singleton_majority_correct"),
    ("new", "raw_mean_margin"),
    ("new", "three_seed_majority"),
    ("new", "train_rms_normalized_mean"),
])
def test_singleton_mismatch_cannot_pass_overall_count_checks(tmp_path, source, method):
    foundation, old, new = generated_case(tmp_path)
    if source == "old":
        old["rows"][0][method] -= 1
    else:
        new["methods"]["classification"][method]["rows"][0]["singleton_correct"] -= 1
    result = run_verifier(tmp_path, foundation, old, new)
    assert result.returncode != 0, result.stdout
    assert "INDEPENDENT verification PASS" not in result.stdout


@pytest.mark.parametrize("optimization", ("-O", "-OO"))
def test_optimized_python_cannot_accept_wrong_singleton_count(tmp_path, optimization):
    foundation, old, new = generated_case(tmp_path)
    old["rows"][0]["singleton_mean_margin_correct"] -= 1
    old_path, new_path = tmp_path / "old.json", tmp_path / "new.json"
    old_path.write_text(json.dumps(old))
    new_path.write_text(json.dumps(new))
    result = subprocess.run(
        [sys.executable, optimization, str(SCRIPT), str(foundation), str(new_path), str(old_path)],
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode != 0
    assert "requires assertions; disable Python optimization" in result.stderr
    assert "INDEPENDENT verification PASS" not in result.stdout
