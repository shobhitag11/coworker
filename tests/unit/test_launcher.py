"""One-click launcher bundle."""

import io
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from coworker_execution.launcher import add_launcher_to_zip, launcher_files, safe_text


def _zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_launcher_files_cover_every_platform():
    files = {f.path: f for f in launcher_files(name="Loan Tracker", key="LOAN-001", version="0.1.0")}
    assert set(files) == {"START-HERE.md", "run.sh", "run.command", "run.bat"}
    assert files["run.bat"].content.count("\r\n") > 20 and "\n" not in files["run.bat"].content.replace("\r\n", "")
    assert files["run.sh"].executable and files["run.command"].executable and not files["run.bat"].executable
    assert "Loan Tracker" in files["START-HERE.md"].content and "LOAN-001" in files["START-HERE.md"].content
    assert "__NAME__" not in "".join(f.content for f in files.values())


def test_scripts_run_natively_without_docker():
    files = {f.path: f.content for f in launcher_files(name="App", key="A-001", version="0.1.0")}
    for script in ("run.sh", "run.bat"):
        text = files[script]
        assert "docker" not in text.lower() and "compose" not in text
        assert "venv" in text and "npm run build" in text and "FRONTEND_DIST" in text
        assert "uvicorn app.main:create_app --factory" in text
    assert "/api/health" in files["run.sh"] and "nodejs.org" in files["run.sh"]
    assert "docker" not in files["START-HERE.md"].lower().replace("no docker", "")


def test_shell_scripts_are_valid_posix_shell():
    with tempfile.TemporaryDirectory() as tmp:
        for item in launcher_files(name="My App", key="A-001", version="0.1.0"):
            if item.path.endswith((".sh", ".command")):
                path = Path(tmp) / item.path
                path.write_text(item.content)
                result = subprocess.run(["sh", "-n", str(path)], capture_output=True, text=True, check=False)  # noqa: S603, S607
                assert result.returncode == 0, f"{item.path}: {result.stderr}"


def test_zip_gets_launchers_with_permissions_and_never_overwrites_app_files():
    source = _zip({"app-1/backend/app/main.py": "x = 1", "app-1/run.sh": "custom"})
    combined = add_launcher_to_zip(source, prefix="app-1/", name="App", key="A-001", version="0.2.0")
    archive = zipfile.ZipFile(io.BytesIO(combined))
    names = set(archive.namelist())
    assert {"app-1/START-HERE.md", "app-1/run.bat", "app-1/run.command"} <= names
    assert archive.read("app-1/run.sh") == b"custom"  # the application's own file wins
    assert archive.read("app-1/backend/app/main.py") == b"x = 1"
    mode = archive.getinfo("app-1/run.command").external_attr >> 16
    assert mode & 0o111 and not archive.getinfo("app-1/run.bat").external_attr >> 16 & 0o111


def test_hostile_project_names_cannot_inject_commands_into_the_scripts():
    hostile = 'Loan"; rm -rf ~; echo "$(touch /tmp/pwned)` `id` %COMSPEC% & calc | more > x ^ y\n\r'
    cleaned = safe_text(hostile)
    assert re.fullmatch(r"[A-Za-z0-9 ._-]*", cleaned) and cleaned.startswith("Loan")  # no shell/batch metacharacters
    hostile_files = {f.path: f.content for f in launcher_files(name=hostile, key='K"; id', version="1.0$(id)")}
    sanitised_files = {f.path: f.content for f in launcher_files(name=cleaned, key=safe_text('K"; id', 24, "APP"),
                                                                 version=safe_text("1.0$(id)", 24, "0.0.0"))}
    assert hostile_files == sanitised_files  # the hostile value had exactly the effect of its sanitised form
    for path, text in hostile_files.items():
        if path != "START-HERE.md":  # executable files: none of the injected metacharacter sequences survive
            for payload in ('"; rm', "$(touch", "`id`", "%COMSPEC%", "& calc", "| more", '$(id)'):
                assert payload not in text, (path, payload)
    with tempfile.TemporaryDirectory() as tmp:  # still valid shell after substitution
        path = Path(tmp) / "run.sh"
        path.write_text(hostile_files["run.sh"])
        assert subprocess.run(["sh", "-n", str(path)], capture_output=True, check=False).returncode == 0  # noqa: S603, S607
