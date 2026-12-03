"""Input checks shared by the historical research replay utilities."""
from __future__ import annotations

import math


GALAR_FOLDS = {
    "A": (1, 3, 21, 27, 29),
    "B": (2, 5, 23, 25, 30),
    "C": (4, 6, 7, 8),
}


def finite_absolute_error(actual: float, expected: float) -> float:
    """Reject nonfinite scores before a tolerance or maximum can hide them."""
    if not math.isfinite(actual) or not math.isfinite(expected):
        raise ValueError("Replay comparison requires finite values.")
    return abs(actual - expected)


def _exam_set(value: object) -> set[int] | None:
    if not isinstance(value, list) or any(type(exam) is not int for exam in value):
        return None
    exams = set(value)
    return exams if len(exams) == len(value) else None


def validate_galar_cv_roster(records: object, arms: tuple[str, ...],
                             fitting_exams: tuple[int, ...]) -> None:
    """Require every frozen fold/arm and its exact fitting/held-out partition."""
    expected = {(fold, arm) for fold in GALAR_FOLDS for arm in arms}
    if not isinstance(records, list) or len(records) != len(expected):
        raise ValueError("Incomplete or invalid frozen model roster.")
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Invalid frozen model record.")
        fold, arm = record.get("fold"), record.get("arm")
        if not isinstance(fold, str) or not isinstance(arm, str):
            raise ValueError("Invalid frozen fold or arm.")
        key = (fold, arm)
        if key not in expected or key in seen:
            raise ValueError("Unexpected or duplicate frozen fold/arm.")
        seen.add(key)
        heldout = set(GALAR_FOLDS[fold])
        if (_exam_set(record.get("heldout_exams")) != heldout
                or record["heldout_exams"] != list(GALAR_FOLDS[fold])):
            raise ValueError("Frozen held-out examination roster changed.")
        if _exam_set(record.get("fit_exams")) != set(fitting_exams) - heldout:
            raise ValueError("Frozen fitting examination roster changed.")
