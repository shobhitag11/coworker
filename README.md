# EY Digital Co-worker

> **Product plan and implementation blueprint**  
> **Version:** 0.1  
> **Status:** Proposed MVP  
> **Pilot application:** AI-powered Data Request Management for an energy and utilities use case

---

## Implementation (MVP)

Describe a business use case in plain language. A **delivery team of AI agents is designed for that
use case** (any size, any roles) and works from a Jira-style board: the co-worker uses a live
OpenAI model to write the requirements, design the architecture, plan the
work, **code a FastAPI + React application through an agentic tool loop, test
it in a local resource-limited sandbox, document it and start it** - streaming every
step to the browser. Gates are decided automatically when validation passes
(autonomous) or by people (supervised).

| | |
|---|---|
| Quick start | [docs/getting-started.md](docs/getting-started.md) - `pip install -r requirements.txt`, then run the API, worker and web (no `make` needed) |
| Architecture | [docs/architecture.md](docs/architecture.md), decisions in [docs/decisions/](docs/decisions/) |
| Data model / API | [docs/data-model.md](docs/data-model.md), [docs/api-design.md](docs/api-design.md) |
| Capabilities | [docs/agent-specifications.md](docs/agent-specifications.md) |
| Security and governance | [docs/security-and-governance.md](docs/security-and-governance.md) |
| Evaluation and tests | [docs/evaluation-plan.md](docs/evaluation-plan.md) - `make test`, `make evaluate` |
| Team, tickets and changes | [ADR-011](docs/decisions/ADR-011-dynamic-delivery-team-and-tickets.md), [ADR-012](docs/decisions/ADR-012-change-management-and-versions.md), [ADR-013](docs/decisions/ADR-013-one-click-launcher.md) |
| What is and is not built | [docs/product-requirements.md](docs/product-requirements.md) |

---

## 1. Product vision

Build an enterprise-ready **Digital Software Delivery Co-worker** that turns a business problem, natural-language brief, and supporting documents into a governed, tested, deployable software solution.

A user should be able to describe a business need and have the co-worker:

1. Discover missing information and clarify the problem.
2. Produce a structured use-case brief and requirements specification.
3. Generate an EPIC, features, user stories, and acceptance criteria.
4. Design the solution architecture, data model, APIs, and workflows.
5. Decompose the solution into sequenced engineering tasks and dependencies.
6. Generate frontend, backend, database, and integration code.
7. Build and run automated tests, analyse failures, and propose fixes.
8. Prepare deployment assets, technical documentation, and user guidance.
9. Request human approval at defined control points and preserve an auditable record of decisions and changes.

**Product principle:** the co-worker owns and coordinates the delivery workflow; specialised capabilities perform bounded work. It is not a free-form chatbot that generates disconnected artefacts.

## 2. Goals and non-goals

### Goals

- Convert business intent into structured, reviewable engineering artefacts.
- Maintain traceability from business requirements through stories, tasks, code, and tests.
- Generate a working application in an isolated development environment.
- Use reusable engineering patterns and approved enterprise standards.
- Make progress, blockers, decisions, approvals, and artefact versions visible.
- Support human review and controlled autonomy.
- Make the platform extensible to multiple industries and use cases.

### Non-goals for the MVP

- Unrestricted access to client or EY production systems.
- Autonomous production deployment or code merge.
- Fully autonomous decisions about regulated, sensitive, or high-impact business data.
- Support for every programming language, cloud, ticketing system, and CI/CD provider.
- Training a foundation model from scratch.
- Treating generated code or LLM output as correct without tests and review.

## 3. First pilot: Data Request Management

### 3.1 Business problem

An energy and utilities organisation receives data requests from internal business teams and other authorised stakeholders. Handling a request can involve manual intake, clarification, classification, identifying data owners, access checks, approvals, data retrieval, validation, response preparation, and audit logging.

The pilot will demonstrate how the Digital Co-worker can build an application that streamlines this lifecycle.

### 3.2 Target users

