"""Delivery team, ticket board, change requests, release history and handover report."""

from __future__ import annotations

import csv
import io
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType, ArtefactType
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Agent, Artefact, ArtefactVersion, ProjectEvent, Ticket, TicketComment, TicketEvent
from coworker_orchestrator import artefact_store as store
from coworker_orchestrator import commands, tickets
from coworker_orchestrator.context import Services
from coworker_orchestrator.reporting import handover_report

from ..deps import ProjectAccess, commit_and_dispatch, get_services, get_session, project_access
from ..schemas import (
    AgentBrief,
    AgentOut,
    AgentPatch,
    ChangeCreate,
    CommentIn,
    CommentOut,
    NowItem,
    NowOut,
    ReleaseOut,
    TicketDetail,
    TicketEventOut,
    TicketPatch,
    TicketSummary,
)

router = APIRouter(prefix="/api/projects/{project_id}", tags=["team and tickets"])

CONTRIBUTORS = ("product_owner", "contributor", "technical_lead", "engineer", "architect", "qa", "release_owner")


def _summary(session: Session, ticket: Ticket, parents: dict[str, str] | None = None,
             counts: tuple[dict, dict] | None = None) -> TicketSummary:
    out = TicketSummary.model_validate(ticket)
    if ticket.parent_id:
        out.parent_key = (parents or {}).get(ticket.parent_id) or session.scalar(
            select(Ticket.key).where(Ticket.id == ticket.parent_id))
    out.comment_count = (counts[0].get(ticket.id, 0) if counts else
                         session.scalar(select(func.count()).select_from(TicketComment).where(
                             TicketComment.ticket_id == ticket.id)) or 0)
    out.commit_count = len(ticket.commits)
    return out


