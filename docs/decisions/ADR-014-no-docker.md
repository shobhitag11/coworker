# ADR-014: Run without Docker

Status: accepted. Supersedes the container parts of ADR-006 and the Docker route of ADR-013.

## Context
The platform needed Docker for three things: PostgreSQL, the isolated build/test sandbox and the live preview.
Requiring Docker Desktop made the platform heavy to install and impossible to run on machines without it.
The owner asked for the dependency to be removed.

## Decision
* **Database**: SQLite is the default (`var/coworker.db`, WAL mode, 30 s busy timeout) so the API and the worker
  processes can share it. A PostgreSQL URL in `COWORKER_DATABASE_URL` still works. Run **one** worker with SQLite:
  job claiming relies on SQLite's single-writer lock rather than `FOR UPDATE SKIP LOCKED`.
* **Sandbox**: `LocalSandboxRunner` runs the same allowlisted steps as child processes using a **local toolchain**
  (`make toolchain`): a Python 3.11 venv with `infra/toolchain/requirements.lock` and the approved frontend
  packages from `infra/toolchain/frontend/package-lock.json`, under `var/toolchain/`. Controls: fixed commands,
  working directory = job workspace, clean environment (no secrets), package installation disabled, CPU-time and
  file-size `setrlimit`, wall-clock timeout, process-group kill.
* **Preview**: `PreviewManager` starts the generated backend with the toolchain's uvicorn as a detached local process on
  a free `127.0.0.1` port; pid and port are stored in `var/previews/<key>.preview.json`.
* **Generated applications** no longer ship a Dockerfile or compose file; the launcher (`run.bat`, `run.command`,
  `run.sh`) runs them natively with Python and Node.js.

## Consequences
* Setup: `uv sync`, `npm install`, `make toolchain` (needs Python via uv, Node.js 20+). Nothing else.
* **Weaker isolation than the container sandbox.** There is no network namespace, no read-only filesystem and no
  memory cap: generated code runs as the current user and could reach the network or read that user's files. Use
  the platform on a machine you trust, with synthetic or approved data only. For shared deployments, implement a
  stronger `SandboxRunner` (VM, gVisor/Kata, or a container runtime) behind the same protocol.
* macOS and Linux are supported for the platform itself; the generated app launcher also covers Windows.
* Existing data in an old Docker PostgreSQL volume is not migrated; start with an empty SQLite database (or point
  `COWORKER_DATABASE_URL` at the old PostgreSQL).