- **Requester:** submits a request and tracks its status.
- **Data owner:** reviews assigned requests and fulfils approved requests.
- **Approver:** approves, rejects, or requests changes to access or release.
- **Administrator:** manages request categories, routing rules, owner directory, and reference data.
- **Auditor:** reviews status history, decisions, and evidence.

### 3.3 Pilot workflow

1. Requester submits a data request using a web form.
2. AI extracts structured fields such as business purpose, data subject, geography, date range, granularity, urgency, and requested format.
3. Validation checks required fields and identifies ambiguity.
4. The requester answers clarifying questions where needed.
5. The request is classified and routed to a configured data owner.
6. Access and approval rules are evaluated.
7. An authorised owner retrieves or attaches permitted sample data.
8. Validation checks completeness, schema, and basic data quality.
9. A human reviewer approves the response package for release.
10. The requester receives the response and the request is closed.
11. The system retains an auditable history of actions and decisions.

### 3.4 MVP scope

**In scope**

- Request submission and attachment upload.
- AI-assisted extraction, classification, and clarification.
- Configurable request categories and owner routing.
- Request status lifecycle and task assignment.
- Role-based review and approval screens.
- Sample-data attachment and response preparation.
- Notifications within the application.
- Request history and audit events.
- Dashboard for request volume, ageing, status, and turnaround.
- Synthetic or explicitly approved sample data only.

**Out of scope for the first pilot**

- Direct connection to production utility data platforms.
- Autonomous release of sensitive data.
- Complex enterprise identity federation beyond the approved development setup.
- Automatic integration with every operating company's workflow tools.
- Production-grade SLA commitments.

### 3.5 Example EPIC and stories

**EPIC-001 — Automate Data Request Intake and Fulfilment**

Enable authorised business users to submit and track data requests through an intelligent workflow that supports request validation, classification, routing, approval, fulfilment, and auditable response delivery.

| Story | User story | Indicative acceptance criteria |
|---|---|---|
| US-001 | As a requester, I want to submit a data request so that the fulfilment team receives a consistent request. | Required fields are validated; a unique request ID is generated; the requester can view the submitted request. |
| US-002 | As a requester, I want the system to identify missing information so that I can complete my request. | Missing fields are shown with explanations; the request remains in clarification status until required details are supplied. |
| US-003 | As a data owner, I want requests routed to the correct queue so that I can process relevant requests. | Routing uses configured category and ownership rules; unmatched requests enter an administrator queue. |
| US-004 | As an approver, I want to approve or reject a request so that access and release remain controlled. | Only authorised roles can decide; a reason is recorded; every decision is timestamped. |
| US-005 | As a data owner, I want to attach a fulfilment package so that the requester receives the requested output. | Attachments are type/size checked; the package is associated with the request; release requires approval. |
| US-006 | As an auditor, I want to review request history so that decisions and changes are traceable. | Actor, action, timestamp, and relevant status transition are recorded and viewable by authorised users. |
| US-007 | As an administrator, I want to configure routing rules so that request ownership can be maintained without code changes. | Rules can be added, edited, activated, and deactivated with an audit record. |
| US-008 | As a manager, I want a dashboard of request volumes and ageing so that I can monitor operational performance. | Dashboard filters by date, status, category, and owner; figures match the underlying request records. |

## 4. Product experience

The platform should provide a project workspace with the following main areas:

1. **Create project:** describe the business problem, desired outcome, users, constraints, systems, and success measures.
2. **Knowledge upload:** add business process documents, sample forms, policies, data dictionaries, API specifications, and approved reference materials.
3. **Discovery:** answer the co-worker's clarifying questions and review its understanding of the problem.
4. **Requirements:** inspect and edit the use-case brief, PRD, EPICs, stories, and acceptance criteria.
5. **Architecture:** review architecture diagrams, component descriptions, data models, APIs, security design, and key decisions.
6. **Delivery plan:** inspect tasks, dependencies, priorities, estimates, and milestones.
7. **Build workspace:** view generated files, code changes, build logs, and development environment status.
8. **Quality:** inspect test plans, test execution, defects, security findings, and quality gates.
9. **Approvals:** review items that require an authorised human decision.
10. **Project activity:** view agent actions, tool calls, versions, decisions, errors, and audit events.

