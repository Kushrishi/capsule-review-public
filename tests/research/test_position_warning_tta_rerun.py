import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import position_warning_tta_rerun as rerun  # noqa: E402


def fake(n=40, seed=3):
    """Locked rows, frozen AUROCs and rerun signals that agree, with 91 ties forced only when n allows."""
    rng = np.random.default_rng(seed)
    locked = [{"exam": f"s{i:03d}", "certainty": float(c), "warned": bool(c < rerun.CUTOFF),
               "error_pct": [float(e), 0.0]} for i, (c, e) in enumerate(zip(rng.uniform(0, 5, n), rng.uniform(0, 10, n)))]
    fixed = {r["exam"]: {"certainty_check": r["certainty"]} | {s: float(rng.random()) for s in rerun.SIGNALS}
             for r in locked}
    bad = np.array([max(r["error_pct"]) > 5 for r in sorted(locked, key=lambda r: r["exam"])])
    frozen = {s: {"auroc": rerun.auroc(bad, np.array([fixed[r["exam"]][s] for r in sorted(locked, key=lambda r: r["exam"])]))}
              for s in rerun.SIGNALS}
    return fixed, locked, frozen


def test_gate_fails_without_the_frozen_tie_count():
    fixed, locked, frozen = fake()
    out = rerun.check(fixed, locked, frozen)
    assert out["certainty_within_tolerance"] and out["warnings_identical"]
    assert all(v["match_3dp"] for v in out["auroc"].values())
    assert out["tta_spread_ties"] != rerun.TTA_TIES and not out["passed"]


def test_gate_passes_when_everything_matches(monkeypatch):
    fixed, locked, frozen = fake()
    monkeypatch.setattr(rerun, "TTA_TIES", rerun.check(fixed, locked, frozen)["tta_spread_ties"])
    assert rerun.check(fixed, locked, frozen)["passed"]


def test_gate_catches_drift_a_flipped_warning_and_a_missing_exam(monkeypatch):
    fixed, locked, frozen = fake()
    monkeypatch.setattr(rerun, "TTA_TIES", 0)
    first = locked[0]["exam"]
    fixed[first]["certainty_check"] += 2e-4
    assert not rerun.check(fixed, locked, frozen)["certainty_within_tolerance"]
    fixed[first]["certainty_check"] = 2.19 if not locked[0]["warned"] else 2.21
    assert not rerun.check(fixed, locked, frozen)["warnings_identical"]
    del fixed[first]
    assert rerun.check(fixed, locked, frozen) == {"same_examinations": False, "passed": False}


def test_gate_catches_a_changed_auroc(monkeypatch):
    fixed, locked, frozen = fake()
    monkeypatch.setattr(rerun, "TTA_TIES", rerun.check(fixed, locked, frozen)["tta_spread_ties"])
    frozen["tta_spread"]["auroc"] += .01
    out = rerun.check(fixed, locked, frozen)
    assert not out["auroc"]["tta_spread"]["match_3dp"] and not out["passed"]


def test_signals_on_fake_passes_use_four_views():
    rng = np.random.default_rng(5)
    logp = np.log(rng.dirichlet(np.ones(3), size=(4, 300)))
    s = rerun.exam_signals(logp)
    assert set(s) == {"certainty_check", *rerun.SIGNALS}
    assert 0 <= s["tta_spread"] <= 1


def test_pilot_gate_on_a_subset():
    fixed, locked, _ = fake()
    some = dict(list(fixed.items())[:5])
    assert rerun.partial(some, locked)["passed"]
    first = next(iter(some))
    some[first] = dict(some[first], certainty_check=some[first]["certainty_check"] + 5e-4)
    assert not rerun.partial(some, locked)["passed"]
    assert not rerun.partial({"s999": {"certainty_check": 3.0}}, locked)["passed"]
    assert not rerun.partial({}, locked)["passed"]


def test_amended_rule_4_uses_the_largest_group_and_needs_rules_1_to_3(monkeypatch):
    fixed, locked, _ = fake()
    for i, e in enumerate(sorted(fixed)):
        fixed[e]["tta_spread"] = 0.0 if i < 10 else (0.5 if i < 14 else float(i))
    rows = sorted(locked, key=lambda r: r["exam"])
    bad = np.array([max(r["error_pct"]) > 5 for r in rows])
    frozen = {s: {"auroc": rerun.auroc(bad, np.array([fixed[r["exam"]][s] for r in rows]))} for s in rerun.SIGNALS}
    monkeypatch.setattr(rerun, "TTA_TIES", 10)
    original = rerun.check(fixed, locked, frozen)
    assert original["tta_spread_ties"] == 14 and not original["passed"]
    out = rerun.amended(original, fixed, locked)
    assert out["passed"] and out["amended_rule_4_largest_tied_group"] == 10 and not out["original_passed"]
    original["warnings_identical"] = False
    assert not rerun.amended(original, fixed, locked)["passed"]
