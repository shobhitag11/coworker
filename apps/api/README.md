# apps/api - Application API

FastAPI application (`coworker_api.main:create_app`). Routers in
`coworker_api/routers/`: `auth`, `projects` (incl. members and workflow
actions), `knowledge` (documents, questions), `artefacts` (artefacts,
versions, edits, diffs, evidence, rendered views), `approvals`, `activity`
(audit, executions, tools, gates, traceability, metrics). Authentication and
project authorisation are in `deps.py`; the API never calls models or the
sandbox - it applies commands from `coworker_orchestrator.commands` and
enqueues jobs. Migrations: `alembic -c apps/api/alembic.ini upgrade head`.
See `docs/api-design.md`.
