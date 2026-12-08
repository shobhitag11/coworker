"""Quality and security checks over a generated workspace, and parsers for
the evidence produced by sandbox steps.

Each check returns ``Finding`` objects with a severity of ``blocking`` or
``warning``. Blocking findings prevent release readiness (README section 8,
Phase 4 exit criteria).
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET  # nosec B405 - parses junit produced by our own sandbox run
from dataclasses import asdict, dataclass, field
from pathlib import Path

from coworker_core.security import scan_secrets

_SKIP_DIRS = {".git", ".coworker", "__pycache__", ".venv", "node_modules", "dist"}
_BLOCKING_LINT_CODES = frozenset({"SYNTAX", "E999", "F821", "F822", "F823", "F811"})
_REQUIREMENT_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)(\[[A-Za-z0-9,_\-]+\])?==([A-Za-z0-9.+\-!]+)$")


@dataclass
class Finding:
    code: str
    severity: str  # blocking | warning
    message: str
    refs: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def iter_text_files(workspace: Path):
    for path in sorted(workspace.rglob("*")):
        if not path.is_file() or any(part in _SKIP_DIRS for part in path.relative_to(workspace).parts):
            continue
        try:
            yield path, path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue


def secret_scan(workspace: Path) -> list[Finding]:
    findings = []
    for path, text in iter_text_files(workspace):
        for hit in scan_secrets(text):
            rel = path.relative_to(workspace).as_posix()
            findings.append(Finding("SECRET_DETECTED", "blocking",
                                    f"{rel}:{hit.line} matches rule '{hit.rule}'", [rel]))
    return findings


def load_allowlist(lock_file: Path) -> dict[str, str]:
    """Parse the sandbox image lock file (``name==version`` per line)."""
    allowed: dict[str, str] = {}
    for line in lock_file.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        match = _REQUIREMENT_RE.match(line)
        if match:
            allowed[match.group(1).lower().replace("_", "-")] = match.group(3)
    return allowed


def dependency_check(project_dir: Path, allowlist: dict[str, str]) -> list[Finding]:
    """Every dependency in requirements.txt (runtime) and requirements-dev.txt
    (test tooling, optional) under ``project_dir`` must be pinned and must be in
    the approved catalogue at the approved version."""
    if not (project_dir / "requirements.txt").is_file():
        return [Finding("REQUIREMENTS_MISSING", "blocking", "requirements.txt is missing")]
    findings: list[Finding] = []
    for filename in ("requirements.txt", "requirements-dev.txt"):
        path = project_dir / filename
        if path.is_file():
            findings.extend(_check_requirements_file(path, allowlist))
    return findings


def frontend_dependency_check(package_json: Path, approved_package_json: Path) -> list[Finding]:
    """The frontend may only declare the approved packages at the approved versions."""
    if not package_json.is_file():
        return [Finding("PACKAGE_JSON_MISSING", "blocking", "frontend/package.json is missing")]
    try:
        declared = json.loads(package_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return [Finding("PACKAGE_JSON_INVALID", "blocking", "frontend/package.json is not valid JSON")]
    approved_data = json.loads(approved_package_json.read_text(encoding="utf-8"))
    approved = {**approved_data.get("dependencies", {}), **approved_data.get("devDependencies", {})}
    findings = []
    for section in ("dependencies", "devDependencies"):
        for name, version in (declared.get(section) or {}).items():
            if name not in approved:
                findings.append(Finding("NPM_DEPENDENCY_NOT_APPROVED", "blocking",
                                        f"'{name}' is not in the approved frontend packages"))
            elif approved[name] != version:
                findings.append(Finding("NPM_VERSION_NOT_APPROVED", "blocking",
                                        f"'{name}@{version}' differs from approved version {approved[name]}"))
    return findings


def _check_requirements_file(requirements: Path, allowlist: dict[str, str]) -> list[Finding]:
    findings = []
    filename = requirements.name
    for number, raw in enumerate(requirements.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = _REQUIREMENT_RE.match(line)
        if not match:
            findings.append(Finding("DEPENDENCY_NOT_PINNED", "blocking",
                                    f"{filename}:{number} '{line}' must be pinned as name==version"))
            continue
        name = match.group(1).lower().replace("_", "-")
        version = match.group(3)
        if name not in allowlist:
            findings.append(Finding("DEPENDENCY_NOT_APPROVED", "blocking",
                                    f"'{name}' is not in the approved dependency catalogue"))
        elif allowlist[name] != version:
            findings.append(Finding("DEPENDENCY_VERSION_NOT_APPROVED", "blocking",
                                    f"'{name}=={version}' differs from approved version {allowlist[name]}"))
    return findings


@dataclass
class JUnitCase:
    nodeid: str
    file: str
    function: str
    outcome: str
    duration_seconds: float
    message: str | None


def parse_junit(xml_text: str) -> list[JUnitCase]:
    root = ET.fromstring(xml_text)  # noqa: S314  # nosec B314 - trusted, sandbox-generated report
    cases = []
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        # pytest classname is dotted module path, e.g. tests.test_submission
        module_path = classname.replace(".", "/") + ".py"
        function = name.split("[", 1)[0]
        outcome, message = "passed", None
        for tag in ("failure", "error", "skipped"):
            element = case.find(tag)
            if element is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                message = (element.get("message") or element.text or "")[:2000]
                break
        cases.append(JUnitCase(
            nodeid=f"{module_path}::{name}", file=module_path, function=function,
            outcome=outcome, duration_seconds=float(case.get("time", "0") or 0), message=message,
        ))
    return cases


def parse_bandit(output: str) -> list[Finding]:
    try:
        data = json.loads(output or "{}")
    except json.JSONDecodeError:
        return [Finding("SAST_OUTPUT_INVALID", "blocking", "bandit output could not be parsed")]
    findings = []
    for issue in data.get("results", []):
        severity = issue.get("issue_severity", "LOW").upper()
        location = f"{issue.get('filename', '?')}:{issue.get('line_number', '?')}"
        findings.append(Finding(
            f"SAST_{issue.get('test_id', 'UNKNOWN')}",
            "blocking" if severity in {"HIGH", "MEDIUM"} else "warning",
            f"{location} [{severity}] {issue.get('issue_text', '')}",
            [issue.get("filename", "")],
        ))
    return findings


def parse_ruff(output: str) -> list[Finding]:
    try:
        data = json.loads(output or "[]")
    except json.JSONDecodeError:
        return [Finding("LINT_OUTPUT_INVALID", "blocking", "ruff output could not be parsed")]
    findings = []
    for issue in data:
        location = f"{issue.get('filename', '?')}:{(issue.get('location') or {}).get('row', '?')}"
        # Ruff reports syntax errors without a rule code.
        code = issue.get("code") or "SYNTAX"
        # Syntax errors and undefined names are defects; other findings are
        # warnings shown to the reviewer.
        severity = "blocking" if code in _BLOCKING_LINT_CODES else "warning"
        findings.append(Finding(f"LINT_{code}", severity, f"{location} {issue.get('message', '')}"))
    return findings
