"""Change management for an already-built application.

A change request is a ticket of type ``change``. The Change Analyst studies
the released application, writes the impact analysis and new/revised stories,
acceptance criteria and tasks, and the team's tickets are created under the
change ticket. After approval the normal Development -> QA -> Documentation ->
Release stages run on a new branch ``coworker/increment-<n>`` cut from
``main``; QA keeps the existing acceptance suite as a regression suite, and the
release becomes version ``0.<n>.0`` with its own git tag.
"""

from __future__ import annotations

import re

from sqlalchemy import select

from coworker_contracts.enums import ActorType, ApprovalGate, ArtefactStatus, ArtefactType, ProjectState
from coworker_contracts.team import ChangeAnalysis
from coworker_core.db import Ticket
from coworker_git import GitError, origin_list_files, origin_ref

from .. import artefact_store as store
from .. import tickets
from ..autonomy import settle_gate
from ..context import StageContext
from ..state_machine import transition
from ..validators import has_blocking, validate_change
from .common import (
    StageBlocked,
    input_ref,
    load_architecture,
    load_requirements,
    mark_validated,
    origin_path,
    request_approval,
)
from .teamwork import architecture_material, requirements_material, sync_task_tickets

A = ArtefactType
CHANGE_MILESTONE_BASE = 1000


def milestone_for(increment: int) -> int:
    return CHANGE_MILESTONE_BASE + increment


def _next_keys(ctx: StageContext) -> str:
    def highest(type_: str, prefix: str) -> int:
        numbers = []
        for artefact in store.list_artefacts(ctx.session, ctx.project.id, [type_], include_superseded=True):
            match = re.match(rf"^{prefix}-(\d+)", artefact.key)
            if match:
                numbers.append(int(match.group(1)))
        return max(numbers, default=0)

    return (f"- requirements: REQ-{highest(A.REQUIREMENT, 'REQ') + 1:03d} (NFR-nnn for non-functional)\n"
            f"- stories: US-{highest(A.USER_STORY, 'US') + 1:03d}\n"
            f"- tasks: TASK-{highest(A.ENGINEERING_TASK, 'TASK') + 1:03d}\n"
            f"- acceptance criteria: AC-<story number>-<n> (for a new story US-0xx use AC-0xx-1, AC-0xx-2 ...)")


def _existing_keys(ctx: StageContext, type_: str, exclude: set[str]) -> set[str]:
    return {a.key for a in store.list_artefacts(ctx.session, ctx.project.id, [type_])} - exclude


