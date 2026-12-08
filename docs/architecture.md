# Architecture

This document describes the implemented MVP. It follows the logical
architecture in README section 5 and records where the implementation makes a
concrete choice (see `docs/decisions/`).

**Team and tickets (ADR-011).** A Delivery Lead designs a delivery team per use case and a kickoff
backlog; stage handlers run as the matching team member; tickets, comments and change logs record who did
what; specialists review; QA raises bugs for the responsible engineer. **Changes (ADR-012)** to a released
version become change tickets with impact analysis, regression-tested increments and tagged versions.

**In one sentence:** a user describes a use case; a live OpenAI model, working
through typed capability contracts and an agentic tool loop, produces
requirements, architecture, a plan, a FastAPI + React application, acceptance
tests and documentation; every build and test runs in a local resource-limited
sandbox; gates are decided automatically (autonomous) or by people
(supervised); progress streams to the browser and the released app starts as a
live preview.

## 1. Logical view

```mermaid
flowchart TB
    U[Business user / reviewers] --> WEB[apps/web - Next.js project workspace]
    WEB --> API[apps/api - FastAPI application API]
    API --> CMD[orchestrator.commands - validated workflow commands]
    CMD --> DB[(SQLite - project state, artefacts, approvals, audit)]
    CMD --> Q[jobs table - durable job queue]
    W[orchestrator.worker] --> Q
    W --> ENG[orchestrator.engine - checkpointed stage handlers]
    ENG --> AG[agents - 7 capabilities]
    AG --> GW[model-gateway - policy, schema validation, metering]
    GW --> P1[OpenAI provider - structured output + tool calling]
    GW --> P2[Azure OpenAI provider]
    ENG --> EV[(project_events - live feed)]
    WEB -->|poll events| API
    ENG --> PV[Preview process - released app on 127.0.0.1]
    ENG --> KN[knowledge - intake + BM25 retrieval]
    ENG --> EX[execution-manager - safe file changes, scans, scaffold]
    EX --> SB[Local sandbox - clean env, limits, timeout]
    ENG --> GIT[integrations/git - allowlisted git operations]
    GIT --> REPO[(Local bare repository per project)]
    ENG --> OBJ[(Object store - documents, diffs, logs, evidence, archives)]
    API --> ID[integrations/identity - dev identity + JWT]
```

## 2. Layer to code mapping (README section 5.2)

| Layer | Implementation |
|---|---|
| Experience | `apps/web` - ten workspace areas from README section 4 |
| Application API | `apps/api/coworker_api` - routers, schemas, auth dependencies |
| Orchestration | `services/orchestrator/coworker_orchestrator` - state machine, job queue, engine, stage handlers, commands |
| Agent capabilities | `agents/coworker_agents` - Discovery, Business Analyst, Solution Architect, Planner, Engineering, QA, Documentation |
| Knowledge | `services/knowledge` (uploads, retrieval), `templates/` (catalogue, coding standards, renderers) |
| Execution | `services/execution-manager` (sandbox, file-change policy, scans, scaffolding), `integrations/git` |
| Data | `services/core/coworker_core/db` (SQLAlchemy models), Alembic migrations in `apps/api/migrations`, object store |
| Governance | `integrations/identity`, RBAC in `apps/api/coworker_api/deps.py` and `orchestrator/commands.py`, approval matrix, audit |

`services/core` is shared by the API and the worker (settings, persistence,
object store, audit and content-safety utilities). It is not listed in README
section 9 but is required so the API and orchestrator do not import each other.

## 3. Process model

* **API process** (`make api`) - validates requests, applies commands inside a
  transaction, and enqueues jobs. It never calls a model or the sandbox.
* **Worker process** (`make worker`) - claims one job at a time with
  `SELECT ... FOR UPDATE SKIP LOCKED`, runs the stage handler, persists results
  and enqueues chained follow-up jobs. Several workers can run in parallel.
* **Web process** (`make web`) - a client-side Next.js app that calls the API
  with a bearer token and polls the project while a job is active.