The interface must clearly distinguish generated, validated, approved, and released artefacts.

## 5. Proposed system architecture

### 5.1 Logical architecture

```mermaid
flowchart TB
    U[Business User / Product Owner] --> UI[Web App: Project Workspace]
    UI --> API[Application API]
    API --> ORCH[Stateful Orchestrator]

    ORCH --> DISC[Discovery Capability]
    ORCH --> BA[Business Analyst Capability]
    ORCH --> ARCH[Solution Architect Capability]
    ORCH --> PLAN[Planning Capability]
    ORCH --> ENG[Engineering Capability]
    ORCH --> QA[QA Capability]
    ORCH --> DOC[Documentation Capability]

    DISC --> KB[Enterprise Knowledge and Templates]
    BA --> KB
    ARCH --> KB
    ENG --> KB
    ORCH <--> DB[(Project Metadata and State DB)]
    ORCH <--> OBJ[(Artefact and File Store)]

    ENG --> SANDBOX[Isolated Build and Test Environment]
    SANDBOX --> GIT[Approved Source Repository]
    QA --> SANDBOX
    SANDBOX --> CI[Controlled CI Pipeline]

    API --> GOV[Identity, Policy, Audit and Approval Controls]
    ORCH --> GOV
    CI --> GOV
```

### 5.2 Architectural layers

| Layer | Responsibilities |
|---|---|
| Experience | Chat/intake, project workspace, artefact viewers, status dashboard, approval UI |
| Application API | Project APIs, authentication integration, validation, upload handling |
| Orchestration | Stateful workflow, task graph, agent dispatch, retries, checkpoints, cancellation |
| Agent capabilities | Discovery, BA, architecture, planning, engineering, QA, documentation |
| Knowledge | Approved patterns, templates, coding standards, reference architectures, retrieval |
| Execution | Repository operations, isolated code execution, build tools, test runners, CI/CD |
| Data | Project metadata, artefact versions, logs, audit events, object storage |
| Governance | SSO, RBAC, policy enforcement, secrets, approvals, audit, security controls |

### 5.3 Agent/capability responsibilities

Agents should initially be logical roles implemented behind a common orchestration contract. They do not need to be separate autonomous services or separate LLMs.

| Capability | Inputs | Outputs | Guardrails |
|---|---|---|---|
| Discovery | User brief, uploaded material, project context | Clarifying questions, use-case brief, assumptions, open issues | Must identify unknowns; must not silently invent facts |
| Business Analyst | Approved discovery brief | PRD, requirements, EPICs, stories, acceptance criteria | Structured schema; requirement coverage checks; human approval |
| Solution Architect | Approved requirements, constraints, standards | Architecture, components, data model, API contracts, ADRs | Approved technology catalogue; security review; architecture approval |
| Planner | Approved stories and architecture | Tasks, dependencies, sequence, estimates, milestones | Every task traces to a story or technical requirement |
| Engineering | Approved task, specifications, repository context | Code changes, migrations, configuration, build output | Sandbox only; least privilege; dependency and secret scanning |
| QA | Requirements, acceptance criteria, code, test environment | Test plan, test code, execution results, defects | Must provide evidence; failed gates block completion |
| Documentation | Approved artefacts, implementation, test results | README, runbooks, API docs, user guide, release notes | Must reflect actual implementation and test outcomes |

### 5.4 Orchestration pattern

Use a **stateful, checkpointed workflow** rather than a free-running multi-agent conversation.

- Model the project as a directed task graph.
- Persist the status and outputs of each step.
- Pass versioned, typed artefacts between capabilities.
- Require approval before crossing defined gates.
- Support retries for transient tool failures and escalation for persistent failures.
- Make actions idempotent where possible.
- Record model, prompt/template version, tool, input artefact version, output version, and execution result.
- Allow a user to pause, resume, cancel, or revise a project.

## 6. Artefact and traceability model

Every generated artefact should have a stable ID, type, version, project ID, status, source references, owner, timestamps, and approval information.

### Core artefact types

