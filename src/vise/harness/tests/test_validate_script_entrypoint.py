from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_validate_script_can_run_directly() -> None:
    harness_root = Path(__file__).resolve().parents[1]
    script = harness_root / "scripts" / "validate_assembly_plan.py"

    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=harness_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "AssemblyPlanningResult" in result.stdout