* **Inline mode** (`COWORKER_ORCHESTRATOR_INLINE=true`) - the API drains the
  queue synchronously after a command. Used only by automated tests; refused in
  production by settings validation.

## 4. Orchestration (README section 5.4)

The project is a stateful, checkpointed workflow rather than a free-running
agent conversation:

* **Explicit state.** `ProjectState` and the `TRANSITIONS` table in
  `state_machine.py`; every change is validated and audited.
* **Typed artefacts between capabilities.** Each capability returns one
  Pydantic contract (`contracts/coworker_contracts/capabilities.py`); the
  orchestrator persists items as versioned artefacts.
* **Approval gates.** `approval_matrix.py` defines six gates, the role that
  decides each, the artefacts under review and the validator that must pass.
* **Retries and escalation.** Transient model errors are retried with
  exponential backoff (`COWORKER_JOB_MAX_ATTEMPTS`); other errors move the
  project to `FAILED`; failed quality gates after bounded fix loops move it to
  `BLOCKED`. Both offer *retry*; `BLOCKED`/`FAILED` in development or QA also
  offer *revise with guidance*.
* **Idempotency.** Jobs have a unique `idempotency_key`; identical artefact
  content does not create a new version; branches are recreated from `main`.
* **Recording.** Each model call is an `AgentExecution` with template id,
  version and hash, provider, model, input and output artefact versions,
  tokens, latency and status. Tool calls are `ToolInvocation`s with logs in the
  object store. Records of failed calls survive the rollback of their job.
* **Pause / resume / cancel / revise** are commands; a paused project's jobs
  are not claimed; cancellation is checked at checkpoints inside long stages.

### Workflow

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> DISCOVERY: start discovery
    DISCOVERY --> DISCOVERY: answers submitted (refine)
    DISCOVERY --> REQUIREMENTS_REVIEW: brief approved -> Business Analyst
    REQUIREMENTS_REVIEW --> REQUIREMENTS_APPROVED: product owner approves
    REQUIREMENTS_APPROVED --> ARCHITECTURE_REVIEW: Solution Architect
    ARCHITECTURE_REVIEW --> ARCHITECTURE_APPROVED: architect approves
    ARCHITECTURE_APPROVED --> PLANNING: Planner
    PLANNING --> DEVELOPMENT: technical lead approves
    DEVELOPMENT --> QA: build passes
    QA --> RELEASE_REVIEW: tests + docs, engineer approves merge, release packaged
    RELEASE_REVIEW --> RELEASE_READY: release owner approves
    RELEASE_READY --> CLOSED
    note right of QA: CHANGES_REQUESTED, BLOCKED, FAILED, CANCELLED\nare reachable from working states