- `UseCaseBrief`
- `Requirement`
- `Epic`
- `Feature`
- `UserStory`
- `AcceptanceCriterion`
- `ArchitectureDocument`
- `ArchitectureDecisionRecord`
- `ComponentSpecification`
- `DataModel`
- `ApiSpecification`
- `WorkflowSpecification`
- `EngineeringTask`
- `SourceChange`
- `TestPlan`
- `TestCase`
- `TestExecution`
- `Defect`
- `ReleasePackage`
- `Runbook`

### Required traceability chain

```text
Business objective
  -> Requirement
    -> EPIC / Feature
      -> User story
        -> Acceptance criterion
          -> Engineering task
            -> Source change
              -> Test case and execution evidence
```

Technical tasks such as security, observability, and infrastructure should link to an approved architecture decision or non-functional requirement.

### Example project lifecycle states

`DRAFT -> DISCOVERY -> REQUIREMENTS_REVIEW -> REQUIREMENTS_APPROVED -> ARCHITECTURE_REVIEW -> ARCHITECTURE_APPROVED -> PLANNING -> DEVELOPMENT -> QA -> RELEASE_REVIEW -> RELEASE_READY -> CLOSED`

A project may also enter `BLOCKED`, `CHANGES_REQUESTED`, `CANCELLED`, or `FAILED`. State transitions must be validated by the application, not inferred from free-form agent text.

## 7. Technology choices

The following is a candidate reference stack. Final selections must be confirmed against EY/client-approved platforms, security requirements, hosting constraints, licensing, and existing engineering standards.

| Area | Candidate | Rationale / decision note |
|---|---|---|
| Web frontend | React / Next.js with TypeScript | Mature component ecosystem for project workspaces |
| Backend API | Python with FastAPI | Strong fit for AI and integration services |
| Agent workflow | LangGraph or Temporal-backed orchestration | Checkpointing, explicit state, retries, human approval |
| LLM access | Enterprise-approved Azure OpenAI or Vertex AI endpoint | Model abstraction, enterprise controls, approved data boundary |
| Relational database | PostgreSQL | Project state, requirements, tasks, approvals, audit metadata |
| Vector retrieval | pgvector or approved enterprise vector store | Retrieval over approved reference material |
| Artefact storage | Approved object storage | Documents, generated code bundles, test reports, build artefacts |
| Source control | GitHub Enterprise or Azure DevOps | Versioned code and pull-request workflow |
| Execution | Ephemeral, isolated containers | Safer builds and tests for generated code |
| CI/CD | Approved GitHub Actions or Azure DevOps pipelines | Reproducible, governed build and release workflow |
| Observability | OpenTelemetry plus approved monitoring stack | Traces, metrics, logs, agent/tool execution visibility |
| Identity | Enterprise SSO and RBAC | Identity lifecycle and permission enforcement |

Do not make the MVP dependent on one model provider. Use a model gateway/adapter that supports approved models, records model versions, and applies consistent policy, logging, and evaluation.

## 8. MVP implementation plan

### Phase 0 — Alignment and design

**Purpose:** confirm constraints before implementation.

Deliverables:
- Product scope and pilot success criteria.
- User personas and primary journeys.
- Approved technology and hosting decisions.
- Threat model and data classification assumptions.
- Artefact schemas and project state model.
- Human approval matrix.
- Synthetic pilot data and sample requirements pack.

Exit criteria:
- Business owner and technical owner agree on the pilot workflow.
- Security and platform constraints are documented.
- MVP scope is baselined.

### Phase 1 — Digital Co-worker foundation

Build:
- Project creation and workspace UI.
- Brief and document intake.
- Project metadata and artefact version storage.
- Stateful orchestrator and event log.
- Discovery and Business Analyst capabilities.
- PRD, EPIC, user story, and acceptance-criteria generation.
- Review, edit, approve, and request-changes actions.

Exit criteria:
- A user can submit a brief and sample documents.
- The system asks clarifying questions when required.
- Structured requirements and backlog artefacts can be generated, edited, versioned, and approved.
- Every story and requirement has a stable ID and traceable source.

### Phase 2 — Architecture and delivery planning

