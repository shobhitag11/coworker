# API design

The API is FastAPI (`apps/api/coworker_api`). The interactive OpenAPI
document is served at `/docs` and `/openapi.json` when the API runs.

## Conventions

* JSON over HTTPS; `Authorization: Bearer <token>` on every endpoint except
  health, catalogue and development sign-in.
* Project-scoped routes live under `/api/projects/{project_id}`. A caller who
  is not a member (and not an administrator) receives **404**, so project
  existence is not disclosed across project boundaries; the attempt is audited.
* Errors return `{"detail": "..."}`: 400 invalid input, 401 unauthenticated,
  403 wrong role, 404 not found, 409 state conflict (wrong lifecycle state, a
  job is running, stale approval, blocking findings), 422 schema/policy
  violation.
* Workflow commands are `POST .../actions/<name>` and return the updated
  project (state, `available_actions`, `active_job`).
* Every response carries `x-request-id` and `x-content-type-options: nosniff`.

## Endpoints

### Operations and reference

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness and configured model provider |
| GET | `/api/catalogue` | Approved technology catalogue and scaffold templates |

### Authentication (development identity provider)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/login` | `{email, password}` -> `{access_token}`; demo account `demo@ey.com` / `demo` (disabled in production) |
| POST | `/api/auth/dev-login` | `{email}` -> `{access_token}` (disabled in production) |
| GET | `/api/auth/me` | Current user |

### Builds (use case -> application)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/builds` `{use_case, name?, autonomy}` | Create a project from a free-text use case (min. 30 characters) and start it; `autonomy` = `autonomous` (default) or `supervised` |
| GET | `/api/projects/{id}/events?after=&limit=` | Live progress feed (poll with the last id) |
| GET | `/api/projects/{id}/files?ref=` | Generated source files (work branch, else `main`) |
| GET | `/api/projects/{id}/files/content?path=&ref=` | One file's content |
| GET | `/api/projects/{id}/download-status` | `{ready, version, reasons[], released_versions[]}`: the latest code is downloadable only when released, all tests and gates pass and no defect is open |
| GET | `/api/projects/{id}/download` | The latest application as a zip. **409 with the reasons** unless `download-status.ready` |
| GET | `/api/projects/{id}/releases/{version}/changes` | Files and patch between a release tag and the previous one (what the AI fixed or improved) |
| GET / POST / DELETE | `/api/projects/{id}/preview` | Preview status / (re)start from `main` / stop |

`GET /api/health` reports the model provider, model and whether it is configured.

### Team, tickets and changes

| Method | Path | Purpose |
|---|---|---|
| GET | `/team` | Agents (name, role, work email, persona, responsibilities) with workload per status |
| PATCH | `/team/{agent_key}` | Edit an AI agent's name, role title or email (`@ey.com` / `@gds.ey.com` only). The new name replaces the old one in comments and ticket history; audited |
| GET | `/now` | Tickets in progress or review with their assignee, and the latest progress message - feeds the status bar |
| GET | `/tickets?status=&agent=&phase=&type=&increment=&q=` | Board data |
| GET | `/tickets/{key}` | Detail: approach, definition of done, relations, commits, comments, change log |
| POST | `/tickets/{key}/comments` | Comment (member roles) |
| PATCH | `/tickets/{key}` | `{priority?, assignee?}`; every change is logged |
| GET | `/tickets/export.csv` | All tickets as CSV |
| POST / GET | `/changes` | Request a change `{title, description, kind}` (RELEASE_READY/CLOSED) / list change tickets |
| GET | `/releases` | Version history, release notes, tags |
| GET | `/report` | Handover report (Markdown) |
| GET | `/download?version=0.1.0` | Zip of an already released version with launchers (`launcher=false` for source only); released tags were verified at release time |

### Projects and membership

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/api/projects` | any user | Projects the user belongs to (all for admins) |
| POST | `/api/projects` | any user | Create project; creator becomes product_owner + contributor |
| GET | `/api/projects/{id}` | member | Detail incl. `my_roles`, `available_actions`, `active_job`, counts |
| PATCH | `/api/projects/{id}` | product_owner, contributor | Edit brief fields (DRAFT only) |
| GET/POST | `/api/projects/{id}/members` | member / product_owner | List / add a role for a user |
| PATCH | `/api/projects/{id}/members/{member_id}` | product_owner | Change a person's display name (the sign-in email never changes) |
| DELETE | `/api/projects/{id}/members/{member_id}` | product_owner | Remove (last product owner is protected) |
| GET | `/api/projects/{id}/jobs` | member | Job history |

### Workflow commands

| Path | Allowed when | Effect |
|---|---|---|
| `actions/start-discovery` | DRAFT | -> DISCOVERY, enqueue discovery |
| `actions/submit-answers` | DISCOVERY, >= 1 answered | enqueue discovery refinement |
| `actions/revise` `{feedback}` | CHANGES_REQUESTED, or BLOCKED/FAILED from DEVELOPMENT/QA | regenerate for the gate / fix on the branch |
| `actions/retry` | BLOCKED, FAILED | return to previous state and re-run the failed job |
| `actions/pause` / `actions/resume` | not terminal | stop / allow job claiming |
| `actions/cancel` `{reason}` | not terminal (product_owner) | -> CANCELLED, queued jobs cancelled, pending approvals superseded |
| `actions/close` | RELEASE_READY | -> CLOSED |

### Knowledge and discovery

| Method | Path | Purpose |
|---|---|---|
| GET | `/documents` | Uploaded documents |
| POST | `/documents` | multipart `file`, `classification`, `synthetic_or_approved` (DRAFT/DISCOVERY) |
| GET | `/documents/{document_id}/chunks` | Extracted text with injection flags |
| GET | `/questions` | Clarifying questions |
| PUT | `/questions/{question_id}` `{answer}` | Answer (DISCOVERY, no running job) |

### Artefacts and views

| Method | Path | Purpose |
|---|---|---|
| GET | `/artefacts?type=...&include_superseded=` | List with status, version, title |
| GET | `/artefacts/{artefact_id}` | Current content, source refs, versions, trace links, `editable` |
| GET | `/artefacts/{artefact_id}/versions/{n}` | A historical version |
| PUT | `/artefacts/{artefact_id}` `{content, note}` | Human edit -> new version, revalidation, refreshed approval |
| GET | `/source-changes/{artefact_id}/diff` | Patch of a commit |
| GET | `/evidence?key=` | Stored log / JUnit evidence (confined to the project) |
| GET | `/views/prd`, `/views/architecture`, `/views/backlog` | Markdown assembled from artefacts |

### Approvals

| Method | Path | Purpose |
|---|---|---|
| GET | `/approvals` | Requests with snapshot, validation result and `can_decide` |
| POST | `/approvals/{approval_id}/decision` `{decision, reason}` | `APPROVED`, `CHANGES_REQUESTED` or `REJECTED` (reason required unless approving) |

A decision is rejected with 409 when the snapshot no longer matches the
current artefact versions, the gate's validator has blocking findings, the
project is not in the gate's review state, or a job is running; with 403 when
the caller lacks the gate's role (audited).

### Activity, traceability and metrics

| Method | Path | Purpose |
|---|---|---|
| GET | `/audit?limit=` | Audit trail (newest first) |
| GET | `/agent-executions` | Model calls |
| GET | `/tool-invocations` | Tool actions |
| GET | `/quality-gates` | Validator and gate results |
| GET | `/traceability` | Matrix rows and coverage percentages |
| GET | `/metrics` | README section 11 co-worker metrics computed from records |
