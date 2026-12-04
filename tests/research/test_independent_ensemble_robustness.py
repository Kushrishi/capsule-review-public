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


def rewrite_generated_scores(foundation, change):
    """Change invented vectors and their invented seals; never use study inputs."""
    nested_name = "frozen-packages/Short_Event_Support_Preoutcome_Evidence_20261109.zip"
    with zipfile.ZipFile(foundation) as archive:
        outer = {name: archive.read(name) for name in archive.namelist()}
    with zipfile.ZipFile(io.BytesIO(outer[nested_name])) as archive:
        inner = {name: archive.read(name) for name in archive.namelist()}
    seal = json.loads(inner["preoutcome-seal.json"])
    for item in seal["files"]:
        payload = json.loads(inner[item["path"]])
        change(payload)
        raw = json.dumps(payload).encode()
        inner[item["path"]] = raw
        item["sha256"] = hashlib.sha256(raw).hexdigest()
    inner["preoutcome-seal.json"] = json.dumps(seal).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, raw in inner.items():
            archive.writestr(name, raw)
    outer[nested_name] = buffer.getvalue()
    with zipfile.ZipFile(foundation, "w") as archive:
        for name, raw in outer.items():
            archive.writestr(name, raw)


def zero_generated_counts(old, new):
    for row in old["rows"]:
        for key in ("mean_margin_correct", "majority_correct",
                    "singleton_mean_margin_correct", "singleton_majority_correct"):
            row[key] = 0
    for arm in new["methods"].values():
        for method in arm.values():
            for row in method["rows"]:
                row["correct"] = row["singleton_correct"] = 0


def test_all_generated_overall_and_singleton_counts_match(tmp_path):
    result = run_verifier(tmp_path, *generated_case(tmp_path))
    assert result.returncode == 0, result.stderr
    assert "singleton matches" in result.stdout


@pytest.mark.parametrize("invalid", (float("nan"), float("inf"), -float("inf"), True, "1"))
def test_nonfinite_or_nonnumeric_logits_cannot_be_counted_as_failures(tmp_path, invalid):
    foundation, old, new = generated_case(tmp_path)
    rewrite_generated_scores(foundation, lambda p: p.update(logits=[[0.0, invalid] for _ in p["logits"]]))
    zero_generated_counts(old, new)
    result = run_verifier(tmp_path, foundation, old, new)
    assert result.returncode != 0
    assert "finite numeric logit" in result.stderr
    assert "verification PASS" not in result.stdout


@pytest.mark.parametrize("case,message", (
    ("length", "equal lengths"),
    ("duplicate", "unique nonnegative integer"),
    ("negative", "unique nonnegative integer"),
    ("boolean", "unique nonnegative integer"),
    ("fraction", "unique nonnegative integer"),
    ("missing", "missing required pair endpoints"),
    ("short_row", "exactly two logits"),
    ("long_row", "exactly two logits"),
))
def test_malformed_vector_cannot_hide_behind_zip_or_index_coercion(tmp_path, case, message):
    foundation, old, new = generated_case(tmp_path)

    def change(payload):
        if case == "length":
            payload["logits"].pop()
        elif case == "duplicate":
            payload["endpoint_indices"][0] = payload["endpoint_indices"][1]
        elif case in ("negative", "boolean", "fraction"):
            payload["endpoint_indices"][0] = {"negative": -1, "boolean": False, "fraction": 0.5}[case]
        elif case == "missing":
            payload["endpoint_indices"].pop()
            payload["logits"].pop()
        else:
            payload["logits"][0] = [0.0] if case == "short_row" else [0.0, 1.0, 2.0]

    rewrite_generated_scores(foundation, change)
    result = run_verifier(tmp_path, foundation, old, new)
    assert result.returncode != 0
    assert message in result.stderr
    assert "verification PASS" not in result.stdout


@pytest.mark.parametrize("case,message", (
    ("class", "class margin"),
    ("pair", "training pair margin"),
    ("square", "squared training margin"),
    ("square_sum", "training square sum"),
    ("zero_rms", "RMS must be positive"),
    ("raw_sum", "raw margin sum"),
    ("normalized", "normalized margin"),
    ("normalized_sum", "normalized margin sum"),
))
def test_finite_operands_with_invalid_derived_values_are_rejected(tmp_path, case, message):
    foundation, old, new = generated_case(tmp_path)

    def change(payload):
        if case == "class":
            payload["logits"] = [[-1e308, 1e308] for _ in payload["logits"]]
        elif case == "pair":
            payload["logits"] = [[0.0, 1e308 if i % 2 else -1e308] for i in payload["endpoint_indices"]]
        else:
            held, train = {
                "square": (1.0, 1e155),
                "square_sum": (1.0, 1e154),
                "zero_rms": (1.0, 0.0),
                "raw_sum": (1e308, 1.0),
                "normalized": (1e155, 1e-154),
                "normalized_sum": (1e154, 1e-154),
            }[case]
            # The invented first exam owns endpoints 0..45. No real endpoint count is assumed.
            payload["logits"] = [[0.0, (held if i < 46 else train) if i % 2 else 0.0]
                                 for i in payload["endpoint_indices"]]

    rewrite_generated_scores(foundation, change)
    result = run_verifier(tmp_path, foundation, old, new)
    assert result.returncode != 0
    assert message in result.stderr
    assert "verification PASS" not in result.stdout


def test_large_finite_derived_values_keep_the_same_generated_results(tmp_path):
    foundation, old, new = generated_case(tmp_path)

    def change(payload):
        payload["logits"] = [[0.0, (1e150 if i < 46 else 1e-150) if i % 2 else 0.0]
                             for i in payload["endpoint_indices"]]

    rewrite_generated_scores(foundation, change)
    result = run_verifier(tmp_path, foundation, old, new)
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
