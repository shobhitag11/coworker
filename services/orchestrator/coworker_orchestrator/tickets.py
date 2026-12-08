"""Jira-style ticketing for the AI delivery team.

Tickets are the shared work record of the project: the Delivery Lead creates the
kickoff backlog, agents pick up and complete tickets as the pipeline reaches
their phase, comment and hand off to each other, QA raises bugs against the
engineers who built the code, and change requests to a released application
become new tickets with their own task breakdown. Every field change, status
move and commit link is written to the ticket's change log.

Status is driven by the pipeline so the board is trustworthy; people comment,
re-assign and re-prioritise.

Workflow: BACKLOG -> TODO -> IN_PROGRESS -> IN_REVIEW -> DONE
          (BLOCKED and CANCELLED can occur from any state)
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coworker_contracts.enums import JobType
from coworker_core.db import Agent, Project, Ticket, TicketComment, TicketEvent, utcnow

STATUSES = ("BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "CANCELLED")
OPEN_STATUSES = ("BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED")
PRIORITIES = ("highest", "high", "medium", "low")
TYPES = ("epic", "story", "task", "bug", "change")

PHASE_BY_JOB: dict[str, str] = {
    JobType.TEAM_FORMATION.value: "discovery",
    JobType.CHANGE_ANALYSIS.value: "change",
    JobType.DISCOVERY.value: "discovery",
    JobType.BUSINESS_ANALYSIS.value: "requirements",
    JobType.ARCHITECTURE.value: "design",
    JobType.PLANNING.value: "planning",
    JobType.DEVELOPMENT.value: "build",
    JobType.QA.value: "testing",
    JobType.DOCUMENTATION.value: "release",
    JobType.RELEASE_PACKAGING.value: "release",
}
PHASE_TITLES = {
    "discovery": "Discovery", "requirements": "Requirements", "design": "Solution design",
    "planning": "Delivery planning", "build": "Build", "testing": "Testing", "release": "Documentation and release",
}
PHASE_ORDER = tuple(PHASE_TITLES)


class TicketError(ValueError):
    pass


# --------------------------------------------------------------------------- team


def roster(session: Session, project_id: str) -> list[Agent]:
    return list(session.scalars(select(Agent).where(Agent.project_id == project_id).order_by(Agent.key)))


EMAIL_DOMAINS = ("ey.com", "gds.ey.com")
# Delivery leadership, design and specialist advice sit in the member-firm domain; the build team in GDS.
_GDS_CAPABILITIES = {"engineering", "testing", "documentation", "analysis"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", ".", text.lower()).strip(".")


def make_email(session: Session, project_id: str, name: str, capability: str) -> str:
    """Placeholder work address for an AI agent, e.g. ``priya.nair@gds.ey.com`` (unique within the project)."""
    domain = "gds.ey.com" if capability in _GDS_CAPABILITIES else "ey.com"
    local = _slug(name) or "agent"
    taken = set(session.scalars(select(Agent.email).where(Agent.project_id == project_id)))
    candidate, n = f"{local}@{domain}", 1
    while candidate in taken:
        n += 1
        candidate = f"{local}{n}@{domain}"
    return candidate


def ensure_emails(session: Session, project_id: str) -> bool:
    """Give agents created before emails existed an address. Returns True when something changed."""
    changed = False
    for agent in roster(session, project_id):
        if not agent.email:
            agent.email = make_email(session, project_id, agent.name, agent.capability)
            changed = True
    return changed


def rename_agent(session: Session, agent: Agent, *, name: str | None, role: str | None, email: str | None) -> None:
    """Edit an agent's display data. Names are copied into comments and events, so those copies follow."""
    if name and name != agent.name:
        tids = select(Ticket.id).where(Ticket.project_id == agent.project_id)
        for entry in session.scalars(select(TicketComment).where(TicketComment.ticket_id.in_(tids),
                                                                  TicketComment.author_ref == agent.key)):
            entry.author_name = name
        for event in session.scalars(select(TicketEvent).where(TicketEvent.ticket_id.in_(tids),
                                                                TicketEvent.actor_type == "agent",
                                                                TicketEvent.actor_name == agent.name)):
            event.actor_name = name
        agent.name = name
    if role:
        agent.role = role
    if email:
        agent.email = email


