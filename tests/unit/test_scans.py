"""Evidence parsers and dependency / secret checks."""

import json

from coworker_execution import dependency_check, load_allowlist, parse_bandit, parse_junit, parse_ruff, secret_scan
from coworker_orchestrator.stages.delivery import DEPENDENCY_LOCK

JUNIT = """<testsuites><testsuite>
<testcase classname="tests.test_a" name="test_ok" time="0.1"/>
<testcase classname="tests.test_a" name="test_bad" time="0.2">
<failure message="assert 1 == 2">trace</failure></testcase>
<testcase classname="tests.test_b" name="test_err[param]" time="0"><error message="boom"/></testcase>
<testcase classname="tests.test_b" name="test_skip" time="0"><skipped message="later"/></testcase>
</testsuite></testsuites>"""


def test_parse_junit():
    cases = parse_junit(JUNIT)
    assert [(c.file, c.function, c.outcome) for c in cases] == [
        ("tests/test_a.py", "test_ok", "passed"), ("tests/test_a.py", "test_bad", "failed"),
        ("tests/test_b.py", "test_err", "error"), ("tests/test_b.py", "test_skip", "skipped")]
    assert cases[1].message == "assert 1 == 2"


def test_parse_bandit_severity_mapping():
    output = json.dumps({"results": [
        {"test_id": "B602", "issue_severity": "HIGH", "filename": "app/x.py", "line_number": 3, "issue_text": "shell"},
        {"test_id": "B101", "issue_severity": "LOW", "filename": "app/y.py", "line_number": 1, "issue_text": "assert"},
    ]})
    findings = parse_bandit(output)
    assert [(f.code, f.severity) for f in findings] == [("SAST_B602", "blocking"), ("SAST_B101", "warning")]
    assert parse_bandit("not json")[0].severity == "blocking"


def test_parse_ruff_severity_mapping():
    output = json.dumps([{"code": "F821", "message": "undefined name", "filename": "a.py", "location": {"row": 1}},
                         {"code": "E501", "message": "long", "filename": "a.py", "location": {"row": 2}},
                         {"code": None, "message": "SyntaxError", "filename": "b.py", "location": {"row": 1}}])
    assert [f.severity for f in parse_ruff(output)] == ["blocking", "warning", "blocking"]


def test_dependency_check(tmp_path):
    allowlist = load_allowlist(DEPENDENCY_LOCK)
    assert allowlist["fastapi"] == "0.115.6"
    (tmp_path / "requirements.txt").write_text("fastapi==0.115.6\nrequests==2.0.0\nsqlalchemy\nuvicorn==0.1.0\n")
    codes = [f.code for f in dependency_check(tmp_path, allowlist)]
    assert codes == ["DEPENDENCY_NOT_APPROVED", "DEPENDENCY_NOT_PINNED", "DEPENDENCY_VERSION_NOT_APPROVED"]
    (tmp_path / "requirements.txt").unlink()
    assert [f.code for f in dependency_check(tmp_path, allowlist)] == ["REQUIREMENTS_MISSING"]


def test_secret_scan_skips_git_and_reports_path(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text('password = "should-not-scan-this"')
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "c.py").write_text('client_secret = "abcdefghijklmnop"')
    findings = secret_scan(tmp_path)
    assert [f.refs for f in findings] == [["app/c.py"]]
