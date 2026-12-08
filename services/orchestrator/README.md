# services/orchestrator - Stateful workflow

`coworker_orchestrator`:

| Module | Responsibility |
|---|---|
| `state_machine.py` | Lifecycle states and validated transitions |
| `approval_matrix.py` | Gates, required roles, artefacts under review, validators, revision jobs |
| `artefact_store.py` | Versioned artefacts, supersession, trace links |
| `validators.py` | Deterministic completeness/traceability checks |
| `jobs.py` | Durable queue, idempotency, claiming, stale-lease recovery |
| `engine.py` | Executes jobs; retries, BLOCKED/FAILED escalation, chaining |
| `context.py` | Services container; per-job recording of agent calls, tools, gates |
| `stages/specification.py` | Discovery, business analysis, architecture, planning |
| `stages/delivery.py` | Development, QA, documentation, release packaging |
| `commands.py` | User commands: approvals, revise, retry, pause, cancel, edits |
| `reporting.py` | Traceability matrix and metrics |
| `rendering.py` | Markdown views from `templates/` |
| `worker.py` | `python -m coworker_orchestrator.worker` |