def agent_by_key(session: Session, project_id: str, key: str | None) -> Agent | None:
    if not key:
        return None
    return session.scalar(select(Agent).where(Agent.project_id == project_id, Agent.key == key))


def lead_for(agents: Iterable[Agent], capability: str) -> Agent | None:
    return next((a for a in agents if a.capability == capability), None)


def describe(agent: Agent) -> str:
    return f"{agent.name} ({agent.role})"


def persona_text(agent: Agent | None) -> str:
    """Text added to the system prompt so the model works as this team member."""
    if agent is None:
        return ""
    duties = "; ".join(agent.responsibilities[:6])
    return (f"You are acting as {agent.name}, {agent.role}, a member of the project's delivery team. "
            f"{agent.persona} Your responsibilities: {duties}.")


def team_summary(agents: Iterable[Agent]) -> str:
    lines = []
    for a in agents:
        lines.append(f"- {a.key} {a.name}, {a.role} [{a.capability}]: " + "; ".join(a.responsibilities[:4]))
    return "\n".join(lines) or "(no team defined)"


# --------------------------------------------------------------------------- tickets


def prefix_for(project: Project) -> str:
    letters = re.match(r"[A-Za-z]+", project.key)
    return (letters.group(0) if letters else "TKT").upper()


def _next_number(session: Session, project_id: str) -> int:
    return (session.scalar(select(func.max(Ticket.number)).where(Ticket.project_id == project_id)) or 0) + 1


def _event(session: Session, ticket: Ticket, field: str, old: Any, new: Any, actor_type: str, actor_name: str) -> None:
    session.add(TicketEvent(ticket_id=ticket.id, actor_type=actor_type, actor_name=actor_name, field=field,
                            old_value=None if old is None else str(old), new_value=None if new is None else str(new)))


def create_ticket(
    session: Session,
    project: Project,
    *,
    type_: str,
    title: str,
    phase: str,
    description: str = "",
    approach: str = "",
    definition_of_done: list[str] | None = None,
    assignee: Agent | None = None,
    reporter: str = "Platform",
    priority: str = "medium",
    parent: Ticket | None = None,
    labels: list[str] | None = None,
    depends_on: list[str] | None = None,
    task_key: str | None = None,
    artefact_refs: list[dict[str, str]] | None = None,
    status: str = "TODO",
    actor_type: str = "system",
) -> Ticket:
    if type_ not in TYPES:
        raise TicketError(f"unknown ticket type {type_!r}")
    number = _next_number(session, project.id)
    ticket = Ticket(
        project_id=project.id, key=f"{prefix_for(project)}-{number}", number=number, type=type_, title=title[:240],
        description=description, approach=approach, definition_of_done=definition_of_done or [], status=status,
        priority=priority if priority in PRIORITIES else "medium", phase=phase, increment=project.increment,
        assignee_id=assignee.id if assignee else None, reporter=reporter, parent_id=parent.id if parent else None,
        labels=labels or [], depends_on=depends_on or [], task_key=task_key, artefact_refs=artefact_refs or [],
    )
    session.add(ticket)
    session.flush()
    _event(session, ticket, "created", None, f"{type_} '{ticket.title}'" + (f" assigned to {describe(assignee)}"
                                                                          if assignee else ""), actor_type, reporter)
    return ticket


def get_ticket(session: Session, project_id: str, key: str) -> Ticket | None:
    return session.scalar(select(Ticket).where(Ticket.project_id == project_id, Ticket.key == key))


def ticket_for_task(session: Session, project_id: str, task_key: str) -> Ticket | None:
    return session.scalar(select(Ticket).where(Ticket.project_id == project_id, Ticket.task_key == task_key))


def set_status(session: Session, ticket: Ticket, status: str, *, actor: Agent | str | None = None,
               actor_type: str = "system") -> bool:
    if status not in STATUSES:
        raise TicketError(f"unknown status {status!r}")
    if ticket.status == status:
        return False
    old = ticket.status
    ticket.status = status
    now = utcnow()
    if status == "IN_PROGRESS" and ticket.started_at is None:
        ticket.started_at = now
    if status == "DONE":
        ticket.done_at = now
    elif old == "DONE":
        ticket.done_at = None
    _event(session, ticket, "status", old, status, "agent" if isinstance(actor, Agent) else actor_type,
           actor.name if isinstance(actor, Agent) else (actor or "Platform"))
    session.flush()
    return True


