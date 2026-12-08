"""Projects, membership and workflow actions."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType, ArtefactStatus, ProjectRole, ProjectState
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Approval, Artefact, ClarificationQuestion, Job, Project, ProjectMember, User
from coworker_orchestrator import commands, jobs
from coworker_orchestrator import tickets as orchestrator_tickets
from coworker_orchestrator.context import Services

from ..deps import ProjectAccess, commit_and_dispatch, current_user, get_services, get_session, project_access
from ..schemas import (
    FeedbackIn,
    JobOut,
    MemberIn,
    MemberOut,
    MemberPatch,
    ProjectCreate,
    ProjectDetail,
    ProjectSummary,
    ProjectUpdate,
    ReasonIn,
    UserOut,
)

WORK_EMAIL = re.compile(r"^[a-z0-9][a-z0-9._-]*@(?:" + "|".join(re.escape(d) for d in orchestrator_tickets.EMAIL_DOMAINS) + r")$")


router = APIRouter(prefix="/api/projects", tags=["projects"])
S = ProjectState
TERMINAL = {S.CLOSED.value, S.CANCELLED.value}


def available_actions(session: Session, project: Project) -> list[str]:
    actions: list[str] = []
    active = jobs.active_job(session, project.id)
    state = project.state
    if state == S.DRAFT:
        actions += ["edit_project", "start_discovery"]
    if state == S.DISCOVERY and active is None:
        answered = session.scalar(select(func.count()).select_from(ClarificationQuestion).where(
            ClarificationQuestion.project_id == project.id, ClarificationQuestion.status == "ANSWERED")) or 0
        if answered:
            actions.append("submit_answers")
    if active is None:
        if state == S.CHANGES_REQUESTED:
            actions.append("revise")
        if state in {S.BLOCKED, S.FAILED}:
            actions.append("retry")
            if project.previous_state in {S.DEVELOPMENT, S.QA}:
                actions.append("revise")
        if state == S.RELEASE_READY:
            actions.append("close")
        if state in {S.RELEASE_READY, S.CLOSED}:
            actions.append("request_change")
    if state not in TERMINAL:
        actions += ["resume"] if project.paused else ["pause"]
        actions.append("cancel")
    return actions


def _detail(session: Session, access: ProjectAccess) -> ProjectDetail:
    project = access.project
    detail = ProjectDetail.model_validate(project)
    detail.my_roles = sorted(access.roles)
    detail.available_actions = available_actions(session, project)
    active = jobs.active_job(session, project.id)
    detail.active_job = JobOut.model_validate(active) if active else None
    detail.pending_approvals = session.scalar(select(func.count()).select_from(Approval).where(
        Approval.project_id == project.id, Approval.status == "PENDING")) or 0
    rows = session.execute(select(Artefact.type, func.count()).where(
        Artefact.project_id == project.id, Artefact.status != ArtefactStatus.SUPERSEDED).group_by(Artefact.type))
    detail.artefact_counts = {t: n for t, n in rows}
    detail.accelerator = (project.planning_notes or {}).get("accelerator")
    return detail


@router.get("", response_model=list[ProjectSummary])
def list_projects(session: Session = Depends(get_session), user: User = Depends(current_user)) -> list[Project]:
    query = select(Project).order_by(Project.created_at.desc())
    if not user.is_admin:
        query = query.where(Project.id.in_(select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)))
    return list(session.scalars(query))


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, session: Session = Depends(get_session),
                   user: User = Depends(current_user)) -> ProjectDetail:
    project = commands.create_project(session, user, body.model_dump())
    session.commit()
    return _detail(session, ProjectAccess(project, user, commands.user_roles(session, project, user)))


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(access: ProjectAccess = Depends(project_access),
                session: Session = Depends(get_session)) -> ProjectDetail:
    return _detail(session, access)


@router.patch("/{project_id}", response_model=ProjectDetail)
def update_project(body: ProjectUpdate, access: ProjectAccess = Depends(project_access),
                   session: Session = Depends(get_session)) -> ProjectDetail:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR)
    if access.project.state != S.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "the project brief can only be edited in DRAFT")
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(access.project, field, value)
    record_audit(session, action=AuditAction.PROJECT_UPDATED, actor_type=ActorType.USER, actor_id=access.user.id,
                 project_id=access.project.id, entity_type="Project", entity_id=access.project.id,
                 details={"fields": sorted(changes)})
    session.commit()
    return _detail(session, access)


# --------------------------------------------------------------------------- members


@router.get("/{project_id}/members", response_model=list[MemberOut])
def list_members(access: ProjectAccess = Depends(project_access),
                 session: Session = Depends(get_session)) -> list[MemberOut]:
    rows = session.execute(select(ProjectMember, User).join(User, User.id == ProjectMember.user_id)
                           .where(ProjectMember.project_id == access.project.id).order_by(User.email))
    return [MemberOut(id=m.id, user=UserOut.model_validate(u), role=m.role) for m, u in rows]


@router.post("/{project_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(body: MemberIn, access: ProjectAccess = Depends(project_access),
               session: Session = Depends(get_session)) -> MemberOut:
    access.require_any(ProjectRole.PRODUCT_OWNER)
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    existing = session.scalar(select(ProjectMember).where(
        ProjectMember.project_id == access.project.id, ProjectMember.user_id == user.id,
        ProjectMember.role == body.role.value))
    if existing:
        return MemberOut(id=existing.id, user=UserOut.model_validate(user), role=existing.role)
    member = ProjectMember(project_id=access.project.id, user_id=user.id, role=body.role.value)
    session.add(member)
    session.flush()
    record_audit(session, action=AuditAction.PROJECT_MEMBER_ADDED, actor_type=ActorType.USER,
                 actor_id=access.user.id, project_id=access.project.id, entity_type="ProjectMember",
                 entity_id=member.id, details={"user": user.email, "role": body.role.value})
    session.commit()
    return MemberOut(id=member.id, user=UserOut.model_validate(user), role=member.role)


@router.patch("/{project_id}/members/{member_id}", response_model=MemberOut)
def edit_member(member_id: str, body: MemberPatch, access: ProjectAccess = Depends(project_access),
                session: Session = Depends(get_session)) -> MemberOut:
    """Change a person's display name and/or work email (the email is how they sign in)."""
    access.require_any(ProjectRole.PRODUCT_OWNER)
    member = session.get(ProjectMember, member_id)
    if member is None or member.project_id != access.project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "member not found")
    user = session.get(User, member.user_id)
    before = {"display_name": user.display_name, "email": user.email}
    if body.display_name is not None:
        name = " ".join(body.display_name.split())
        if not re.fullmatch(r"[^\W\d_][\w .'\-]{1,79}", name, re.UNICODE):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "name may contain letters, spaces, . ' and -")
        user.display_name = name
    if body.email is not None:
        email = body.email.strip().lower()
        if not WORK_EMAIL.match(email):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"email must end with @{' or @'.join(orchestrator_tickets.EMAIL_DOMAINS)}")
        taken = session.scalar(select(User).where(User.email == email, User.id != user.id))
        if taken is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "another person already uses this email")
        user.email = email
    record_audit(session, action=AuditAction.PROJECT_UPDATED, actor_type=ActorType.USER, actor_id=access.user.id,
                 project_id=access.project.id, entity_type="User", entity_id=user.id,
                 details={"before": before, "after": {"display_name": user.display_name, "email": user.email}})
    session.commit()
    return MemberOut(id=member.id, user=UserOut.model_validate(user), role=member.role)


