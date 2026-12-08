"""Test doubles for the sandbox and the model provider.

In production every response comes from the configured model (OpenAI). Tests
use ``FakeModelProvider``, which replays the recorded fixture scenario
(``tests/fixtures/scenario``) for structured calls and drives the real
agentic tool loop with scripted tool calls for engineering.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from coworker_contracts.tools import SandboxResult, SandboxStep
from coworker_model_gateway import (
    ChatMessage,
    ChatTurn,
    ModelRequest,
    ProviderResponse,
    ScriptedProvider,
    ToolCall,
    ToolSpec,
    TransientModelError,
)

_TEST_FN = re.compile(r"^def (test_[A-Za-z0-9_]+)\(", re.MULTILINE)


class FakeSandbox:
    """Simulates sandbox steps without running any tools.

    TEST writes a JUnit report in which every ``test_*`` function under
    ``backend/tests`` passes, except functions listed in ``failing`` for the
    first ``fail_runs`` test runs.
    """

    def __init__(self, *, failing: set[str] | None = None, fail_runs: int = 0, build_ok: bool = True) -> None:
        self.failing = failing or set()
        self.fail_runs = fail_runs
        self.build_ok = build_ok
        self.calls: list[SandboxStep] = []
        self.test_runs = 0

    def run(self, step: SandboxStep, workspace: Path) -> SandboxResult:
        self.calls.append(step)
        if step in (SandboxStep.BUILD, SandboxStep.BACKEND_BUILD, SandboxStep.FRONTEND_BUILD):
            return SandboxResult(step=step, exit_code=0 if self.build_ok else 1,
                                 stdout="build ok" if self.build_ok else "",
                                 stderr="" if self.build_ok else "ImportError: boom", duration_ms=1)
        if step == SandboxStep.TEST:
            self.test_runs += 1
            failing = self.failing if self.test_runs <= self.fail_runs else set()
            backend = workspace / "backend"
            cases = []
            for path in sorted((backend / "tests").rglob("test_*.py")):
                module = path.relative_to(backend).with_suffix("").as_posix().replace("/", ".")
                for fn in _TEST_FN.findall(path.read_text(encoding="utf-8")):
                    body = '<failure message="assert False">AssertionError</failure>' if fn in failing else ""
                    cases.append(f'<testcase classname="{module}" name="{fn}" time="0.01">{body}</testcase>')
            report = workspace / ".coworker" / "junit.xml"
            report.parent.mkdir(exist_ok=True)
            report.write_text(f'<testsuites><testsuite name="pytest">{"".join(cases)}</testsuite></testsuites>')
            return SandboxResult(step=step, exit_code=1 if failing else 0, stdout=f"{len(cases)} tests", stderr="",
                                 duration_ms=1)
        if step == SandboxStep.LINT:
            return SandboxResult(step=step, exit_code=0, stdout="[]", stderr="", duration_ms=1)
        if step == SandboxStep.SAST:
            return SandboxResult(step=step, exit_code=0, stdout='{"results": []}', stderr="", duration_ms=1)
        openapi = {"openapi": "3.1.0", "info": {"title": "fake", "version": "0.1.0"},
                   "paths": {"/api/health": {"get": {"summary": "Health"}}}}
        return SandboxResult(step=step, exit_code=0, stdout=json.dumps(openapi), stderr="", duration_ms=1)


class FakeModelProvider:
    """Recorded responses for structured calls; scripted tool calls for agent loops.

    ``overrides`` maps a template id (or ``template_id__key``) to a payload or
    an exception. A list value is consumed one item per call. Engineering
    loops are keyed ``engineering.task__TASK-nnn`` and
    ``engineering.fix__<kind>-<n>`` (kind: qa, build, review); their payload is
    ``{"summary": ..., "changes": [{"path", "action", "content"}]}``.
    """

    name = "scripted"

    def __init__(self, scenario_dir: Path, overrides: dict | None = None) -> None:
        self.base = ScriptedProvider(scenario_dir)
        self.overrides = overrides if overrides is not None else {}
        self.requests: list[ModelRequest] = []
        self.chats: list[list[ChatMessage]] = []
        self._plans: dict[str, list[tuple[str, dict]]] = {}
        self._fix_counts: Counter[str] = Counter()

    def _override(self, *keys: str):
        for key in keys:
            if key in self.overrides:
                value = self.overrides[key]
                if isinstance(value, list):
                    value = value.pop(0) if len(value) > 1 else value[0]
                return True, value
        return False, None

    def complete(self, request: ModelRequest) -> ProviderResponse:
        self.requests.append(request)
        found, value = self._override(f"{request.template_id}__{request.scenario_key}", request.template_id)
        if found:
            if isinstance(value, Exception):
                raise value
            text = value if isinstance(value, str) else json.dumps(value)
            return ProviderResponse(text=text, provider="scripted", model="override")
        return self.base.complete(request)

    # ------------------------------------------------------------------ tool loops

    def _changeset(self, prompt: str) -> dict:
        task = re.match(r"# Task (TASK-\d+):", prompt)
        if task:
            key = task.group(1)
            found, value = self._override(f"engineering.task__{key}")
            if found:
                return value
            path = self.base.scenario_dir / "responses" / f"engineering.implement_task__{key}.json"
            if not path.is_file():
                return {"summary": f"{key}: nothing recorded", "changes": []}
            request = ModelRequest("engineering.implement_task", "1", "h", [], "FileChangeSet", {}, scenario_key=key)
            return json.loads(self.base.complete(request).text)
        kind = "qa" if "acceptance tests" in prompt else "build" if "build failure" in prompt else "review"
        self._fix_counts[kind] += 1
        found, value = self._override(f"engineering.fix__{kind}-{self._fix_counts[kind]}")
        return value if found else {"summary": "no change needed", "changes": []}

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec], max_output_tokens: int) -> ChatTurn:
        self.chats.append(messages)
        prompt = messages[1].content
        if prompt.startswith("---") or "# Task: verify the finished application" in prompt:
            if prompt not in self._plans:
                checks = [("report_check", {"journey": f"Journey {n}", "passed": True, "evidence": "scripted"})
                          for n in range(1, 5)]
                self._plans[prompt] = [("http_request", {"method": "GET", "path": "/api/health"}), *checks,
                                       ("finish", {"verdict": "scripted verification passed"})]
        elif prompt not in self._plans:
            changeset = self._changeset(prompt)
            plan: list[tuple[str, dict]] = [("list_files", {})]
            for change in changeset.get("changes", []):
                if change.get("action") == "delete":
                    plan.append(("delete_file", {"path": change["path"]}))
                else:
                    plan.append(("write_file", {"path": change["path"], "content": change.get("content", "")}))
            plan += [("run_check", {"check": "build"}), ("finish", {"summary": changeset.get("summary", "done")})]
            self._plans[prompt] = plan
        plan = self._plans[prompt]
        step = sum(1 for m in messages if m.role == "assistant")
        name, args = plan[min(step, len(plan) - 1)]
        call = ToolCall(id=f"call-{step}", name=name, arguments=json.dumps(args))
        return ChatTurn(message=ChatMessage("assistant", "", tool_calls=(call,)), provider="scripted",
                        model="scripted-tools", prompt_tokens=sum(len(m.content) for m in messages) // 4,
                        completion_tokens=len(call.arguments) // 4)


def transient(message: str = "throttled") -> TransientModelError:
    return TransientModelError(message)