Build:
- Solution Architect capability.
- Architecture and data model templates.
- API specification generation.
- Architecture decision records.
- Planning capability for tasks, dependencies, and milestones.
- Traceability and completeness validators.

Exit criteria:
- Approved requirements produce a reviewable architecture package.
- Every user story has acceptance criteria and at least one implementation task or an explicit reason why it does not.
- Architecture and plan approvals are recorded.

### Phase 3 — Engineering and sandbox execution

Build:
- Repository/project scaffolding.
- Frontend and backend code-generation workflows.
- Database migration generation.
- Approved tool adapters for Git and build tools.
- Ephemeral sandbox with resource and network restrictions.
- Build logs and code-diff viewer.
- Human review before merge.

Exit criteria:
- The co-worker generates a runnable application skeleton and a vertical slice.
- Code builds in the sandbox.
- No secrets are embedded in generated source.
- Code changes are linked to approved tasks.
- A human can review the diff before it is merged.

### Phase 4 — QA and controlled release readiness

Build:
- Test plan and test case generation.
- Unit, API, integration, and end-to-end test execution.
- Defect creation and bounded fix/retest loop.
- Static analysis, dependency checks, and secret scanning.
- Deployment manifests and release documentation.
- Release-readiness dashboard.

Exit criteria:
- Required tests execute with recorded evidence.
- Blocking quality or security findings prevent release readiness.
- Release package and runbook reflect the actual build and test results.
- Deployment requires authorised human approval.

### Phase 5 — Pilot hardening and reusable product capabilities

Build:
- Operational monitoring and evaluation dashboards.
- Additional approved integrations.
- Reusable templates and industry knowledge packs.
- Multi-project access controls.
- Feedback capture and quality evaluation.
- Cost and latency controls.

Exit criteria:
- Pilot users can complete the agreed workflow.
- Measured results are compared with a manual baseline.
- Known limitations and remediation backlog are documented.

## 9. Suggested repository structure

```text
ey-digital-coworker/
├── README.md
├── docs/
│   ├── product-requirements.md
│   ├── architecture.md
│   ├── security-and-governance.md
│   ├── data-model.md
│   ├── api-design.md
│   ├── agent-specifications.md
│   ├── evaluation-plan.md
│   └── decisions/
├── apps/
│   ├── web/                      # React/Next.js user interface
│   └── api/                      # FastAPI application API
├── services/
│   ├── orchestrator/             # Stateful project workflow
│   ├── model-gateway/             # Approved model provider adapters
│   ├── knowledge/                # Ingestion and retrieval
│   └── execution-manager/        # Sandbox/build/test lifecycle
├── agents/
│   ├── discovery/
│   ├── business-analyst/
│   ├── solution-architect/
│   ├── planner/
│   ├── engineering/
│   ├── qa/
│   └── documentation/
├── contracts/
│   ├── artefacts/                # JSON schemas / typed contracts
│   ├── events/
│   └── tools/
├── integrations/
│   ├── git/
│   ├── issue-tracker/
│   ├── identity/
│   └── ci-cd/
├── templates/
│   ├── requirements/
│   ├── architecture/
│   ├── backlog/
│   └── documentation/
├── pilots/
│   └── data-request-management/
│       ├── requirements/
│       ├── sample-data/
│       ├── generated-app/
│       └── tests/
├── infra/
│   ├── environments/
│   └── toolchain/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── end-to-end/
│   ├── security/
│   └── evaluations/
└── scripts/
```

## 10. Security, governance, and responsible execution

The platform will process business documents and generate executable code. Security and governance must therefore be designed into the product, not added after the MVP.

### Minimum controls

- Enterprise SSO; role-based access control; project-level access boundaries.
- Data classification and approved handling rules for all uploaded content.
- Explicit tenant and project isolation.
- Encryption in transit and at rest using approved enterprise services.
- Secrets stored in a secrets manager; never included in prompts, logs, or generated source.
- Sandboxed code execution with CPU, memory, time, filesystem, and network restrictions.
- Allowlisted tools and destinations; no unrestricted shell or network access.
- Human approval for requirements baseline, architecture, code merge, sensitive data release, and deployment.
- Audit events for user actions, agent decisions, tool invocations, approvals, and artefact versions.
- Dependency, vulnerability, static code, and secret scanning.
- Retention, deletion, and access policies aligned with client and EY requirements.
- Prompt-injection and malicious-document safeguards; retrieved content is treated as untrusted data.
- Model/provider approval, data-boundary validation, and model-version tracking.