def run_change_analysis(ctx: StageContext) -> None:
    session, project = ctx.session, ctx.project
    ticket_key = ctx.job.payload.get("ticket_key") or project.planning_notes.get("change_ticket")
    change_ticket = tickets.get_ticket(session, project.id, ticket_key or "")
    if change_ticket is None:
        raise StageBlocked("the change request ticket could not be found")
    feedback = ctx.job.payload.get("feedback")
    analyst_agent = ctx.lead("analysis")
    if project.state != ProjectState.PLANNING.value:  # a revision after "changes requested" returns to review
        transition(session, project, ProjectState.PLANNING, actor_type=ActorType.SYSTEM, actor_id="orchestrator")
    kind = next((label for label in change_ticket.labels if label != "change"), "enhancement")
    previous = project.planning_notes.get("change_keys", {})
    exclude_tasks, exclude_reqs = set(previous.get("tasks", [])), set(previous.get("requirements", []))

    tickets.set_status(session, change_ticket, "IN_PROGRESS", actor=analyst_agent)
    tickets.assign(session, change_ticket, analyst_agent, actor_name="Platform")
    ctx.emit("stage", f"Analysing change request {change_ticket.key}: {change_ticket.title}", ticket=change_ticket.key)

    requirements = load_requirements(ctx)
    architecture = load_architecture(ctx)
    existing_tasks = [t for t in store.contents(session, project.id, A.ENGINEERING_TASK)]
    origin = origin_path(ctx)
    base = origin_ref(origin, "main")
    try:
        files = "\n".join(origin_list_files(origin, base)) if base else "(no code)"
    except GitError:
        files = "(unavailable)"
    milestone_order = milestone_for(project.increment)

    result = ctx.change_analyst.analyse(
        variables={
            "change": {"title": change_ticket.title, "description": change_ticket.description, "kind": kind},
            "team": tickets.team_summary(ctx.team()), "requirements": requirements_material(requirements),
            "architecture": architecture_material(architecture),
            "existing_tasks": "\n".join(f"- {t['key']} {t['title']} ({t['milestone']})" for t in existing_tasks
                                        if t["key"] not in exclude_tasks) or "(none)",
            "file_tree": files, "next_keys": _next_keys(ctx), "milestone_order": milestone_order, "feedback": feedback,
        },
        input_refs=[{"kind": "ticket", "key": change_ticket.key}, *[input_ref(A.USER_STORY, s.key, 0) for s in
                                                                    requirements.stories[:20]]],
    )
    analysis: ChangeAnalysis = result.output

    existing_req_keys = _existing_keys(ctx, A.REQUIREMENT, exclude_reqs)
    existing_task_keys = _existing_keys(ctx, A.ENGINEERING_TASK, exclude_tasks)
    findings = validate_change(
        analysis, existing_requirements=existing_req_keys, existing_stories={s.key for s in requirements.stories},
        existing_features={f.key for f in requirements.features}, existing_tasks=existing_task_keys,
        agent_keys={a.key for a in ctx.team()})
    ctx.record_gate("CHANGE_VALIDATION", findings)
    # A new requirement or task must never replace an existing one, even when its analysis is being rejected.
    skip_requirements = {r.key for r in analysis.requirements} & existing_req_keys
    skip_tasks = {t.key for t in analysis.tasks} & existing_task_keys
    analysis.requirements = [r for r in analysis.requirements if r.key not in skip_requirements]
    analysis.tasks = [t for t in analysis.tasks if t.key not in skip_tasks]

    # Withdraw tasks from a previous attempt of this same change before recording the new ones.
    new_task_keys = {t.key for t in analysis.tasks}
    for key in exclude_tasks - new_task_keys:
        artefact = store.get_artefact(session, project.id, A.ENGINEERING_TASK, key)
        if artefact is not None:
            store.set_status(session, artefact, ArtefactStatus.SUPERSEDED, actor_type=ActorType.SYSTEM,
                             actor_id="orchestrator")
    outputs = []
    for type_, items in ((A.REQUIREMENT, analysis.requirements), (A.USER_STORY, analysis.stories),
                         (A.ACCEPTANCE_CRITERION, analysis.acceptance_criteria), (A.ENGINEERING_TASK, analysis.tasks)):
        for item in items:
            artefact, _ = store.upsert_artefact(
                session, project_id=project.id, type_=type_, content=item.model_dump(mode="json"),
                created_by_type=ActorType.AGENT, created_by="change_analyst", owner="change_analyst",
                agent_execution_id=result.execution_id, change_note=f"{change_ticket.key}: {change_ticket.title}")
            outputs.append(input_ref(type_, artefact.key, artefact.current_version))
    ctx.set_execution_outputs(result.execution_id, outputs)
    store.rebuild_trace_links(session, project.id)
    if not has_blocking(findings):
        mark_validated(ctx, [A.REQUIREMENT, A.USER_STORY, A.ACCEPTANCE_CRITERION, A.ENGINEERING_TASK])
    project.planning_notes = {
        **project.planning_notes, "active_milestone": milestone_order, "change_ticket": change_ticket.key,
        "change_keys": {"tasks": sorted(new_task_keys), "requirements": sorted(r.key for r in analysis.requirements)},
    }

    # Tickets: one per task under the change ticket, plus regression and release tickets.
    created = sync_task_tickets(ctx, analysis.tasks, analysis.acceptance_criteria, parent=change_ticket,
                                labels=["change", kind], first_milestone=milestone_order, cancel_missing=True)
    existing_children = {(t.phase, t.type) for t in session.scalars(select(Ticket).where(
        Ticket.parent_id == change_ticket.id))}
    qa, lead = ctx.lead("testing"), ctx.lead("delivery")
    if qa and ("testing", "task") not in existing_children:
        tickets.create_ticket(
            session, project, type_="task", title=f"Regression and acceptance testing for {change_ticket.key}",
            phase="testing", assignee=qa, reporter=analyst_agent.name if analyst_agent else "Change Analyst",
            parent=change_ticket, labels=["change", "testing"], description=analysis.regression_scope,
            approach="Keep the existing acceptance suite as the regression suite, add tests for the new criteria and run "
                     "all quality gates.", definition_of_done=["All existing tests still pass", "New criteria are covered",
                                                              "Build, lint, SAST, secret and dependency gates pass"])
    if lead and ("release", "task") not in existing_children:
        tickets.create_ticket(
            session, project, type_="task", title=f"Document and release {change_ticket.key}", phase="release",
            assignee=lead, reporter=analyst_agent.name if analyst_agent else "Change Analyst", parent=change_ticket,
            labels=["change", "release"], description="Update the documentation, package and release the new version.",
            approach="Regenerate the README, user guide, runbook and API reference, tag the release and update the "
                     "preview.", definition_of_done=["Documentation matches the new behaviour", "Release is tagged"])
    for story in analysis.stories:
        tickets.add_artefact_ref(change_ticket, A.USER_STORY.value, story.key)
    lines = [f"**Impact analysis** ({analysis.change_type.replace('_', ' ')}, risk: {analysis.risk}). {analysis.summary}"]
    lines += [f"- Affects: {note}" for note in analysis.impact_notes]
    lines.append(f"- Regression scope: {analysis.regression_scope}")
    lines.append("Work breakdown: " + "; ".join(f"{t.key} {t.title} -> {t.assignee.name if t.assignee else '?'}"
                                                  for t in created))
    tickets.comment(session, change_ticket, "\n".join(lines), author=analyst_agent, kind="handoff")
    ctx.emit("info", f"Impact: {analysis.summary}", risk=analysis.risk, impact=analysis.impact_notes[:8],
             tasks=[f"{t.key} {t.title}" for t in created])
    ctx.emit("ticket", f"{len(created)} task ticket(s) created under {change_ticket.key}",
             tickets=[t.key for t in created])

    approval = request_approval(ctx, ApprovalGate.CHANGE_IMPACT,
                                f"{change_ticket.key}: {len(analysis.stories)} stor(ies), {len(analysis.tasks)} task(s), "
                                f"risk {analysis.risk}.")
    settle_gate(ctx, approval)
