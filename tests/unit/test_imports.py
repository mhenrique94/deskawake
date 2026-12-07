from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_daemon_import_does_not_emit_pygi_warning():
    result = subprocess.run(
        [sys.executable, "-c", "import core.daemon"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert "PyGIWarning" not in result.stderr
