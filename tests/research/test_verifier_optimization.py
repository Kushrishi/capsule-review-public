"""Assertion-dependent research CLIs must reject optimized Python before inputs."""
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
VERIFIERS = (
    "independent_ensemble_robustness.py",
    "independent_exam_pair_transfer.py",
    "independent_exploratory_seed_ensemble.py",
    "independent_foundation_guarded_control.py",
    "independent_galar313437_replay.py",
    "independent_local_short_event_replay.py",
    "independent_matched_diversity_replay.py",
    "independent_representation_transfer_audit.py",
    "independent_short_event_support.py",
    "verify_galar_frozen_mobilenet_cv.py",
    "verify_galar_negative_expansion_pixels.py",
    "verify_galar_run_coverage.py",
)


@pytest.mark.parametrize("script", VERIFIERS)
@pytest.mark.parametrize("optimization", ("-O", "-OO"))
def test_optimized_verifier_stops_before_dependencies_or_inputs(tmp_path, script, optimization):
    result = subprocess.run(
        [sys.executable, optimization, str(SCRIPTS / script)],
        cwd=tmp_path, capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode != 0
    assert "requires assertions; disable Python optimization" in result.stderr
    assert "PASS" not in result.stdout
    assert not list(tmp_path.iterdir())
