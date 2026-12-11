"""Live preview of a generated application (no Docker).

Starts the generated backend (which serves the built React frontend) with the toolchain's uvicorn as a
detached local process bound to ``127.0.0.1`` on a free port, so the user can open the application the
co-worker built. The process id and port are kept in ``<workspace>/.coworker/preview.json`` so the API
and the worker, which are separate processes, can both see, stop and replace it.

The process runs with the same clean environment as build/test steps (no secrets, own SQLite file).
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess  # nosec B404 - fixed argument vectors only
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from .sandbox import clean_environment
from .toolchain import INSTALL_HINT, is_ready, venv_exe


class PreviewError(RuntimeError):
    pass


@dataclass(frozen=True)
class PreviewInfo:
    pid: int
    port: int

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


class PreviewManager:
    def __init__(self, toolchain: Path, state_dir: Path) -> None:
        self.toolchain, self.state_dir = toolchain, state_dir

    def _state_file(self, project_key: str) -> Path:
        return self.state_dir / f"{project_key.lower()}.preview.json"

    def status(self, project_key: str) -> PreviewInfo | None:
        try:
            state = json.loads(self._state_file(project_key).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        info = PreviewInfo(pid=int(state["pid"]), port=int(state["port"]))
        if not _alive(info.pid):
            self._state_file(project_key).unlink(missing_ok=True)
            return None
        return info

    def stop(self, project_key: str) -> None:
        info = self.status(project_key)
        if info is not None:
            try:
                if sys.platform == "win32":
                    os.kill(info.pid, signal.SIGTERM)
                else:
                    os.killpg(info.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        self._state_file(project_key).unlink(missing_ok=True)

    def start(self, project_key: str, workspace: Path, wait_seconds: float = 30) -> PreviewInfo:
        if not (workspace / "backend" / "app" / "main.py").is_file():
            raise PreviewError("workspace has no backend/app/main.py")
        if not is_ready(self.toolchain):
            raise PreviewError(f"build toolchain is not installed; {INSTALL_HINT}")
        self.stop(project_key)
        workspace = workspace.resolve()
        home = workspace / ".coworker" / "home"
        home.mkdir(parents=True, exist_ok=True)
        port = _free_port()
        env = clean_environment(self.toolchain, home, home / "preview.db")
        env["FRONTEND_DIST"] = str(workspace / "frontend" / "dist")
        log = (home / "preview.log").open("wb")
        process = subprocess.Popen(  # noqa: S603  # nosec B603 - fixed argument vector
            [str(venv_exe(self.toolchain, "uvicorn")), "app.main:create_app", "--factory", "--host", "127.0.0.1",
             "--port", str(port)],
            cwd=workspace / "backend", env=env, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=sys.platform != "win32",
        )
        info = PreviewInfo(pid=process.pid, port=port)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._state_file(project_key).write_text(json.dumps({"pid": info.pid, "port": info.port}), encoding="utf-8")
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                if httpx.get(f"{info.url}/api/health", timeout=2).status_code == 200:
                    return info
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        logs = (home / "preview.log").read_text(errors="replace")[-800:]
        self.stop(project_key)
        raise PreviewError(f"preview did not become healthy within {wait_seconds:.0f}s: {logs}")
