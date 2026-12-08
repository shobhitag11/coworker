"""Approval matrix (README section 10).

| Gate                   | Who decides (project role) | Artefacts under review                 |
|------------------------|----------------------------|----------------------------------------|
| DISCOVERY_BRIEF        | product_owner              | UseCaseBrief                           |
| REQUIREMENTS_BASELINE  | product_owner              | requirements, EPICs, features, stories |
| ARCHITECTURE           | architect                  | architecture package                   |
| DELIVERY_PLAN          | technical_lead             | engineering tasks                      |
| CODE_MERGE             | engineer                   | source changes + test evidence         |
| RELEASE                | release_owner              | release package + runbook              |
| CHANGE_IMPACT          | product_owner              | change stories, criteria and tasks     |

Production deployment and business-data release are not autonomous in the
MVP and are not performed by the platform at all.
"""

from __future__ import annotations

from dataclasses import dataclass

from coworker_contracts.enums import ApprovalGate, ArtefactType, JobType, ProjectRole, ProjectState

G, A = ApprovalGate, ArtefactType


@dataclass(frozen=True)
class GateDefinition:
    gate: ApprovalGate
    required_role: ProjectRole
    artefact_types: tuple[ArtefactType, ...]
    review_state: ProjectState
    revision_job: JobType
    validation_gate: str
    description: str


GATES: dict[ApprovalGate, GateDefinition] = {
    G.DISCOVERY_BRIEF: GateDefinition(
        G.DISCOVERY_BRIEF, ProjectRole.PRODUCT_OWNER, (A.USE_CASE_BRIEF,),
        ProjectState.DISCOVERY, JobType.DISCOVERY, "DISCOVERY_VALIDATION",
        "Confirm the co-worker's understanding of the problem before requirements are written.",
    ),
    G.REQUIREMENTS_BASELINE: GateDefinition(
        G.REQUIREMENTS_BASELINE, ProjectRole.PRODUCT_OWNER,
        (A.REQUIREMENT, A.EPIC, A.FEATURE, A.USER_STORY, A.ACCEPTANCE_CRITERION),
        ProjectState.REQUIREMENTS_REVIEW, JobType.BUSINESS_ANALYSIS, "REQUIREMENTS_VALIDATION",
        "Baseline the requirements, EPICs, stories and acceptance criteria.",
    ),
    G.ARCHITECTURE: GateDefinition(
        G.ARCHITECTURE, ProjectRole.ARCHITECT,
        (A.ARCHITECTURE_DOCUMENT, A.COMPONENT_SPECIFICATION, A.DATA_MODEL, A.API_SPECIFICATION,
         A.WORKFLOW_SPECIFICATION, A.ARCHITECTURE_DECISION_RECORD),
        ProjectState.ARCHITECTURE_REVIEW, JobType.ARCHITECTURE, "ARCHITECTURE_VALIDATION",
        "Approve the architecture, data model, API contracts and decisions.",
    ),
    G.DELIVERY_PLAN: GateDefinition(
        G.DELIVERY_PLAN, ProjectRole.TECHNICAL_LEAD, (A.ENGINEERING_TASK,),
        ProjectState.PLANNING, JobType.PLANNING, "PLAN_VALIDATION",
        "Approve the task plan; milestone 1 will be built next.",
    ),
    G.CODE_MERGE: GateDefinition(
        G.CODE_MERGE, ProjectRole.ENGINEER,
        (A.SOURCE_CHANGE, A.TEST_PLAN, A.TEST_CASE, A.TEST_EXECUTION, A.DEFECT),
        ProjectState.QA, JobType.DEVELOPMENT, "QA_GATES",
        "Review the code diff and test evidence before the branch is merged.",
    ),
    G.CHANGE_IMPACT: GateDefinition(
        G.CHANGE_IMPACT, ProjectRole.PRODUCT_OWNER, (A.USER_STORY, A.ACCEPTANCE_CRITERION, A.ENGINEERING_TASK),
        ProjectState.PLANNING, JobType.CHANGE_ANALYSIS, "CHANGE_VALIDATION",
        "Approve the impact analysis and work breakdown for the change request.",
    ),
    G.RELEASE: GateDefinition(
        G.RELEASE, ProjectRole.RELEASE_OWNER, (A.RELEASE_PACKAGE, A.RUNBOOK),
        ProjectState.RELEASE_REVIEW, JobType.DEVELOPMENT, "RELEASE_READINESS",
        "Approve the release package for a controlled demo deployment.",
    ),
}
