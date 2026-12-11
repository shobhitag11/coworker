"""Team formation, ticket synchronisation and specialist reviews.

* ``run_team_formation`` - the Delivery Lead designs the team and kickoff
  backlog for the use case (team size and roles are decided per use case).
* ``sync_task_tickets``  - planner tasks become tickets assigned to engineers.
* ``run_specialist_reviews`` - specialist agents review work products and
  leave comments and recommendations that later phases receive as guidance.
* bug helpers            - QA raises bugs against the engineer who built the code.
"""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy import select

from coworker_contracts.enums import ArtefactType, JobType
from coworker_contracts.team import PHASES, TeamPlan
from coworker_core.db import Agent, Ticket, TicketComment
from coworker_execution import Finding
from coworker_model_gateway import ModelOutputError

from .. import artefact_store as store
from .. import tickets
from ..autonomy import schedule_next
from ..context import StageContext
from ..validators import has_blocking, validate_team
from .common import StageBlocked, project_dict

A = ArtefactType
STACK = ("FastAPI + SQLAlchemy backend and a React + TypeScript + Vite single-page frontend, served as one "
         "application; pytest acceptance tests, ruff, bandit; built and tested in a local resource-limited sandbox.")
INTRODUCTION_SECONDS = 1.2  # pause between team members appearing in a recorded sample build
PRIORITY_BY_TASK = {"must": "high", "should": "medium", "could": "low"}
_APPROACH = ("Implement as specified by the task and satisfy {stories}. Read the existing code first, write backend and "
             "frontend changes together, and run the build in the sandbox until it passes.")


# --------------------------------------------------------------------------- phases


def begin_phase(ctx: StageContext, phase: str) -> None:
    moved = tickets.start_phase(ctx.session, ctx.project, phase)
    if moved:
        ctx.emit("ticket", f"{tickets.PHASE_TITLES[phase]}: {len(moved)} ticket(s) in progress",
                 phase=phase, tickets=[t.key for t in moved])


def finish_phase(ctx: StageContext, phase: str, summary: str) -> None:
    done = tickets.complete_phase(ctx.session, ctx.project, phase, summary)
    if done:
        ctx.emit("ticket", f"{tickets.PHASE_TITLES[phase]}: {len(done)} ticket(s) done",
                 phase=phase, tickets=[t.key for t in done])


# --------------------------------------------------------------------------- team formation