def assign(session: Session, ticket: Ticket, agent: Agent | None, *, actor_type: str = "system",
           actor_name: str = "Platform") -> None:
    old = ticket.assignee
    if (old.id if old else None) == (agent.id if agent else None):
        return
    ticket.assignee_id = agent.id if agent else None
    ticket.assignee = agent
    _event(session, ticket, "assignee", describe(old) if old else None, describe(agent) if agent else None,
           actor_type, actor_name)


def set_priority(session: Session, ticket: Ticket, priority: str, *, actor_type: str = "user",
                 actor_name: str = "User") -> None:
    if priority not in PRIORITIES:
        raise TicketError(f"priority must be one of {', '.join(PRIORITIES)}")
    if ticket.priority != priority:
        _event(session, ticket, "priority", ticket.priority, priority, actor_type, actor_name)
        ticket.priority = priority


def comment(session: Session, ticket: Ticket, body: str, *, author: Agent | None = None,
            author_type: str | None = None, author_name: str | None = None, kind: str = "comment",
            meta: dict[str, Any] | None = None) -> TicketComment:
    entry = TicketComment(
        ticket_id=ticket.id, author_type=author_type or ("agent" if author else "system"),
        author_name=author_name or (author.name if author else "Platform"),
        author_ref=author.key if author else None, kind=kind, body=body.strip(), meta=meta or {},
    )
    session.add(entry)
    ticket.updated_at = utcnow()
    session.flush()
    return entry


def link_commit(session: Session, ticket: Ticket, *, change_key: str, sha: str, summary: str,
                actor: Agent | None = None) -> None:
    ticket.commits = [*ticket.commits, {"key": change_key, "sha": sha, "summary": summary[:200]}]
    _event(session, ticket, "commit", None, f"{change_key} {sha[:10]}: {summary[:120]}",
           "agent" if actor else "system", actor.name if actor else "Platform")


def add_artefact_ref(ticket: Ticket, type_: str, key: str) -> None:
    ref = {"type": type_, "key": key}
    if ref not in ticket.artefact_refs:
        ticket.artefact_refs = [*ticket.artefact_refs, ref]


# --------------------------------------------------------------------------- phases


def phase_tickets(session: Session, project_id: str, phase: str, *, increment: int = 1,
                  include_epics: bool = False) -> list[Ticket]:
    query = select(Ticket).where(Ticket.project_id == project_id, Ticket.phase == phase,
                                 Ticket.increment == increment, Ticket.task_key.is_(None),
                                 Ticket.type.in_(["story", "task"] + (["epic"] if include_epics else [])),
                                 Ticket.status.notin_(["CANCELLED"]))
    return list(session.scalars(query.order_by(Ticket.number)))


def phase_epic(session: Session, project_id: str, phase: str, increment: int = 1) -> Ticket | None:
    return session.scalar(select(Ticket).where(Ticket.project_id == project_id, Ticket.type == "epic",
                                               Ticket.phase == phase, Ticket.increment == increment))


def start_phase(session: Session, project: Project, phase: str) -> list[Ticket]:
    """Move the phase's kickoff tickets (and, in the first increment, its epic) to IN_PROGRESS.

    Tickets that were BLOCKED by an earlier failure are resumed."""
    moved = []
    if project.increment == 1:
        epic = phase_epic(session, project.id, phase)
        if epic is not None:
            set_status(session, epic, "IN_PROGRESS")
    for ticket in phase_tickets(session, project.id, phase, increment=project.increment):
        if ticket.status in ("BACKLOG", "TODO", "BLOCKED"):
            set_status(session, ticket, "IN_PROGRESS", actor=ticket.assignee)
            moved.append(ticket)
    return moved


def next_phase_owners(session: Session, project_id: str, phase: str, increment: int = 1) -> list[Agent]:
    """Agents who own tickets in the phase after ``phase`` (for hand-off messages)."""
    index = PHASE_ORDER.index(phase) if phase in PHASE_ORDER else -1
    for later in PHASE_ORDER[index + 1:]:
        owners: dict[str, Agent] = {}
        for t in phase_tickets(session, project_id, later, increment=increment):
            if t.assignee is not None:
                owners[t.assignee.id] = t.assignee
        if owners:
            return list(owners.values())
    return []


