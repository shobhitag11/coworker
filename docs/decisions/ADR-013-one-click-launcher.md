# ADR-013: One-click launcher bundles

- Status: Accepted
- Date: 2026-11-27

## Decision
Every download of a generated application (`GET /api/projects/{id}/download`) is a zip of the
tagged source plus `START-HERE.md`, `run.bat`, `run.command` and `run.sh`
(`coworker_execution/launcher.py`). The scripts start the application on the user's computer and
open the browser when `/api/health` answers: **natively** with Python 3 and Node.js (virtual environment, `npm run build`,
uvicorn, port 8080). Docker is not used (ADR-014). If Python or Node.js is missing the script explains what to install.

Launchers never overwrite a file the application itself ships and add nothing to the repository; they
are added when the zip is created, so applications built before this feature gain them too.

## Consequences
The native route was tested on macOS. The Windows `.bat` shares the same logic but
was not run on Windows in this environment.
