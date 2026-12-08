# ADR-010: Agentic engineering on a FastAPI + React stack

- Status: Accepted (supersedes the generated-app stack in ADR-006)
- Date: 2026-11-27

## Context
One-shot "return all files" generation cannot see build or test errors, and
the previous generated-app stack (server-rendered HTML) produced plain UIs.

## Decision
* Generated apps use the `fullstack-fastapi-react` scaffold: FastAPI +
  SQLAlchemy backend in `backend/` (routes under `/api`) and React 19 +
  TypeScript + Vite frontend in `frontend/`, served by the backend.
* The sandbox image adds Node 22 and a pinned, approved set of frontend
  packages; `frontend/node_modules` is a directory of links to them, so builds
  stay offline and the image stays read-only.
* Engineering works in a tool loop (OpenAI tool calling): `list_files`,
  `read_file`, `write_file`, `delete_file`, `run_check` (build / backend_tests
  / lint in the sandbox) and `finish`. Each tool is executed by the
  orchestrator under the file-change policy; policy errors are returned to the
  model so it can correct itself. Acceptance tests (`backend/tests/acceptance`)
  are written by QA and are read-only for Engineering.
* Finished releases are started as a live preview container bound to
  127.0.0.1.

## Consequences
The model iterates against real compiler and test output. Cost and duration
scale with the number of tasks and turns (`COWORKER_AGENT_MAX_TURNS`, default
40 per task). Only the approved packages are available to generated code.