def complete_phase(session: Session, project: Project, phase: str, summary: str, *,
                   skip_specialists: bool = True) -> list[Ticket]:
    """Finish the phase's kickoff tickets with a hand-off comment from each assignee.

    Tickets owned by specialists stay open until their review has run
    (``reviews.run_specialist_reviews``)."""
    done = []
    owners = next_phase_owners(session, project.id, phase, project.increment)
    handoff = (" Handing over to " + ", ".join(f"@{o.name}" for o in owners[:4]) + ".") if owners else ""
    for ticket in phase_tickets(session, project.id, phase, increment=project.increment):
        if ticket.status == "DONE":
            continue
        if skip_specialists and ticket.assignee is not None and ticket.assignee.capability == "specialist":
            continue
        comment(session, ticket, f"Done. {summary}{handoff}", author=ticket.assignee, kind="handoff")
        set_status(session, ticket, "DONE", actor=ticket.assignee)
        done.append(ticket)
    refresh_epics(session, project.id)
    return done


def refresh_epics(session: Session, project_id: str) -> None:
    """An epic is DONE when all its children are done or cancelled."""
    for epic in session.scalars(select(Ticket).where(Ticket.project_id == project_id, Ticket.type == "epic",
                                                     Ticket.status.notin_(["DONE", "CANCELLED"]))):
        children = list(session.scalars(select(Ticket).where(Ticket.parent_id == epic.id)))
        if children and all(c.status in ("DONE", "CANCELLED") for c in children):
            set_status(session, epic, "DONE")


# --------------------------------------------------------------------------- queries


def counts_by_status(session: Session, project_id: str, increment: int | None = None) -> dict[str, int]:
    query = select(Ticket.status, func.count()).where(Ticket.project_id == project_id, Ticket.type != "epic")
    if increment is not None:
        query = query.where(Ticket.increment == increment)
    return {status: n for status, n in session.execute(query.group_by(Ticket.status))}


def workload(session: Session, project_id: str) -> dict[str, dict[str, int]]:
    """agent id -> {status: count} (epics excluded)."""
    rows = session.execute(
        select(Ticket.assignee_id, Ticket.status, func.count())
        .where(Ticket.project_id == project_id, Ticket.type != "epic", Ticket.assignee_id.is_not(None))
        .group_by(Ticket.assignee_id, Ticket.status)
    ).all()
    result: dict[str, dict[str, int]] = {}
    for agent_id, status, n in rows:
        result.setdefault(agent_id, {})[status] = n
    return result


# --------------------------------------------------------------------------- failure and release


def block_active(session: Session, project: Project, phase: str, reason: str) -> list[Ticket]:
    """Mark the phase's in-progress work BLOCKED when the pipeline stops, with the reason."""
    blocked = []
    phases = [phase] + (["change"] if project.increment > 1 and phase != "change" else [])
    query = select(Ticket).where(Ticket.project_id == project.id, Ticket.increment == project.increment,
                                 Ticket.phase.in_(phases), Ticket.status.in_(["IN_PROGRESS", "IN_REVIEW"]),
                                 Ticket.type != "epic")
    lead = lead_for(roster(session, project.id), "delivery")
    for ticket in session.scalars(query):
        comment(session, ticket, f"Blocked: {reason[:500]}", author=lead, kind="status")
        set_status(session, ticket, "BLOCKED", actor=lead)
        blocked.append(ticket)
    return blocked


def close_out_release(session: Session, project: Project, *, version: str, commit_sha: str,
                      release_key: str, actor: str = "Platform") -> list[Ticket]:
    """The release was approved: finish this increment's remaining tickets and the change request."""
    lead = lead_for(roster(session, project.id), "delivery")
    closed = []
    query = select(Ticket).where(Ticket.project_id == project.id, Ticket.increment == project.increment,
                                 Ticket.type != "epic", Ticket.status.in_(["IN_PROGRESS", "IN_REVIEW", "TODO"]))
    for ticket in session.scalars(query):
        if ticket.type == "change":
            comment(session, ticket, f"Released as v{version} ({release_key}, commit {commit_sha[:10]}). "
                    "The change is live in the released application.", author=lead, kind="handoff")
        else:
            comment(session, ticket, f"Shipped in v{version} (commit {commit_sha[:10]}).", author=lead, kind="status")
        set_status(session, ticket, "DONE", actor=lead or actor)
        closed.append(ticket)
    refresh_epics(session, project.id)
    return closed
