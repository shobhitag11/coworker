"""End-to-end verification: boot the built application and let the verifier agent use it like a real user.

Two layers (ADR-015):

* **Platform checks** (deterministic): the process starts, ``/api/health`` answers, the web page is served and every
  script and stylesheet it references loads.
* **Verifier agent** (AI, tool loop): reads the backend to learn the real API, walks through every user story over HTTP
  with realistic data, tries the negative cases the stories imply and reports each journey with evidence.

Any failed check is a blocking finding of the ``E2E_VERIFICATION`` gate.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

import httpx

from coworker_agents import AgentTool
from coworker_contracts.tools import SandboxStep
from coworker_execution import Finding
from coworker_execution.preview import PreviewError
from coworker_git import GitRepository
from coworker_model_gateway import ToolSpec

from ..context import StageContext

MAX_BODY_CHARS = 3_000
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
MIN_AGENT_CHECKS = 4
_ASSET = re.compile(r"""(?:src|href)=["']([^"']+\.(?:js|css|mjs))["']""")


def verification_tools(ctx: StageContext, repo: GitRepository, base_url: str) -> tuple[list[AgentTool], list[dict[str, Any]]]:
    """The verifier agent's tools, plus the list that collects the journeys it reports.

    HTTP is confined to the one application instance started for this check.
    """
    base_url = base_url.rstrip("/")
    checks: list[dict[str, Any]] = []

    def list_files(_args: dict[str, Any]) -> str:
        return "\n".join(sorted(p for p in repo.tracked_files() if p.startswith(("backend/", "frontend/src/"))))

    def read_file(args: dict[str, Any]) -> str:
        path = str(args.get("path", ""))
        target = (repo.workdir / path).resolve()
        if not str(target).startswith(str(repo.workdir.resolve())) or not target.is_file():
            return f"ERROR: no such file {path!r}"
        return target.read_text(encoding="utf-8", errors="replace")[:60_000]

    def http_request(args: dict[str, Any]) -> str:
        method = str(args.get("method", "GET")).upper()
        path = str(args.get("path", ""))
        if method not in METHODS or not path.startswith("/") or path.startswith("//") or "://" in path:
            return "ERROR: use method GET/POST/PUT/PATCH/DELETE and a path that starts with a single /"
        headers = {str(k): str(v) for k, v in (args.get("headers") or {}).items() if str(k).lower() != "host"}
        try:
            response = httpx.request(method, base_url + path, headers=headers, timeout=15, json=args.get("json"))
        except httpx.HTTPError as exc:
            return f"ERROR: request failed: {exc}"
        ctx.emit("verify", f"{method} {path} -> {response.status_code}", method=method, path=path,
                 status=response.status_code)
        return f"HTTP {response.status_code}\n{response.text[:MAX_BODY_CHARS]}"

    def report_check(args: dict[str, Any]) -> str:
        check = {"journey": str(args.get("journey", "")).strip()[:160], "passed": bool(args.get("passed")),
                 "evidence": str(args.get("evidence", "")).strip()[:600]}
        if not check["journey"]:
            return "ERROR: journey is required"
        checks.append(check)
        ctx.emit("verify", f"{'PASS' if check['passed'] else 'FAIL'}: {check['journey']}", **check)
        return f"recorded ({len(checks)} checks so far)"

    def finish(args: dict[str, Any]) -> str:
        return str(args.get("verdict", "")).strip() or "done"

    def schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
        return {"type": "object", "properties": properties, "required": required or [], "additionalProperties": False}

    tools = [
        AgentTool(ToolSpec("list_files", "List the backend and frontend source files.", schema({})), list_files),
        AgentTool(ToolSpec("read_file", "Read a source file.", schema({"path": {"type": "string"}}, ["path"])),
                  read_file),
        AgentTool(ToolSpec(
            "http_request", "Send an HTTP request to the running application (paths like /api/...). Returns the "
            "status code and the start of the body.",
            schema({"method": {"type": "string", "enum": sorted(METHODS)}, "path": {"type": "string"},
                    "json": {"description": "JSON request body"}, "headers": {"type": "object"}},
                   ["method", "path"])), http_request),
        AgentTool(ToolSpec(
            "report_check", "Record the outcome of one verified journey or rule.",
            schema({"journey": {"type": "string"}, "passed": {"type": "boolean"}, "evidence": {"type": "string"}},
                   ["journey", "passed", "evidence"])), report_check),
        AgentTool(ToolSpec("finish", "Finish with a one-paragraph verdict once every story was exercised.",
                           schema({"verdict": {"type": "string"}}, ["verdict"])), finish, terminal=True),
    ]
    return tools, checks


def platform_checks(base_url: str) -> list[dict[str, Any]]:
    """Deterministic checks: health, the page, and every asset the page references."""
    checks: list[dict[str, Any]] = []

    def record(journey: str, passed: bool, evidence: str) -> None:
        checks.append({"journey": journey, "passed": passed, "evidence": evidence, "source": "platform"})

    try:
        health = httpx.get(f"{base_url}/api/health", timeout=10)
        record("Backend is up (GET /api/health)", health.status_code == 200, f"HTTP {health.status_code}")
    except httpx.HTTPError as exc:
        record("Backend is up (GET /api/health)", False, str(exc))
        return checks
    try:
        page = httpx.get(f"{base_url}/", timeout=10, follow_redirects=True)
        html = page.text
        is_spa = "<script" in html and 'type="module"' in html
        has_root = 'id="root"' in html
        mounted = has_root or not is_spa  # a module script without a mount point renders a blank page
        record("Web page is served and can render", page.status_code == 200 and bool(html.strip()) and mounted,
               f"HTTP {page.status_code}, " + ("app root found" if has_root else
                                              "no app root" if is_spa else "server-rendered page"))
        assets = _ASSET.findall(html)
        broken = []
        for asset in assets:
            res = httpx.get(urljoin(str(page.url), asset), timeout=10, follow_redirects=True)
            if res.status_code != 200 or not res.content:
                broken.append(f"{asset} -> {res.status_code}")
        record("All scripts and styles of the page load", not broken,
               f"{len(assets)} asset(s); " + ("problems: " + ", ".join(broken) if broken else "all loaded"))
    except httpx.HTTPError as exc:
        record("Web page is served and can render", False, str(exc))
    return checks


def run_verification(ctx: StageContext, repo: GitRepository, *, stories_text: str, feedback: str | None = None) -> tuple[
        list[Finding], list[dict[str, Any]], str]:
    """Run both layers against the workspace. Returns (findings, checks, verdict)."""
    preview = ctx.services.preview
    if preview is None:
        return [], [], "verification skipped: no runtime available"
    ctx.emit("stage", "End-to-end verification: starting the application and testing it like a user")
    build = ctx.run_sandbox(SandboxStep.FRONTEND_BUILD, repo.workdir)
    if not build.ok:
        return ([Finding("E2E_BUILD_FAILED", "blocking", "frontend build failed before verification: "
                         + (build.stdout + build.stderr)[-400:])], [], "")
    key = f"{ctx.project.key}-verify"
    try:
        info = preview.start(key, repo.workdir)
    except PreviewError as exc:
        return [Finding("E2E_START_FAILED", "blocking", f"the application did not start: {exc}")], [], ""
    try:
        checks = platform_checks(info.url)
        for c in checks:
            ctx.emit("verify", f"{'PASS' if c['passed'] else 'FAIL'}: {c['journey']}", **c)
        verdict = ""
        findings = [Finding("E2E_CHECK_FAILED", "blocking", f"{c['journey']}: {c['evidence']}")
                    for c in checks if not c["passed"]]
        if findings:  # nothing else can work if the app or page is broken
            return findings, checks, verdict
        tools, reported = verification_tools(ctx, repo, info.url)
        result = ctx.verifier.verify(
            variables={"stories": stories_text, "feedback": feedback}, tools=tools,
            input_refs=[{"kind": "workspace", "project": ctx.project.key}],
            max_turns=ctx.services.settings.agent_max_turns,
            on_thought=lambda text: ctx.emit("thought", text[:600], capability="testing"))
        verdict = result.summary
        checks.extend({**c, "source": "agent"} for c in reported)
        if not result.finished:
            findings.append(Finding("E2E_INCOMPLETE", "blocking", "the verifier did not finish its walkthrough"))
        failed = [c for c in reported if not c["passed"]]
        findings += [Finding("E2E_CHECK_FAILED", "blocking", f"{c['journey']}: {c['evidence']}") for c in failed]
        if len(reported) < MIN_AGENT_CHECKS:
            findings.append(Finding("E2E_TOO_FEW_CHECKS", "blocking",
                                    f"only {len(reported)} journey check(s) were reported; "
                                    f"at least {MIN_AGENT_CHECKS} are needed"))
        return findings, checks, verdict
    finally:
        preview.stop(key)
