"""Specification stages: discovery, business analysis, architecture, planning.

Each handler: gathers approved inputs -> calls its capability -> persists the
typed artefacts as new versions -> rebuilds trace links -> runs deterministic
validators -> requests the human approval for its gate.
"""

from __future__ import annotations

import json

from sqlalchemy import func, select

from coworker_contracts.enums import ActorType, ApprovalGate, ArtefactType, ProjectState
from coworker_core.catalogue import load_catalogue
from coworker_core.db import ClarificationQuestion
from coworker_execution import available_templates

from .. import artefact_store as store
from .. import tickets
from ..autonomy import is_autonomous, settle_gate
from ..context import StageContext
from ..diagrams import normalise_mermaid
from ..state_machine import transition
from ..validators import (
    has_blocking,
    validate_architecture,
    validate_discovery,
    validate_plan,
    validate_requirements,
)
from .common import (
    REQUIREMENT_TYPES,
    answered_questions,
    feedback_and_previous,
    load_architecture,
    load_requirements,
    mark_validated,
    persist_items,
    project_dict,
    refs_for,
    request_approval,
)
from .teamwork import (
    architecture_material,
    begin_phase,
    finish_phase,
    requirements_material,
    run_specialist_reviews,
    sync_task_tickets,
    team_guidance,
)

A = ArtefactType
ARCHITECTURE_TYPES = [A.ARCHITECTURE_DOCUMENT, A.COMPONENT_SPECIFICATION, A.DATA_MODEL, A.API_SPECIFICATION,
                      A.WORKFLOW_SPECIFICATION, A.ARCHITECTURE_DECISION_RECORD]


def _system_transition(ctx: StageContext, target: ProjectState) -> None:
    if ctx.project.state != target.value:
        transition(ctx.session, ctx.project, target, actor_type=ActorType.SYSTEM, actor_id=ctx.actor)


# --------------------------------------------------------------------------- discovery


def run_discovery(ctx: StageContext) -> None:
    project = ctx.project
    reference, doc_refs = ctx.retrieve(
        " ".join([project.name, project.problem_statement, project.desired_outcome, project.target_users])
    )
    existing_brief = store.content_of(ctx.session, project.id, A.USE_CASE_BRIEF, "BRIEF-001")
    answered = answered_questions(ctx)
    feedback = ctx.job.payload.get("feedback")
    input_refs = [{"kind": "project", "key": project.key}, *doc_refs]

    autonomous = is_autonomous(ctx)
    begin_phase(ctx, "discovery")
    ctx.emit("info", "Analysing the use case" + (" and uploaded material" if doc_refs else ""))
    if autonomous:
        result = ctx.discovery.autonomous(project=project_dict(project), reference_material=reference,
                                          feedback=feedback, input_refs=input_refs)
    elif existing_brief is None:
        result = ctx.discovery.initial(project=project_dict(project), reference_material=reference,
                                       input_refs=input_refs)
    else:
        last_key = ctx.session.scalar(
            select(func.max(ClarificationQuestion.key)).where(ClarificationQuestion.project_id == project.id)
        ) or "Q-000"
        input_refs += refs_for(ctx, [A.USE_CASE_BRIEF]) + [{"kind": "clarification", "key": q["key"]}
                                                          for q in answered]
        result = ctx.discovery.refine(
            project=project_dict(project), current_brief=json.dumps(existing_brief, indent=2), answered=answered,
            last_question_key=last_key, feedback=feedback, reference_material=reference, input_refs=input_refs,
        )
    output = result.output

    outputs = persist_items(ctx, A.USE_CASE_BRIEF, [output.brief], owner="discovery",
                            execution_id=result.execution_id,
                            note="revised with clarification answers" if existing_brief else "initial discovery")
    _store_questions(ctx, output.questions)
    ctx.set_execution_outputs(result.execution_id, outputs)
    store.rebuild_trace_links(ctx.session, project.id)

    findings = validate_discovery(output)
    ctx.record_gate("DISCOVERY_VALIDATION", findings)
    if not has_blocking(findings):
        mark_validated(ctx, [A.USE_CASE_BRIEF])

    _system_transition(ctx, ProjectState.DISCOVERY)
    brief = output.brief
    ctx.emit("info", f"Use-case brief: {len(brief.business_objectives)} objectives, {len(brief.users)} user roles, "
                     f"{len(brief.assumptions)} assumptions", title=brief.title,
             objectives=[o.statement for o in brief.business_objectives],
             assumptions=[a.statement for a in brief.assumptions][:12])
    open_blocking = 0 if autonomous else ctx.session.scalar(
        select(func.count()).select_from(ClarificationQuestion).where(
            ClarificationQuestion.project_id == project.id, ClarificationQuestion.status == "OPEN",
            ClarificationQuestion.blocking.is_(True)))
    ctx.job.result = {"open_blocking_questions": open_blocking, "questions_returned": len(output.questions)}
    if not open_blocking:
        if not has_blocking(findings):
            finish_phase(ctx, "discovery", f"Use-case brief {brief.key} ready: {len(brief.business_objectives)} "
                                           f"objectives, {len(brief.users)} user roles, {len(brief.assumptions)} assumptions.")
        approval = request_approval(ctx, ApprovalGate.DISCOVERY_BRIEF,
                                    "Review the use-case brief, assumptions and open issues.")
        settle_gate(ctx, approval)