@router.get("/team", response_model=list[AgentOut])
def team(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> list[AgentOut]:
    if tickets.ensure_emails(session, access.project.id):
        session.commit()
    load = tickets.workload(session, access.project.id)
    result = []
    for agent in tickets.roster(session, access.project.id):
        out = AgentOut.model_validate(agent)
        out.workload = load.get(agent.id, {})
        result.append(out)
    return result


_NAME = re.compile(r"^[^\W\d_][\w .'\-]{1,59}$", re.UNICODE)
_EMAIL = re.compile(r"^[a-z0-9][a-z0-9._-]*@(?:" + "|".join(re.escape(d) for d in tickets.EMAIL_DOMAINS) + r")$")


@router.patch("/team/{agent_key}", response_model=AgentOut)
def edit_agent(agent_key: str, body: AgentPatch, access: ProjectAccess = Depends(project_access),
               session: Session = Depends(get_session)) -> AgentOut:
    """Edit an AI team member's name, role title or work email (names flow into comments and history)."""
    access.require_any(*CONTRIBUTORS)
    agent = tickets.agent_by_key(session, access.project.id, agent_key)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "team member not found")
    name = body.name.strip() if body.name else None
    email = body.email.strip().lower() if body.email else None
    if name and not _NAME.match(name):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "name may contain letters, spaces, . ' and -")
    if email:
        if not _EMAIL.match(email):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"email must end with @{' or @'.join(tickets.EMAIL_DOMAINS)}")
        if any(a.email == email and a.id != agent.id for a in tickets.roster(session, access.project.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "another team member already uses this email")
    before = {"name": agent.name, "role": agent.role, "email": agent.email}
    tickets.rename_agent(session, agent, name=name, role=body.role.strip() if body.role else None, email=email)
    record_audit(session, action=AuditAction.PROJECT_UPDATED, actor_type=ActorType.USER, actor_id=access.user.id,
                 project_id=access.project.id, entity_type="Agent", entity_id=agent.id,
                 details={"before": before, "after": {"name": agent.name, "role": agent.role, "email": agent.email}})
    session.commit()
    out = AgentOut.model_validate(agent)
    out.workload = tickets.workload(session, access.project.id).get(agent.id, {})
    return out


@router.get("/now", response_model=NowOut)
def now(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> NowOut:
    """Which tickets are being worked on right now, and by whom (drives the status bar)."""
    rows = session.execute(
        select(Ticket, Agent).outerjoin(Agent, Agent.id == Ticket.assignee_id)
        .where(Ticket.project_id == access.project.id, Ticket.type != "epic",
               Ticket.status.in_(["IN_PROGRESS", "IN_REVIEW"]))
        .order_by(Ticket.updated_at.desc()).limit(12)).all()
    working = [NowItem(agent=AgentBrief.model_validate(a) if a else None, ticket_key=t.key, ticket_title=t.title,
                       ticket_status=t.status, phase=t.phase) for t, a in rows]
    last = session.scalar(select(ProjectEvent).where(ProjectEvent.project_id == access.project.id)
                          .order_by(ProjectEvent.id.desc()).limit(1))
    return NowOut(working=working, active_agent_keys=sorted({w.agent.key for w in working if w.agent}),
                  last_event=last.message[:200] if last else None,
                  last_event_at=last.created_at.isoformat() if last else None)


@router.get("/tickets", response_model=list[TicketSummary])
def list_tickets(
    status_: str | None = Query(default=None, alias="status"),
    agent: str | None = None,
    phase: str | None = None,
    type: str | None = None,  # noqa: A002 - query parameter name
    increment: int | None = None,
    q: str | None = None,
    access: ProjectAccess = Depends(project_access),
    session: Session = Depends(get_session),
) -> list[TicketSummary]:
    query = select(Ticket).where(Ticket.project_id == access.project.id)
    if status_:
        query = query.where(Ticket.status.in_(status_.split(",")))
    if phase:
        query = query.where(Ticket.phase == phase)
    if type:
        query = query.where(Ticket.type.in_(type.split(",")))
    if increment is not None:
        query = query.where(Ticket.increment == increment)
    if agent:
        found = tickets.agent_by_key(session, access.project.id, agent)
        query = query.where(Ticket.assignee_id == (found.id if found else "none"))
    if q:
        like = f"%{q.lower()}%"
        query = query.where(func.lower(Ticket.title).like(like) | func.lower(Ticket.key).like(like))
    rows = list(session.scalars(query.order_by(Ticket.number)))
    parents = {t.id: t.key for t in session.scalars(select(Ticket).where(Ticket.project_id == access.project.id))}
    counts = {tid: n for tid, n in session.execute(
        select(TicketComment.ticket_id, func.count()).join(Ticket, Ticket.id == TicketComment.ticket_id)
        .where(Ticket.project_id == access.project.id).group_by(TicketComment.ticket_id))}
    return [_summary(session, t, parents, (counts, {})) for t in rows]


@router.get("/tickets/export.csv")
def export_csv(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["key", "type", "title", "status", "priority", "phase", "increment", "assignee", "role", "reporter",
                     "parent", "labels", "depends_on", "commits", "created", "updated", "done"])
    keys = {t.id: t.key for t in session.scalars(select(Ticket).where(Ticket.project_id == access.project.id))}
    for t in session.scalars(select(Ticket).where(Ticket.project_id == access.project.id).order_by(Ticket.number)):
        writer.writerow([t.key, t.type, t.title, t.status, t.priority, t.phase, t.increment,
                         t.assignee.name if t.assignee else "", t.assignee.role if t.assignee else "", t.reporter,
                         keys.get(t.parent_id or "", ""), ";".join(t.labels), ";".join(t.depends_on),
                         ";".join(c["sha"][:10] for c in t.commits), t.created_at.isoformat(), t.updated_at.isoformat(),
                         t.done_at.isoformat() if t.done_at else ""])
    return Response(buffer.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{access.project.key.lower()}-tickets.csv"'})


def _get(session: Session, access: ProjectAccess, key: str) -> Ticket:
    ticket = tickets.get_ticket(session, access.project.id, key)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket not found")
    return ticket


def _detail(session: Session, ticket: Ticket) -> TicketDetail:
    base = _summary(session, ticket).model_dump()
    comments = list(session.scalars(select(TicketComment).where(TicketComment.ticket_id == ticket.id)
                                    .order_by(TicketComment.created_at)))
    events = list(session.scalars(select(TicketEvent).where(TicketEvent.ticket_id == ticket.id)
                                  .order_by(TicketEvent.created_at)))
    children = list(session.scalars(select(Ticket).where(Ticket.parent_id == ticket.id).order_by(Ticket.number)))
    blockers = [t for t in (tickets.get_ticket(session, ticket.project_id, k) for k in ticket.depends_on) if t]
    return TicketDetail(
        **base, description=ticket.description, approach=ticket.approach,
        definition_of_done=ticket.definition_of_done, commits=ticket.commits, artefact_refs=ticket.artefact_refs,
        started_at=ticket.started_at, comments=[CommentOut.model_validate(c) for c in comments],
        events=[TicketEventOut.model_validate(e) for e in events],
        children=[_summary(session, c) for c in children], blocked_by=[_summary(session, b) for b in blockers])


@router.get("/tickets/{key}", response_model=TicketDetail)
def ticket_detail(key: str, access: ProjectAccess = Depends(project_access),
                  session: Session = Depends(get_session)) -> TicketDetail:
    return _detail(session, _get(session, access, key))


@router.post("/tickets/{key}/comments", response_model=TicketDetail, status_code=status.HTTP_201_CREATED)
def add_comment(key: str, body: CommentIn, access: ProjectAccess = Depends(project_access),
                session: Session = Depends(get_session)) -> TicketDetail:
    access.require_any(*CONTRIBUTORS)
    ticket = _get(session, access, key)
    tickets.comment(session, ticket, body.body, author_type="user", author_name=access.user.display_name)
    session.commit()
    return _detail(session, ticket)


@router.patch("/tickets/{key}", response_model=TicketDetail)
def update_ticket(key: str, body: TicketPatch, access: ProjectAccess = Depends(project_access),
                  session: Session = Depends(get_session)) -> TicketDetail:
    access.require_any(*CONTRIBUTORS)
    ticket = _get(session, access, key)
    if body.priority:
        tickets.set_priority(session, ticket, body.priority, actor_name=access.user.display_name)
    if body.assignee is not None:
        agent = tickets.agent_by_key(session, access.project.id, body.assignee or None)
        if body.assignee and agent is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")
        tickets.assign(session, ticket, agent, actor_type="user", actor_name=access.user.display_name)
    session.commit()
    return _detail(session, ticket)


# --------------------------------------------------------------------------- changes and releases


@router.get("/changes", response_model=list[TicketSummary])
def list_changes(access: ProjectAccess = Depends(project_access),
                 session: Session = Depends(get_session)) -> list[TicketSummary]:
    rows = session.scalars(select(Ticket).where(Ticket.project_id == access.project.id, Ticket.type == "change")
                           .order_by(Ticket.number.desc()))
    return [_summary(session, t) for t in rows]


@router.post("/changes", response_model=TicketSummary, status_code=status.HTTP_201_CREATED)
def request_change(body: ChangeCreate, access: ProjectAccess = Depends(project_access),
                   session: Session = Depends(get_session), services: Services = Depends(get_services)):
    """Ask for a modification to the released application; it is analysed, built, tested and released as a new
    version with its own tickets."""
    access.require_any("product_owner", "contributor")
    ticket, _job = commands.request_change(session, services.settings, access.project, access.user, title=body.title,
                                           description=body.description, kind=body.kind)
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(ticket)
    return _summary(session, ticket)


@router.get("/releases", response_model=list[ReleaseOut])
def releases(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> list[ReleaseOut]:
    artefact = store.get_artefact(session, access.project.id, ArtefactType.RELEASE_PACKAGE, "REL-001")
    if artefact is None:
        return []
    versions = list(session.scalars(select(ArtefactVersion).where(ArtefactVersion.artefact_id == artefact.id)
                                    .order_by(ArtefactVersion.version.desc())))
    change_tickets = {t.increment: t.key for t in session.scalars(select(Ticket).where(
        Ticket.project_id == access.project.id, Ticket.type == "change"))}
    out, seen = [], set()
    for v in versions:
        c = v.content
        if c["version"] in seen:  # a re-packaged release of the same version replaces the older entry
            continue
        seen.add(c["version"])
        increment = int(c["version"].split(".")[1])
        out.append(ReleaseOut(version=c["version"], tag=f"v{c['version']}", key=c["key"], commit_sha=c["commit_sha"],
                              created_at=v.created_at, release_notes_md=c["release_notes_md"],
                              known_limitations=c["known_limitations"], test_execution_ref=c["test_execution_ref"],
                              change_ticket=change_tickets.get(increment) if increment > 1 else None,
                              current=not out))
    return out


@router.get("/report", response_class=PlainTextResponse)
def report(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> str:
    """Handover report (Markdown): use case, team, work done, quality evidence, releases and open items."""
    return handover_report(session, access.project)


__all__ = ["router", "Agent", "Artefact"]
