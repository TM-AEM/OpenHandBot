"""OHB2-QW-P2-WP03: guard the `smoke` marker registry and its exact membership.

The marker is a classification of existing tests only. This guard fails when the
marker disappears from the pytest configuration, when its documented scope is
weakened, when the selected set drifts, or when it is applied to suites that are
allowed to touch live services.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTEST_INI = (ROOT / "pytest.ini").read_text(encoding="utf-8")

EXPECTED = {
    "tests/test_app.py::test_build_application_wires_lifecycle_and_state",
    "tests/test_bootstrap.py::test_check_python_accepts_supported",
    "tests/test_bootstrap.py::test_prepare_runtime_first_run_creates_dirs",
    "tests/test_config.py::test_loads_required_values",
    "tests/test_db_maintenance.py::test_quick_and_full_check_pass_on_fresh_db",
    "tests/test_outbox.py::test_oldest_pending_id",
}

LIVE_OR_NETWORK_SUITES = (
    "tests/test_miniapp_integration.py",
    "tests/test_autopush_security.py",
    "tests/test_review_canary_linkage.py",
    "tests/_real_http.py",
)


def _smoke_marker_line() -> str:
    lines = [line for line in PYTEST_INI.splitlines() if "smoke:" in line]
    assert len(lines) == 1, f"expected exactly one smoke marker line, found {len(lines)}"
    return lines[0]


def test_smoke_marker_is_registered_with_scope():
    assert "markers =" in PYTEST_INI
    scope = _smoke_marker_line().lower()
    assert "local" in scope and "offline" in scope
    assert "never" in scope and "production" in scope


def test_smoke_selection_matches_expected_set():
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-m",
            "smoke",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    collected = {line.strip() for line in proc.stdout.splitlines() if "::" in line}
    assert collected == EXPECTED


def test_smoke_marker_absent_from_live_or_network_suites():
    for relative in LIVE_OR_NETWORK_SUITES:
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert "pytest.mark.smoke" not in text, f"{relative} must not be marked smoke"
