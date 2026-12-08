"""Typed artefact contracts.

Every artefact type listed in README section 6 has a content model here.
Capabilities exchange *only* these typed, versioned artefacts (README 5.4,
"Pass versioned, typed artefacts between capabilities").

Conventions
-----------
* ``key`` is the stable, human-readable identifier (e.g. ``US-001``). It is
  unique per project and artefact type and survives regeneration, so a
  regenerated artefact becomes a new *version* of the same artefact.
* Fields ending in ``_refs`` hold keys of other artefacts. The orchestrator
  turns them into trace links (README section 6, "Required traceability chain").
* ``source_refs`` record where the content came from (an uploaded document,
  the brief, a clarification answer) so nothing is presented without a source.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

KEY_PATTERNS: dict[str, str] = {
    "objective": r"^OBJ-\d{1,3}$",
    "assumption": r"^ASM-\d{1,3}$",
    "open_issue": r"^ISS-\d{1,3}$",
    "question": r"^Q-\d{3}$",
    "UseCaseBrief": r"^BRIEF-\d{3}$",
    "Requirement": r"^(REQ|NFR)-\d{3}$",
    "Epic": r"^EPIC-\d{3}$",
    "Feature": r"^FEAT-\d{3}$",
    "UserStory": r"^US-\d{3}$",
    "AcceptanceCriterion": r"^AC-\d{3}-\d{1,2}$",
    "ArchitectureDocument": r"^ARCH-\d{3}$",
    "ArchitectureDecisionRecord": r"^ADR-\d{3}$",
    "ComponentSpecification": r"^COMP-\d{3}$",
    "DataModel": r"^DM-\d{3}$",
    "ApiSpecification": r"^API-\d{3}$",
    "WorkflowSpecification": r"^WF-\d{3}$",
    "EngineeringTask": r"^TASK-\d{3}$",
    "SourceChange": r"^SC-\d{3}$",
    "TestPlan": r"^TP-\d{3}$",
    "TestCase": r"^TC-\d{3}$",
    "TestExecution": r"^TE-\d{3}$",
    "Defect": r"^DEF-\d{3}$",
    "ReleasePackage": r"^REL-\d{3}$",
    "Runbook": r"^RB-\d{3}$",
}


class Contract(BaseModel):
    """Base for all contracts: unknown fields are rejected so that model output
    which drifts from the schema fails validation instead of being silently
    accepted."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SourceRef(Contract):
    kind: Literal["document", "brief", "clarification", "artefact", "project", "standard"]
    ref: str = Field(description="Document filename, artefact key, question key or standard id")
    note: str | None = None


# --------------------------------------------------------------------------- discovery


class BusinessObjective(Contract):
    id: str = Field(pattern=KEY_PATTERNS["objective"])
    statement: str = Field(min_length=5)


class UserGroup(Contract):
    role: str
    description: str


class Assumption(Contract):
    id: str = Field(pattern=KEY_PATTERNS["assumption"])
    statement: str
    source_refs: list[SourceRef] = Field(default_factory=list)


class OpenIssue(Contract):
    id: str = Field(pattern=KEY_PATTERNS["open_issue"])
    description: str
    blocking: bool = False


class UseCaseBrief(Contract):
    key: str = Field(pattern=KEY_PATTERNS["UseCaseBrief"])
    title: str
    problem_statement: str
    business_objectives: list[BusinessObjective] = Field(min_length=1)
    users: list[UserGroup] = Field(min_length=1)
    in_scope: list[str] = Field(default_factory=list)
    out_of_scope: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    systems: list[str] = Field(default_factory=list)
    success_measures: list[str] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    open_issues: list[OpenIssue] = Field(default_factory=list)
    source_refs: list[SourceRef] = Field(default_factory=list)


class ClarifyingQuestion(Contract):
    key: str = Field(pattern=KEY_PATTERNS["question"])
    question: str
    rationale: str = Field(description="Why the answer is needed - which unknown it resolves")
    category: Literal[
        "request_types", "user_roles", "approval_criteria", "data_sources",
        "response_formats", "constraints", "scope", "success_measures", "other",
    ]
    blocking: bool = Field(description="True when requirements cannot be produced without the answer")


# --------------------------------------------------------------------------- requirements


class Requirement(Contract):
    key: str = Field(pattern=KEY_PATTERNS["Requirement"])
    title: str
    description: str
    type: Literal["functional", "non_functional"]
    priority: Literal["must", "should", "could", "wont"]
    objective_refs: list[str] = Field(default_factory=list)
    source_refs: list[SourceRef] = Field(min_length=1)


class Epic(Contract):
    key: str = Field(pattern=KEY_PATTERNS["Epic"])
    title: str
    description: str
    requirement_refs: list[str] = Field(min_length=1)


