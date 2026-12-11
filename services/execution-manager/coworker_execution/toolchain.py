"""Local toolchain for building and testing generated applications (no Docker).

``ensure`` creates, once, under ``<data_dir>/toolchain``:

* ``venv/``      a Python 3.11 virtual environment (independent of the host Python, so 3.15 works)
                 with the approved, fully pinned dependency set
                 (``infra/toolchain/requirements.lock``);
* ``frontend/``  the approved frontend packages installed from the lockfile (``npm ci``).

Generated applications can only use what is installed here: build and test steps run with package
installation disabled (see ``sandbox.py``). Run it with ``python -m coworker_execution.toolchain``.
"""

from __future__ import annotations

import shutil
import subprocess  # nosec B404 - fixed argument vectors only
import sys
from pathlib import Path

from coworker_core.settings import REPO_ROOT, Settings, get_settings

LOCK_DIR = REPO_ROOT / "infra" / "toolchain"
PYTHON_VERSION = "3.11"


class ToolchainMissing(RuntimeError):
    """The toolchain has not been installed. Not retryable; run ``python -m coworker_execution.toolchain``."""


def venv_bin(toolchain: Path) -> Path:
    return toolchain / "venv" / ("Scripts" if sys.platform == "win32" else "bin")


def _uv() -> list[str] | None:
    """uv, from PATH or installed in this Python (it is a dependency); it can fetch Python 3.11 itself."""
    found = shutil.which("uv")
    if found:
        return [found]
    probe = subprocess.run([sys.executable, "-m", "uv", "--version"], capture_output=True)  # noqa: S603  # nosec B603
    return [sys.executable, "-m", "uv"] if probe.returncode == 0 else None


def _compatible_python() -> str | None:
    """A Python 3.11-3.13 for the toolchain: the generated apps' pinned packages have no wheels for newer ones."""
    if (3, 11) <= sys.version_info[:2] <= (3, 13):
        return sys.executable
    for minor in (11, 12, 13):
        found = shutil.which(f"python3.{minor}")
        if found:
            return found
        if sys.platform == "win32" and shutil.which("py"):  # the Windows launcher: py -3.11
            probe = subprocess.run(["py", f"-3.{minor}", "-c", "import sys; print(sys.executable)"],  # noqa: S603, S607
                                   capture_output=True, text=True)  # nosec B603 B607
            if probe.returncode == 0 and probe.stdout.strip():
                return probe.stdout.strip()
    return None


def _require_supported_python(python: str, venv: Path) -> None:
    out = subprocess.run([python, "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],  # noqa: S603
                         capture_output=True, text=True).stdout.split()  # nosec B603
    version = (int(out[0]), int(out[1])) if len(out) == 2 else (0, 0)
    if not (3, 11) <= version <= (3, 13):
        raise ToolchainMissing(
            f"The build environment at {venv} uses Python {version[0]}.{version[1]}, but its packages only exist for "
            f"3.11-3.13 (pip would try to compile them and fail). Delete the folder '{venv.parent}', then run this "
            "again with uv available (pip install -r requirements.txt) or with Python 3.11-3.13 installed.")


def venv_exe(toolchain: Path, name: str) -> Path:
    """Path of a program in the toolchain venv (``.exe`` suffix on Windows)."""
    return venv_bin(toolchain) / (f"{name}.exe" if sys.platform == "win32" else name)


INSTALL_HINT = "run 'python -m coworker_execution.toolchain' once (or start the worker with internet access)"


def is_ready(toolchain: Path) -> bool:
    return (venv_exe(toolchain, "uvicorn").exists() and venv_exe(toolchain, "pytest").exists()
            and (toolchain / "frontend" / "node_modules" / "vite").exists())


def _run(*args: str, cwd: Path | None = None) -> None:
    print("+", " ".join(args), flush=True)
    subprocess.run(args, cwd=cwd, check=True)  # noqa: S603  # nosec B603 - fixed argument vectors


def ensure(settings: Settings | None = None) -> Path:
    toolchain = (settings or get_settings()).toolchain_dir
    if is_ready(toolchain):
        return toolchain
    toolchain.mkdir(parents=True, exist_ok=True)
    uv, npm = _uv(), shutil.which("npm")
    if not npm or not shutil.which("node"):
        raise ToolchainMissing("Node.js 20+ (node and npm) is required to build generated frontends")
    venv = toolchain / "venv"
    if not venv_exe(toolchain, "python").exists():
        if uv:
            _run(*uv, "venv", "--python", PYTHON_VERSION, str(venv))  # downloads 3.11 if the host Python is newer
        else:
            base = _compatible_python()
            if base is None:
                raise ToolchainMissing(f"Python {sys.version_info.major}.{sys.version_info.minor} is too new for the "
                                       "build toolchain; install uv (pip install uv) or Python 3.11-3.13")
            _run(base, "-m", "venv", str(venv))
    python = str(venv_exe(toolchain, "python"))
    _require_supported_python(python, venv)
    if uv:
        _run(*uv, "pip", "install", "--python", python, "--no-deps", "-r", str(LOCK_DIR / "requirements.lock"))
    else:
        _run(python, "-m", "pip", "install", "--no-deps", "-r", str(LOCK_DIR / "requirements.lock"))
    frontend = toolchain / "frontend"
    frontend.mkdir(exist_ok=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copy2(LOCK_DIR / "frontend" / name, frontend / name)
    _run(npm, "ci", "--no-audit", "--no-fund", cwd=frontend)
    return toolchain


if __name__ == "__main__":
    print("Toolchain ready:", ensure())