### Approval matrix for MVP

| Activity | Co-worker autonomy | Human control |
|---|---|---|
| Extract and classify requirements | Can perform autonomously | User reviews and corrects |
| Generate EPICs and stories | Can generate | Product owner approves baseline |
| Generate architecture | Can propose | Architect approves |
| Generate implementation tasks | Can generate | Technical lead can revise |
| Generate source code | Can modify sandbox branch | Engineer reviews before merge |
| Run tests and static checks | Can execute approved checks | QA/engineering reviews exceptions |
| Prepare release package | Can prepare | Authorised release owner approves |
| Deploy to production | Not autonomous in MVP | Explicit authorised approval and existing release controls |
| Release business data | Not autonomous in MVP | Designated data owner/approver approves |

## 11. Evaluation and success metrics

Measure platform quality and pilot business outcomes separately.

### Digital Co-worker metrics

| Metric | Definition |
|---|---|
| Requirement completeness | Percentage of required fields and agreed requirement areas captured |
| Story acceptance rate | Percentage of generated stories accepted with no or minor edits |
| Traceability coverage | Percentage of requirements linked through stories, tasks, code changes, and tests where applicable |
| Plan coverage | Percentage of stories with acceptance criteria and implementation tasks |
| Build success rate | Percentage of generated builds that complete successfully |
| Test pass rate | Percentage of required automated tests passing |
| Defect escape rate | Defects discovered after the relevant quality gate |
| Human intervention rate | Number and type of human interventions per project/stage |
| Cost and latency | Model/tool cost and elapsed time by workflow stage |
| Security findings | Number and severity of unresolved security issues |

### Pilot business metrics

- Time from request submission to triage.
- Time from complete request to owner assignment.
- End-to-end request turnaround time.
- Percentage of requests returned for clarification.
- Request backlog and ageing.
- First-time-right fulfilment rate.
- Approval cycle time.
- User satisfaction.

Set numeric targets only after establishing a manual baseline and agreeing the scope with the pilot business owner.

## 12. Testing strategy

1. **Unit tests:** validators, state transitions, permissions, routing rules, schema validators, and tool adapters.
2. **Contract tests:** agent input/output schemas, API contracts, event formats, and integration contracts.
3. **Workflow tests:** happy paths, missing information, rejected approvals, retries, timeouts, cancellation, and recovery.
4. **Generated-code tests:** compile/build, unit tests, API tests, database migration checks, and end-to-end user journeys.
5. **Security tests:** access-control tests, tenant isolation, prompt injection, malicious uploads, secret leakage, dependency scanning, and sandbox escape testing.
6. **LLM evaluations:** requirement extraction accuracy, clarification quality, hallucination rate, output schema validity, traceability, and consistency.
7. **Human acceptance tests:** business owner, architect, engineer, QA, and end-user review of the complete pilot.

Evaluation datasets should use synthetic or approved material and include expected outputs, edge cases, and known failure examples.

## 13. Key risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Ambiguous business requirements | Incorrect application or rework | Discovery questions, assumptions register, completeness checks, approval gate |
| Inconsistent artefacts across agents | Architecture/code mismatch | Versioned contracts, shared project state, traceability, validators |
| Incorrect generated code | Defects or security exposure | Sandbox, tests, code review, static analysis, restricted permissions |
| Prompt injection in documents | Unsafe tool actions or data disclosure | Treat documents/retrieval as untrusted; tool allowlists; policy enforcement |
| Excessive agent autonomy | Unapproved changes or release | Least privilege, checkpoints, explicit human approvals |
| Client data leakage | Confidentiality breach | Approved data boundary, project isolation, encryption, retention controls |
| Model variability | Unstable output quality | Evaluation suites, version tracking, structured schemas, regression tests |
| Uncontrolled cost/latency | Poor usability and operating economics | Token budgets, caching where appropriate, model routing, timeouts, usage monitoring |
| Integration dependency | Pilot delays | Mock adapters first; integrate only the minimum approved systems |
| Overly broad MVP | Incomplete proof of value | One vertical slice, explicit non-goals, staged expansion |