def run_team_formation(ctx: StageContext) -> None:
    session, project = ctx.session, ctx.project
    if ctx.team():
        ctx.emit("info", f"Delivery team already formed ({len(ctx.team())} agents)")
        schedule_next(ctx, JobType.DISCOVERY)
        return
    reference, doc_refs = ctx.retrieve(" ".join([project.name, project.problem_statement, project.target_users]))
    ctx.emit("info", "The Delivery Lead is designing the team and the kickoff backlog for this use case")
    feedback: str | None = None
    plan: TeamPlan | None = None
    execution_id = ""
    for attempt in (1, 2):
        result = ctx.delivery_lead.form_team(
            project=project_dict(project), reference_material=reference, stack=STACK,
            phases=", ".join(PHASES), feedback=feedback, input_refs=[{"kind": "project", "key": project.key}, *doc_refs],
        )
        plan, execution_id = result.output, result.execution_id
        findings = validate_team(plan)
        ctx.record_gate("TEAM_VALIDATION", findings)
        if not has_blocking(findings):
            break
        feedback = "Fix these problems:\n" + "\n".join(f"- {f.message}" for f in findings if f.severity == "blocking")
        if attempt == 2:
            raise StageBlocked("the proposed team failed validation twice: " + feedback.replace("\n", " "))
        ctx.emit("warning", "The proposed team has problems; asking the Delivery Lead to correct them")
    assert plan is not None

    agents: dict[str, Agent] = {}
    for spec in plan.agents:
        agent = Agent(project_id=project.id, key=spec.key, name=spec.name, role=spec.role, capability=spec.capability,
                      persona=spec.persona, responsibilities=spec.responsibilities, skills=spec.skills,
                      email=tickets.make_email(session, project.id, spec.name, spec.capability))
        session.add(agent)
        session.flush()
        agents[spec.key] = agent
        ctx.refresh_team()
        # One event (and commit) per person, so the team appears on screen one member at a time.
        ctx.emit("team", f"{agent.name} joined the team as {agent.role}", agent=agent.key, capability=agent.capability)
        if ctx.project.planning_notes.get("accelerator"):
            time.sleep(INTRODUCTION_SECONDS * ctx.services.settings.demo_pace)
    session.flush()
    lead = tickets.lead_for(agents.values(), "delivery") or next(iter(agents.values()))
    ctx.emit("team", f"Team formed: {len(agents)} agents", rationale=plan.rationale,
             agents=[{"key": a.key, "name": a.name, "role": a.role, "capability": a.capability, "email": a.email}
                     for a in agents.values()])

    epics: dict[str, Ticket] = {}
    for phase in PHASES:
        epic = tickets.create_ticket(
            session, project, type_="epic", title=tickets.PHASE_TITLES[phase], phase=phase, assignee=lead,
            reporter=lead.name, status="TODO" if phase == "discovery" else "BACKLOG",
            description=f"All work in the {tickets.PHASE_TITLES[phase].lower()} phase.", labels=[phase])
        epics[phase] = epic
    by_ref: dict[str, Ticket] = {}
    for spec in plan.tickets:
        assignee = agents[spec.assignee]
        ticket = tickets.create_ticket(
            session, project, type_=spec.type, title=spec.title, phase=spec.phase, description=spec.description,
            approach=spec.approach, definition_of_done=spec.definition_of_done, assignee=assignee, reporter=lead.name,
            priority=spec.priority, parent=epics[spec.phase], labels=[spec.phase],
            status="TODO" if spec.phase == "discovery" else "BACKLOG")
        by_ref[spec.ref] = ticket
    for spec in plan.tickets:
        by_ref[spec.ref].depends_on = [by_ref[d].key for d in spec.depends_on if d in by_ref]
    for phase, epic in epics.items():
        members = [t for t in by_ref.values() if t.phase == phase]
        tickets.comment(session, epic, f"Kickoff: {len(members)} ticket(s) planned. "
                        + "; ".join(f"{t.key} -> {t.assignee.name}" for t in members if t.assignee),
                        author=lead, kind="handoff")
    tickets.comment(session, epics["discovery"], f"Team rationale: {plan.rationale}", author=lead)
    ctx.set_execution_outputs(execution_id, [{"kind": "agent", "key": a.key} for a in agents.values()])
    ctx.emit("ticket", f"Kickoff backlog created: {len(by_ref)} tickets across {len(epics)} phases",
             tickets=[t.key for t in by_ref.values()][:40])
    ctx.job.result = {"agents": len(agents), "tickets": len(by_ref) + len(epics)}
    schedule_next(ctx, JobType.DISCOVERY)


# --------------------------------------------------------------------------- task tickets


def engineers(ctx: StageContext) -> list[Agent]:
    return [a for a in ctx.team() if a.capability == "engineering"]


def sync_task_tickets(ctx: StageContext, tasks: list[Any], criteria: list[Any], *, parent: Ticket | None = None,
                      labels: list[str] | None = None, first_milestone: int | None = None,
                      cancel_missing: bool = False) -> list[Ticket]:
    """Create or update one ticket per engineering task."""
    session, project = ctx.session, ctx.project
    team = ctx.team()
    if not team:
        return []
    eng = engineers(ctx) or [team[0]]
    build_epic = tickets.phase_epic(session, project.id, "build")
    packages = [t for t in tickets.phase_tickets(session, project.id, "build")]
    result: list[Ticket] = []
    for index, task in enumerate(tasks):
        assignee = tickets.agent_by_key(session, project.id, task.assignee_ref) or eng[index % len(eng)]
        ac_texts = [f"{c.key}: {c.statement}" for c in criteria
                    if c.key in task.acceptance_criterion_refs or (not task.acceptance_criterion_refs
                                                                  and c.story_ref in task.story_refs)]
        description = task.description + (f"\n\nStories: {', '.join(task.story_refs)}" if task.story_refs else "")
        ticket = tickets.ticket_for_task(session, project.id, task.key)
        status = "TODO" if first_milestone is None or task.milestone_order <= first_milestone else "BACKLOG"
        if ticket is None:
            package = next((p for p in packages if p.assignee_id == assignee.id), None)
            ticket = tickets.create_ticket(
                session, project, type_="task", title=f"{task.key} {task.title}", phase="build",
                description=description,
                approach=_APPROACH.format(stories=", ".join(task.story_refs) or "the stated requirements"),
                definition_of_done=ac_texts or ["Task implemented", "Build passes in the sandbox"], assignee=assignee,
                reporter=(ctx.lead("delivery").name if ctx.lead("delivery") else "Platform"),
                priority=PRIORITY_BY_TASK.get(task.priority, "medium"),
                parent=parent or (package or build_epic), labels=labels or ["build"], task_key=task.key, status=status,
                artefact_refs=[{"type": A.ENGINEERING_TASK.value, "key": task.key}, *({"type": A.USER_STORY.value, "key": s}
                                                                                    for s in task.story_refs)])
        else:
            if ticket.title != f"{task.key} {task.title}":
                ticket.title = f"{task.key} {task.title}"[:240]
            ticket.description = description
            tickets.assign(session, ticket, assignee, actor_name="Planner")
            if ticket.status == "CANCELLED":
                tickets.set_status(session, ticket, status)
        result.append(ticket)
    for task, ticket in zip(tasks, result, strict=True):
        keys = []
        for dep in task.depends_on:
            dep_ticket = tickets.ticket_for_task(session, project.id, dep)
            if dep_ticket is not None:
                keys.append(dep_ticket.key)
        ticket.depends_on = keys
    if cancel_missing:
        current = {t.key for t in tasks}
        for ticket in session.scalars(select(Ticket).where(
                Ticket.project_id == project.id, Ticket.type == "task", Ticket.task_key.is_not(None),
                Ticket.task_key.like("TASK-%"), Ticket.increment == project.increment)):
            if ticket.task_key not in current and ticket.status not in ("DONE", "CANCELLED"):
                tickets.comment(session, ticket, "Removed from the plan after a revision.", author_name="Planner",
                                author_type="agent")
                tickets.set_status(session, ticket, "CANCELLED", actor="Planner")
    session.flush()
    return result


