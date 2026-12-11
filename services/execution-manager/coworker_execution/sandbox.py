"""Build-and-test sandbox without Docker.

Each allowlisted step runs as a separate child process of the worker, using the local toolchain
(``toolchain.py``: pinned Python venv + approved frontend packages). Controls:

* fixed, allowlisted command per step (``STEP_COMMANDS``); generated code never chooses the command;
* working directory is the job's workspace; ``HOME`` and temp files go to a private directory inside it;
* clean environment: no API keys, tokens or other host variables are passed to the process;
* package installation disabled (``PIP_NO_INDEX``, ``npm_config_offline``) and proxies pointed nowhere;
* CPU-time and file-size limits (``setrlimit``), wall-clock timeout, and the whole process group is
  killed on timeout.

Limitation (see ADR-014): unlike the earlier container sandbox there is no network namespace and no
filesystem isolation, so generated code could in principle reach the network or read files the
current user can read. Use it for prototypes on a machine you trust, with synthetic data.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess  # nosec B404 - fixed argument vectors only
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from coworker_contracts.tools import SandboxResult, SandboxStep
from coworker_core.security import redact_secrets

from .toolchain import INSTALL_HINT, ToolchainMissing, is_ready, venv_bin

MAX_CAPTURE_BYTES = 200_000

# Generated applications have a FastAPI backend in backend/ and a React/Vite
# frontend in frontend/. The frontend's node_modules is a directory of links
# to the approved packages installed in the toolchain ($TOOLCHAIN_FRONTEND),
# so builds work offline.
_LINK_NODE_MODULES = (
    "mkdir -p frontend/node_modules && "
    'for d in "$TOOLCHAIN_FRONTEND"/node_modules/* "$TOOLCHAIN_FRONTEND"/node_modules/.bin; do '
    'ln -sfn "$d" frontend/node_modules/; done'
)
_BACKEND_IMPORT = (
    "cd backend && python -c \"import ast, pathlib\n"
    "for p in sorted(pathlib.Path('app').rglob('*.py')):\n"
    "    ast.parse(p.read_text(encoding='utf-8'), filename=str(p))\n"
    "from app.main import create_app\n"
    "create_app()\n"
    "print('backend build ok')\""
)
_FRONTEND_BUILD = (
    "cd frontend && node node_modules/typescript/bin/tsc --noEmit && "
    "node node_modules/vite/bin/vite.js build --logLevel warn && echo 'frontend build ok'"
)

# Fixed commands - the complete list of what may execute in the sandbox.
STEP_COMMANDS: dict[SandboxStep, list[str]] = {
    SandboxStep.BUILD: ["sh", "-c", f"set -e; {_LINK_NODE_MODULES}; ({_BACKEND_IMPORT}); ({_FRONTEND_BUILD})"],
    SandboxStep.BACKEND_BUILD: ["sh", "-c", f"set -e; {_BACKEND_IMPORT}"],
    SandboxStep.FRONTEND_BUILD: ["sh", "-c", f"set -e; {_LINK_NODE_MODULES}; {_FRONTEND_BUILD}"],
    SandboxStep.TEST: [
        "sh", "-c",
        "cd backend && python -m pytest -q -p no:cacheprovider --junitxml=../.coworker/junit.xml tests",
    ],
    SandboxStep.LINT: ["sh", "-c", "cd backend && ruff check --no-cache --output-format=json app tests"],
    SandboxStep.SAST: ["bandit", "-r", "backend/app", "-f", "json", "-q"],
    SandboxStep.OPENAPI: [
        "sh", "-c",
        "cd backend && python -c \"import json\nfrom app.main import create_app\n"
        "print(json.dumps(create_app().openapi(), indent=2))\"",
    ],
}


class SandboxUnavailable(RuntimeError):
    """The local toolchain is not installed. Not retryable."""


class SandboxRunner(Protocol):
    def run(self, step: SandboxStep, workspace: Path) -> SandboxResult: ...


@dataclass(frozen=True)
class LocalSandboxConfig:
    toolchain: Path
    cpu_seconds: int
    timeout_seconds: int


def _truncate(data: bytes | str | None) -> str:
    raw = data.encode() if isinstance(data, str) else (data or b"")
    text = raw[:MAX_CAPTURE_BYTES].decode("utf-8", "replace")
    if len(raw) > MAX_CAPTURE_BYTES:
        text += "\n[output truncated]"
    return redact_secrets(text)


def clean_environment(toolchain: Path, home: Path, database_file: Path) -> dict[str, str]:
    """The only variables a generated application's build/test process sees."""
    system_path = os.environ.get("PATH", "/usr/bin:/bin")
    windows = {k: os.environ[k] for k in ("SYSTEMROOT", "COMSPEC", "PATHEXT", "USERPROFILE")
               if sys.platform == "win32" and k in os.environ}
    return {
        **windows,
        "PATH": os.pathsep.join([str(venv_bin(toolchain)), system_path]),
        "HOME": str(home), "TMPDIR": str(home), "TEMP": str(home), "TMP": str(home), "LANG": "C.UTF-8",
        "VIRTUAL_ENV": str(toolchain / "venv"),
        "TOOLCHAIN_FRONTEND": str(toolchain / "frontend"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "DATABASE_URL": f"sqlite:///{database_file}",
        "PIP_NO_INDEX": "1", "npm_config_offline": "true", "npm_config_update_notifier": "false",
        "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost",
    }


def find_sh() -> str | None:
    """A POSIX shell: on PATH, or (Windows) inside a Git for Windows install."""
    found = shutil.which("sh")
    if found or sys.platform != "win32":
        return found
    roots = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    git = shutil.which("git")
    if git:  # ...\Git\cmd\git.exe or ...\Git\bin\git.exe -> ...\Git
        roots.append(str(Path(git).resolve().parent.parent))
    for root in filter(None, roots):
        for base in (Path(root), Path(root) / "Git", Path(root) / "Programs" / "Git"):
            for rel in ("usr/bin/sh.exe", "bin/sh.exe"):
                if (base / rel).is_file():
                    return str(base / rel)
    return None


def _limits(cpu_seconds: int):
    def apply() -> None:  # runs in the child between fork and exec
        import resource

        os.setsid()
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
        resource.setrlimit(resource.RLIMIT_FSIZE, (512 * 1024 * 1024, 512 * 1024 * 1024))
    return apply


class LocalSandboxRunner:
    def __init__(self, config: LocalSandboxConfig) -> None:
        self.config = config

    def ensure_available(self) -> None:
        if not is_ready(self.config.toolchain):
            raise SandboxUnavailable(f"build toolchain is not installed; {INSTALL_HINT}")
        if not shutil.which("node"):
            raise SandboxUnavailable("Node.js was not found on PATH")
        if not find_sh():
            raise SandboxUnavailable("a POSIX 'sh' was not found. On Windows, install Git for Windows "
                                     "(https://git-scm.com/download/win) or use WSL")

    def run(self, step: SandboxStep, workspace: Path) -> SandboxResult:
        self.ensure_available()
        workspace = workspace.resolve()
        (workspace / ".coworker").mkdir(exist_ok=True)
        home = workspace / ".coworker" / "home"
        home.mkdir(exist_ok=True)
        env = clean_environment(self.config.toolchain, home, home / "app.db")
        command = list(STEP_COMMANDS[step])
        shell = find_sh()
        if shell and sys.platform == "win32":
            env["PATH"] = os.pathsep.join([env["PATH"], str(Path(shell).parent)])  # mkdir, ln, ... from Git
        command[0] = (shell if command[0] == "sh" else None) or shutil.which(command[0], path=env["PATH"]) or command[0]
        started = time.monotonic()
        process = subprocess.Popen(  # noqa: S603  # nosec B603 - allowlisted step
            command, cwd=workspace, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            preexec_fn=_limits(self.config.cpu_seconds) if sys.platform != "win32" else None,  # noqa: PLW1509
        )
        try:
            stdout, stderr = process.communicate(timeout=self.config.timeout_seconds)
        except subprocess.TimeoutExpired:
            try:
                if sys.platform == "win32":
                    process.kill()
                else:
                    os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                process.kill()
            stdout, stderr = process.communicate()
            return SandboxResult(
                step=step, exit_code=-1, stdout=_truncate(stdout), stderr=_truncate(stderr) + "\n[sandbox timeout]",
                duration_ms=int((time.monotonic() - started) * 1000), timed_out=True,
            )
        return SandboxResult(
            step=step, exit_code=process.returncode, stdout=_truncate(stdout), stderr=_truncate(stderr),
            duration_ms=int((time.monotonic() - started) * 1000),
        )


__all__ = ["STEP_COMMANDS", "LocalSandboxConfig", "LocalSandboxRunner", "SandboxRunner", "SandboxUnavailable",
           "ToolchainMissing"]
