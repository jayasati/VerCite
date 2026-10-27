"""The package must import and run its health check without loading large models.

These tests start a fresh Python process, because the test process itself may
already have other modules imported.
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def run_python(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=60
    )


def test_import_does_not_load_heavy_ml_libraries():
    result = run_python(
        "-c", "import sys, vericite; print('torch' in sys.modules, 'transformers' in sys.modules)"
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False False"


def test_info_command_runs():
    result = run_python("-m", "vericite", "info")

    assert result.returncode == 0, result.stderr
    assert "VeriCite" in result.stdout
    assert "heavy ML modules loaded: none" in result.stdout