def engineer_for_story(ctx: StageContext, story_ref: str | None) -> Agent | None:
    """The engineer who owns a task implementing ``story_ref`` (for routing bugs)."""
    if story_ref:
        for task in store.contents(ctx.session, ctx.project.id, A.ENGINEERING_TASK):
            if story_ref in task.get("story_refs", []):
                ticket = tickets.ticket_for_task(ctx.session, ctx.project.id, task["key"])
                if ticket is not None and ticket.assignee is not None:
                    return ticket.assignee
    eng = engineers(ctx)
    return eng[0] if eng else ctx.lead("delivery")


# --------------------------------------------------------------------------- bugs


def raise_bug(ctx: StageContext, *, defect_key: str, title: str, message: str, story_ref: str | None,
              test_case: str | None, execution: str) -> Ticket | None:
    if not ctx.team():
        return None
    session, project = ctx.session, ctx.project
    qa = ctx.lead("testing")
    owner = engineer_for_story(ctx, story_ref)
    parent = tickets.phase_epic(session, project.id, "testing")
    ticket = tickets.create_ticket(
        session, project, type_="bug", title=f"{defect_key}: {title}"[:240], phase="testing",
        description=f"Acceptance test failed in {execution}.\n\n{message[:1500]}", assignee=owner,
        reporter=qa.name if qa else "QA", priority="high", parent=parent, labels=["bug", "testing"],
        task_key=defect_key, status="TODO", artefact_refs=[{"type": A.DEFECT.value, "key": defect_key}],
        definition_of_done=["The failing test passes", "No other test regresses"])
    tickets.comment(session, ticket, f"Raised against {owner.name if owner else 'the engineering team'}"
                    + (f" (test case {test_case})" if test_case else "") + f". Failure: {message[:500]}",
                    author=qa, kind="comment")
    ctx.emit("ticket", f"Bug {ticket.key} raised by {qa.name if qa else 'QA'} for "
                       f"{owner.name if owner else 'engineering'}: {title[:120]}", ticket=ticket.key)
    return ticket


def update_bug(ctx: StageContext, defect_key: str, status: str, *, source_change: str | None = None,
               sha: str | None = None, execution: str | None = None) -> None:
    ticket = tickets.ticket_for_task(ctx.session, ctx.project.id, defect_key)
    if ticket is None:
        return
    qa = ctx.lead("testing")
    if status == "fixed":
        tickets.comment(ctx.session, ticket, f"Fix committed in {source_change} ({(sha or '')[:10]}); ready for QA re-test.",
                        author=ticket.assignee, kind="handoff")
        if source_change and sha:
            tickets.link_commit(ctx.session, ticket, change_key=source_change, sha=sha, summary=f"Fix for {defect_key}",
                                actor=ticket.assignee)
        tickets.set_status(ctx.session, ticket, "IN_REVIEW", actor=ticket.assignee)
    elif status == "verified":
        tickets.comment(ctx.session, ticket, f"Verified: the test passes in {execution}.", author=qa, kind="handoff")
        tickets.set_status(ctx.session, ticket, "DONE", actor=qa)
    elif status == "unresolved":
        tickets.comment(ctx.session, ticket, "Still failing after the allowed fix attempts; needs human guidance.",
                        author=qa)
        tickets.set_status(ctx.session, ticket, "BLOCKED", actor=qa)


# --------------------------------------------------------------------------- specialist reviews


