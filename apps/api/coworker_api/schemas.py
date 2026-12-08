"""API request and response models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from coworker_contracts.enums import ProjectRole


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- auth


class DevLoginRequest(BaseModel):
    email: str = Field(max_length=320)


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth token type, not a secret


class UserOut(ORM):
    id: str
    email: str
    display_name: str
    is_admin: bool


# --------------------------------------------------------------------------- projects


class BuildCreate(BaseModel):
    use_case: str = Field(min_length=30, max_length=20000,
                          description="Free-text description of the business use case to build")
    name: str | None = Field(default=None, max_length=200)
    autonomy: Literal["autonomous", "supervised"] = "autonomous"


class EventOut(ORM):
    id: int
    job_id: str | None
    stage: str | None
    kind: str
    message: str
    data: dict[str, Any]
    created_at: datetime


class PreviewOut(BaseModel):
    running: bool
    url: str | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    problem_statement: str = Field(min_length=20, max_length=20000)
    desired_outcome: str = Field(default="", max_length=20000)
    target_users: str = Field(default="", max_length=20000)
    constraints: str = Field(default="", max_length=20000)
    systems: str = Field(default="", max_length=20000)
    success_measures: str = Field(default="", max_length=20000)
    autonomy: Literal["autonomous", "supervised"] = "supervised"


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    problem_statement: str | None = Field(default=None, min_length=20, max_length=20000)
    desired_outcome: str | None = Field(default=None, max_length=20000)
    target_users: str | None = Field(default=None, max_length=20000)
    constraints: str | None = Field(default=None, max_length=20000)
    systems: str | None = Field(default=None, max_length=20000)
    success_measures: str | None = Field(default=None, max_length=20000)


class ProjectSummary(ORM):
    id: str
    key: str
    name: str
    state: str
    paused: bool
    created_at: datetime
    updated_at: datetime


class JobOut(ORM):
    id: str
    job_type: str
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None
    payload: dict[str, Any]
    result: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    requested_by: str


class ProjectDetail(ProjectSummary):
    problem_statement: str
    desired_outcome: str
    target_users: str
    constraints: str
    systems: str
    success_measures: str
    previous_state: str | None
    status_reason: str | None
    autonomy: str
    pending_revision_gate: str | None
    increment: int
    my_roles: list[str] = []
    available_actions: list[str] = []
    active_job: JobOut | None = None
    pending_approvals: int = 0
    artefact_counts: dict[str, int] = {}
    accelerator: str | None = None  # recorded sample build this project replays, if any


class MemberIn(BaseModel):
    email: str
    role: ProjectRole


class MemberPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    email: str | None = Field(default=None, max_length=320)


class AgentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=60)
    role: str | None = Field(default=None, min_length=2, max_length=80)
    email: str | None = Field(default=None, max_length=120)


class NowItem(BaseModel):
    agent: AgentBrief | None
    ticket_key: str
    ticket_title: str
    ticket_status: str
    phase: str


class NowOut(BaseModel):
    working: list[NowItem]
    active_agent_keys: list[str]
    last_event: str | None = None
    last_event_at: str | None = None


class MemberOut(BaseModel):
    id: str
    user: UserOut
    role: str


class FeedbackIn(BaseModel):
    feedback: str = Field(min_length=3, max_length=20000)


class ReasonIn(BaseModel):
    reason: str = Field(default="", max_length=4000)


# --------------------------------------------------------------------------- knowledge


class DocumentOut(ORM):
    id: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    classification: str
    synthetic_or_approved: bool
    status: str
    injection_suspected: bool
    chunk_count: int
    error: str | None
    created_at: datetime


class ChunkOut(ORM):
    ordinal: int
    text: str
    injection_suspected: bool


class QuestionOut(ORM):
    id: str
    key: str
    round: int
    question: str
    rationale: str
    category: str
    blocking: bool
    status: str
    answer: str | None
    answered_at: datetime | None


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)


# --------------------------------------------------------------------------- artefacts


class ArtefactSummary(ORM):
    id: str
    type: str
    key: str
    status: str
    current_version: int
    owner: str
    updated_at: datetime
    title: str | None = None


class VersionOut(ORM):
    version: int
    content_hash: str
    created_by_type: str
    created_by: str
    agent_execution_id: str | None
    change_note: str | None
    created_at: datetime


class TraceLinkOut(BaseModel):
    relation: str
    artefact_id: str
    type: str
    key: str


class ArtefactDetail(ArtefactSummary):
    content: dict[str, Any]
    source_refs: list[Any]
    versions: list[VersionOut]
    traces_to: list[TraceLinkOut]
    traced_from: list[TraceLinkOut]
    editable: bool


class ArtefactEdit(BaseModel):
    content: dict[str, Any]
    note: str | None = Field(default=None, max_length=2000)


# --------------------------------------------------------------------------- approvals


class ApprovalOut(ORM):
    id: str
    gate: str
    status: str
    required_role: str
    summary: str
    snapshot: list[Any]
    decided_by: str | None
    decided_at: datetime | None
    decision_reason: str | None
    created_at: datetime
    description: str = ""
    validation_gate: str = ""
    validation_passed: bool | None = None
    validation_findings: list[Any] = []
    can_decide: bool = False


class DecisionIn(BaseModel):
    decision: Literal["APPROVED", "CHANGES_REQUESTED", "REJECTED"]
    reason: str | None = Field(default=None, max_length=4000)


# --------------------------------------------------------------------------- activity


class AuditOut(ORM):
    id: str
    actor_type: str
    actor_id: str
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any]
    created_at: datetime


class AgentExecutionOut(ORM):
    id: str
    job_id: str | None
    capability: str
    template_id: str
    template_version: str
    template_hash: str
    provider: str
    model: str
    input_refs: list[Any]
    output_refs: list[Any]
    status: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    error: str | None
    started_at: datetime


class ToolInvocationOut(ORM):
    id: str
    job_id: str | None
    tool: str
    arguments: dict[str, Any]
    status: str
    exit_code: int | None
    duration_ms: int
    output_storage_key: str | None
    summary: str | None
    started_at: datetime


class GateResultOut(ORM):
    id: str
    job_id: str | None
    gate: str
    passed: bool
    findings: list[Any]
    created_at: datetime


# --------------------------------------------------------------------------- team, tickets, changes


class AgentBrief(ORM):
    id: str
    key: str
    name: str
    role: str
    capability: str
    email: str = ""


class AgentOut(AgentBrief):
    persona: str
    responsibilities: list[str]
    skills: list[str]
    workload: dict[str, int] = {}


class TicketSummary(ORM):
    id: str
    key: str
    type: str
    title: str
    status: str
    priority: str
    phase: str
    increment: int
    assignee: AgentBrief | None
    reporter: str
    parent_key: str | None = None
    labels: list[str]
    depends_on: list[str]
    task_key: str | None
    comment_count: int = 0
    commit_count: int = 0
    created_at: datetime
    updated_at: datetime
    done_at: datetime | None


class CommentOut(ORM):
    id: str
    author_type: str
    author_name: str
    author_ref: str | None
    kind: str
    body: str
    meta: dict[str, Any]
    created_at: datetime


class TicketEventOut(ORM):
    id: str
    actor_type: str
    actor_name: str
    field: str
    old_value: str | None
    new_value: str | None
    created_at: datetime


class TicketDetail(TicketSummary):
    description: str
    approach: str
    definition_of_done: list[str]
    commits: list[dict[str, Any]]
    artefact_refs: list[dict[str, Any]]
    started_at: datetime | None
    comments: list[CommentOut]
    events: list[TicketEventOut]
    children: list[TicketSummary]
    blocked_by: list[TicketSummary] = []


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=8000)


class TicketPatch(BaseModel):
    priority: Literal["highest", "high", "medium", "low"] | None = None
    assignee: str | None = Field(default=None, description="Agent key (AGT-nnn); empty string unassigns")


class ChangeCreate(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=20, max_length=20000)
    kind: Literal["enhancement", "defect_fix", "code_improvement", "ui_change", "data_change", "configuration"] = "enhancement"


class ReleaseOut(BaseModel):
    version: str
    tag: str
    key: str
    commit_sha: str
    created_at: datetime
    release_notes_md: str
    known_limitations: list[str]
    test_execution_ref: str
    change_ticket: str | None = None
    current: bool = False
