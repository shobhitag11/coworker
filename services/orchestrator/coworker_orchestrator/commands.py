"""User-initiated workflow commands.

These functions are the only way the API changes workflow state. Each one
validates the current state, the actor's authority and the inputs before
acting, and records an audit event. They raise ``CommandError`` (with an HTTP
status hint) on any violation.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coworker_contracts.artefacts import ARTEFACT_MODELS, SYSTEM_OWNED_TYPES
from coworker_contracts.capabilities import DiscoveryOutput
from coworker_contracts.enums import (
    ActorType,
    ApprovalGate,
    ApprovalStatus,
    ArtefactStatus,
    ArtefactType,
    JobStatus,
    JobType,
    ProjectRole,
    ProjectState,
)
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.catalogue import load_catalogue
from coworker_core.db import (
    Approval,
    Artefact,
    ClarificationQuestion,
    Job,
    Project,
    ProjectEvent,
    ProjectMember,
    QualityGateResult,
    User,
    utcnow,
)
from coworker_core.settings import Settings
from coworker_execution import available_templates

from . import artefact_store as store
from . import jobs, tickets
from .accelerator import find_sample
from .approval_matrix import GATES
from .stages.common import architecture_package, create_approval, plan_package, requirements_package
from .state_machine import InvalidTransition, transition
from .validators import validate_architecture, validate_discovery, validate_plan, validate_requirements

S = ProjectState

#: Gates whose artefacts a human may edit while the gate is under review.
EDITABLE_GATES = (ApprovalGate.DISCOVERY_BRIEF, ApprovalGate.REQUIREMENTS_BASELINE, ApprovalGate.ARCHITECTURE,
                  ApprovalGate.DELIVERY_PLAN)


class CommandError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def _require_state(project: Project, *states: ProjectState) -> None:
    if project.state not in {s.value for s in states}:
        raise CommandError(f"not allowed while project is {project.state}")


def _require_no_active_job(session: Session, project: Project) -> None:
    active = jobs.active_job(session, project.id)
    if active is not None:
        raise CommandError(f"wait for the running {active.job_type} job to finish")


def _move(session: Session, project: Project, target: ProjectState, user: User, reason: str | None = None) -> None:
    try:
        transition(session, project, target, actor_type=ActorType.USER, actor_id=user.id, reason=reason)
    except InvalidTransition as exc:
        raise CommandError(str(exc)) from exc


def _enqueue(session: Session, settings: Settings, project: Project, job_type: JobType, *, trigger: str,
             user: User, payload: dict[str, Any] | None = None) -> Job:
    try:
        return jobs.enqueue(session, project, job_type, trigger=trigger, requested_by=user.id,
                            max_attempts=settings.job_max_attempts, payload=payload)
    except jobs.ActiveJobExists as exc:
        raise CommandError(str(exc)) from exc


# --------------------------------------------------------------------------- projects


def make_project_key(session: Session, name: str) -> str:
    letters = re.sub(r"[^A-Za-z]", "", name).upper()[:4] or "PROJ"
    count = session.scalar(select(func.count()).select_from(Project).where(Project.key.like(f"{letters}-%"))) or 0
    return f"{letters}-{count + 1:03d}"


def create_project(session: Session, user: User, data: dict[str, Any]) -> Project:
    data = {**data}
    autonomy = data.pop("autonomy", None) or "supervised"
    project = Project(key=make_project_key(session, data["name"]), created_by=user.id, state=S.DRAFT,
                      autonomy=autonomy, **data)
    session.add(project)
    session.flush()
    for role in (ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR):
        session.add(ProjectMember(project_id=project.id, user_id=user.id, role=role.value))
    record_audit(session, action=AuditAction.PROJECT_CREATED, actor_type=ActorType.USER, actor_id=user.id,
                 project_id=project.id, entity_type="Project", entity_id=project.id,
                 details={"key": project.key, "name": project.name, "autonomy": autonomy})
    return project


def derive_name(use_case: str) -> str:
    """A short project name from the first clause of a use-case description,
    e.g. "Build an equipment loan tracker for ..." -> "Equipment loan tracker for ..."."""
    first = re.split(r"[.:;\n]", use_case.strip(), maxsplit=1)[0]
    first = re.sub(r"^(please\s+)?(build|create|make|develop|design)\s+(me\s+)?(an?|the)?\s*", "", first,
                   flags=re.IGNORECASE)
    words = re.sub(r"[^A-Za-z0-9 \-]", " ", first).split()
    name = " ".join(words[:7])[:80]
    return (name[:1].upper() + name[1:]) if name else "New application"


def create_build(session: Session, settings: Settings, user: User, *, use_case: str, name: str | None,
                 autonomy: str) -> tuple[Project, Job]:
    """Create a project from a free-text use case and start building it immediately."""
    project = create_project(session, user, {
        "name": (name or derive_name(use_case)).strip(), "problem_statement": use_case.strip(),
        "autonomy": autonomy,
    })
    # The requester holds every approval role on a build they start, so they can
    # approve each gate themselves (supervised) or intervene if an autonomous
    # build blocks. More people can be added on the Overview tab.
    for role in (ProjectRole.ARCHITECT, ProjectRole.TECHNICAL_LEAD, ProjectRole.ENGINEER,
                 ProjectRole.RELEASE_OWNER):
        session.add(ProjectMember(project_id=project.id, user_id=user.id, role=role.value))
    sample = find_sample(settings, use_case)
    if sample:
        project.planning_notes = {**(project.planning_notes or {}), "accelerator": sample}
        session.add(ProjectEvent(project_id=project.id, stage="team_formation", kind="stage", data={},
                                 message="Pre-built accelerator: this use case matches a recorded sample build. The "
                                         "build is replayed step by step; tests, builds and checks run for real."))
    session.flush()
    job = start_discovery(session, settings, project, user)
    return project, job


def start_discovery(session: Session, settings: Settings, project: Project, user: User) -> Job:
    _require_state(project, S.DRAFT)
    _move(session, project, S.DISCOVERY, user)
    # The Delivery Lead forms the team and kickoff backlog first; discovery follows automatically.
    return _enqueue(session, settings, project, JobType.TEAM_FORMATION, trigger="initial", user=user)


# --------------------------------------------------------------------------- discovery


def answer_question(session: Session, project: Project, question: ClarificationQuestion, user: User,
                    answer: str) -> None:
    _require_state(project, S.DISCOVERY)
    _require_no_active_job(session, project)
    if question.project_id != project.id:
        raise CommandError("question not found", 404)
    if question.status == "WITHDRAWN":
        raise CommandError("question was withdrawn")
    question.answer, question.status = answer.strip(), "ANSWERED"
    question.answered_by, question.answered_at = user.id, utcnow()
    record_audit(session, action=AuditAction.QUESTION_ANSWERED, actor_type=ActorType.USER, actor_id=user.id,
                 project_id=project.id, entity_type="ClarificationQuestion", entity_id=question.id,
                 details={"key": question.key})


def submit_answers(session: Session, settings: Settings, project: Project, user: User) -> Job:
    _require_state(project, S.DISCOVERY)
    answered = session.scalar(select(func.count()).select_from(ClarificationQuestion).where(
        ClarificationQuestion.project_id == project.id, ClarificationQuestion.status == "ANSWERED")) or 0
    if answered == 0:
        raise CommandError("answer at least one question first", 400)
    latest = session.scalar(select(func.max(ClarificationQuestion.answered_at)).where(
        ClarificationQuestion.project_id == project.id))
    return _enqueue(session, settings, project, JobType.DISCOVERY, user=user,
                    trigger=f"answers-{answered}-{latest.isoformat() if latest else ''}")


# --------------------------------------------------------------------------- approvals


def user_roles(session: Session, project: Project, user: User) -> set[str]:
    return set(session.scalars(select(ProjectMember.role).where(
        ProjectMember.project_id == project.id, ProjectMember.user_id == user.id)))


def latest_gate_result(session: Session, project_id: str, gate: str) -> QualityGateResult | None:
    return session.scalar(select(QualityGateResult).where(
        QualityGateResult.project_id == project_id, QualityGateResult.gate == gate,
    ).order_by(QualityGateResult.created_at.desc()).limit(1))


def decide_approval(session: Session, settings: Settings, project: Project, approval: Approval, user: User,
                    decision: ApprovalStatus, reason: str | None) -> Job | None:
    if approval.project_id != project.id:
        raise CommandError("approval not found", 404)
    if approval.status != ApprovalStatus.PENDING:
        raise CommandError(f"approval is already {approval.status}")
    if decision not in {ApprovalStatus.APPROVED, ApprovalStatus.CHANGES_REQUESTED, ApprovalStatus.REJECTED}:
        raise CommandError("decision must be APPROVED, CHANGES_REQUESTED or REJECTED", 400)
    if decision != ApprovalStatus.APPROVED and not (reason and reason.strip()):
        raise CommandError("a reason is required when requesting changes or rejecting", 400)
    gate = ApprovalGate(approval.gate)
    definition = GATES[gate]
    if approval.required_role not in user_roles(session, project, user):
        record_audit(session, action=AuditAction.ACCESS_DENIED, actor_type=ActorType.USER, actor_id=user.id,
                     project_id=project.id, entity_type="Approval", entity_id=approval.id,
                     details={"required_role": approval.required_role})
        raise CommandError(f"only a project {approval.required_role} can decide this approval", 403)
    _require_state(project, definition.review_state)
    _require_no_active_job(session, project)
    current = {(s["type"], s["key"]): s["version"] for s in store.snapshot(session, project.id,
                                                                         definition.artefact_types)}
    reviewed = {(s["type"], s["key"]): s["version"] for s in approval.snapshot}
    if current != reviewed:
        raise CommandError("artefacts changed after this approval was requested; review the refreshed request")

    if decision == ApprovalStatus.APPROVED:
        validation = latest_gate_result(session, project.id, definition.validation_gate)
        if validation is None or not validation.passed:
            raise CommandError(f"{definition.validation_gate} has blocking findings; request changes or edit "
                               f"the artefacts before approving")

    approval.status, approval.decided_by, approval.decided_at = decision, user.id, utcnow()
    approval.decision_reason = (reason or "").strip() or None
    record_audit(session, action=AuditAction.APPROVAL_DECIDED, actor_type=ActorType.USER, actor_id=user.id,
                 project_id=project.id, entity_type="Approval", entity_id=approval.id,
                 details={"gate": gate.value, "decision": decision.value, "reason": approval.decision_reason,
                          "artefacts": approval.snapshot})

    if decision != ApprovalStatus.APPROVED:
        _move(session, project, S.CHANGES_REQUESTED, user, reason=approval.decision_reason)
        project.pending_revision_gate = gate.value
        return None

    final_status = ArtefactStatus.RELEASED if gate == ApprovalGate.RELEASE else ArtefactStatus.APPROVED
    for item in approval.snapshot:
        artefact = session.get(Artefact, item["artefact_id"])
        if artefact is not None:
            store.set_status(session, artefact, final_status, actor_type=ActorType.USER, actor_id=user.id)
    return _after_approval(session, settings, project, gate, approval, user)


PHASE_OF_GATE = {ApprovalGate.DISCOVERY_BRIEF: "discovery", ApprovalGate.REQUIREMENTS_BASELINE: "requirements",
                 ApprovalGate.ARCHITECTURE: "design", ApprovalGate.DELIVERY_PLAN: "planning"}


def _after_approval(session: Session, settings: Settings, project: Project, gate: ApprovalGate,
                    approval: Approval, user: User) -> Job | None:
    trigger = f"approval-{approval.id}"
    if gate in PHASE_OF_GATE:  # accepted by a person: the phase's tickets are done
        tickets.complete_phase(session, project, PHASE_OF_GATE[gate], f"Approved by {user.display_name}.")
    if gate == ApprovalGate.DISCOVERY_BRIEF:
        return _enqueue(session, settings, project, JobType.BUSINESS_ANALYSIS, trigger=trigger, user=user)
    if gate == ApprovalGate.REQUIREMENTS_BASELINE:
        _move(session, project, S.REQUIREMENTS_APPROVED, user)
        return _enqueue(session, settings, project, JobType.ARCHITECTURE, trigger=trigger, user=user)
    if gate == ApprovalGate.ARCHITECTURE:
        _move(session, project, S.ARCHITECTURE_APPROVED, user)
        return _enqueue(session, settings, project, JobType.PLANNING, trigger=trigger, user=user)
    if gate == ApprovalGate.DELIVERY_PLAN:
        _move(session, project, S.DEVELOPMENT, user)
        return _enqueue(session, settings, project, JobType.DEVELOPMENT, trigger=trigger, user=user)
    if gate == ApprovalGate.CODE_MERGE:
        return _enqueue(session, settings, project, JobType.RELEASE_PACKAGING, trigger=trigger, user=user)
    if gate == ApprovalGate.CHANGE_IMPACT:
        _move(session, project, S.DEVELOPMENT, user)
        return _enqueue(session, settings, project, JobType.DEVELOPMENT, trigger=trigger, user=user)
    if gate == ApprovalGate.RELEASE:
        package = store.contents(session, project.id, ArtefactType.RELEASE_PACKAGE)
        if package:
            tickets.close_out_release(session, project, version=package[0]["version"],
                                      commit_sha=package[0]["commit_sha"], release_key=package[0]["key"])
        # Tests, source changes and cases shipped in the package become RELEASED.
        for type_ in (ArtefactType.SOURCE_CHANGE, ArtefactType.TEST_EXECUTION, ArtefactType.TEST_CASE,
                      ArtefactType.TEST_PLAN):
            for artefact in store.list_artefacts(session, project.id, [type_]):
                store.set_status(session, artefact, ArtefactStatus.RELEASED, actor_type=ActorType.USER,
                                 actor_id=user.id)
        _move(session, project, S.RELEASE_READY, user)
        return None
    raise CommandError(f"unknown gate {gate}")  # pragma: no cover


# --------------------------------------------------------------------------- revision and control


def revise(session: Session, settings: Settings, project: Project, user: User, feedback: str) -> Job:
    """Start a revision with reviewer feedback.

    From CHANGES_REQUESTED the capability that owns the gate regenerates its
    artefacts (passing the previous version when changes were requested, or
    starting from scratch when the approval was rejected). From BLOCKED or
    FAILED during development/QA, the guidance goes to the Engineering
    capability as a fix on the branch.
    """
    if not feedback.strip():
        raise CommandError("feedback is required", 400)
    _require_no_active_job(session, project)
    if project.state == S.CHANGES_REQUESTED:
        gate = ApprovalGate(project.pending_revision_gate)
        last = session.scalar(select(Approval).where(Approval.project_id == project.id, Approval.gate == gate.value)
                              .order_by(Approval.decided_at.desc().nulls_last()).limit(1))
        mode = "rejected" if last is not None and last.status == ApprovalStatus.REJECTED else "changes"
        job_type = GATES[gate].revision_job
        payload = {"feedback": feedback.strip(), "revision_mode": mode, "gate": gate.value}
        if job_type == JobType.DEVELOPMENT:
            _move(session, project, S.DEVELOPMENT, user)
        count = session.scalar(select(func.count()).select_from(Job).where(Job.project_id == project.id)) or 0
        return _enqueue(session, settings, project, job_type, trigger=f"revision-{count}", user=user, payload=payload)
    if project.state in {S.BLOCKED, S.FAILED} and project.previous_state in {S.DEVELOPMENT, S.QA}:
        _move(session, project, S.DEVELOPMENT, user)
        count = session.scalar(select(func.count()).select_from(Job).where(Job.project_id == project.id)) or 0
        return _enqueue(session, settings, project, JobType.DEVELOPMENT, trigger=f"guidance-{count}", user=user,
                        payload={"feedback": feedback.strip(), "revision_mode": "changes", "gate": "QA"})
    raise CommandError(f"nothing to revise while project is {project.state}")


def retry(session: Session, settings: Settings, project: Project, user: User) -> Job:
    _require_state(project, S.FAILED, S.BLOCKED)
    _require_no_active_job(session, project)
    failed = session.scalar(select(Job).where(Job.project_id == project.id, Job.status == JobStatus.FAILED)
                            .order_by(Job.finished_at.desc()).limit(1))
    if failed is None or not project.previous_state:
        raise CommandError("no failed job to retry")
    _move(session, project, ProjectState(project.previous_state), user)
    return _enqueue(session, settings, project, JobType(failed.job_type), trigger=f"retry-{failed.id}", user=user,
                    payload=failed.payload)


def set_paused(session: Session, project: Project, user: User, paused: bool) -> None:
    if project.state in {S.CLOSED, S.CANCELLED}:
        raise CommandError(f"project is {project.state}")
    if project.paused == paused:
        return
    project.paused = paused
    record_audit(session, action=AuditAction.PROJECT_PAUSED if paused else AuditAction.PROJECT_RESUMED,
                 actor_type=ActorType.USER, actor_id=user.id, project_id=project.id, entity_type="Project",
                 entity_id=project.id)


def cancel(session: Session, project: Project, user: User, reason: str) -> None:
    _move(session, project, S.CANCELLED, user, reason=reason or "cancelled by user")
    for job in session.scalars(select(Job).where(Job.project_id == project.id, Job.status == JobStatus.QUEUED)):
        job.status, job.finished_at = JobStatus.CANCELLED, utcnow()
    for approval in session.scalars(select(Approval).where(Approval.project_id == project.id,
                                                           Approval.status == ApprovalStatus.PENDING)):
        approval.status = ApprovalStatus.SUPERSEDED
    record_audit(session, action=AuditAction.PROJECT_CANCELLED, actor_type=ActorType.USER, actor_id=user.id,
                 project_id=project.id, entity_type="Project", entity_id=project.id, details={"reason": reason})


def recheck_release(session: Session, settings: Settings, project: Project, approval: Approval, user: User) -> Job:
    """Recover a release approval that is blocked only by defects a later, passing QA run already resolved.

    Defects left 'unresolved' by an earlier blocked run used to keep release readiness failing forever. If the latest
    QA gate evaluation passed, those defects are verified (with their bug tickets) and release packaging is re-run, which
    evaluates readiness again and replaces the pending approval."""
    _require_state(project, S.RELEASE_REVIEW)
    _require_no_active_job(session, project)
    qa = latest_gate_result(session, project.id, "QA_GATES")
    if qa is None or not qa.passed:
        raise CommandError("the latest quality gates did not pass; fix the failing tests before re-checking the release")
    verified = 0
    for artefact in store.list_artefacts(session, project.id, [ArtefactType.DEFECT]):
        content = store.current_version(session, artefact).content
        if content["status"] in ("open", "unresolved", "fixed"):
            store.upsert_artefact(session, project_id=project.id, type_=ArtefactType.DEFECT,
                                  content={**content, "status": "verified"}, created_by_type=ActorType.USER,
                                  created_by=user.id, owner="qa",
                                  change_note="verified: the latest quality gates passed")
            ticket = tickets.ticket_for_task(session, project.id, content["key"])
            if ticket is not None and ticket.status != "DONE":
                tickets.comment(session, ticket, "Verified: the latest quality gates passed.", author_type="user",
                                author_name=user.display_name)
                tickets.set_status(session, ticket, "DONE", actor=user.display_name, actor_type="user")
            verified += 1
    return _enqueue(session, settings, project, JobType.RELEASE_PACKAGING, trigger=f"recheck-{approval.id}", user=user,
                    payload={"rechecked_defects": verified})


CHANGE_KINDS = ("enhancement", "defect_fix", "code_improvement", "ui_change", "data_change", "configuration")


def request_change(session: Session, settings: Settings, project: Project, user: User, *, title: str,
                   description: str, kind: str = "enhancement") -> tuple[Any, Job]:
    """Open a change request against the released version.

    Creates the change ticket, starts a new increment (own branch from ``main``, next version) and queues the
    impact analysis. The change goes through the same gates, tests and release as the original build."""
    _require_state(project, S.RELEASE_READY, S.CLOSED)
    _require_no_active_job(session, project)
    if kind not in CHANGE_KINDS:
        raise CommandError(f"kind must be one of: {', '.join(CHANGE_KINDS)}", 400)
    project.increment += 1
    ticket = tickets.create_ticket(
        session, project, type_="change", title=title.strip(), description=description.strip(), phase="change",
        reporter=user.display_name, priority="medium", labels=["change", kind], status="TODO", actor_type="user")
    project.planning_notes = {**project.planning_notes, "change_ticket": ticket.key,
                              "active_milestone": 1000 + project.increment, "change_keys": {}}
    _move(session, project, S.PLANNING, user, reason=f"Change request {ticket.key}: {title.strip()[:120]}")
    record_audit(session, action=AuditAction.CHANGE_REQUESTED, actor_type=ActorType.USER, actor_id=user.id,
                 project_id=project.id, entity_type="Ticket", entity_id=ticket.id,
                 details={"ticket": ticket.key, "title": title.strip()[:200], "kind": kind,
                          "increment": project.increment})
    job = _enqueue(session, settings, project, JobType.CHANGE_ANALYSIS, trigger=f"change-{ticket.key}", user=user,
                   payload={"ticket_key": ticket.key})
    return ticket, job


def close(session: Session, project: Project, user: User) -> None:
    _require_state(project, S.RELEASE_READY)
    _move(session, project, S.CLOSED, user, reason="closed after release approval")


# --------------------------------------------------------------------------- artefact edits


def edit_artefact(session: Session, project: Project, artefact: Artefact, user: User, content: dict[str, Any],
                  note: str | None) -> Artefact:
    if artefact.project_id != project.id:
        raise CommandError("artefact not found", 404)
    if artefact.type in SYSTEM_OWNED_TYPES:
        raise CommandError(f"{artefact.type} is evidence recorded by the platform and cannot be edited", 403)
    gate = next((g for g in EDITABLE_GATES if artefact.type in GATES[g].artefact_types), None)
    if gate is None:
        raise CommandError(f"{artefact.type} cannot be edited", 403)
    definition = GATES[gate]
    _require_state(project, definition.review_state)
    _require_no_active_job(session, project)
    roles = user_roles(session, project, user)
    if not roles & {definition.required_role.value, ProjectRole.CONTRIBUTOR.value}:
        raise CommandError("you need the contributor or approver role on this project to edit", 403)
    if content.get("key") != artefact.key:
        raise CommandError("the artefact key cannot be changed", 400)
    try:
        ARTEFACT_MODELS[artefact.type].model_validate(content)
    except ValidationError as exc:
        raise CommandError(f"content does not match the {artefact.type} schema: {exc}", 422) from exc
    updated, changed = store.upsert_artefact(
        session, project_id=project.id, type_=artefact.type, content=content, created_by_type=ActorType.USER,
        created_by=user.id, owner=artefact.owner, change_note=note or "edited by reviewer",
    )
    if changed:
        store.rebuild_trace_links(session, project.id)
        revalidate(session, project, gate)
        pending = session.scalar(select(Approval).where(Approval.project_id == project.id,
                                                        Approval.gate == gate.value,
                                                        Approval.status == ApprovalStatus.PENDING))
        if pending is not None:
            create_approval(session, project, gate, pending.summary + " (refreshed after edit)")
    return updated


def revalidate(session: Session, project: Project, gate: ApprovalGate) -> QualityGateResult:
    """Re-run the deterministic validator for a gate after a human edit."""
    catalogue = load_catalogue()
    pid = project.id
    if gate == ApprovalGate.DISCOVERY_BRIEF:
        brief = store.content_of(session, pid, ArtefactType.USE_CASE_BRIEF, "BRIEF-001")
        findings = validate_discovery(DiscoveryOutput(brief=brief, questions=[]))
    elif gate == ApprovalGate.REQUIREMENTS_BASELINE:
        brief = store.content_of(session, pid, ArtefactType.USE_CASE_BRIEF, "BRIEF-001") or {}
        findings = validate_requirements(requirements_package(session, pid),
                                         {o["id"] for o in brief.get("business_objectives", [])})
    elif gate == ApprovalGate.ARCHITECTURE:
        findings = validate_architecture(architecture_package(session, pid), requirements_package(session, pid),
                                         catalogue)
    else:
        findings = validate_plan(plan_package(session, project), requirements_package(session, pid),
                                 architecture_package(session, pid), catalogue, available_templates())
    definition = GATES[gate]
    passed = not any(f.severity == "blocking" for f in findings)
    result = QualityGateResult(project_id=pid, gate=definition.validation_gate, passed=passed,
                               findings=[f.as_dict() for f in findings])
    session.add(result)
    if passed:
        for artefact in store.list_artefacts(session, pid, definition.artefact_types):
            if artefact.status == ArtefactStatus.GENERATED:
                store.set_status(session, artefact, ArtefactStatus.VALIDATED, actor_type=ActorType.SYSTEM,
                                 actor_id="orchestrator")
    session.flush()
    return result