class Feature(Contract):
    key: str = Field(pattern=KEY_PATTERNS["Feature"])
    title: str
    description: str
    epic_ref: str = Field(pattern=KEY_PATTERNS["Epic"])
    requirement_refs: list[str] = Field(min_length=1)


class UserStory(Contract):
    key: str = Field(pattern=KEY_PATTERNS["UserStory"])
    title: str
    as_a: str
    i_want: str
    so_that: str
    feature_ref: str = Field(pattern=KEY_PATTERNS["Feature"])
    requirement_refs: list[str] = Field(min_length=1)
    priority: Literal["must", "should", "could", "wont"]


class AcceptanceCriterion(Contract):
    key: str = Field(pattern=KEY_PATTERNS["AcceptanceCriterion"])
    story_ref: str = Field(pattern=KEY_PATTERNS["UserStory"])
    statement: str


# --------------------------------------------------------------------------- architecture


class TechnologyChoice(Contract):
    area: str
    catalogue_id: str = Field(description="Identifier from the approved technology catalogue")
    rationale: str
    adr_ref: str | None = Field(default=None, pattern=KEY_PATTERNS["ArchitectureDecisionRecord"])


class ArchitectureDocument(Contract):
    key: str = Field(pattern=KEY_PATTERNS["ArchitectureDocument"])
    title: str
    overview: str
    context: str
    technology_choices: list[TechnologyChoice] = Field(min_length=1)
    security_design: str
    deployment_view: str
    diagram_mermaid: str = Field(description="Mermaid flowchart source of the logical architecture")
    requirement_refs: list[str] = Field(min_length=1)


class ArchitectureDecisionRecord(Contract):
    key: str = Field(pattern=KEY_PATTERNS["ArchitectureDecisionRecord"])
    title: str
    status: Literal["proposed", "accepted", "superseded"]
    context: str
    decision: str
    consequences: str
    alternatives: list[str] = Field(default_factory=list)
    requirement_refs: list[str] = Field(default_factory=list)


class ComponentSpecification(Contract):
    key: str = Field(pattern=KEY_PATTERNS["ComponentSpecification"])
    name: str
    responsibility: str
    technology: str
    interfaces: list[str] = Field(default_factory=list)
    requirement_refs: list[str] = Field(min_length=1)


class EntityField(Contract):
    name: str
    type: str
    required: bool
    description: str


class Entity(Contract):
    name: str
    description: str
    fields: list[EntityField] = Field(min_length=1)
    relationships: list[str] = Field(default_factory=list)


class DataModel(Contract):
    key: str = Field(pattern=KEY_PATTERNS["DataModel"])
    entities: list[Entity] = Field(min_length=1)
    requirement_refs: list[str] = Field(min_length=1)


class ApiEndpoint(Contract):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str = Field(pattern=r"^/")
    summary: str
    request_body: str | None = None
    response: str
    roles: list[str] = Field(default_factory=list)
    story_refs: list[str] = Field(min_length=1)


class ApiSpecification(Contract):
    key: str = Field(pattern=KEY_PATTERNS["ApiSpecification"])
    base_path: str = "/"
    endpoints: list[ApiEndpoint] = Field(min_length=1)


class WorkflowTransition(Contract):
    from_state: str
    to_state: str
    trigger: str
    roles: list[str] = Field(default_factory=list)


class WorkflowSpecification(Contract):
    key: str = Field(pattern=KEY_PATTERNS["WorkflowSpecification"])
    name: str
    states: list[str] = Field(min_length=2)
    initial_state: str
    transitions: list[WorkflowTransition] = Field(min_length=1)
    story_refs: list[str] = Field(min_length=1)


# --------------------------------------------------------------------------- planning


class EngineeringTask(Contract):
    key: str = Field(pattern=KEY_PATTERNS["EngineeringTask"])
    title: str
    description: str
    kind: Literal["scaffold", "implementation", "infrastructure", "security", "observability"]
    story_refs: list[str] = Field(default_factory=list)
    acceptance_criterion_refs: list[str] = Field(default_factory=list)
    technical_refs: list[str] = Field(
        default_factory=list,
        description="ADR or non-functional requirement keys for technical tasks (README section 6)",
    )
    depends_on: list[str] = Field(default_factory=list)
    estimate_points: int = Field(ge=1, le=13)
    priority: Literal["must", "should", "could"]
    milestone: str
    milestone_order: int = Field(ge=1)
    scaffold_template: str | None = Field(
        default=None, description="Catalogue template id; required when kind == 'scaffold'"
    )
    assignee_ref: str | None = Field(default=None, pattern=r"^AGT-\d{3}$",
                                     description="Delivery-team agent who owns this task")