def run_specialist_reviews(ctx: StageContext, phase: str, material: str) -> None:
    """Specialists who own tickets in ``phase`` review the work products."""
    session, project = ctx.session, ctx.project
    pending = [t for t in tickets.phase_tickets(session, project.id, phase, increment=project.increment)
               if t.assignee is not None and t.assignee.capability == "specialist" and t.status != "DONE"]
    for ticket in pending:
        agent = ticket.assignee
        assert agent is not None
        ctx.emit("agent", f"{agent.name} ({agent.role}) is reviewing the {tickets.PHASE_TITLES[phase].lower()} work",
                 agent=agent.key)
        reviewer = ctx.reviewer
        reviewer.persona = tickets.persona_text(agent)
        try:
            result = reviewer.review(agent=agent, ticket=ticket, phase=phase, material=material[:40000],
                                     input_refs=[{"kind": "ticket", "key": ticket.key}])
        except ModelOutputError as exc:
            ctx.emit("warning", f"{agent.name}'s review could not be parsed and was skipped: {exc}"[:300])
            tickets.comment(session, ticket, "Review skipped: the response could not be processed.", author=agent)
            tickets.set_status(session, ticket, "DONE", actor=agent)
            continue
        notes = result.output
        lines = [f"**Verdict: {notes.verdict.replace('_', ' ')}.** {notes.summary}"]
        lines += [f"- [{c.severity}] {c.text}" for c in notes.comments]
        if notes.recommendations:
            lines.append("**Recommendations for later phases:**")
            lines += [f"- {r}" for r in notes.recommendations]
        tickets.comment(session, ticket, "\n".join(lines), author=agent, kind="review",
                        meta={"verdict": notes.verdict, "recommendations": notes.recommendations, "phase": phase})
        tickets.set_status(session, ticket, "DONE", actor=agent)
        blockers = [c for c in notes.comments if c.severity == "blocker"]
        ctx.emit("review", f"{agent.name}: {notes.verdict.replace('_', ' ')}"
                 + (f" ({len(blockers)} blocker(s) noted)" if blockers else ""),
                 agent=agent.key, recommendations=notes.recommendations[:5], ticket=ticket.key)
    if pending:
        tickets.refresh_epics(session, project.id)


def team_guidance(ctx: StageContext) -> str:
    """Recommendations from specialist reviews so far, for later prompts."""
    rows = ctx.session.execute(
        select(TicketComment, Ticket).join(Ticket, Ticket.id == TicketComment.ticket_id)
        .where(Ticket.project_id == ctx.project.id, TicketComment.kind == "review").order_by(TicketComment.created_at)
    ).all()
    lines: list[str] = []
    for comment, _ticket in rows:
        for recommendation in comment.meta.get("recommendations", []):
            lines.append(f"- ({comment.author_name}) {recommendation}")
    return "\n".join(lines)[:4000]


def requirements_material(pkg: Any) -> str:
    stories = "\n".join(f"- {s.key} {s.title}: as a {s.as_a}, I want {s.i_want} so that {s.so_that}"
                        for s in pkg.stories)
    criteria = "\n".join(f"- {a.key} ({a.story_ref}): {a.statement}" for a in pkg.acceptance_criteria)
    reqs = "\n".join(f"- {r.key} [{r.priority}] {r.title}: {r.description}" for r in pkg.requirements)
    return f"REQUIREMENTS\n{reqs}\n\nUSER STORIES\n{stories}\n\nACCEPTANCE CRITERIA\n{criteria}"


def architecture_material(pkg: Any) -> str:
    entities = "\n".join(f"- {e.name}: " + ", ".join(f"{f.name}:{f.type}" for f in e.fields) for e in pkg.data_model.entities)
    endpoints = "\n".join(f"- {e.method} {e.path} ({', '.join(e.roles)}): {e.summary}"
                          for e in pkg.api_specification.endpoints)
    decisions = "\n".join(f"- {d.key} {d.title}: {d.decision}" for d in pkg.decisions)
    return (f"ARCHITECTURE\n{pkg.architecture.overview}\n\nSECURITY DESIGN\n{pkg.architecture.security_design}\n\n"
            f"DATA MODEL\n{entities}\n\nAPI\n{endpoints}\n\nDECISIONS\n{decisions}")


def findings_to_text(findings: list[Finding]) -> str:
    return "\n".join(f"- {f.message}" for f in findings if f.severity == "blocking")


__all__ = ["begin_phase", "finish_phase", "run_team_formation", "sync_task_tickets", "engineer_for_story",
           "raise_bug", "update_bug", "run_specialist_reviews", "team_guidance", "requirements_material",
           "architecture_material", "project_dict"]
