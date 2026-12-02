"""اختبارات البوابة G7 — سياسة QW-P1 للمهلة والتحذيرات (OHB2-PHASE1-EVIDENCE-REFRESH…).

التحقق المطلوب: إعداد صحيح يمر، وأي إعداد مخالف يفشل برسالة تحمل `pytest.ini:<سطر>`.
كل التحكمات السلبية على نسخ مؤقتة — ملف `pytest.ini` الحقيقي لا يُعدَّل ولا يُلمَس.
"""
from __future__ import annotations

from pathlib import Path

from tools.check_quality_gates import gate_g7, run

ROOT = Path(__file__).resolve().parents[1]

VALID_INI = """[pytest]
asyncio_mode = auto
timeout = 60
timeout_method = thread
filterwarnings =
    error
    ignore:Using `httpx` with `starlette.testclient` is deprecated:starlette.exceptions.StarletteDeprecationWarning
    ignore:The anyio.abc.BlockingPortal alias is deprecated:DeprecationWarning
    ignore:Deprecated since version v22.2:DeprecationWarning
"""


def _root(tmp_path: Path, text: str) -> Path:
    (tmp_path / "pytest.ini").write_text(text, encoding="utf-8")
    return tmp_path


def _line_of(text: str, needle: str) -> int:
    for lineno, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return lineno
    raise AssertionError(f"needle not found: {needle}")


def _findings(tmp_path: Path, text: str):
    return gate_g7(_root(tmp_path, text)).findings


def test_repository_pytest_ini_passes(tmp_path):
    result = gate_g7(ROOT)
    assert result.ok, [f.render() for f in result.findings]


def test_valid_copy_passes(tmp_path):
    assert _findings(tmp_path, VALID_INI) == []


def test_all_seven_gates_run_on_repository():
    results = run(ROOT)
    assert [r.gate for r in results] == ["G1", "G2", "G3", "G4", "G5", "G6", "G7"]
    assert all(r.ok for r in results), [f.render() for r in results for f in r.findings]


def test_missing_timeout_reports_line(tmp_path):
    text = VALID_INI.replace("timeout = 60\n", "")
    findings = _findings(tmp_path, text)
    assert findings and all(f.path == "pytest.ini" for f in findings)
    assert any("'timeout' is not declared" in f.message for f in findings)


def test_wrong_timeout_value_reports_line(tmp_path):
    text = VALID_INI.replace("timeout = 60", "timeout = 120")
    findings = _findings(tmp_path, text)
    assert len(findings) == 1
    finding = findings[0]
    assert (finding.path, finding.line) == ("pytest.ini", _line_of(text, "timeout = 120"))
    assert "timeout" in finding.message


def test_wrong_timeout_method_reports_line(tmp_path):
    text = VALID_INI.replace("timeout_method = thread", "timeout_method = signal")
    findings = _findings(tmp_path, text)
    assert len(findings) == 1
    finding = findings[0]
    assert (finding.path, finding.line) == ("pytest.ini", _line_of(text, "timeout_method = signal"))
    assert "thread" in finding.message


def test_error_not_default_rejected(tmp_path):
    text = VALID_INI.replace("    error\n", "    default\n", 1)
    findings = _findings(tmp_path, text)
    assert any("default action must be a bare 'error'" in f.message for f in findings)
    assert all(f.path == "pytest.ini" and f.line for f in findings if "default action" in f.message)


def test_broad_ignore_rejected(tmp_path):
    text = VALID_INI.replace(
        "    ignore:Deprecated since version v22.2:DeprecationWarning",
        "    ignore::DeprecationWarning",
    )
    findings = _findings(tmp_path, text)
    assert len(findings) == 2
    broad = [f for f in findings if "too broad" in f.message]
    assert broad and broad[0].line == _line_of(text, "ignore::DeprecationWarning")
    assert any("exception is missing" in f.message for f in findings)


def test_undocumented_ignore_rejected(tmp_path):
    text = VALID_INI + "    ignore:Some random third-party noise:DeprecationWarning\n"
    findings = _findings(tmp_path, text)
    assert len(findings) == 1
    finding = findings[0]
    assert finding.line == _line_of(text, "Some random third-party noise")
    assert "undocumented" in finding.message


def test_wrong_category_for_documented_message_rejected(tmp_path):
    text = VALID_INI.replace(
        "ignore:The anyio.abc.BlockingPortal alias is deprecated:DeprecationWarning",
        "ignore:The anyio.abc.BlockingPortal alias is deprecated:UserWarning",
    )
    findings = _findings(tmp_path, text)
    mismatched = [f for f in findings if "must be scoped to 'DeprecationWarning'" in f.message]
    assert len(mismatched) == 1
    assert mismatched[0].path == "pytest.ini"
    assert mismatched[0].line == _line_of(text, "UserWarning")
    # لا يُحتسب الاستثناء مقبولًا، فيظهر أيضًا كـ«مفقود» — سلوك مقصود.
    assert any("exception is missing" in f.message for f in findings)


def test_non_ignore_action_rejected(tmp_path):
    text = VALID_INI + "    always:Something:UserWarning\n"
    findings = _findings(tmp_path, text)
    assert any("only scoped 'ignore:'" in f.message for f in findings)


def test_duplicate_documented_exception_rejected(tmp_path):
    text = VALID_INI + "    ignore:Deprecated since version v22.2:DeprecationWarning\n"
    findings = _findings(tmp_path, text)
    assert len(findings) == 1
    assert "duplicate" in findings[0].message


def test_module_scope_rejected(tmp_path):
    text = VALID_INI.replace(
        "ignore:Deprecated since version v22.2:DeprecationWarning",
        "ignore:Deprecated since version v22.2:DeprecationWarning::telegram.error",
    )
    findings = _findings(tmp_path, text)
    assert any("module/line scoping" in f.message for f in findings)


def test_missing_pytest_ini_reports_gate_failure(tmp_path):
    result = gate_g7(tmp_path)
    assert not result.ok
    assert result.findings[0].path == "pytest.ini"
    assert "missing" in result.findings[0].message