def _store_questions(ctx: StageContext, questions) -> None:
    session, pid = ctx.session, ctx.project.id
    existing = {q.key: q for q in session.scalars(select(ClarificationQuestion).where(
        ClarificationQuestion.project_id == pid))}
    round_no = max((q.round for q in existing.values()), default=0) + 1
    next_number = max((int(k.split("-")[1]) for k in existing), default=0) + 1
    used: set[str] = set()
    for question in questions:
        key = question.key
        current = existing.get(key)
        if current is not None and current.status == "OPEN" and key not in used:
            # The model restated an open question: refresh its wording.
            current.question, current.rationale = question.question, question.rationale
            current.blocking, current.category = question.blocking, question.category
            used.add(key)
            continue
        if current is not None or key in used:
            # Key collides with an answered question or a duplicate: allocate a new key.
            while f"Q-{next_number:03d}" in existing or f"Q-{next_number:03d}" in used:
                next_number += 1
            key = f"Q-{next_number:03d}"
        used.add(key)
        session.add(ClarificationQuestion(
            project_id=pid, key=key, round=round_no, question=question.question, rationale=question.rationale,
            category=question.category, blocking=question.blocking, status="OPEN",
        ))
    session.flush()


# --------------------------------------------------------------------------- requirements


def run_business_analysis(ctx: StageContext) -> None:
    project = ctx.project
    brief = store.content_of(ctx.session, project.id, A.USE_CASE_BRIEF, "BRIEF-001")
    if brief is None:
        raise RuntimeError("no approved use-case brief")
    reference, doc_refs = ctx.retrieve(brief["problem_statement"] + " " + " ".join(brief.get("in_scope", [])))
    feedback, previous = feedback_and_previous(ctx, REQUIREMENT_TYPES)
    answered = answered_questions(ctx)
    begin_phase(ctx, "requirements")
    ctx.emit("info", "Writing requirements, EPICs, user stories and acceptance criteria")
    result = ctx.business_analyst.generate(
        brief=json.dumps(brief, indent=2), answered=answered, reference_material=reference,
        previous=previous, feedback=feedback,
        input_refs=refs_for(ctx, [A.USE_CASE_BRIEF]) + doc_refs,
    )
    pkg = result.output
    outputs = []
    for type_, items in ((A.REQUIREMENT, pkg.requirements), (A.EPIC, pkg.epics), (A.FEATURE, pkg.features),
                         (A.USER_STORY, pkg.stories), (A.ACCEPTANCE_CRITERION, pkg.acceptance_criteria)):
        outputs += persist_items(ctx, type_, items, owner="business_analyst", execution_id=result.execution_id,
                                 note="revision" if feedback else None)
    ctx.set_execution_outputs(result.execution_id, outputs)
    store.rebuild_trace_links(ctx.session, project.id)

    findings = validate_requirements(pkg, {o["id"] for o in brief["business_objectives"]})
    ctx.record_gate("REQUIREMENTS_VALIDATION", findings)
    if not has_blocking(findings):
        mark_validated(ctx, REQUIREMENT_TYPES)
    _system_transition(ctx, ProjectState.REQUIREMENTS_REVIEW)
    run_specialist_reviews(ctx, "requirements", requirements_material(pkg))
    if not has_blocking(findings):
        finish_phase(ctx, "requirements", f"{len(pkg.requirements)} requirements, {len(pkg.stories)} user stories and "
                                          f"{len(pkg.acceptance_criteria)} acceptance criteria are ready.")
    ctx.emit("info", f"Requirements: {len(pkg.requirements)} requirements, {len(pkg.stories)} user stories, "
                     f"{len(pkg.acceptance_criteria)} acceptance criteria",
             stories=[f"{st.key} {st.title}" for st in pkg.stories])
    approval = request_approval(ctx, ApprovalGate.REQUIREMENTS_BASELINE,
                                f"{len(pkg.requirements)} requirements, {len(pkg.stories)} stories and "
                                f"{len(pkg.acceptance_criteria)} acceptance criteria to baseline.")
    settle_gate(ctx, approval)


# --------------------------------------------------------------------------- architecture


