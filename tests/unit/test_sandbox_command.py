"""The local sandbox: allowlisted steps, clean environment, no Docker."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from coworker_contracts.tools import SandboxStep
from coworker_execution import STEP_COMMANDS, LocalSandboxConfig, LocalSandboxRunner
from coworker_execution.sandbox import SandboxUnavailable, clean_environment


def test_only_allowlisted_steps_exist():
    assert set(STEP_COMMANDS) == set(SandboxStep)
    assert all("docker" not in " ".join(command) for command in STEP_COMMANDS.values())


def test_environment_is_clean_and_offline(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("COWORKER_OPENAI_API_KEY", "sk-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    env = clean_environment(tmp_path / "tc", tmp_path / "home", tmp_path / "home" / "app.db")
    assert "sk-secret" not in " ".join(env.values()) and "AWS_SECRET_ACCESS_KEY" not in env
    assert env["PIP_NO_INDEX"] == "1" and env["npm_config_offline"] == "true"
    assert env["PATH"].startswith(str(tmp_path / "tc" / "venv"))
    assert env["DATABASE_URL"].startswith("sqlite:///")


def test_missing_toolchain_is_reported_not_retryable(tmp_path: Path):
    runner = LocalSandboxRunner(LocalSandboxConfig(toolchain=tmp_path / "none", cpu_seconds=10, timeout_seconds=10))
    with pytest.raises(SandboxUnavailable, match="coworker_execution.toolchain"):
        runner.run(SandboxStep.TEST, tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX process groups")
def test_timeout_kills_the_step(tmp_path: Path, monkeypatch):
    toolchain = tmp_path / "tc"
    (toolchain / "venv" / "bin").mkdir(parents=True)
    for tool in ("uvicorn", "pytest"):
        (toolchain / "venv" / "bin" / tool).write_text("")
    (toolchain / "frontend" / "node_modules").mkdir(parents=True)
    (toolchain / "frontend" / "node_modules" / "vite").write_text("")
    monkeypatch.setitem(STEP_COMMANDS, SandboxStep.LINT, ["sh", "-c", "sleep 30"])
    runner = LocalSandboxRunner(LocalSandboxConfig(toolchain=toolchain, cpu_seconds=10, timeout_seconds=1))
    real_which = shutil.which
    monkeypatch.setattr("coworker_execution.sandbox.shutil.which",
                        lambda name, path=None: "/usr/bin/node" if name == "node" else real_which(name, path=path))
    result = runner.run(SandboxStep.LINT, tmp_path)
    assert result.timed_out and result.exit_code == -1 and os.path.isdir(tmp_path / ".coworker")


def test_health_reports_missing_toolchain(tmp_path: Path):
    from fastapi.testclient import TestClient

    from coworker_api.main import create_app

    app = create_app()
    app.state.services.sandbox = LocalSandboxRunner(
        LocalSandboxConfig(toolchain=tmp_path / "none", cpu_seconds=10, timeout_seconds=10))
    body = TestClient(app).get("/api/health").json()
    assert body["builder"]["ready"] is False
    assert "toolchain" in body["builder"]["problem"]
