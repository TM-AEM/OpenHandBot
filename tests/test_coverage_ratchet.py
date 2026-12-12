"""OHB2-QW-P3-WP01: coverage ratchet guard.

The ratchet is shipped inline in both workflows (no standalone gate script).
These tests extract the exact snippet from the YAML files and run it as a real
subprocess against fixture inputs, so the shipped logic is what gets exercised.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CI_PATH = ROOT / ".github/workflows/ci.yml"
VERIFY_PATH = ROOT / ".github/workflows/verify.yml"
BASELINE_PATH = ROOT / "docs/quality/COVERAGE-BASELINE.md"
GITIGNORE_PATH = ROOT / ".gitignore"

BEGIN = "# --- coverage-ratchet-begin ---"
END = "# --- coverage-ratchet-end ---"
MARKER_RE = re.compile(
    r"<!--\s*coverage-ratchet:\s*python=(\d+\.\d+)\s+covered=(\d+)\s+total=(\d+)\s*-->"
)
VERSION = f"{sys.version_info.major}.{sys.version_info.minor}"


def _snippet(text: str) -> str:
    assert BEGIN in text and END in text, "ratchet markers missing"
    body = text.split(BEGIN, 1)[1].split(END, 1)[0]
    lines = [line[10:] if line.startswith(" " * 10) else line for line in body.splitlines()]
    return "\n".join(lines).strip("\n") + "\n"


CI_SNIPPET = _snippet(CI_PATH.read_text(encoding="utf-8"))
VERIFY_SNIPPET = _snippet(VERIFY_PATH.read_text(encoding="utf-8"))


def _baseline(rows) -> str:
    return "".join(
        f"<!-- coverage-ratchet: python={version} covered={covered} total={total} -->\n"
        for version, covered, total in rows
    )


def _run(tmp_path, snippet, coverage=None, baseline=None, raw_json=None, baseline_bytes=None):
    script = tmp_path / "ratchet.py"
    script.write_text(snippet, encoding="utf-8")
    coverage_path = tmp_path / "coverage.json"
    if raw_json is not None:
        coverage_path.write_text(raw_json, encoding="utf-8")
    elif coverage is not None:
        coverage_path.write_text(json.dumps({"totals": coverage}), encoding="utf-8")
    baseline_path = tmp_path / "COVERAGE-BASELINE.md"
    if baseline_bytes is not None:
        baseline_path.write_bytes(baseline_bytes)
    elif baseline is not None:
        baseline_path.write_text(baseline, encoding="utf-8")
    env = {
        "PATH": "/usr/bin:/bin",
        "COVERAGE_JSON": str(coverage_path),
        "COVERAGE_BASELINE": str(baseline_path),
    }
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )


def _steps(path: Path):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for job in data["jobs"].values():
        yield from job.get("steps", [])


def _matrix_versions(path: Path) -> set[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for job in data["jobs"].values():
        matrix = (job.get("strategy") or {}).get("matrix") or {}
        found.update(matrix.get("python-version", []))
    return found


def test_snippet_is_identical_in_both_workflows():
    assert CI_SNIPPET == VERIFY_SNIPPET


def _baseline_rows() -> dict[str, tuple[int, int]]:
    rows: dict[str, tuple[int, int]] = {}
    for version, covered, total in MARKER_RE.findall(
        BASELINE_PATH.read_text(encoding="utf-8")
    ):
        assert version not in rows, f"duplicate baseline row for Python {version}"
        rows[version] = (int(covered), int(total))
    return rows


def test_baseline_has_exactly_one_row_per_ci_matrix_version():
    rows = _baseline_rows()
    matrix = _matrix_versions(CI_PATH) | _matrix_versions(VERIFY_PATH)
    assert matrix, "no python-version matrix found in the workflows"
    assert set(rows) == matrix, f"baseline rows {sorted(rows)} != CI matrix {sorted(matrix)}"
    for version, (covered, total) in rows.items():
        assert 0 <= covered <= total, f"invalid baseline for Python {version}: {covered}/{total}"


def test_baseline_markers_match_measured_table():
    rows = _baseline_rows()
    table: dict[str, tuple[int, int]] = {}
    for line in BASELINE_PATH.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"\d+\.\d+\.\d+", cells[0]):
            covered, total = cells[1], cells[2]
            if covered.isdigit() and total.isdigit():
                table[cells[0]] = (int(covered), int(total))
    assert table, "measured coverage table not found in the baseline document"
    for version, (covered, total) in rows.items():
        matches = [pair for py, pair in table.items() if py.startswith(version + ".")]
        assert matches == [(covered, total)], (
            f"Python {version}: markers say {covered}/{total}, table rows say {matches}"
        )


def test_equal_coverage_passes(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 9000, "num_statements": 10000},
        baseline=_baseline([(VERSION, 9000, 10000)]),
    )
    assert proc.returncode == 0, proc.stderr


def test_higher_coverage_passes(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 9001, "num_statements": 10000},
        baseline=_baseline([(VERSION, 9000, 10000)]),
    )
    assert proc.returncode == 0, proc.stderr


def test_one_basis_point_below_fails(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 8999, "num_statements": 10000},
        baseline=_baseline([(VERSION, 9000, 10000)]),
    )
    assert proc.returncode == 1, proc.stderr
    assert "regression" in proc.stderr.lower()


def test_equal_ratio_with_different_totals_passes(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 900, "num_statements": 1000},
        baseline=_baseline([(VERSION, 90, 100)]),
    )
    assert proc.returncode == 0, proc.stderr


def test_missing_coverage_json_fails_closed(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        baseline=_baseline([(VERSION, 9000, 10000)]),
    )
    assert proc.returncode == 2, proc.stderr


def test_malformed_coverage_json_fails_closed(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        raw_json="{not json",
        baseline=_baseline([(VERSION, 9000, 10000)]),
    )
    assert proc.returncode == 2, proc.stderr


@pytest.mark.parametrize(
    "totals",
    [
        {},
        {"covered_lines": 1},
        {"covered_lines": "1", "num_statements": 2},
        {"covered_lines": True, "num_statements": 2},
        {"covered_lines": 5, "num_statements": 2},
        {"covered_lines": 0, "num_statements": 0},
    ],
)
def test_invalid_coverage_totals_fail_closed(tmp_path, totals):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage=totals,
        baseline=_baseline([(VERSION, 9000, 10000)]),
    )
    assert proc.returncode == 2, proc.stderr


def test_missing_baseline_file_fails_closed(tmp_path):
    proc = _run(tmp_path, CI_SNIPPET, coverage={"covered_lines": 1, "num_statements": 2})
    assert proc.returncode == 2, proc.stderr


def test_baseline_without_marker_fails_closed(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 1, "num_statements": 2},
        baseline="no markers here\n",
    )
    assert proc.returncode == 2, proc.stderr


def test_baseline_missing_current_python_fails_closed(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 1, "num_statements": 2},
        baseline=_baseline([("9.9", 1, 2)]),
    )
    assert proc.returncode == 2, proc.stderr


def test_baseline_with_zero_total_fails_closed(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 1, "num_statements": 2},
        baseline=_baseline([(VERSION, 0, 0)]),
    )
    assert proc.returncode == 2, proc.stderr


def test_unreadable_baseline_bytes_fail_closed(tmp_path):
    proc = _run(
        tmp_path,
        CI_SNIPPET,
        coverage={"covered_lines": 1, "num_statements": 2},
        baseline_bytes=b"\xff\xfe\x00invalid",
    )
    assert proc.returncode == 2, proc.stderr


@pytest.mark.parametrize("path", [CI_PATH, VERIFY_PATH])
def test_workflow_measures_with_coverage(path):
    runs = [str(step.get("run", "")) for step in _steps(path)]
    assert any(
        "--cov=bot" in run
        and "--cov=main" in run
        and "--cov-report=json:coverage.json" in run
        and "python -m pytest -q" in run
        for run in runs
    ), f"{path.name}: pytest step must measure bot/ + main.py into coverage.json"


@pytest.mark.parametrize("path", [CI_PATH, VERIFY_PATH])
def test_workflow_has_one_mandatory_ratchet_step(path):
    ratchet = [
        step for step in _steps(path) if BEGIN in str(step.get("run", ""))
    ]
    assert len(ratchet) == 1, f"{path.name}: expected exactly one ratchet step"
    step = ratchet[0]
    assert "if" not in step, f"{path.name}: ratchet must not be conditional"
    assert step.get("continue-on-error") in (None, False), (
        f"{path.name}: ratchet must not be continue-on-error"
    )


@pytest.mark.parametrize("path", [CI_PATH, VERIFY_PATH])
def test_workflow_does_not_suppress_ratchet_failures(path):
    text = path.read_text(encoding="utf-8")
    assert "continue-on-error" not in text
    assert "|| true" not in text
    assert "set +e" not in text


def test_gitignore_ignores_coverage_artifacts():
    entries = {line.strip() for line in GITIGNORE_PATH.read_text(encoding="utf-8").splitlines()}
    assert ".coverage" in entries
    assert "coverage.json" in entries


def test_baseline_documents_every_matrix_python():
    versions = {version for version, _, _ in MARKER_RE.findall(BASELINE_PATH.read_text(encoding="utf-8"))}
    assert {"3.11", "3.13"} <= versions
    for path in (CI_PATH, VERIFY_PATH):
        assert _matrix_versions(path) <= versions, f"{path.name}: baseline missing a matrix version"
