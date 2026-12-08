"""Authoring script for the recorded Data Request Management TEST FIXTURE.

Run ``python tests/fixtures/scenario/author_scenario.py`` to (re)write
``responses/*.json``. This scenario is used only by automated tests (through
``tests/fakes.py``) so the orchestration, sandbox and quality gates can be
exercised deterministically without a model. In real use every artefact and
line of code is generated live by the configured model provider.

Content is derived from README section 3 and the synthetic documents in
``pilots/data-request-management/requirements``.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "responses"


def f(path: str) -> dict:
    return {"$file": path}


def ref(kind: str, value: str, note: str | None = None) -> dict:
    item = {"kind": kind, "ref": value}
    if note:
        item["note"] = note
    return item


# --------------------------------------------------------------------------- discovery

USERS = [
    {"role": "Requester", "description": "Submits a data request and tracks its status."},
    {"role": "Data owner", "description": "Reviews assigned requests and fulfils approved requests."},
    {"role": "Approver", "description": "Approves, rejects, or requests changes to access or release."},
    {"role": "Administrator", "description": "Manages request categories, routing rules, owner directory and "
                                         "reference data."},
    {"role": "Auditor", "description": "Reviews status history, decisions, and evidence."},
]

OBJECTIVES = [
    {"id": "OBJ-1", "statement": "Provide a consistent, validated intake for data requests."},
    {"id": "OBJ-2", "statement": "Route complete requests to the configured data owner without manual triage."},
    {"id": "OBJ-3", "statement": "Keep access and release controlled through recorded human approval."},
    {"id": "OBJ-4", "statement": "Retain an auditable history of actions and decisions."},
    {"id": "OBJ-5", "statement": "Give managers visibility of request volume, ageing, status and turnaround."},
]

IN_SCOPE = [
    "Request submission and attachment upload.",
    "AI-assisted extraction, classification, and clarification.",
    "Configurable request categories and owner routing.",
    "Request status lifecycle and task assignment.",
    "Role-based review and approval screens.",
    "Sample-data attachment and response preparation.",
    "Notifications within the application.",
    "Request history and audit events.",
    "Dashboard for request volume, ageing, status, and turnaround.",
    "Synthetic or explicitly approved sample data only.",
]

OUT_OF_SCOPE = [
    "Direct connection to production utility data platforms.",
    "Autonomous release of sensitive data.",
    "Complex enterprise identity federation beyond the approved development setup.",
    "Automatic integration with every operating company's workflow tools.",
    "Production-grade SLA commitments.",
]

CONSTRAINTS = [
    "Synthetic or explicitly approved sample data only.",
    "No direct connection to production utility data platforms.",
    "Sensitive data is never released autonomously; release requires a human approver.",
    "Enterprise identity federation is out of scope for the pilot.",
]

SUCCESS = [
    "Time from request submission to triage.",
    "Percentage of requests returned for clarification.",
    "Approval cycle time.",
]

DISCOVERY_INITIAL = {
    "brief": {
        "key": "BRIEF-001",
        "title": "Data Request Management",
        "problem_statement": (
            "An energy and utilities organisation receives data requests from internal business teams and other "
            "authorised stakeholders. Handling a request involves manual intake, clarification, classification, "
            "identifying data owners, access checks, approvals, data retrieval, validation, response preparation "
            "and audit logging. Requests arrive by e-mail and spreadsheet, are often incomplete, and are routed "
            "by hand."
        ),
        "business_objectives": OBJECTIVES,
        "users": USERS,
        "in_scope": IN_SCOPE,
        "out_of_scope": OUT_OF_SCOPE,
        "constraints": CONSTRAINTS,
        "systems": ["No production data platforms; synthetic sample data supplied by data owners."],
        "success_measures": SUCCESS,
        "assumptions": [
            {"id": "ASM-1", "statement": "Requests are submitted through a web form instead of e-mail.",
             "source_refs": [ref("project", "desired_outcome")]},
            {"id": "ASM-2", "statement": "The owner of a request is determined by its category.",
             "source_refs": [ref("document", "routing-rules.csv#chunk-0")]},
            {"id": "ASM-3", "statement": "The required intake fields are those marked required on the sample "
                                         "request form.",
             "source_refs": [ref("document", "sample-request-form.md#chunk-0")]},
        ],
        "open_issues": [
            {"id": "ISS-1", "description": "Which roles may approve or reject requests, and what an approver "
                                           "must record, is not stated.", "blocking": True},
            {"id": "ISS-2", "description": "Handling of categories without a configured owner is not stated.",
             "blocking": True},
        ],
        "source_refs": [ref("project", "problem_statement"), ref("document", "business-brief.md#chunk-0")],
    },
    "questions": [
        {"key": "Q-001", "category": "request_types", "blocking": True,
         "question": "Which request categories must the first release support, and what should happen to a "
                     "request whose category has no routing rule?",
         "rationale": "The routing rules cover three categories while the sample form lists four; routing "
                      "requirements cannot be written without this."},
        {"key": "Q-002", "category": "user_roles", "blocking": True,
         "question": "Which roles may approve or reject a request? May a data owner approve requests in their "
                     "own queue?",
         "rationale": "Approval authority determines the access-control requirements (ISS-1)."},
        {"key": "Q-003", "category": "approval_criteria", "blocking": True,
         "question": "What must an approver record when deciding, and can a decision be changed afterwards?",
         "rationale": "Needed to define the decision record and the request lifecycle after a decision."},
        {"key": "Q-004", "category": "data_sources", "blocking": False,
         "question": "Will the pilot retrieve data from any platform, or do data owners attach permitted sample "
                     "files manually?",
         "rationale": "Determines whether fulfilment needs an integration."},
        {"key": "Q-005", "category": "response_formats", "blocking": False,
         "question": "Which response formats and maximum attachment size are acceptable for fulfilment packages?",
         "rationale": "Needed for the attachment type and size checks."},
        {"key": "Q-006", "category": "user_roles", "blocking": False,
         "question": "The dashboard need refers to managers. Is a manager a separate role from the five user "
                     "groups listed?",
         "rationale": "The listed users do not include a manager."},
    ],
}

ANSWERS = {
    "Q-001": "Support consumption, network-assets, outages and customer-service. Only the first three have owners "
             "today; requests with no matching rule must go to an administrator queue.",
    "Q-002": "Only users with the approver role may approve or reject. Data owners cannot approve.",
    "Q-003": "A reason is mandatory for every decision and each decision must be timestamped. Decisions are final "
             "in the first release; a new request is needed to change the outcome.",
    "Q-004": "No platform connection. Data owners attach permitted synthetic sample files manually.",
    "Q-005": "csv, xlsx or json, up to 10 MB per attachment.",
    "Q-006": "Yes. A manager is a read-only role that only needs the dashboard.",
}

DISCOVERY_REFINE = {
    "brief": {
        **DISCOVERY_INITIAL["brief"],
        "users": [*USERS, {"role": "Manager", "description": "Read-only role that monitors the dashboard "
                                                               "(Q-006)."}],
        "constraints": [*CONSTRAINTS, "Only the approver role may decide; data owners cannot approve (Q-002).",
                        "Decisions are final in the first release (Q-003)."],
        "systems": ["No platform integration; data owners attach permitted synthetic files manually (Q-004)."],
        "assumptions": [
            *DISCOVERY_INITIAL["brief"]["assumptions"],
            {"id": "ASM-4", "statement": "Categories are consumption, network-assets, outages and customer-service; "
                                         "unmatched requests go to an administrator queue.",
             "source_refs": [ref("clarification", "Q-001")]},
            {"id": "ASM-5", "statement": "Fulfilment packages are csv, xlsx or json files of at most 10 MB.",
             "source_refs": [ref("clarification", "Q-005")]},
        ],
        "open_issues": [],
        "source_refs": [*DISCOVERY_INITIAL["brief"]["source_refs"],
                        *[ref("clarification", k) for k in ANSWERS]],
    },
    "questions": [],
}

# --------------------------------------------------------------------------- requirements


def req(key, title, description, type_, priority, objectives, sources):
    return {"key": key, "title": title, "description": description, "type": type_, "priority": priority,
            "objective_refs": objectives, "source_refs": sources}


REQUIREMENTS = [
    req("REQ-001", "Request submission", "Authorised users submit a data request through a web form capturing "
        "title, business purpose, data subject, category, geography, date range, granularity, urgency and "
        "requested format.", "functional", "must", ["OBJ-1"],
        [ref("brief", "OBJ-1"), ref("document", "sample-request-form.md#chunk-0")]),
    req("REQ-002", "Request identification and tracking", "Each request receives a unique reference and the "
        "requester can view the request and its status.", "functional", "must", ["OBJ-1"], [ref("brief", "OBJ-1")]),
    req("REQ-003", "Completeness validation and clarification", "Required fields are validated; missing "
        "information is explained to the requester and the request stays in clarification until supplied.",
        "functional", "must", ["OBJ-1"], [ref("brief", "OBJ-1"), ref("brief", "ASM-3")]),
    req("REQ-004", "Category-based routing", "Complete requests are routed to the owner configured for their "
        "category; requests without a matching rule enter an administrator queue.", "functional", "must",
        ["OBJ-2"], [ref("clarification", "Q-001"), ref("document", "routing-rules.csv#chunk-0")]),
    req("REQ-005", "Controlled approval", "Only the approver role may approve or reject; a reason is mandatory "
        "and every decision is timestamped. Decisions are final in the first release.", "functional", "must",
        ["OBJ-3"], [ref("clarification", "Q-002"), ref("clarification", "Q-003")]),
    req("REQ-006", "Fulfilment package", "Data owners attach a fulfilment package (csv, xlsx or json, at most "
        "10 MB) to an approved request; release to the requester requires approval.", "functional", "should",
        ["OBJ-3"], [ref("clarification", "Q-004"), ref("clarification", "Q-005")]),
    req("REQ-007", "Request history", "Authorised users can review the actor, action, timestamp and status "
        "transition of every change to a request.", "functional", "must", ["OBJ-4"], [ref("brief", "OBJ-4")]),
    req("REQ-008", "Routing rule administration", "Administrators add, edit, activate and deactivate routing "
        "rules without code changes; each change is audited.", "functional", "should", ["OBJ-2"],
        [ref("brief", "OBJ-2")]),
    req("REQ-009", "Operational dashboard", "Managers see request volume, ageing, status and turnaround, "
        "filterable by date, status, category and owner.", "functional", "should", ["OBJ-5"],
        [ref("brief", "OBJ-5"), ref("clarification", "Q-006")]),
    req("REQ-010", "AI-assisted extraction", "The system proposes structured request fields from a free-text "
        "description for the requester to confirm.", "functional", "could", ["OBJ-1"],
        [ref("brief", "OBJ-1", "README 3.3 step 2 and 3.4 in-scope item")]),
    req("REQ-011", "In-application notifications", "Requesters and owners are notified within the application "
        "when a request is routed or decided.", "functional", "could", ["OBJ-2"],
        [ref("brief", "OBJ-2", "README 3.4 in-scope item")]),
    req("NFR-001", "Synthetic data only", "The application uses synthetic or explicitly approved sample data and "
        "has no connection to production data platforms.", "non_functional", "must", [],
        [ref("brief", "ASM-1", "constraint"), ref("document", "business-brief.md#chunk-0")]),
    req("NFR-002", "Server-side authorisation", "Role checks are enforced by the server on every state-changing "
        "operation.", "non_functional", "must", [], [ref("clarification", "Q-002")]),
    req("NFR-003", "Auditability", "Every state change records actor, action, timestamp and status transition.",
        "non_functional", "must", [], [ref("brief", "OBJ-4")]),
]

EPICS = [{
    "key": "EPIC-001", "title": "Automate Data Request Intake and Fulfilment",
    "description": "Enable authorised business users to submit and track data requests through an intelligent "
                   "workflow that supports request validation, classification, routing, approval, fulfilment, "
                   "and auditable response delivery.",
    "requirement_refs": [r["key"] for r in REQUIREMENTS],
}]

FEATURES = [
    {"key": "FEAT-001", "title": "Request intake and clarification", "epic_ref": "EPIC-001",
     "description": "Submission, validation, clarification and AI-assisted extraction.",
     "requirement_refs": ["REQ-001", "REQ-002", "REQ-003", "REQ-010"]},
    {"key": "FEAT-002", "title": "Routing and ownership", "epic_ref": "EPIC-001",
     "description": "Category routing, administrator queue, rule administration and notifications.",
     "requirement_refs": ["REQ-004", "REQ-008", "REQ-011"]},
    {"key": "FEAT-003", "title": "Approval and fulfilment", "epic_ref": "EPIC-001",
     "description": "Controlled decisions and fulfilment packages.",
     "requirement_refs": ["REQ-005", "REQ-006", "NFR-002"]},
    {"key": "FEAT-004", "title": "Audit and reporting", "epic_ref": "EPIC-001",
     "description": "Request history and operational dashboard.",
     "requirement_refs": ["REQ-007", "REQ-009", "NFR-003"]},
]


def story(key, title, as_a, i_want, so_that, feature, reqs, priority):
    return {"key": key, "title": title, "as_a": as_a, "i_want": i_want, "so_that": so_that, "feature_ref": feature,
            "requirement_refs": reqs, "priority": priority}


STORIES = [
    story("US-001", "Submit a data request", "requester", "to submit a data request",
          "the fulfilment team receives a consistent request", "FEAT-001", ["REQ-001", "REQ-002", "NFR-001"], "must"),
    story("US-002", "Identify missing information", "requester", "the system to identify missing information",
          "I can complete my request", "FEAT-001", ["REQ-003"], "must"),
    story("US-003", "Route requests to the correct queue", "data owner", "requests routed to the correct queue",
          "I can process relevant requests", "FEAT-002", ["REQ-004"], "must"),
    story("US-004", "Approve or reject a request", "approver", "to approve or reject a request",
          "access and release remain controlled", "FEAT-003", ["REQ-005", "NFR-002", "NFR-003"], "must"),
    story("US-005", "Attach a fulfilment package", "data owner", "to attach a fulfilment package",
          "the requester receives the requested output", "FEAT-003", ["REQ-006"], "should"),
    story("US-006", "Review request history", "auditor", "to review request history",
          "decisions and changes are traceable", "FEAT-004", ["REQ-007", "NFR-003"], "must"),
    story("US-007", "Configure routing rules", "administrator", "to configure routing rules",
          "request ownership can be maintained without code changes", "FEAT-002", ["REQ-008"], "should"),
    story("US-008", "Monitor request volumes and ageing", "manager", "a dashboard of request volumes and ageing",
          "I can monitor operational performance", "FEAT-004", ["REQ-009"], "should"),
    story("US-009", "Extract request fields from a description", "requester",
          "the system to propose request fields from my free-text description",
          "I do not have to re-key information", "FEAT-001", ["REQ-010"], "could"),
    story("US-010", "Be notified of routing and decisions", "requester or data owner",
          "an in-application notification when a request is routed or decided",
          "I know when action is needed", "FEAT-002", ["REQ-011"], "could"),
]


def ac(key, story_ref, statement):
    return {"key": key, "story_ref": story_ref, "statement": statement}


CRITERIA = [
    ac("AC-001-1", "US-001", "Required fields are validated."),
    ac("AC-001-2", "US-001", "A unique request ID is generated."),
    ac("AC-001-3", "US-001", "The requester can view the submitted request."),
    ac("AC-002-1", "US-002", "Missing fields are shown with explanations."),
    ac("AC-002-2", "US-002", "The request remains in clarification status until required details are supplied."),
    ac("AC-003-1", "US-003", "Routing uses configured category and ownership rules."),
    ac("AC-003-2", "US-003", "Unmatched requests enter an administrator queue."),
    ac("AC-004-1", "US-004", "Only authorised roles can decide."),
    ac("AC-004-2", "US-004", "A reason is recorded."),
    ac("AC-004-3", "US-004", "Every decision is timestamped."),
    ac("AC-005-1", "US-005", "Attachments are type and size checked."),
    ac("AC-005-2", "US-005", "The package is associated with the request."),
    ac("AC-005-3", "US-005", "Release requires approval."),
    ac("AC-006-1", "US-006", "Actor, action, timestamp, and relevant status transition are recorded."),
    ac("AC-006-2", "US-006", "History is viewable by authorised users."),
    ac("AC-007-1", "US-007", "Rules can be added, edited, activated, and deactivated."),
    ac("AC-007-2", "US-007", "Every rule change has an audit record."),
    ac("AC-008-1", "US-008", "The dashboard filters by date, status, category, and owner."),
    ac("AC-008-2", "US-008", "Figures match the underlying request records."),
    ac("AC-009-1", "US-009", "Proposed fields are shown for the requester to confirm or correct."),
    ac("AC-009-2", "US-009", "Proposed values are never saved without requester confirmation."),
    ac("AC-010-1", "US-010", "Requesters and assigned owners see a notification when a request is routed or "
                             "decided."),
]

BA = {"requirements": REQUIREMENTS, "epics": EPICS, "features": FEATURES, "stories": STORIES,
      "acceptance_criteria": CRITERIA}

# --------------------------------------------------------------------------- architecture


def choice(area, cid, rationale, adr=None):
    item = {"area": area, "catalogue_id": cid, "rationale": rationale}
    if adr:
        item["adr_ref"] = adr
    return item


ARCHITECTURE = {
    "architecture": {
        "key": "ARCH-001",
        "title": "Data Request Management application",
        "overview": "A single FastAPI service that provides a JSON API and server-rendered pages for submitting, "
                    "clarifying, routing and deciding data requests. Business rules live in a service layer; "
                    "persistence uses SQLAlchemy.",
        "context": "Used by requesters, data owners, approvers, administrators, auditors and managers inside the "
                   "organisation. No external systems are integrated in the pilot; reference data is synthetic.",
        "technology_choices": [
            choice("language", "python-3.11", "Runtime of the approved sandbox."),
            choice("backend-framework", "fastapi", "API and pages in one service.", "ADR-001"),
            choice("language-frontend", "typescript", "Typed frontend code.", "ADR-001"),
            choice("frontend", "react", "Single-page UI served by the backend.", "ADR-001"),
            choice("frontend-build", "vite", "Frontend build in the sandbox.", "ADR-001"),
            choice("data-access", "sqlalchemy-2", "ORM; portable between SQLite and PostgreSQL.", "ADR-002"),
            choice("database-development", "sqlite", "Isolated database per test and in the sandbox.", "ADR-002"),
            choice("database-production", "postgresql", "Target database for shared environments.", "ADR-002"),
            choice("validation", "pydantic-2", "Request/response validation."),
            choice("testing", "pytest", "API and UI tests with TestClient."),
            choice("static-analysis", "ruff", "Lint gate."),
            choice("security-analysis", "bandit", "SAST gate."),
            choice("packaging", "local-launcher", "One-click launcher scripts for the controlled demo."),
            choice("identity", "header-demo-identity", "Federation is out of scope for the pilot.", "ADR-003"),
        ],
        "security_design": "Every state-changing operation checks the caller's role on the server (NFR-002). "
                           "Only the approver role may decide. Identity in the pilot is a development-only "
                           "mechanism (X-User / X-Role headers for the API, a SameSite=Strict cookie for pages) "
                           "and must be replaced by the approved identity provider before any shared deployment. "
                           "Templates autoescape output. No secrets are required; configuration comes from "
                           "environment variables. Only synthetic data is stored (NFR-001).",
        "deployment_view": "One local process started by the one-click launcher, listening on port 8080 with a "
                           "volume for the SQLite file in the demo. Shared environments would use PostgreSQL via "
                           "DATABASE_URL.",
        "diagram_mermaid": "flowchart LR\n  U[Users] --> UI[Server-rendered pages]\n  U --> API[JSON API]\n"
                           "  UI --> SVC[Service layer]\n  API --> SVC\n  SVC --> VAL[Validation and clarification]\n"
                           "  SVC --> RT[Routing]\n  SVC --> APR[Approvals]\n  SVC --> AUD[Audit]\n"
                           "  VAL --> DB[(Database)]\n  RT --> DB\n  APR --> DB\n  AUD --> DB",
        "requirement_refs": [r["key"] for r in REQUIREMENTS],
    },
    "components": [
        {"key": "COMP-001", "name": "Web pages", "responsibility": "Submission form, request list and detail, "
         "clarification and decision forms.", "technology": "FastAPI + Jinja2",
         "interfaces": ["/requests", "/requests/new", "/requests/{reference}"],
         "requirement_refs": ["REQ-001", "REQ-002", "REQ-003", "REQ-005"]},
        {"key": "COMP-002", "name": "Request API", "responsibility": "JSON endpoints for requests and decisions.",
         "technology": "FastAPI", "interfaces": ["/api/requests"],
         "requirement_refs": ["REQ-001", "REQ-002", "REQ-003", "REQ-005", "NFR-002"]},
        {"key": "COMP-003", "name": "Validation and clarification service",
         "responsibility": "Required-field checks with explanations; keeps requests in clarification.",
         "technology": "Python", "interfaces": ["services.requests"], "requirement_refs": ["REQ-003"]},
        {"key": "COMP-004", "name": "Routing service", "responsibility": "Applies active category rules; "
         "unmatched requests go to the administrator queue.", "technology": "Python",
         "interfaces": ["services.routing"], "requirement_refs": ["REQ-004", "REQ-008"]},
        {"key": "COMP-005", "name": "Approval service", "responsibility": "Role-checked decisions with mandatory "
         "reason and timestamp.", "technology": "Python", "interfaces": ["services.approvals"],
         "requirement_refs": ["REQ-005", "NFR-002"]},
        {"key": "COMP-006", "name": "Audit service", "responsibility": "Appends actor, action, timestamp and "
         "status transition for every change.", "technology": "Python", "interfaces": ["services.audit"],
         "requirement_refs": ["REQ-007", "NFR-003"]},
        {"key": "COMP-007", "name": "Persistence", "responsibility": "ORM models, schema creation and synthetic "
         "seed data.", "technology": "SQLAlchemy 2", "interfaces": ["database", "models", "seed"],
         "requirement_refs": ["REQ-001", "REQ-002", "NFR-001"]},
        {"key": "COMP-008", "name": "Fulfilment (milestone 2)", "responsibility": "Attachment checks and package "
         "association; release after approval.", "technology": "FastAPI", "interfaces": ["/api/requests/{ref}/package"],
         "requirement_refs": ["REQ-006"]},
        {"key": "COMP-009", "name": "Reporting (milestone 3)", "responsibility": "Dashboard aggregates computed "
         "from request records.", "technology": "FastAPI + Jinja2", "interfaces": ["/api/dashboard"],
         "requirement_refs": ["REQ-009"]},
        {"key": "COMP-010", "name": "Extraction adapter (milestone 3)", "responsibility": "Proposes fields from "
         "free text. Requires an approved model endpoint, which is not in the technology catalogue yet.",
         "technology": "To be selected (open decision)", "interfaces": ["/api/requests/extract"],
         "requirement_refs": ["REQ-010"]},
        {"key": "COMP-011", "name": "Notifications (milestone 2)", "responsibility": "In-application "
         "notifications on routing and decisions.", "technology": "FastAPI", "interfaces": ["/api/notifications"],
         "requirement_refs": ["REQ-011"]},
    ],
    "data_model": {
        "key": "DM-001",
        "entities": [
            {"name": "DataRequest", "description": "A request and its lifecycle status.", "fields": [
                {"name": "reference", "type": "string", "required": True, "description": "Unique ID DR-nnnnnn"},
                {"name": "requester", "type": "string", "required": True, "description": "Requester identity"},
                {"name": "title", "type": "string", "required": False, "description": "Required to route"},
                {"name": "business_purpose", "type": "text", "required": False, "description": "Required to route"},
                {"name": "data_subject", "type": "string", "required": False, "description": "Required to route"},
                {"name": "category", "type": "string", "required": False, "description": "Routing key"},
                {"name": "geography", "type": "string", "required": False, "description": "Optional"},
                {"name": "date_range_start", "type": "date", "required": False, "description": "Required to route"},
                {"name": "date_range_end", "type": "date", "required": False, "description": "Required to route"},
                {"name": "granularity", "type": "string", "required": False, "description": "Optional"},
                {"name": "urgency", "type": "enum(low,normal,high)", "required": True, "description": "Default normal"},
                {"name": "requested_format", "type": "enum(csv,xlsx,json)", "required": False,
                 "description": "Required to route"},
                {"name": "status", "type": "string", "required": True, "description": "WF-001 state"},
                {"name": "assigned_owner", "type": "string", "required": False, "description": "From routing"},
                {"name": "assigned_queue", "type": "string", "required": False, "description": "From routing"},
                {"name": "created_at", "type": "datetime", "required": True, "description": "UTC"},
                {"name": "updated_at", "type": "datetime", "required": True, "description": "UTC"},
            ], "relationships": ["has many Decision", "has many AuditRecord"]},
            {"name": "RoutingRule", "description": "Category to owner/queue mapping.", "fields": [
                {"name": "category", "type": "string", "required": True, "description": "Unique"},
                {"name": "owner", "type": "string", "required": True, "description": "Data owner identity"},
                {"name": "queue", "type": "string", "required": True, "description": "Queue name"},
                {"name": "active", "type": "boolean", "required": True, "description": "Only active rules route"},
            ], "relationships": []},
            {"name": "Decision", "description": "An approver's decision.", "fields": [
                {"name": "decision", "type": "enum(approve,reject)", "required": True, "description": ""},
                {"name": "reason", "type": "text", "required": True, "description": "Mandatory"},
                {"name": "decided_by", "type": "string", "required": True, "description": "Approver identity"},
                {"name": "decided_at", "type": "datetime", "required": True, "description": "UTC timestamp"},
            ], "relationships": ["belongs to DataRequest"]},
            {"name": "AuditRecord", "description": "Append-only history entry.", "fields": [
                {"name": "actor", "type": "string", "required": True, "description": ""},
                {"name": "action", "type": "string", "required": True, "description": ""},
                {"name": "from_status", "type": "string", "required": False, "description": ""},
                {"name": "to_status", "type": "string", "required": False, "description": ""},
                {"name": "details", "type": "text", "required": False, "description": ""},
                {"name": "created_at", "type": "datetime", "required": True, "description": "UTC"},
            ], "relationships": ["belongs to DataRequest"]},
            {"name": "FulfilmentPackage", "description": "Milestone 2: attached response file.", "fields": [
                {"name": "filename", "type": "string", "required": True, "description": ""},
                {"name": "content_type", "type": "string", "required": True, "description": "csv, xlsx or json"},
                {"name": "size_bytes", "type": "integer", "required": True, "description": "At most 10 MB"},
            ], "relationships": ["belongs to DataRequest"]},
        ],
        "requirement_refs": ["REQ-001", "REQ-002", "REQ-004", "REQ-005", "REQ-006", "REQ-007"],
    },
    "api_specification": {
        "key": "API-001", "base_path": "/",
        "endpoints": [
            {"method": "POST", "path": "/api/requests", "summary": "Submit a request", "request_body": "RequestFields",
             "response": "RequestOut with missing_fields", "roles": ["requester"], "story_refs": ["US-001", "US-002"]},
            {"method": "GET", "path": "/api/requests", "summary": "List visible requests", "response": "RequestOut[]",
             "roles": ["requester", "data_owner", "approver", "administrator", "auditor"],
             "story_refs": ["US-001", "US-003"]},
            {"method": "GET", "path": "/api/requests/{reference}", "summary": "View a request",
             "response": "RequestOut", "roles": ["requester", "data_owner", "approver", "administrator", "auditor"],
             "story_refs": ["US-001"]},
            {"method": "PATCH", "path": "/api/requests/{reference}", "summary": "Supply missing details",
             "request_body": "RequestFields", "response": "RequestOut", "roles": ["requester"],
             "story_refs": ["US-002"]},
            {"method": "POST", "path": "/api/requests/{reference}/decision", "summary": "Approve or reject",
             "request_body": "DecisionIn", "response": "RequestOut", "roles": ["approver"], "story_refs": ["US-004"]},
            {"method": "POST", "path": "/api/requests/{reference}/package", "summary": "Attach fulfilment package "
             "(milestone 2)", "request_body": "multipart file", "response": "RequestOut", "roles": ["data_owner"],
             "story_refs": ["US-005"]},
            {"method": "GET", "path": "/api/requests/{reference}/history", "summary": "Request history "
             "(milestone 2)", "response": "AuditRecord[]", "roles": ["auditor", "administrator"],
             "story_refs": ["US-006"]},
            {"method": "GET", "path": "/api/routing-rules", "summary": "List routing rules (milestone 2)",
             "response": "RoutingRule[]", "roles": ["administrator"], "story_refs": ["US-007"]},
            {"method": "POST", "path": "/api/routing-rules", "summary": "Add routing rule (milestone 2)",
             "request_body": "RoutingRule", "response": "RoutingRule", "roles": ["administrator"],
             "story_refs": ["US-007"]},
            {"method": "PATCH", "path": "/api/routing-rules/{category}", "summary": "Edit or (de)activate a rule "
             "(milestone 2)", "request_body": "RoutingRule", "response": "RoutingRule", "roles": ["administrator"],
             "story_refs": ["US-007"]},
            {"method": "GET", "path": "/api/notifications", "summary": "My notifications (milestone 2)",
             "response": "Notification[]", "roles": ["requester", "data_owner"], "story_refs": ["US-010"]},
            {"method": "GET", "path": "/api/dashboard", "summary": "Volume, ageing, status and turnaround "
             "(milestone 3)", "response": "DashboardOut", "roles": ["manager", "administrator"],
             "story_refs": ["US-008"]},
            {"method": "POST", "path": "/api/requests/extract", "summary": "Propose fields from text (milestone 3)",
             "request_body": "free text", "response": "RequestFields", "roles": ["requester"],
             "story_refs": ["US-009"]},
        ],
    },
    "workflow": {
        "key": "WF-001", "name": "Data request lifecycle",
        "states": ["NEW", "CLARIFICATION_REQUIRED", "AWAITING_APPROVAL", "ADMIN_QUEUE", "APPROVED", "REJECTED",
                   "PACKAGE_ATTACHED", "RELEASED"],
        "initial_state": "NEW",
        "transitions": [
            {"from_state": "NEW", "to_state": "CLARIFICATION_REQUIRED", "trigger": "required fields missing",
             "roles": ["requester"]},
            {"from_state": "NEW", "to_state": "AWAITING_APPROVAL", "trigger": "complete and rule matched",
             "roles": ["requester"]},
            {"from_state": "NEW", "to_state": "ADMIN_QUEUE", "trigger": "complete, no matching rule",
             "roles": ["requester"]},
            {"from_state": "CLARIFICATION_REQUIRED", "to_state": "AWAITING_APPROVAL",
             "trigger": "details supplied, rule matched", "roles": ["requester"]},
            {"from_state": "CLARIFICATION_REQUIRED", "to_state": "ADMIN_QUEUE",
             "trigger": "details supplied, no matching rule", "roles": ["requester"]},
            {"from_state": "AWAITING_APPROVAL", "to_state": "APPROVED", "trigger": "approve with reason",
             "roles": ["approver"]},
            {"from_state": "AWAITING_APPROVAL", "to_state": "REJECTED", "trigger": "reject with reason",
             "roles": ["approver"]},
            {"from_state": "APPROVED", "to_state": "PACKAGE_ATTACHED", "trigger": "package attached (milestone 2)",
             "roles": ["data_owner"]},
            {"from_state": "PACKAGE_ATTACHED", "to_state": "RELEASED", "trigger": "release approved (milestone 2)",
             "roles": ["approver"]},
        ],
        "story_refs": ["US-001", "US-002", "US-003", "US-004", "US-005"],
    },
    "decisions": [
        {"key": "ADR-001", "title": "Single FastAPI service with server-rendered pages", "status": "proposed",
         "context": "The pilot needs API and UI; the sandbox has no JavaScript toolchain.",
         "decision": "Build one FastAPI service exposing a JSON API and Jinja2 pages over a shared service layer.",
         "consequences": "Simple build and test; a richer SPA can be added later against the same API.",
         "alternatives": ["Separate SPA frontend", "Separate API and UI services"],
         "requirement_refs": ["REQ-001", "REQ-002"]},
        {"key": "ADR-002", "title": "SQLite for development and test, PostgreSQL as target", "status": "proposed",
         "context": "Tests must run offline in an isolated sandbox.",
         "decision": "Use SQLAlchemy with SQLite in development/test and PostgreSQL in shared environments via "
                     "DATABASE_URL.", "consequences": "No migrations tooling in the first increment; schema is "
                     "created at start-up.", "alternatives": ["PostgreSQL everywhere"],
         "requirement_refs": ["REQ-002"]},
        {"key": "ADR-003", "title": "Development-only demo identity", "status": "proposed",
         "context": "Enterprise identity federation is out of scope for the pilot.",
         "decision": "Identify API callers with X-User/X-Role headers and browser users with a SameSite=Strict "
                     "cookie; enforce roles server-side.", "consequences": "Not suitable for shared deployment; "
                     "must be replaced by the approved identity provider.",
         "alternatives": ["Integrate an OIDC provider now"], "requirement_refs": ["NFR-002"]},
        {"key": "ADR-004", "title": "Routing rules as data", "status": "proposed",
         "context": "Administrators must maintain ownership without code changes (REQ-008).",
         "decision": "Store routing rules in a table keyed by category with an active flag; seed synthetic rules.",
         "consequences": "Rule administration UI can be added in milestone 2 without changing routing logic.",
         "alternatives": ["Configuration file"], "requirement_refs": ["REQ-004", "REQ-008"]},
    ],
}

# --------------------------------------------------------------------------- planning


def task(key, title, description, kind, stories, acs, technical, depends, points, priority, milestone, order,
         template=None):
    item = {"key": key, "title": title, "description": description, "kind": kind, "story_refs": stories,
            "acceptance_criterion_refs": acs, "technical_refs": technical, "depends_on": depends,
            "estimate_points": points, "priority": priority, "milestone": milestone, "milestone_order": order}
    if template:
        item["scaffold_template"] = template
    return item


M1, M2, M3 = "Vertical slice: submit, route and approve", "Fulfilment, audit and administration", \
    "Insight and assistance"

ASSIGNEES = {"TASK-001": "AGT-004", "TASK-002": "AGT-004", "TASK-003": "AGT-004", "TASK-004": "AGT-004",
             "TASK-005": "AGT-004", "TASK-006": "AGT-005", "TASK-007": "AGT-004", "TASK-008": "AGT-004",
             "TASK-009": "AGT-005", "TASK-010": "AGT-005", "TASK-011": "AGT-005", "TASK-012": "AGT-004"}

PLAN = {
    "tasks": [
        task("TASK-001", "Scaffold the service", "Create the repository from the approved python-fastapi-service "
             "template.", "scaffold", [], [], ["ADR-001"], [], 1, "must", M1, 1, "fullstack-fastapi-react"),
        task("TASK-002", "Data model and persistence", "Create app/database.py (engine, session factory, get_db) "
             "and app/models.py (DataRequest, RoutingRule, Decision, AuditRecord) per DM-001.", "implementation",
             ["US-001", "US-003", "US-004"], [], ["NFR-003"], ["TASK-001"], 3, "must", M1, 1),
        task("TASK-003", "Routing rules and routing service", "Create app/services/audit.py, app/services/routing.py "
             "and app/seed.py with the synthetic rules; seed rules at start-up in app/main.py.", "implementation",
             ["US-003"], ["AC-003-1", "AC-003-2"], ["ADR-004"], ["TASK-002"], 3, "must", M1, 1),
        task("TASK-004", "Submission, validation and clarification API", "Create app/identity.py, app/schemas.py, "
             "app/services/requests.py and app/api/requests.py (POST/GET/PATCH /api/requests); register the router.",
             "implementation", ["US-001", "US-002"], ["AC-001-1", "AC-001-2", "AC-001-3", "AC-002-1", "AC-002-2"],
             [], ["TASK-003"], 5, "must", M1, 1),
        task("TASK-005", "Approval decision API", "Create app/services/approvals.py and app/api/decisions.py "
             "(POST /api/requests/{reference}/decision); add decision schemas; register the router.",
             "implementation", ["US-004"], ["AC-004-1", "AC-004-2", "AC-004-3"], ["NFR-002"], ["TASK-004"], 3,
             "must", M1, 1),
        task("TASK-006", "Web pages for the vertical slice", "Create app/web/routes.py, templates and stylesheet "
             "for identity, request list, submission form, detail, clarification and decision.", "implementation",
             ["US-001", "US-002", "US-004"], ["AC-001-3", "AC-002-1"], [], ["TASK-005"], 5, "must", M1, 1),
        task("TASK-007", "Fulfilment package attachment", "Attachment endpoint with type/size checks; release after "
             "approval.", "implementation", ["US-005"], ["AC-005-1", "AC-005-2", "AC-005-3"], [], ["TASK-005"], 5,
             "should", M2, 2),
        task("TASK-008", "Request history view", "History endpoint and page for auditors.", "implementation",
             ["US-006"], ["AC-006-1", "AC-006-2"], [], ["TASK-005"], 3, "must", M2, 2),
        task("TASK-009", "Routing rule administration", "Administrator endpoints and page to manage rules with "
             "audit.", "implementation", ["US-007"], ["AC-007-1", "AC-007-2"], ["ADR-004"], ["TASK-003"], 5,
             "should", M2, 2),
        task("TASK-010", "In-application notifications", "Notifications on routing and decisions.",
             "implementation", ["US-010"], ["AC-010-1"], [], ["TASK-005"], 3, "could", M2, 2),
        task("TASK-011", "Operational dashboard", "Dashboard aggregates and filters computed from request records.",
             "implementation", ["US-008"], ["AC-008-1", "AC-008-2"], [], ["TASK-008"], 5, "should", M3, 3),
        task("TASK-012", "AI-assisted field extraction", "Extraction adapter behind an approved model endpoint; "
             "blocked until an endpoint is added to the catalogue.", "implementation", ["US-009"],
             ["AC-009-1", "AC-009-2"], [], ["TASK-004"], 8, "could", M3, 3),
    ],
    "stories_without_tasks": [],
}

# --------------------------------------------------------------------------- engineering


def changes(task_dir: str, paths: list[str]) -> list[dict]:
    return [{"path": f"backend/{p}", "action": "create", "content": f(f"{task_dir}/{p}")} for p in paths]


ENGINEERING = {
    "TASK-002": {"summary": "Add the SQLAlchemy session factory and ORM models from DM-001.",
                 "changes": changes("TASK-002", ["app/database.py", "app/models.py"])},
    "TASK-003": {"summary": "Add audit and routing services, synthetic routing rules and start-up seeding.",
                 "changes": changes("TASK-003", ["app/services/__init__.py", "app/services/audit.py",
                                                 "app/services/routing.py", "app/seed.py"])
                 + [{"path": "backend/app/main.py", "action": "update", "content": f("TASK-003/app/main.py")}]},
    "TASK-004": {"summary": "Add demo identity, schemas, submission/validation/clarification service and the "
                            "requests API.",
                 "changes": changes("TASK-004", ["app/identity.py", "app/schemas.py", "app/services/requests.py",
                                                 "app/api/__init__.py", "app/api/requests.py"])
                 + [{"path": "backend/app/main.py", "action": "update", "content": f("TASK-004/app/main.py")}]},
    "TASK-005": {"summary": "Add the approval service and decision endpoint; extend schemas with decisions.",
                 "changes": changes("TASK-005", ["app/services/approvals.py", "app/api/decisions.py"])
                 + [{"path": "backend/app/schemas.py", "action": "update", "content": f("TASK-005/app/schemas.py")},
                    {"path": "backend/app/main.py", "action": "update", "content": f("TASK-005/app/main.py")}]},
    "TASK-006": {"summary": "Add server-rendered pages for identity, list, submission, detail, clarification and "
                            "decision.",
                 "changes": changes("TASK-006", ["app/web/__init__.py", "app/web/routes.py",
                                                 "app/templates/base.html", "app/templates/identity.html",
                                                 "app/templates/list.html", "app/templates/_fields.html",
                                                 "app/templates/new.html", "app/templates/detail.html",
                                                 "app/static/style.css"])
                 + [{"path": "backend/app/main.py", "action": "update", "content": f("TASK-006/app/main.py")}]},
}

# --------------------------------------------------------------------------- QA


def tc(key, title, level, stories, acs, file, fn):
    file = file.replace("tests/", "tests/acceptance/", 1)
    return {"key": key, "title": title, "level": level, "story_refs": stories, "acceptance_criterion_refs": acs,
            "test_file": file, "test_function": fn}


QA = {
    "test_plan": {
        "key": "TP-001",
        "scope": "Milestone 1 vertical slice: US-001, US-002, US-003 and US-004.",
        "strategy": "API tests through FastAPI TestClient against an isolated SQLite database per test, plus one "
                    "end-to-end journey through the server-rendered pages. Each acceptance criterion has at "
                    "least one test case.",
        "test_levels": ["api", "end_to_end"],
        "entry_criteria": ["Build gate passed in the sandbox."],
        "exit_criteria": ["All test cases pass.", "No blocking static-analysis, SAST, secret or dependency "
                                                  "findings."],
        "story_refs": ["US-001", "US-002", "US-003", "US-004"],
    },
    "test_cases": [
        tc("TC-001", "Required fields are validated", "api", ["US-001"], ["AC-001-1"], "tests/test_submission.py",
           "test_required_fields_are_validated"),
        tc("TC-002", "Unique request ID is generated", "api", ["US-001"], ["AC-001-2"], "tests/test_submission.py",
           "test_unique_request_id_is_generated"),
        tc("TC-003", "Requester can view the submitted request", "api", ["US-001"], ["AC-001-3"],
           "tests/test_submission.py", "test_requester_can_view_submitted_request"),
        tc("TC-004", "Missing fields are shown with explanations", "api", ["US-002"], ["AC-002-1"],
           "tests/test_clarification.py", "test_missing_fields_are_shown_with_explanations"),
        tc("TC-005", "Request stays in clarification until details are supplied", "api", ["US-002"], ["AC-002-2"],
           "tests/test_clarification.py", "test_request_stays_in_clarification_until_details_supplied"),
        tc("TC-006", "Routing uses configured category rules", "api", ["US-003"], ["AC-003-1"],
           "tests/test_routing.py", "test_routing_uses_configured_category_rules"),
        tc("TC-007", "Unmatched requests enter the administrator queue", "api", ["US-003"], ["AC-003-2"],
           "tests/test_routing.py", "test_unmatched_requests_enter_administrator_queue"),
        tc("TC-008", "Only authorised roles can decide", "api", ["US-004"], ["AC-004-1"], "tests/test_approval.py",
           "test_only_authorised_roles_can_decide"),
        tc("TC-009", "Decision reason is recorded", "api", ["US-004"], ["AC-004-2"], "tests/test_approval.py",
           "test_decision_reason_is_recorded"),
        tc("TC-010", "Every decision is timestamped", "api", ["US-004"], ["AC-004-3"], "tests/test_approval.py",
           "test_every_decision_is_timestamped"),
        tc("TC-011", "Submission, clarification and approval journey in the UI", "end_to_end",
           ["US-001", "US-002", "US-004"], ["AC-001-1", "AC-001-3", "AC-002-2", "AC-004-1"],
           "tests/test_web_journey.py", "test_web_submission_clarification_and_approval_journey"),
    ],
    "files": [{"path": f"backend/tests/acceptance/{name}", "action": "create",
               "content": f(f"QA/tests/acceptance/{name}")}
              for name in ["__init__.py", "conftest.py", "test_submission.py", "test_clarification.py",
                           "test_routing.py", "test_approval.py", "test_web_journey.py"]],
}

DOCUMENTATION = {
    "readme_md": f("DOCS/README.md"),
    "user_guide_md": f("DOCS/user-guide.md"),
    "runbook_md": f("DOCS/runbook.md"),
    "known_limitations": [
        "Identity is a development-only demo mechanism (X-User/X-Role headers and a cookie); it must be replaced "
        "by the approved identity provider before any shared deployment.",
        "Data is stored in SQLite; the schema is created at start-up and there is no migration tooling yet.",
        "Fulfilment packages (US-005), request history view (US-006), routing rule administration (US-007) and "
        "notifications (US-010) are planned for milestone 2.",
        "The dashboard (US-008) and AI-assisted extraction (US-009) are planned for milestone 3; extraction "
        "needs an approved model endpoint.",
        "Requests in the administrator queue cannot yet be reassigned from the UI (routing administration is "
        "milestone 2).",
        "Decisions are final; changing an outcome requires a new request.",
        "Only synthetic data is used; no data platform is connected.",
    ],
}


# --------------------------------------------------------------------------- team and tickets

AGENTS = [
    {"key": "AGT-001", "name": "Priya Nair", "role": "Delivery Lead", "capability": "delivery",
     "persona": "Calm and structured programme lead who keeps scope tight and makes hand-offs explicit.",
     "responsibilities": ["Plan the delivery", "Sequence the backlog", "Unblock the team", "Own the release"],
     "skills": ["delivery planning", "risk management"]},
    {"key": "AGT-002", "name": "Daniel Okafor", "role": "Business Analyst", "capability": "analysis",
     "persona": "Curious analyst who turns vague asks into testable stories and challenges assumptions politely.",
     "responsibilities": ["Clarify scope and users", "Write requirements and stories", "Define acceptance criteria"],
     "skills": ["requirements", "utilities domain"]},
    {"key": "AGT-003", "name": "Mei Lin", "role": "Solution Architect", "capability": "architecture",
     "persona": "Pragmatic architect who prefers the simplest design that satisfies the requirements.",
     "responsibilities": ["Design the data model and API", "Record architecture decisions"],
     "skills": ["API design", "data modelling"]},
    {"key": "AGT-004", "name": "Carlos Ruiz", "role": "Backend Engineer", "capability": "engineering",
     "persona": "Careful backend engineer who writes small, well-tested services and validates every input.",
     "responsibilities": ["Implement the data model and API", "Enforce roles on the server", "Keep an audit trail"],
     "skills": ["Python", "FastAPI", "SQLAlchemy"]},
    {"key": "AGT-005", "name": "Aisha Khan", "role": "Frontend Engineer", "capability": "engineering",
     "persona": "User-focused frontend engineer who cares about clear forms, empty states and accessibility.",
     "responsibilities": ["Build the screens", "Show validation and clarification messages clearly"],
     "skills": ["React", "TypeScript", "UX"]},
    {"key": "AGT-006", "name": "Tom Becker", "role": "QA Lead", "capability": "testing",
     "persona": "Sceptical tester who proves each acceptance criterion with an automated test and owns regressions.",
     "responsibilities": ["Write acceptance tests", "Run the quality gates", "Raise and verify bugs"],
     "skills": ["pytest", "regression testing"]},
    {"key": "AGT-007", "name": "Elena Petrova", "role": "Data Governance Specialist", "capability": "specialist",
     "persona": "Governance specialist for regulated utilities data who looks for access, audit and retention gaps.",
     "responsibilities": ["Review requirements for governance gaps", "Review design for access control and audit",
                          "Review code for data handling"],
     "skills": ["data governance", "access control", "audit"]},
]


def kt(ref, phase, type_, title, desc, approach, dod, assignee, priority="medium", depends=None):
    return {"ref": ref, "phase": phase, "type": type_, "title": title, "description": desc, "approach": approach,
            "definition_of_done": dod, "assignee": assignee, "priority": priority, "depends_on": depends or []}


TEAM = {
    "rationale": ("A governed, role-based workflow for utility data requests needs strong analysis and design, two "
                  "engineers (API/data and screens), a QA lead for regression and a data governance specialist "
                  "because access to utility data must be controlled and audited."),
    "agents": AGENTS,
    "tickets": [
        kt("K1", "discovery", "story", "Confirm scope, roles and assumptions for data request handling",
           "Capture who submits, routes, approves and audits data requests and what is out of scope.",
           "Read the brief, list the five user roles, record assumptions for categories and approval authority.",
           ["Use-case brief with objectives and users", "Assumptions recorded with sources"], "AGT-002", "high"),
        kt("K2", "requirements", "story", "Write requirements, user stories and acceptance criteria",
           "Turn the brief into traceable requirements and stories for intake, routing, approval and audit.",
           "Derive requirements from objectives, group them into one EPIC, write stories and testable criteria.",
           ["Every requirement is covered by a story", "Every story has acceptance criteria"], "AGT-002", "high", ["K1"]),
        kt("K3", "requirements", "task", "Data governance review of the requirements",
           "Check that access control, decision reasons and audit are specified for utility data requests.",
           "Read the stories and criteria; look for missing access rules, retention and audit expectations.",
           ["Governance gaps listed with recommendations"], "AGT-007", "medium", ["K2"]),
        kt("K4", "design", "story", "Design the data model, API and request workflow",
           "Design entities, endpoints and the request status workflow within the approved stack.",
           "Model requests, rules, decisions and audit records; map each endpoint to stories; record decisions.",
           ["Every must requirement allocated to a component", "Endpoints trace to stories"], "AGT-003", "high", ["K2"]),
        kt("K5", "design", "task", "Access-control and audit review of the design",
           "Review the API roles and audit design for the data request workflow.",
           "Check that each state-changing endpoint names the allowed roles and that audit records are append-only.",
           ["Review comments posted with recommendations"], "AGT-007", "medium", ["K4"]),
        kt("K6", "planning", "story", "Break the design into sequenced engineering tasks",
           "Plan the engineering tasks, their dependencies and the order of delivery.",
           "Create vertical tasks per feature, assign them to the engineers and order them by dependency.",
           ["Every story has a task", "Dependencies are acyclic"], "AGT-001", "high", ["K4"]),
        kt("K7", "build", "story", "Backend: data model, routing, validation and approval API",
           "Implement the persistence, services and API for requests, routing and decisions.",
           "Build models first, then services, then routes; run the build after each task.",
           ["API behaves as specified", "Roles enforced server-side"], "AGT-004", "high", ["K6"]),
        kt("K8", "build", "story", "Frontend: request form, list, detail and approval screens",
           "Build the screens for submitting, clarifying, reviewing and deciding requests.",
           "Implement pages against the API, add validation messages, loading and empty states.",
           ["All journeys possible from the UI"], "AGT-005", "high", ["K6"]),
        kt("K9", "build", "task", "Data handling review of the implementation",
           "Review the code for access checks, input validation and audit coverage.",
           "Read the services and routes that change state.", ["Review comments posted"], "AGT-007", "medium", ["K7"]),
        kt("K10", "testing", "story", "Acceptance, regression and quality gates",
           "Prove every acceptance criterion with automated tests and run all quality gates.",
           "Write API and journey tests, run build, lint, SAST, secret and dependency checks, raise bugs.",
           ["All tests pass", "No blocking findings"], "AGT-006", "high", ["K7", "K8"]),
        kt("K11", "release", "task", "Documentation, release notes and handover",
           "Produce the README, user guide, runbook and release notes and package the release.",
           "Use the verified evidence; list known limitations honestly.", ["Documentation matches the build"],
           "AGT-001", "medium", ["K10"]),
    ],
}

REVIEW = {
    "verdict": "approve_with_recommendations",
    "summary": "The work covers the main governance needs; a few access and audit details should be tightened.",
    "comments": [
        {"severity": "minor", "text": "Role names should be validated against the allowed list on every request."},
        {"severity": "praise", "text": "Decision reasons and timestamps are recorded for every outcome."},
    ],
    "recommendations": [
        "Validate the request category against the configured list before routing.",
        "Record the actor and status transition for every state change.",
    ],
}

CHANGE = {
    "summary": "Add an urgency filter to the request list so data owners can handle urgent requests first.",
    "change_type": "enhancement", "risk": "low",
    "impact_notes": ["Request list API (GET /api/requests) gains an optional urgency parameter",
                     "No data model change"],
    "regression_scope": "Request submission, clarification, routing and approval journeys must still pass.",
    "requirements": [],
    "stories": [story("US-011", "Filter requests by urgency", "data owner", "to filter the request list by urgency",
                      "I can handle urgent requests first", "FEAT-002", ["REQ-004"], "must")],
    "acceptance_criteria": [ac("AC-011-1", "US-011", "The request list can be filtered by urgency."),
                            ac("AC-011-2", "US-011", "Requests with other urgencies are excluded from a filtered list.")],
    "tasks": [task("TASK-013", "Urgency filter on the request list", "Add an optional `urgency` query parameter to "
                   "GET /api/requests in backend/app/api/requests.py and filter the visible requests by it.",
                   "implementation", ["US-011"], ["AC-011-1", "AC-011-2"], [], ["TASK-005"], 2, "must",
                   "Change: Urgency filter", 1002)],
}
CHANGE["tasks"][0]["assignee_ref"] = "AGT-004"

CHANGE_QA = {
    "test_plan": {
        "key": "TP-001", "scope": "Urgency filter change (US-011) plus the existing regression suite.",
        "strategy": "Keep all earlier acceptance tests as the regression suite; add one API test for the filter.",
        "test_levels": ["api"], "entry_criteria": ["Build gate passed"],
        "exit_criteria": ["All tests pass"], "story_refs": ["US-011"]},
    "test_cases": [tc("TC-012", "Request list can be filtered by urgency", "api", ["US-011"],
                      ["AC-011-1", "AC-011-2"], "tests/test_urgency_filter.py", "test_filter_by_urgency")],
    "files": [{"path": "backend/tests/acceptance/test_urgency_filter.py", "action": "create",
               "content": f("QA/tests/change/test_urgency_filter.py")}],
}

for _t in PLAN["tasks"]:
    _t["assignee_ref"] = ASSIGNEES[_t["key"]]


def write(name: str, payload: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    write("discovery.initial", DISCOVERY_INITIAL)
    write("discovery.refine", DISCOVERY_REFINE)
    write("discovery.autonomous", DISCOVERY_REFINE)
    write("business_analyst.generate", BA)
    write("solution_architect.generate", ARCHITECTURE)
    write("planner.generate", PLAN)
    for key, payload in ENGINEERING.items():
        write(f"engineering.implement_task__{key}", payload)
    write("qa.generate", QA)
    write("qa.generate__change", CHANGE_QA)
    write("delivery_lead.form_team", TEAM)
    write("reviewer.review", REVIEW)
    write("change_analyst.analyse", CHANGE)
    write("engineering.implement_task__TASK-013", {
        "summary": "Add the urgency filter to the request list endpoint.",
        "changes": [{"path": "backend/app/api/requests.py", "action": "update", "content": f("TASK-013/app/api/requests.py")}]})
    write("documentation.generate", DOCUMENTATION)
    (HERE / "answers.json").write_text(json.dumps(ANSWERS, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
