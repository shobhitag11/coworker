# Product requirements and implementation status

The product requirements are the plan in the repository `README.md`
(sections 1-17). This document records, item by item, what the MVP
implements, so nothing is claimed that is not built.

## Definition of Done (README section 17)

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Create a project and submit a brief with supporting files | Done | `POST /api/projects`, `POST /documents`; Knowledge page |
| 2 | Discovery identifies gaps and asks clarifying questions | Done | `discovery.initial` / `refine`; blocking questions gate the brief approval |
| 3 | Structured requirements, EPICs, stories and ACs | Done | `RequirementsPackage`; requirements validator |
| 4 | Edit, version, approve or request changes | Done | `PUT /artefacts/{id}`, approvals API, revise command |
| 5 | Architecture package and dependency-aware plan from approved requirements | Done | Solution Architect and Planner stages; plan validator (cycles, ordering) |
| 6 | Every task and code change traces to an approved requirement or decision | Done | plan validator; `SourceChange.task_ref`; trace links; matrix |
| 7 | Working vertical slice in an isolated sandbox | Done for the pilot | local sandbox (ADR-014); `tests/end_to_end`; `pilots/.../generated-app` |
| 8 | Automated tests run and results stored as evidence | Done | `TestExecution` artefacts, JUnit and logs in the object store |
| 9 | Blocking build, test or security findings prevent release readiness | Done | BUILD, QA_GATES and RELEASE_READINESS gates; approvals refuse blocking findings |
| 10 | Documentation generated from actual artefacts and implementation | Done | OpenAPI-derived API reference, injected test evidence, docs restricted to `README.md`/`docs/` |
| 11 | Human approvals and agent/tool activity auditable | Done | `audit_events`, `agent_executions`, `tool_invocations`; Activity page |
| 12 | Pilot journey passes agreed acceptance tests with synthetic data | Done for the recorded scenario | 11 generated tests pass in the sandbox; agreement with a business owner is a human step |
| 13 | Pilot reviewed against a manual baseline; limitations recorded | Not done | Requires a manual baseline (README 15.4); known limitations are recorded in the release package |

## Phase coverage (README section 8)

| Phase | Status |
|---|---|
| 0 Alignment and design | Design artefacts are in `docs/`; business alignment, threat-model sign-off and approved hosting are human activities still open |
| 1 Foundation | Implemented |
| 2 Architecture and planning | Implemented |
| 3 Engineering and sandbox | Implemented (local sandbox, local git system of record) |
| 4 QA and release readiness | Implemented, except vulnerability (CVE) scanning (see security doc) |
| 5 Hardening and reusable capabilities | Not implemented (out of MVP scope): monitoring dashboards, more integrations, industry packs, multi-project access controls beyond project membership, feedback capture, cost controls |

## Deliberately not implemented (README non-goals / open decisions)

* Production deployment, code merge to client repositories, or business-data release by the platform.
* Enterprise SSO, approved cloud, object storage, CI/CD and issue tracker
  integrations - open decisions (README 16). `integrations/issue-tracker` and
  `integrations/ci-cd` contain only a README.
* Stacks other than the approved FastAPI + React/TypeScript template (ADR-010).
* Embedding-based retrieval (requires an approved embedding endpoint; see ADR-004).

## Team, tickets and change management

* The Delivery Lead designs a team per use case (any size) and a kickoff backlog; work is tracked on a Jira-style
  board with comments, hand-offs, bugs routed to engineers, specialist reviews and a change log per ticket.
* Released applications are modified through change requests (impact analysis, tasks, regression-tested
  increment, new tagged version); earlier versions remain available.
* Downloads include one-click launchers for Windows, macOS and Linux.

## Building any use case

A user submits a free-text use case (`POST /api/builds` or the home page). A
live model (OpenAI) produces every artefact and all code; the platform builds,
tests, documents and releases the application and starts a live preview. The
quality of a given build depends on the model and the use case; the gates
ensure that a release only happens when the build, acceptance tests, static
analysis, SAST, secret and dependency checks pass. The Data Request Management
pilot inputs in `pilots/data-request-management/requirements` can be used as a
use case; automated tests use a recorded version of it as a fixture.
