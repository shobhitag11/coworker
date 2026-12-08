"""Project lifecycle state machine.

README section 6: "State transitions must be validated by the application,
not inferred from free-form agent text." Every state change goes through
``transition``; any transition not in ``TRANSITIONS`` raises
``InvalidTransition``.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType, ProjectState
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Project

S = ProjectState

TERMINAL_STATES = frozenset({S.CLOSED, S.CANCELLED})
EXCEPTION_STATES = frozenset({S.BLOCKED, S.FAILED, S.CHANGES_REQUESTED})

_ALWAYS = {S.CANCELLED}
_WORKING = {S.FAILED, S.BLOCKED}

TRANSITIONS: dict[ProjectState, set[ProjectState]] = {
    S.DRAFT: {S.DISCOVERY} | _ALWAYS,
    S.DISCOVERY: {S.REQUIREMENTS_REVIEW, S.CHANGES_REQUESTED} | _WORKING | _ALWAYS,
    S.REQUIREMENTS_REVIEW: {S.REQUIREMENTS_APPROVED, S.CHANGES_REQUESTED} | _WORKING | _ALWAYS,
    S.REQUIREMENTS_APPROVED: {S.ARCHITECTURE_REVIEW} | _WORKING | _ALWAYS,
    S.ARCHITECTURE_REVIEW: {S.ARCHITECTURE_APPROVED, S.CHANGES_REQUESTED} | _WORKING | _ALWAYS,
    S.ARCHITECTURE_APPROVED: {S.PLANNING} | _WORKING | _ALWAYS,
    S.PLANNING: {S.DEVELOPMENT, S.CHANGES_REQUESTED} | _WORKING | _ALWAYS,
    S.DEVELOPMENT: {S.QA} | _WORKING | _ALWAYS,
    S.QA: {S.RELEASE_REVIEW, S.CHANGES_REQUESTED} | _WORKING | _ALWAYS,
    S.RELEASE_REVIEW: {S.RELEASE_READY, S.CHANGES_REQUESTED} | _WORKING | _ALWAYS,
    # A released solution remains changeable through a new governed increment.
    # The transition is deliberately explicit: it can only be started by the
    # change-request command, which records the request and creates a new
    # delivery branch rather than modifying the released baseline in place.
    S.RELEASE_READY: {S.CLOSED, S.DEVELOPMENT, S.PLANNING} | _ALWAYS,  # PLANNING: change request
    S.CHANGES_REQUESTED: {
        S.DISCOVERY, S.REQUIREMENTS_REVIEW, S.ARCHITECTURE_REVIEW, S.PLANNING, S.DEVELOPMENT,
    } | _WORKING | _ALWAYS,
    # BLOCKED / FAILED may return to the state recorded in previous_state, or
    # to DEVELOPMENT when a reviewer supplies guidance for a fix (see
    # ``allowed_targets``).
    S.BLOCKED: {S.DEVELOPMENT} | _ALWAYS,
    S.FAILED: {S.DEVELOPMENT} | _ALWAYS,
    S.CLOSED: {S.PLANNING},  # a closed project is reopened by a change request
    S.CANCELLED: set(),
}


class InvalidTransition(ValueError):
    pass


def allowed_targets(project: Project) -> set[ProjectState]:
    current = ProjectState(project.state)
    targets = set(TRANSITIONS[current])
    if current in {S.BLOCKED, S.FAILED} and project.previous_state:
        targets.add(ProjectState(project.previous_state))
    return targets


def transition(
    session: Session,
    project: Project,
    target: ProjectState,
    *,
    actor_type: ActorType,
    actor_id: str,
    reason: str | None = None,
) -> None:
    current = ProjectState(project.state)
    if target not in allowed_targets(project):
        raise InvalidTransition(f"transition {current} -> {target} is not allowed")
    if target in EXCEPTION_STATES:
        # Remember the state to return to on retry/resume. CHANGES_REQUESTED
        # itself is a valid return point (a failed revision job is retried
        # from CHANGES_REQUESTED); pending_revision_gate is kept.
        if target != current:
            project.previous_state = current.value
    else:
        project.previous_state = None
        project.pending_revision_gate = None
    project.state = target.value
    project.status_reason = reason if target in EXCEPTION_STATES | TERMINAL_STATES else None
    record_audit(
        session,
        action=AuditAction.PROJECT_STATE_CHANGED,
        actor_type=actor_type,
        actor_id=actor_id,
        project_id=project.id,
        entity_type="Project",
        entity_id=project.id,
        details={"from": current.value, "to": target.value, "reason": reason},
    )
