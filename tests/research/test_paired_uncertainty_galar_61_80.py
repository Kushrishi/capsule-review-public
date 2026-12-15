import copy
import json

import pytest

from scripts.paired_uncertainty_galar_61_80 import AGGREGATE, analyse


def test_public_aggregate_reproduces_the_locked_result():
    result = analyse(json.loads(AGGREGATE.read_text(encoding="utf-8")))
    assert result["examinations"] == [62, 65, 74, 75, 78, 79]
    assert result["better_worse_tied"] == [4, 0, 2]
    assert result["mean_difference_pp"] == pytest.approx(9.855, abs=.001)
    assert result["one_sided_sign_flip_p"] == 1 / 16
    assert result["decision"] == "not shown"
    assert result["t95_interval_pp"] == pytest.approx([-0.301, 20.011], abs=.001)


def test_changed_counts_are_refused():
    aggregate = copy.deepcopy(json.loads(AGGREGATE.read_text(encoding="utf-8")))
    row = next(r for r in aggregate["examinations"]["62"]["review_results"] if r["review_percent"] == 10)
    row["policies"]["uniform"]["distinct_positive_annotation_runs_hit"] = 0
    with pytest.raises(ValueError):
        analyse(aggregate)
