"""One-click launcher scripts for a generated application.

The download bundle contains the application source plus these files, so a
person can unzip it and double-click ``run.bat`` (Windows) or ``run.command``
(macOS) / run ``./run.sh`` (Linux) without doing anything else. No Docker is
needed: the script installs the app into a local virtual environment with
Python 3 and Node.js, builds the React frontend and starts the server. If
Python or Node.js is missing, the script explains what to install.

The browser opens automatically once the application answers its health check.
Nothing is installed globally and nothing leaves the machine.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass


@dataclass(frozen=True)
class LauncherFile:
    path: str
    content: str
    executable: bool = False


RUN_SH = r'''#!/usr/bin/env sh
# Starts __NAME__ on this computer and opens it in your browser.
# Usage: ./run.sh        (stop with Ctrl+C)
set -e
cd "$(dirname "$0")"
PORT="${PORT:-8080}"

have() { command -v "$1" >/dev/null 2>&1; }

open_browser() {
  if have open; then open "$1" >/dev/null 2>&1 || true
  elif have xdg-open; then xdg-open "$1" >/dev/null 2>&1 || true
  fi
}

healthy() {
  if have curl; then curl -fs "$1/api/health" >/dev/null 2>&1
  elif have python3; then
    python3 -c "import sys,urllib.request as u; u.urlopen(sys.argv[1], timeout=2)" "$1/api/health" >/dev/null 2>&1
  else return 1
  fi
}

PY=""
for candidate in python3 python; do
  if have "$candidate"; then PY="$candidate"; break; fi
done

if [ -n "$PY" ] && have npm; then
  echo "Starting with $($PY --version 2>&1) and Node.js $(node --version 2>/dev/null)..."
  [ -d .venv ] || "$PY" -m venv .venv
  # shellcheck disable=SC1091
  . .venv/bin/activate
  pip install --quiet -r backend/requirements.txt
  (cd frontend && npm install --no-audit --no-fund && npm run build)
  export FRONTEND_DIST="$PWD/frontend/dist"
  export DATABASE_URL="sqlite:///$PWD/app.db"
  URL="http://localhost:$PORT"
  ( i=0; while [ "$i" -lt 60 ]; do if healthy "$URL"; then open_browser "$URL"; break; fi; i=$((i + 1)); sleep 1; done ) &
  echo "Starting __NAME__ at $URL (press Ctrl+C to stop)"
  cd backend
  exec uvicorn app.main:create_app --factory --host 127.0.0.1 --port "$PORT"
fi

echo "Could not start __NAME__."
echo "Install Python 3.11+ (https://www.python.org/downloads/) and Node.js 20+ (https://nodejs.org/), then run this script again."
exit 1
'''

RUN_COMMAND = r'''#!/usr/bin/env sh
# Double-click on macOS: opens Terminal and runs the application.
cd "$(dirname "$0")"
exec ./run.sh
'''

RUN_BAT = r'''@echo off
rem Starts __NAME__ on this computer and opens it in your browser.
setlocal
cd /d "%~dp0"
if "%PORT%"=="" set PORT=8080

:native
set PY=
where py >nul 2>&1 && set PY=py -3
if not defined PY (where python >nul 2>&1 && set PY=python)
where npm >nul 2>&1
if errorlevel 1 goto missing
if not defined PY goto missing
echo Starting with Python and Node.js...
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
call .venv\Scripts\activate.bat
pip install --quiet -r backend\requirements.txt
if errorlevel 1 goto fail
pushd frontend
call npm install --no-audit --no-fund
if errorlevel 1 goto fail
call npm run build
if errorlevel 1 goto fail
popd
set FRONTEND_DIST=%CD%\frontend\dist
set "DBPATH=%CD:\=/%"
set DATABASE_URL=sqlite:///%DBPATH%/app.db
start "" cmd /c "timeout /t 5 >nul & start "" http://localhost:%PORT%"
echo Starting __NAME__ at http://localhost:%PORT% (press Ctrl+C to stop)
cd backend
uvicorn app.main:create_app --factory --host 127.0.0.1 --port %PORT%
goto end

:missing
echo Could not start __NAME__.
echo Install Python 3.11+ (https://www.python.org/downloads/) and Node.js 20+ (https://nodejs.org/), then run this file again.
goto fail

:fail
echo.
echo Startup failed. Press any key to close.
pause >nul
exit /b 1

:end
endlocal
'''

START_HERE = '''# __NAME__ - run it on your computer

This folder contains the application built by the EY Digital Co-worker
(**__KEY__**, version **__VERSION__**). You need **Python 3.11+** and
**Node.js 20+** installed. Nothing else - no Docker.

## Start it

| Your computer | Do this |
|---|---|
| Windows | Double-click **run.bat** |
| macOS | Double-click **run.command** (if macOS blocks it: right-click it, choose Open) |
| Linux | Run `./run.sh` in a terminal |

The first start takes a few minutes while the application is built. Your
browser opens automatically at **http://localhost:8080** when it is ready.

## Stop it

Press Ctrl+C in the window that is running it (or close the window).

## Check it works

1. Open the application in the browser and try the main journeys.
2. Read `README.md` and `docs/user-guide.md` for what each role can do.
3. `docs/test-evidence.md` shows the automated tests that passed before release.

## Notes

* Everything runs locally; no data leaves your computer.
* The application uses **synthetic demo data** and a **demo sign-in**. It is a
  prototype for validation, not a production deployment.
* Source code, tests and documentation are included so your engineers can
  review and continue the work.
'''


_SAFE_TEXT = re.compile(r"[^A-Za-z0-9 ._-]")


def safe_text(value: str, limit: int = 60, fallback: str = "Application") -> str:
    """Values are placed inside shell and batch scripts, so only harmless characters survive.

    Quotes, ``$``, backticks, ``%``, ``&``, ``|``, ``<``, ``>``, ``^``, ``;`` and newlines are removed: a project
    name chosen by a user must never be able to run a command when the launcher is executed."""
    cleaned = re.sub(r"\s+", " ", _SAFE_TEXT.sub("", value)).strip(" .-")[:limit]
    return cleaned or fallback


def launcher_files(*, name: str, key: str, version: str) -> list[LauncherFile]:
    name, key, version = safe_text(name), safe_text(key, 24, "APP"), safe_text(version, 24, "0.0.0")

    def fill(text: str) -> str:
        return text.replace("__NAME__", name).replace("__KEY__", key).replace("__VERSION__", version)

    return [
        LauncherFile("START-HERE.md", fill(START_HERE)),
        LauncherFile("run.sh", fill(RUN_SH), executable=True),
        LauncherFile("run.command", fill(RUN_COMMAND), executable=True),
        # Windows batch files need CRLF line endings.
        LauncherFile("run.bat", fill(RUN_BAT).replace("\n", "\r\n")),
    ]


def add_launcher_to_zip(zip_bytes: bytes, *, prefix: str, name: str, key: str, version: str) -> bytes:
    """Return ``zip_bytes`` with the launcher files added under ``prefix`` (e.g. ``data-001/``)."""
    source = zipfile.ZipFile(io.BytesIO(zip_bytes))
    names = set(source.namelist())
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info, source.read(info.filename))
        for item in launcher_files(name=name, key=key, version=version):
            path = f"{prefix}{item.path}"
            if path in names:  # never overwrite a file the application itself ships
                continue
            entry = zipfile.ZipInfo(path)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (0o755 if item.executable else 0o644) << 16
            target.writestr(entry, item.content)
    return output.getvalue()