@router.delete("/{project_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(member_id: str, access: ProjectAccess = Depends(project_access),
                  session: Session = Depends(get_session)) -> None:
    access.require_any(ProjectRole.PRODUCT_OWNER)
    member = session.get(ProjectMember, member_id)
    if member is None or member.project_id != access.project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "member not found")
    if member.role == ProjectRole.PRODUCT_OWNER and session.scalar(select(func.count()).select_from(
            ProjectMember).where(ProjectMember.project_id == access.project.id,
                                 ProjectMember.role == ProjectRole.PRODUCT_OWNER)) == 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "a project must keep at least one product owner")
    session.delete(member)
    record_audit(session, action=AuditAction.PROJECT_MEMBER_REMOVED, actor_type=ActorType.USER,
                 actor_id=access.user.id, project_id=access.project.id, entity_type="ProjectMember",
                 entity_id=member_id, details={"role": member.role})
    session.commit()


# --------------------------------------------------------------------------- actions


def _actor_check(access: ProjectAccess) -> None:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR, ProjectRole.TECHNICAL_LEAD,
                       ProjectRole.ENGINEER, ProjectRole.ARCHITECT, ProjectRole.RELEASE_OWNER, ProjectRole.QA)


@router.post("/{project_id}/actions/start-discovery", response_model=ProjectDetail)
def start_discovery(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session),
                    services: Services = Depends(get_services)) -> ProjectDetail:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR)
    commands.start_discovery(session, services.settings, access.project, access.user)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(access.project)
    return _detail(session, access)