```

### Jobs per stage

| Job | Capability / work | Result |
|---|---|---|
| `team_formation` | Delivery Lead: team + kickoff backlog (always first) | agents, epics, tickets; schedules discovery |
| `discovery` | Discovery (`initial` or `refine` template) | brief, questions; DISCOVERY_BRIEF approval when no blocking question is open |
| `business_analysis` | Business Analyst | requirements package -> REQUIREMENTS_REVIEW |
| `architecture` | Solution Architect | architecture package -> ARCHITECTURE_REVIEW |
| `planning` | Planner | tasks -> PLANNING (DELIVERY_PLAN approval) |
| `change_analysis` | Change Analyst: impact, stories, criteria, tasks for a change request | change tickets; CHANGE_IMPACT approval -> development |
| `development` | scaffold, then an Engineering tool loop per milestone-1 task (read/write files, run builds/tests in the sandbox), bounded build-fix loop | branch `coworker/increment-n` -> QA |
| `qa` | QA writes acceptance tests (one repair if they cannot run), sandbox build/test/lint/SAST, secret and dependency scans, bounded Engineering fix loop | TestExecution evidence, defects |
| `documentation` | real OpenAPI export + Documentation capability | docs committed to the branch; CODE_MERGE approval |
| `release_packaging` | merge to `main`, archive, release notes, runbook, readiness gate; autonomous: release approval + live preview | ReleasePackage -> RELEASE_REVIEW / RELEASE_READY |

In **autonomous** projects (ADR-009) each stage decides its own gate when
validation passed and schedules the next job; a failing validation triggers one
automatic revision with the findings as feedback, then BLOCKED.

### Live progress

Stage handlers call `ctx.emit(kind, message, **data)`, which appends a
`project_events` row and commits immediately. Kinds: `stage`, `info`, `agent`,
`thought`, `task`, `file`, `command`, `commit`, `test`, `gate`, `approval`,
`success`, `warning`, `error`, `preview`. The web app polls
`GET /api/projects/{id}/events?after=<last id>` every second while a job runs.

`development -> qa -> documentation` are chained without a human gate; every
other transition requires a decision.

## 5. Model gateway

`ModelGateway.generate(request, contract)` redacts secrets from messages,
calls the provider, parses JSON (accepting one Markdown fence), validates it
against the contract with `extra="forbid"`, and on failure performs one repair
attempt that feeds the validation error back. Output that is still invalid
raises `ModelOutputError`. Providers:

* `openai` (default) - REST chat completions: `response_format=json_schema`
  for structured outputs and function tools for agent loops.
* `azure_openai` - the same for an Azure OpenAI deployment.
* Transient errors (408/409/429/5xx, timeouts) are retried by the gateway
  (3 retries with backoff) and then by the job. A missing key yields an
  `UnconfiguredProvider` that fails with a clear message.
* Tests use a recorded fixture provider (`tests/fakes.py`), never production.

## 6. Sandbox

Each allowlisted step (`build` = backend import + frontend `tsc` + `vite build`,
`backend_build`, `frontend_build`, `test` = backend pytest, `lint`, `sast`,
`openapi`) runs as a child process in the job workspace with a clean environment, package
installation disabled, CPU-time/file-size limits and a wall-clock timeout (ADR-014). The local
toolchain (`make toolchain`) holds Python with the pinned set in `infra/toolchain/requirements.lock`
and the pinned frontend packages in `infra/toolchain/frontend/package-lock.json`; both are also the
dependency allowlists. The released app runs as a **preview** process bound to 127.0.0.1 only.

## 7. Storage

* SQLite by default (PostgreSQL optional) for all metadata - see `docs/data-model.md`.
* Object store (`LocalObjectStore`, `var/objects`) for uploads, diffs, tool
  logs, JUnit evidence and release archives. Keys are validated and confined.
* One bare git repository per project (`var/repositories/<key>.git`) as the
  system of record for generated code; job workspaces in `var/workspaces`.

## 8. Web workspace

| Area (README section 4) | Route |
|---|---|
| Describe a use case and build it | `/projects` |
| Team (agents, roles, workload) / Board (Kanban, list, ticket detail) | `/projects/{id}/team`, `/board`, `/tickets/{key}` |
| Change requests, versions, handover report | `/projects/{id}/changes` |
| Run & monitor: live feed, preview, launcher download | `/projects/{id}` |
| Generated code browser | `/projects/{id}/code` |
| Project brief, team, metrics | `/projects/{id}/overview` |
| Knowledge upload | `/projects/{id}/knowledge` |
| Discovery | `/projects/{id}/discovery` |
| Requirements (+ traceability, PRD view) | `/projects/{id}/requirements` |
| Architecture (+ Mermaid diagram) | `/projects/{id}/architecture` |
| Delivery plan | `/projects/{id}/plan` |
| Build workspace (diffs, build and tool logs) | `/projects/{id}/build` |
| Quality (gates, executions, defects, release) | `/projects/{id}/quality` |
| Approvals | `/projects/{id}/approvals` |
| Project activity (jobs, agent executions, audit) | `/projects/{id}/activity` |
| Artefact detail, versions, trace links, edit | `/projects/{id}/artefacts/{artefactId}` |

Artefact statuses GENERATED, VALIDATED, APPROVED, RELEASED and SUPERSEDED have
distinct visual treatments (README section 4).
