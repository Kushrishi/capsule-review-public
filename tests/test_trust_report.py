"""The trust report's numbers must match the result files they cite."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_trust_report_matches_results() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "trust" / "check.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
