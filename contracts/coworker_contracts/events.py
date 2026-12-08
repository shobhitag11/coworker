"""Audit event contract (README section 10: audit events for user actions,
agent decisions, tool invocations, approvals, and artefact versions)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from .enums import ActorType


class AuditAction(StrEnum):
    # Projects
    PROJECT_CREATED = "project.created"
    PROJECT_UPDATED = "project.updated"
    PROJECT_STATE_CHANGED = "project.state_changed"
    PROJECT_PAUSED = "project.paused"
    PROJECT_RESUMED = "project.resumed"
    PROJECT_CANCELLED = "project.cancelled"
    CHANGE_REQUESTED = "change.requested"
    PROJECT_MEMBER_ADDED = "project.member_added"
    PROJECT_MEMBER_REMOVED = "project.member_removed"
    # Knowledge
    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_REJECTED = "document.rejected"
    # Discovery
    QUESTION_ANSWERED = "question.answered"
    # Artefacts
    ARTEFACT_VERSION_CREATED = "artefact.version_created"
    ARTEFACT_STATUS_CHANGED = "artefact.status_changed"
    # Approvals
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECIDED = "approval.decided"
    APPROVAL_SUPERSEDED = "approval.superseded"
    # Orchestration
    JOB_ENQUEUED = "job.enqueued"
    JOB_STARTED = "job.started"
    JOB_SUCCEEDED = "job.succeeded"
    JOB_RETRY_SCHEDULED = "job.retry_scheduled"
    JOB_FAILED = "job.failed"
    AGENT_EXECUTED = "agent.executed"
    TOOL_INVOKED = "tool.invoked"
    QUALITY_GATE_EVALUATED = "quality_gate.evaluated"
    # Security
    AUTH_LOGIN = "auth.login"
    ACCESS_DENIED = "auth.access_denied"


class AuditEventOut(BaseModel):
    id: str
    project_id: str | None
    actor_type: ActorType
    actor_id: str
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