def run_architecture(ctx: StageContext) -> None:
    requirements = load_requirements(ctx)
    catalogue = load_catalogue()
    feedback, previous = feedback_and_previous(ctx, ARCHITECTURE_TYPES)
    begin_phase(ctx, "design")
    ctx.emit("info", "Designing the architecture, data model, API and workflow")
    result = ctx.architect.generate(
        requirements=requirements.model_dump_json(indent=2), catalogue=catalogue.render_for_prompt(),
        constraints=ctx.project.constraints, previous=previous, feedback=feedback,
        input_refs=refs_for(ctx, REQUIREMENT_TYPES),
    )
    pkg = result.output
    pkg.architecture.diagram_mermaid = normalise_mermaid(pkg.architecture.diagram_mermaid)
    outputs = []
    for type_, items in ((A.ARCHITECTURE_DOCUMENT, [pkg.architecture]), (A.COMPONENT_SPECIFICATION, pkg.components),
                         (A.DATA_MODEL, [pkg.data_model]), (A.API_SPECIFICATION, [pkg.api_specification]),
                         (A.WORKFLOW_SPECIFICATION, [pkg.workflow]),
                         (A.ARCHITECTURE_DECISION_RECORD, pkg.decisions)):
        outputs += persist_items(ctx, type_, items, owner="solution_architect", execution_id=result.execution_id,
                                 note="revision" if feedback else None)
    ctx.set_execution_outputs(result.execution_id, outputs)
    store.rebuild_trace_links(ctx.session, ctx.project.id)

    findings = validate_architecture(pkg, requirements, catalogue)
    ctx.record_gate("ARCHITECTURE_VALIDATION", findings)
    if not has_blocking(findings):
        mark_validated(ctx, ARCHITECTURE_TYPES)
    _system_transition(ctx, ProjectState.ARCHITECTURE_REVIEW)
    run_specialist_reviews(ctx, "design", architecture_material(pkg))
    if not has_blocking(findings):
        finish_phase(ctx, "design", f"Architecture {pkg.architecture.key} with {len(pkg.components)} components, "
                                    f"{len(pkg.data_model.entities)} entities and {len(pkg.api_specification.endpoints)} "
                                    f"API endpoints is ready.")
    ctx.emit("info", f"Architecture: {len(pkg.components)} components, {len(pkg.data_model.entities)} entities, "
                     f"{len(pkg.api_specification.endpoints)} API endpoints",
             entities=[e.name for e in pkg.data_model.entities],
             endpoints=[f"{e.method} {e.path}" for e in pkg.api_specification.endpoints][:40])
    approval = request_approval(ctx, ApprovalGate.ARCHITECTURE,
                                f"{len(pkg.components)} components, {len(pkg.api_specification.endpoints)} "
                                f"endpoints, {len(pkg.decisions)} decisions.")
    settle_gate(ctx, approval)


# --------------------------------------------------------------------------- planning


def run_planning(ctx: StageContext) -> None:
    requirements = load_requirements(ctx)
    architecture = load_architecture(ctx)
    catalogue = load_catalogue()
    feedback, previous = feedback_and_previous(ctx, [A.ENGINEERING_TASK])
    begin_phase(ctx, "planning")
    ctx.emit("info", "Planning engineering tasks and their dependencies")
    result = ctx.planner.generate(
        requirements=requirements.model_dump_json(indent=2), architecture=architecture.model_dump_json(indent=2),
        scaffold_templates=", ".join(catalogue.scaffold_templates), autonomous=is_autonomous(ctx),
        team=tickets.team_summary(ctx.team()) if ctx.team() else "", guidance=team_guidance(ctx),
        previous=previous, feedback=feedback,
        input_refs=refs_for(ctx, REQUIREMENT_TYPES + ARCHITECTURE_TYPES),
    )
    plan = result.output
    outputs = persist_items(ctx, A.ENGINEERING_TASK, plan.tasks, owner="planner",
                            execution_id=result.execution_id, note="revision" if feedback else None)
    ctx.project.planning_notes = {
        **{k: v for k, v in ctx.project.planning_notes.items() if k == "accelerator"},
        "stories_without_tasks": [s.model_dump(mode="json") for s in plan.stories_without_tasks]
    }
    ctx.set_execution_outputs(result.execution_id, outputs)
    store.rebuild_trace_links(ctx.session, ctx.project.id)

    findings = validate_plan(plan, requirements, architecture, catalogue, available_templates(),
                             agent_keys={a.key for a in ctx.team()} or None)
    ctx.record_gate("PLAN_VALIDATION", findings)
    if not has_blocking(findings):
        mark_validated(ctx, [A.ENGINEERING_TASK])
    _system_transition(ctx, ProjectState.PLANNING)
    first = min(t.milestone_order for t in plan.tasks)
    increment = [t for t in plan.tasks if t.milestone_order == first]
    created = sync_task_tickets(ctx, plan.tasks, requirements.acceptance_criteria, first_milestone=first,
                                cancel_missing=True)
    if created:
        ctx.emit("ticket", f"{len(created)} task ticket(s) created and assigned to the engineers",
                 tickets=[f"{t.key} {t.title}" for t in created][:30])
    if not has_blocking(findings):
        finish_phase(ctx, "planning", f"{len(plan.tasks)} engineering tasks planned; milestone "
                                      f"'{increment[0].milestone}' ({len(increment)} tasks) is built first.")
    ctx.emit("info", f"Plan: {len(increment)} tasks to build now", tasks=[f"{t.key} {t.title}" for t in increment])
    approval = request_approval(ctx, ApprovalGate.DELIVERY_PLAN,
                                f"{len(plan.tasks)} tasks; milestone '{increment[0].milestone}' ({len(increment)} "
                                f"tasks, {sum(t.estimate_points for t in increment)} points) will be built next.")
    settle_gate(ctx, approval)
