# Data model

Defined in `services/core/coworker_core/db/models.py`; schema migrations in
`apps/api/migrations` (Alembic). Identifiers are UUID strings. All timestamps
are timezone-aware UTC.

```mermaid
erDiagram
    users ||--o{ project_members : has
    projects ||--o{ project_members : has
    projects ||--o{ documents : has
    documents ||--o{ document_chunks : split_into
    projects ||--o{ clarification_questions : asks
    projects ||--o{ artefacts : owns
    artefacts ||--o{ artefact_versions : versioned_as
    artefacts ||--o{ trace_links : source_or_target
    projects ||--o{ approvals : requests
    projects ||--o{ jobs : runs
    jobs ||--o{ agent_executions : records
    jobs ||--o{ tool_invocations : records
    jobs ||--o{ quality_gate_results : evaluates
    agent_executions ||--o{ artefact_versions : produced
    projects ||--o{ audit_events : logs
```

## Tables

| Table | Purpose | Key columns |
|---|---|---|
| `users` | Identities (development directory in the MVP) | `email` (unique), `is_admin`, `is_active` |
| `projects` | One use case and its lifecycle | `key` (e.g. `DATA-001`), brief fields, `state`, `previous_state`, `status_reason`, `pending_revision_gate`, `paused`, `increment`, `planning_notes` |
| `project_members` | Project-level RBAC | `(project_id, user_id, role)` unique |
| `documents` | Uploaded reference material | `classification`, `synthetic_or_approved`, `sha256`, `storage_key`, `injection_suspected`, `chunk_count` |
| `document_chunks` | Extracted text for retrieval | `ordinal`, `text`, `injection_suspected` |
| `clarification_questions` | Discovery questions and answers | `key` (`Q-001`), `round`, `category`, `blocking`, `status`, `answer`, `answered_by` |
| `artefacts` | Stable identity of an artefact | `(project_id, type, key)` unique, `status`, `current_version`, `owner` |
| `artefact_versions` | Immutable versions | `version`, `content` (JSON contract), `content_hash`, `source_refs`, `created_by_type`, `agent_execution_id`, `change_note` |
| `trace_links` | Derived traceability graph | `source_artefact_id` -> `target_artefact_id`, `relation` (field name) |
| `approvals` | Human control points | `gate`, `status`, `required_role`, `snapshot` (exact artefact versions), `decided_by`, `decided_at`, `decision_reason` |
| `jobs` | Durable queue | `job_type`, `payload`, `status`, `attempts`, `max_attempts`, `idempotency_key` (unique), `available_at`, `locked_by`, `result` |
| `agent_executions` | One model call | `capability`, `template_id`, `template_version`, `template_hash`, `provider`, `model`, `input_refs`, `output_refs`, tokens, `latency_ms`, `status`, `error` |
| `tool_invocations` | One tool action | `tool`, `arguments`, `status`, `exit_code`, `duration_ms`, `output_storage_key` |
| `quality_gate_results` | Validator / gate outcomes | `gate`, `passed`, `findings` (`code`, `severity`, `message`, `refs`) |
| `agents` | The project's AI delivery team (size decided per use case) | `key` (`AGT-001`), `name`, `role`, `email` (`@ey.com` for leadership/design/specialists, `@gds.ey.com` for the build team; editable), `capability`, `persona`, `responsibilities`, `skills` |
| `tickets` | Jira-style work items | `key` (`DATA-12`), `type` (epic/story/task/bug/change), `status`, `priority`, `phase`, `increment`, `assignee_id`, `parent_id`, `depends_on`, `task_key`, `commits`, `definition_of_done` |
| `ticket_comments` | Comments, hand-offs and specialist reviews | `author_type` (agent/user/system), `kind`, `body`, `meta` (review recommendations) |
| `ticket_events` | Change log of a ticket | `field`, `old_value`, `new_value`, actor |
| `project_events` | Live progress feed | monotonic `id`, `kind`, `message`, `data` |
| `audit_events` | Append-only audit log | `actor_type`, `actor_id`, `action`, `entity_type`, `entity_id`, `details` (secrets redacted) |

## Artefact model (README section 6)

Every artefact has a stable ID (`artefacts.id`), a human key, a type, a
version, the project, a status, source references, an owner, timestamps and -
through `approvals.snapshot` - approval information.

Artefact contents are the Pydantic contracts in
`contracts/coworker_contracts/artefacts.py`; JSON Schemas are exported to
`contracts/artefacts/*.schema.json`.

| Type | Key | Written by |
|---|---|---|
| UseCaseBrief | `BRIEF-001` | Discovery |
| Requirement | `REQ-nnn` / `NFR-nnn` | Business Analyst |
| Epic, Feature, UserStory, AcceptanceCriterion | `EPIC-`, `FEAT-`, `US-`, `AC-nnn-n` | Business Analyst |
| ArchitectureDocument, ComponentSpecification, DataModel, ApiSpecification, WorkflowSpecification, ArchitectureDecisionRecord | `ARCH-`, `COMP-`, `DM-`, `API-`, `WF-`, `ADR-` | Solution Architect |
| EngineeringTask | `TASK-nnn` | Planner |
| SourceChange | `SC-nnn` | platform (from Engineering/QA/Documentation commits) |
| TestPlan, TestCase | `TP-`, `TC-` | QA |
| TestExecution | `TE-nnn` | platform (sandbox evidence) |
| Defect | `DEF-nnn` | platform (failing tests) |
| ReleasePackage, Runbook | `REL-`, `RB-` | platform |

`SourceChange`, `TestExecution` and `ReleasePackage` are evidence and can never
be edited by users.

## Status lifecycle

```
GENERATED --(validators pass)--> VALIDATED --(gate approved)--> APPROVED --(release approved)--> RELEASED
     ^                                                                     
     +-- any new version (agent regeneration or human edit)
SUPERSEDED: no longer present in a regenerated package (history kept)
```

## Traceability

Trace links are rebuilt deterministically from reference fields after every
generation or edit: any `*_ref`, `*_refs` or `depends_on` field links to the
referenced artefact; `objective_refs` and `source_refs` of kind `brief` link to
the brief. The matrix endpoint follows
requirement -> story -> acceptance criterion -> task -> source change ->
test case -> latest test result (README section 6, "Required traceability
chain").
