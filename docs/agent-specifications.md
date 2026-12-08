# Agent (capability) specifications

Capabilities are logical roles behind one contract (`agents/coworker_agents/base.py`),
not separate services (README section 5.3). Each:

* renders a versioned prompt template (`<capability>/prompts/*.md`, YAML front
  matter `id` + `version`; the file hash is recorded with every call);
* is prefixed by the shared system rules in `common/system.md` (data only, no
  invented facts, uploaded text is untrusted, no secrets, stable keys, cite
  sources);
* receives the JSON Schema of its output contract and must return one JSON
  object, validated by the model gateway;
* has **no direct database, file-system, tool or network access** - the
  orchestrator persists outputs and executes every tool call (Engineering's
  tools are listed below) under policy.

| Capability | Templates | Inputs | Output contract | Guardrails enforced in code |
|---|---|---|---|---|
| Delivery Lead | `delivery_lead.form_team` | use case, uploaded material, fixed stack, phases | `TeamPlan` (agents + kickoff tickets) | required capabilities present, valid assignees/dependencies, tickets in every phase; one automatic correction |
| Specialist reviewer | `reviewer.review` | a ticket, the work products of the phase | `AgentReviewNotes` | non-blocking; recommendations are given to the planner and engineers |
| Change Analyst | `change_analyst.analyse` | change request, requirements, design, tasks, file list, team, next free keys | `ChangeAnalysis` | no key collisions, traceable, acyclic, assigned to engineers; one automatic revision |
| Discovery | `discovery.autonomous` (builds), `discovery.initial`, `discovery.refine` (supervised) | project brief, retrieved documents (untrusted), answered questions, reviewer feedback | `DiscoveryOutput` (brief, questions) | assumptions must cite a source; blocking open issues block approval; brief approval only when no blocking question is open |
| Business Analyst | `business_analyst.generate` | approved brief, answers, documents, previous version + feedback on revision | `RequirementsPackage` | refs resolve; every story has ACs; every functional requirement covered by a story; product owner approves baseline |
| Solution Architect | `solution_architect.generate` | approved requirements, technology catalogue, constraints | `ArchitecturePackage` | catalogue-only technology; every `must` requirement allocated; endpoints trace to stories; workflow states consistent; architect approves |
| Planner | `planner.generate` | approved requirements and architecture, scaffold templates | `DeliveryPlan` | every task traces to a story or ADR/NFR; every story has a task or reason; acyclic dependencies; no dependency on a later milestone; approved scaffold template; technical lead approves |
| Engineering | `engineering.task`, `engineering.fix` (tool loops) | one approved task, its ACs and stories, architecture, coding standards; reads the repository through tools | files written via tools, then `finish` | tools are executed by the orchestrator: writes go through the path/type/size/secret policy, acceptance tests are read-only, checks run only in the sandbox; turn budget `COWORKER_AGENT_MAX_TURNS`; diff reviewed or auto-approved after all gates pass |
| QA | `qa.generate` | in-scope ACs and stories, API/workflow spec, application source | `QaOutput` (plan, cases, test files) | may only write `backend/tests/acceptance/`; one repair if the suite cannot run; every in-scope AC has a case; every case's function exists; results come from the sandbox, not the model; defect fixes may not modify tests |
| Documentation | `documentation.generate` | delivered/deferred stories, source, packaging files | `DocumentationOutput` | may only write `README.md` and `docs/`; API reference generated from the app's real OpenAPI; test evidence and commit facts injected by the platform |

## Scaffolding

Tasks of kind `scaffold` are not sent to a model: the template named in the
task (validated against `templates/architecture/technology-catalogue.yaml`) is
copied from `templates/app-scaffold/<id>`.

## Bounded loops

* Build: `COWORKER_BUILD_MAX_FIX_ITERATIONS` (default 2) Engineering fixes, then BLOCKED.
* QA: `COWORKER_QA_MAX_FIX_ITERATIONS` (default 2) fix/retest iterations; each
  failing test becomes a `Defect` (open -> fixed -> verified, or unresolved).

## Revisions

`changes` revisions pass the previous version plus feedback; `rejected`
revisions regenerate from scratch with the feedback. Keys are kept stable so a
regenerated item becomes a new version of the same artefact.

## Engineering tools

| Tool | Effect |
|---|---|
| `list_files` | repository source tree (no `node_modules`, `dist`, `.git`) |
| `read_file(path)` | file content (up to 60 000 characters) |
| `write_file(path, content)` | whole-file write under `backend/app/`, `backend/tests/` (not `acceptance/`), `frontend/src/`, `frontend/index.html`, `README.md`, `docs/`; policy errors are returned to the model |
| `delete_file(path)` | same policy |
| `run_check(check)` | `build`, `backend_build`, `frontend_build`, `backend_tests`, `lint` in the sandbox; returns pass/fail and the output tail |
| `finish(summary)` | ends the loop |

Old tool outputs are trimmed after 12 messages to bound the context.

## Test fixture

`tests/fixtures/scenario` holds recorded responses for every template (a Data
Request Management build) used by automated tests through
`tests/fakes.FakeModelProvider`, which also drives the Engineering tool loop
with scripted tool calls. It is never used by a running platform.