## 14. First end-to-end demonstration

The first demo should follow one coherent scenario:

1. A user creates a project: **Data Request Management**.
2. The user supplies a short business brief, a sample request form, and synthetic routing rules.
3. The Discovery capability asks about request types, user roles, approval criteria, data sources, and expected response formats.
4. The Business Analyst capability creates the approved PRD, EPIC, stories, and acceptance criteria.
5. The Architect capability proposes the application architecture, data model, APIs, and workflow.
6. The Planner creates a dependency-aware implementation backlog.
7. The Engineering capability creates a working vertical slice: request submission, request list/detail, owner assignment, and approval.
8. The QA capability generates and executes tests for submission, validation, routing, and approval.
9. The Documentation capability creates setup instructions, API documentation, test evidence, and a user guide.
10. The user reviews the release-readiness summary and approves the package for a controlled demo deployment.

**Demo success condition:** the generated application runs in an isolated development environment, the core user journey passes its agreed tests, all required approvals are recorded, and the artefacts remain traceable to the original business brief.

## 15. Immediate next steps

1. Confirm the pilot business owner, product owner, technical lead, and security contact.
2. Confirm whether the first demonstration is a standalone prototype or must use a specific EY-approved cloud/platform environment.
3. Agree the pilot personas, workflow, approval rules, and sample data.
4. Baseline a manual delivery of the same narrow vertical slice for later comparison.
5. Finalise the artefact schemas and state-transition model.
6. Create the repository and implement project intake, orchestration state, and artefact versioning.
7. Build the first vertical slice in this order: brief intake → requirements → approval → architecture → task plan → one working application feature → automated test.
8. Evaluate the result with business and engineering reviewers before expanding agent autonomy or integrations.

## 16. Open decisions

These decisions should be recorded before the corresponding implementation phase:

- Which EY/client-approved cloud and model endpoints can be used?
- Which source-control and work-management systems are approved for the pilot?
- Which data classification applies to the pilot documents and generated artefacts?
- Which identity provider and role model must be integrated?
- Is the first application hosted locally, in an isolated cloud sandbox, or in an approved shared development environment?
- Which programming languages and application templates are supported in the MVP?
- What are the document retention, audit, and deletion requirements?
- Who can approve requirements, architecture, code merge, data release, and deployment?
- What manual baseline and acceptance thresholds will be used to evaluate success?

---

## 17. Definition of Done for the MVP

The MVP is considered complete when all of the following are true:

- [ ] A user can create a project and submit a business brief with supporting files.
- [ ] The Discovery capability identifies material gaps and asks clarifying questions.
- [ ] The system generates structured requirements, EPICs, stories, and acceptance criteria.
- [ ] Users can edit, version, approve, or request changes to generated artefacts.
- [ ] The system generates an architecture package and dependency-aware task plan from approved requirements.
- [ ] Every generated task and code change has traceability to an approved requirement or architecture decision.
- [ ] Engineering generates a working application vertical slice in an isolated sandbox.
- [ ] Automated tests run and their results are stored as evidence.
- [ ] Blocking build, test, or security findings prevent release readiness.
- [ ] Documentation is generated from the actual project artefacts and implementation.
- [ ] Human approvals and agent/tool activity are auditable.
- [ ] The pilot Data Request Management journey passes agreed acceptance tests using synthetic or approved sample data.
- [ ] The pilot is reviewed against a documented manual baseline and known limitations are recorded.

---

**Status note:** Sections 1-17 are the product and implementation plan. The MVP implementation and its exact coverage of this plan are described in [docs/product-requirements.md](docs/product-requirements.md); integrations listed as open decisions (enterprise SSO, approved cloud and model endpoints, source control, CI/CD, issue tracking) are not connected. Technology selections, security controls, and client-specific assumptions still require confirmation through the relevant EY and client governance processes.
