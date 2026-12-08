"""Tools offered to the Engineering capability during its agentic loop.

Every tool is executed by the orchestrator, never by the model:

* ``list_files`` / ``read_file``  read-only views of the job workspace
* ``write_file`` / ``delete_file`` go through the file-change policy
  (allowed prefixes, protected paths, file types, size, secret scan)
* ``run_check``                   runs one allowlisted step in the sandbox
* ``finish``                      ends the loop with a summary

Each action is streamed to the live feed and recorded as a tool invocation.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from coworker_agents import AgentTool
from coworker_contracts.capabilities import FileChange
from coworker_contracts.tools import SandboxStep
from coworker_execution import UnsafeChangeError, apply_changes
from coworker_git import GitRepository
from coworker_model_gateway import ToolSpec

from ..context import StageContext
from .common import file_tree

MAX_READ_CHARS = 60_000
OUTPUT_TAIL_CHARS = 8_000
CHECKS: dict[str, SandboxStep] = {
    "build": SandboxStep.BUILD,
    "backend_build": SandboxStep.BACKEND_BUILD,
    "frontend_build": SandboxStep.FRONTEND_BUILD,
    "backend_tests": SandboxStep.TEST,
    "lint": SandboxStep.LINT,
}


class Workbench:
    def __init__(self, ctx: StageContext, repo: GitRepository, *, allowed: tuple[str, ...],
                 protected: tuple[str, ...] = ()) -> None:
        self.ctx, self.repo, self.allowed, self.protected = ctx, repo, allowed, protected
        self.written: set[str] = set()
        self.checks_run: list[tuple[str, bool]] = []

    # ------------------------------------------------------------------ helpers

    def _resolve(self, raw: str) -> str:
        path = PurePosixPath(raw.strip().lstrip("./"))
        if raw.startswith("/") or ".." in path.parts or not path.parts:
            raise ValueError(f"invalid path {raw!r}: use a relative path inside the repository")
        if {"node_modules", ".git", "dist"} & set(path.parts):
            raise ValueError(f"{raw!r} is not part of the source tree")
        return path.as_posix()

    def _guard_protected(self, path: str) -> None:
        if path.startswith(self.protected):
            raise ValueError(f"{path} is protected in this step (owned by the QA capability)")

    # ------------------------------------------------------------------ tools

    def list_files(self, _args: dict[str, Any]) -> str:
        return file_tree(self.repo)

    def read_file(self, args: dict[str, Any]) -> str:
        path = self._resolve(str(args.get("path", "")))
        target = (self.repo.workdir / path).resolve()
        if self.repo.workdir.resolve() not in target.parents or not target.is_file():
            return f"ERROR: {path} does not exist"
        self.ctx.emit("read", f"read {path}", path=path)
        text = target.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_READ_CHARS:
            text = text[:MAX_READ_CHARS] + "\n[file truncated]"
        return text

    def write_file(self, args: dict[str, Any]) -> str:
        path = self._resolve(str(args.get("path", "")))
        self._guard_protected(path)
        content = args.get("content")
        if not isinstance(content, str):
            return "ERROR: content must be a string with the complete file content"
        try:
            apply_changes(self.repo.workdir, [FileChange(path=path, action="update", content=content)], self.allowed)
        except UnsafeChangeError as exc:
            self.ctx.emit("warning", f"Rejected write to {path}: {exc}", path=path)
            return f"ERROR: write rejected by policy: {exc}"
        self.written.add(path)
        lines = content.count("\n") + 1
        self.ctx.emit("file", f"wrote {path} ({lines} lines)", path=path, lines=lines)
        return f"wrote {path} ({lines} lines)"

    def delete_file(self, args: dict[str, Any]) -> str:
        path = self._resolve(str(args.get("path", "")))
        self._guard_protected(path)
        try:
            apply_changes(self.repo.workdir, [FileChange(path=path, action="delete")], self.allowed)
        except UnsafeChangeError as exc:
            return f"ERROR: delete rejected by policy: {exc}"
        self.written.add(path)
        self.ctx.emit("file", f"deleted {path}", path=path, deleted=True)
        return f"deleted {path}"

    def run_check(self, args: dict[str, Any]) -> str:
        name = str(args.get("check", ""))
        step = CHECKS.get(name)
        if step is None:
            return f"ERROR: unknown check {name!r}; choose one of {sorted(CHECKS)}"
        self.ctx.emit("command", f"running {name} in the sandbox", check=name)
        result = self.ctx.run_sandbox(step, self.repo.workdir)
        output = f"{result.stdout}\n{result.stderr}".strip()
        self.checks_run.append((name, result.ok))
        tail = output[-OUTPUT_TAIL_CHARS:]
        self.ctx.emit("command", f"{name}: {'passed' if result.ok else 'failed'}", check=name, ok=result.ok,
                      output=tail[-1500:])
        timed_out = ", timed out" if result.timed_out else ""
        status = "PASSED" if result.ok else f"FAILED (exit code {result.exit_code}{timed_out})"
        return f"{name}: {status}\n{tail}"

    def finish(self, args: dict[str, Any]) -> str:
        summary = str(args.get("summary", "")).strip() or "done"
        return summary

    def tools(self) -> list[AgentTool]:
        path_param = {"type": "string", "description": "Repository-relative path, e.g. backend/app/main.py"}
        return [
            AgentTool(ToolSpec("list_files", "List all source files in the repository.",
                               {"type": "object", "properties": {}, "additionalProperties": False}),
                      self.list_files),
            AgentTool(ToolSpec("read_file", "Read a file from the repository.",
                               {"type": "object", "properties": {"path": path_param}, "required": ["path"],
                                "additionalProperties": False}), self.read_file),
            AgentTool(ToolSpec("write_file", "Create or overwrite a file with its complete content.",
                               {"type": "object", "properties": {
                                   "path": path_param,
                                   "content": {"type": "string", "description": "The complete new file content"}},
                                "required": ["path", "content"], "additionalProperties": False}), self.write_file),
            AgentTool(ToolSpec("delete_file", "Delete a file you created that is no longer needed.",
                               {"type": "object", "properties": {"path": path_param}, "required": ["path"],
                                "additionalProperties": False}), self.delete_file),
            AgentTool(ToolSpec("run_check", "Run a check in the isolated sandbox and return its output. "
                               "'build' = backend import + frontend typecheck and production build; "
                               "'backend_tests' = pytest for backend/tests; 'lint' = ruff.",
                               {"type": "object", "properties": {"check": {"type": "string", "enum": sorted(CHECKS)}},
                                "required": ["check"], "additionalProperties": False}), self.run_check),
            AgentTool(ToolSpec("finish", "Finish this task once the work is complete and the build passes.",
                               {"type": "object", "properties": {"summary": {"type": "string"}},
                                "required": ["summary"], "additionalProperties": False}),
                      self.finish, terminal=True),
        ]
