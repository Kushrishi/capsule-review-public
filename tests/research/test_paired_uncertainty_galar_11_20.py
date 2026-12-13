"""Checks the README uncertainty numbers against the saved Galar 11-20 aggregate."""
from __future__ import annotations

import copy
import json

import pytest

from scripts.paired_uncertainty_galar_11_20 import AGGREGATE, analyse


def saved():
    return json.loads(AGGREGATE.read_text(encoding="utf-8"))


def test_reproduces_saved_primary_result():
    result = analyse(saved())
    assert result["n"] == 6
    assert result["better_worse_tied"] == [2, 2, 2]
    assert result["mean_difference_pp"] == pytest.approx(-1.2668765)
    low, high = result["t95_interval_pp"]
    assert low == pytest.approx(-11.5184, abs=1e-3)
    assert high == pytest.approx(8.9847, abs=1e-3)
    assert result["t_quantile_0975"] == pytest.approx(2.570582, abs=1e-6)
    assert result["sign_test_two_sided_p"] == 1.0
    assert result["sign_flip_permutation_two_sided_p"] == 1.0


def test_rejects_a_changed_per_exam_difference():
    data = copy.deepcopy(saved())
    row = next(r for r in data["primary_per_examination"] if r["examination"] == 11)
    row["difference"] = -row["difference"]
    with pytest.raises(ValueError, match="Mean difference"):
        analyse(data)