@router.post("/{project_id}/actions/submit-answers", response_model=ProjectDetail)
def submit_answers(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session),
                   services: Services = Depends(get_services)) -> ProjectDetail:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR)
    commands.submit_answers(session, services.settings, access.project, access.user)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(access.project)
    return _detail(session, access)


@router.post("/{project_id}/actions/revise", response_model=ProjectDetail)
def revise(body: FeedbackIn, access: ProjectAccess = Depends(project_access),
           session: Session = Depends(get_session), services: Services = Depends(get_services)) -> ProjectDetail:
    _actor_check(access)
    commands.revise(session, services.settings, access.project, access.user, body.feedback)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(access.project)
    return _detail(session, access)


@router.post("/{project_id}/actions/request-change", response_model=ProjectDetail)
def request_change(body: FeedbackIn, access: ProjectAccess = Depends(project_access),
                   session: Session = Depends(get_session), services: Services = Depends(get_services)) -> ProjectDetail:
    """Quick form of ``POST /changes``: free text becomes the title (first line) and description of a change ticket."""
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.CONTRIBUTOR)
    text = body.feedback.strip()
    title = commands.derive_name(text) if "\n" not in text and len(text) > 80 else text.splitlines()[0][:120]
    if len(text) < 20:
        raise commands.CommandError("describe the change in at least 20 characters", 400)
    commands.request_change(session, services.settings, access.project, access.user, title=title, description=text)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(access.project)
    return _detail(session, access)


@router.post("/{project_id}/actions/retry", response_model=ProjectDetail)
def retry(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session),
          services: Services = Depends(get_services)) -> ProjectDetail:
    _actor_check(access)
    commands.retry(session, services.settings, access.project, access.user)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(access.project)
    return _detail(session, access)


@router.post("/{project_id}/actions/pause", response_model=ProjectDetail)
def pause(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> ProjectDetail:
    _actor_check(access)
    commands.set_paused(session, access.project, access.user, True)
    session.commit()
    return _detail(session, access)


@router.post("/{project_id}/actions/resume", response_model=ProjectDetail)
def resume(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session),
           services: Services = Depends(get_services)) -> ProjectDetail:
    _actor_check(access)
    commands.set_paused(session, access.project, access.user, False)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(access.project)
    return _detail(session, access)


@router.post("/{project_id}/actions/cancel", response_model=ProjectDetail)
def cancel(body: ReasonIn, access: ProjectAccess = Depends(project_access),
           session: Session = Depends(get_session)) -> ProjectDetail:
    access.require_any(ProjectRole.PRODUCT_OWNER)
    commands.cancel(session, access.project, access.user, body.reason)
    session.commit()
    return _detail(session, access)


@router.post("/{project_id}/actions/close", response_model=ProjectDetail)
def close(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> ProjectDetail:
    access.require_any(ProjectRole.PRODUCT_OWNER, ProjectRole.RELEASE_OWNER)
    commands.close(session, access.project, access.user)
    session.commit()
    return _detail(session, access)


@router.get("/{project_id}/jobs", response_model=list[JobOut])
def list_jobs(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> list[Job]:
    return list(session.scalars(select(Job).where(Job.project_id == access.project.id)
                                .order_by(Job.created_at.desc())))