class StoryWithoutTask(Contract):
    story_ref: str = Field(pattern=KEY_PATTERNS["UserStory"])
    reason: str


# --------------------------------------------------------------------------- engineering


class ChangedFile(Contract):
    path: str
    change_type: Literal["added", "modified", "deleted"]
    additions: int = 0
    deletions: int = 0


class SourceChange(Contract):
    key: str = Field(pattern=KEY_PATTERNS["SourceChange"])
    task_ref: str | None = Field(default=None, pattern=KEY_PATTERNS["EngineeringTask"])
    defect_refs: list[str] = Field(default_factory=list)
    summary: str
    branch: str
    commit_sha: str
    files: list[ChangedFile]
    diff_storage_key: str
    scan_findings: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- quality


class TestPlan(Contract):
    __test__ = False  # not a pytest test class

    key: str = Field(pattern=KEY_PATTERNS["TestPlan"])
    scope: str
    strategy: str
    test_levels: list[Literal["unit", "api", "integration", "end_to_end"]] = Field(min_length=1)
    entry_criteria: list[str] = Field(default_factory=list)
    exit_criteria: list[str] = Field(default_factory=list)
    story_refs: list[str] = Field(min_length=1)


class TestCase(Contract):
    __test__ = False

    key: str = Field(pattern=KEY_PATTERNS["TestCase"])
    title: str
    level: Literal["unit", "api", "integration", "end_to_end"]
    story_refs: list[str] = Field(min_length=1)
    acceptance_criterion_refs: list[str] = Field(min_length=1)
    test_file: str = Field(pattern=r"^tests/[A-Za-z0-9_/]+\.py$")
    test_function: str = Field(pattern=r"^test_[A-Za-z0-9_]+$")


class TestResult(Contract):
    __test__ = False

    test_case_ref: str | None
    nodeid: str
    outcome: Literal["passed", "failed", "error", "skipped"]
    duration_seconds: float
    message: str | None = None


class GateResult(Contract):
    gate: str
    passed: bool
    blocking: bool
    summary: str


class TestExecution(Contract):
    __test__ = False

    key: str = Field(pattern=KEY_PATTERNS["TestExecution"])
    commit_sha: str
    iteration: int = Field(ge=1)
    passed: int
    failed: int
    errors: int
    skipped: int
    results: list[TestResult]
    gates: list[GateResult]
    evidence_storage_keys: list[str]


class Defect(Contract):
    key: str = Field(pattern=KEY_PATTERNS["Defect"])
    title: str
    description: str
    severity: Literal["critical", "major", "minor"]
    status: Literal["open", "fixed", "verified", "unresolved"]
    test_case_ref: str | None = None
    test_execution_ref: str = Field(pattern=KEY_PATTERNS["TestExecution"])
    fix_source_change_ref: str | None = None


# --------------------------------------------------------------------------- release


class ApprovalRecord(Contract):
    gate: str
    decided_by: str
    decided_at: str
    status: str
    reason: str | None = None


class ReleasePackage(Contract):
    key: str = Field(pattern=KEY_PATTERNS["ReleasePackage"])
    version: str
    commit_sha: str
    archive_storage_key: str
    included_task_refs: list[str]
    test_execution_ref: str
    gates: list[GateResult]
    approvals: list[ApprovalRecord]
    release_notes_md: str
    known_limitations: list[str]


class Runbook(Contract):
    key: str = Field(pattern=KEY_PATTERNS["Runbook"])
    title: str
    content_md: str
    commit_sha: str


ARTEFACT_MODELS: dict[str, type[Contract]] = {
    "UseCaseBrief": UseCaseBrief,
    "Requirement": Requirement,
    "Epic": Epic,
    "Feature": Feature,
    "UserStory": UserStory,
    "AcceptanceCriterion": AcceptanceCriterion,
    "ArchitectureDocument": ArchitectureDocument,
    "ArchitectureDecisionRecord": ArchitectureDecisionRecord,
    "ComponentSpecification": ComponentSpecification,
    "DataModel": DataModel,
    "ApiSpecification": ApiSpecification,
    "WorkflowSpecification": WorkflowSpecification,
    "EngineeringTask": EngineeringTask,
    "SourceChange": SourceChange,
    "TestPlan": TestPlan,
    "TestCase": TestCase,
    "TestExecution": TestExecution,
    "Defect": Defect,
    "ReleasePackage": ReleasePackage,
    "Runbook": Runbook,
}

#: Artefact types that only the platform may write (evidence must not be
#: editable by users - README section 5.3, QA "Must provide evidence").
SYSTEM_OWNED_TYPES: frozenset[str] = frozenset(
    {"SourceChange", "TestExecution", "ReleasePackage"}
)
