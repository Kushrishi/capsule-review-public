"""Generated-only rejection checks; no medical inputs or model execution."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import types

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from replay_validation import finite_absolute_error, validate_galar_cv_roster


FOLDS = {"A": (1, 3, 21, 27, 29), "B": (2, 5, 23, 25, 30), "C": (4, 6, 7, 8)}
EVAL_EXAMS = (1, 2, 3, 4, 5, 6, 7, 8, 21, 23, 25, 27, 29, 30)
CV_SCRIPTS = ("verify_galar_exam_cv", "verify_galar_negative_expansion_cv")


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"generated_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("reverse", [False, True])
def test_nonfinite_operand_is_rejected(value, reverse):
    pair = (value, 0.25) if reverse else (0.25, value)
    with pytest.raises(ValueError, match="finite"):
        finite_absolute_error(*pair)


@pytest.mark.parametrize("values", [[float("nan"), 0.25], [0.25, float("nan")]])
def test_maximum_cannot_hide_nonfinite_score(values):
    with pytest.raises(ValueError, match="finite"):
        max(finite_absolute_error(value, 0.25) for value in values)


def test_finite_error_preserves_tolerance_comparisons():
    assert finite_absolute_error(0.25, 0.25) == 0
    assert finite_absolute_error(0.25, 0.25 + 1e-9) < 1e-7
    assert finite_absolute_error(0.25, 0.25 + 1e-5) > 1e-7


def roster(negative=False):
    arms = ("pooled_weighted",) if negative else ("pooled_weighted", "exam_balanced_jitter")
    fitting = (*EVAL_EXAMS, 22, 24) if negative else EVAL_EXAMS
    records = [
        {"fold": fold, "arm": arm, "heldout_exams": list(heldout),
         "fit_exams": sorted(set(fitting) - set(heldout))}
        for fold, heldout in FOLDS.items() for arm in arms
    ]
    return records, arms, fitting


@pytest.mark.parametrize("negative", [False, True])
def test_complete_frozen_rosters_are_accepted(negative):
    records, arms, fitting = roster(negative)
    validate_galar_cv_roster(records, arms, fitting)
    validate_galar_cv_roster(list(reversed(records)), arms, fitting)


@pytest.mark.parametrize("negative", [False, True])
@pytest.mark.parametrize("fault", [
    "empty", "missing", "duplicate", "extra", "foreign_fold", "foreign_arm",
    "heldout_changed", "heldout_duplicate", "heldout_boolean", "fit_leakage",
    "fit_missing", "fit_duplicate", "invalid_record",
])
def test_incomplete_or_changed_partition_is_rejected(negative, fault):
    records, arms, fitting = roster(negative)
    if fault == "empty":
        records = []
    elif fault == "missing":
        records.pop()
    elif fault == "duplicate":
        records[-1] = copy.deepcopy(records[0])
    elif fault == "extra":
        records.append(copy.deepcopy(records[0]))
    elif fault == "foreign_fold":
        records[0]["fold"] = "D"
    elif fault == "foreign_arm":
        records[0]["arm"] = "unplanned"
    elif fault == "heldout_changed":
        records[0]["heldout_exams"] = [9]
    elif fault == "heldout_duplicate":
        records[0]["heldout_exams"].append(1)
    elif fault == "heldout_boolean":
        records[0]["heldout_exams"][0] = True
    elif fault == "fit_leakage":
        records[0]["fit_exams"].append(1)
    elif fault == "fit_missing":
        records[0]["fit_exams"].pop()
    elif fault == "fit_duplicate":
        records[0]["fit_exams"].append(records[0]["fit_exams"][0])
    else:
        records[0] = None
    with pytest.raises(ValueError):
        validate_galar_cv_roster(records, arms, fitting)


def stub_unused_model_imports(monkeypatch):
    """Only import the CLI; any model/data operation is unavailable here."""
    numpy = types.ModuleType("numpy")
    torch = types.ModuleType("torch")
    nn = types.ModuleType("torch.nn")
    nn.Module = object
    torch.nn = nn
    sklearn = types.ModuleType("sklearn")
    metrics = types.ModuleType("sklearn.metrics")

    def forbidden(*args, **kwargs):
        raise AssertionError("This generated test must not execute a model or metric.")

    metrics.roc_auc_score = metrics.average_precision_score = forbidden
    for name, module in {"numpy": numpy, "torch": torch, "torch.nn": nn,
                         "sklearn": sklearn, "sklearn.metrics": metrics}.items():
        monkeypatch.setitem(sys.modules, name, module)


@pytest.mark.parametrize("script", CV_SCRIPTS)
@pytest.mark.parametrize("missing", [False, True])
def test_empty_roster_cli_fails_before_private_input_access(tmp_path, monkeypatch, script, missing):
    stub_unused_model_imports(monkeypatch)
    module = load_script(script)
    module.ROOT = tmp_path
    (tmp_path / "aggregate.json").write_text(json.dumps({} if missing else {"model_records": []}))
    with pytest.raises(ValueError, match="model roster"):
        module.main()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["aggregate.json"]


@pytest.mark.parametrize("script", CV_SCRIPTS)
def test_optimized_python_rejected_before_dependencies_or_data(script, tmp_path):
    result = subprocess.run([sys.executable, "-O", str(SCRIPTS / f"{script}.py")],
                            cwd=tmp_path, text=True, capture_output=True, check=False)
    assert result.returncode != 0
    assert "requires assertions; disable Python optimization" in result.stderr
    assert not list(tmp_path.iterdir())


def budget_fixture(module, historical_mean):
    current = {"budget_results": {}}
    previous = {name: {"budgets": {}} for name in ("cnn", "fixed_red_excess_comparator")}
    for percent in module.BUDGETS:
        current["budget_results"][str(percent)] = {"per_examination": {}}
        for table in previous.values():
            table["budgets"][str(percent)] = {"per_examination": {}}
        for exam in module.EXAMS:
            current["budget_results"][str(percent)]["per_examination"][str(exam)] = {
                "policies": {key: {"positive_frames": 0} for key in ("cnn_top", "red_top", "uniform")},
                "random_100_draws": {"mean_positive_frames": 0.25}, "budget_images": 1,
            }
            for table in previous.values():
                table["budgets"][str(percent)]["per_examination"][str(exam)] = {
                    "model_positive_hits": 0, "uniform_positive_hits": 0,
                    "random_mean_positive_hits": historical_mean, "selected": 1,
                }
    return current, previous


@pytest.mark.parametrize("mean", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_historical_budget_mean_is_rejected(tmp_path, mean):
    module = load_script("review_budget_audit")
    current, previous = budget_fixture(module, mean)
    path = tmp_path / "generated-metrics.json"
    path.write_text(json.dumps(previous))
    with pytest.raises(ValueError, match="finite"):
        module.verify_prior_budget_counts(current, path)


def test_matching_finite_budget_mean_is_accepted(tmp_path):
    module = load_script("review_budget_audit")
    current, previous = budget_fixture(module, 0.25)
    path = tmp_path / "generated-metrics.json"
    path.write_text(json.dumps(previous))
    module.verify_prior_budget_counts(current, path)
