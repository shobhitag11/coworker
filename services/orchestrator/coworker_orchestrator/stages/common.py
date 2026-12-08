"""Helpers shared by the stage handlers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from coworker_contracts.artefacts import EngineeringTask
from coworker_contracts.capabilities import ArchitecturePackage, DeliveryPlan, RequirementsPackage
from coworker_contracts.enums import ActorType, ApprovalGate, ApprovalStatus, ArtefactStatus, ArtefactType
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Approval, ClarificationQuestion, Project
from coworker_git import GitRepository

from .. import artefact_store as store
from ..approval_matrix import GATES
from ..context import StageContext
from ..validators import topological_order

A = ArtefactType

MAX_CONTEXT_FILE_BYTES = 60_000
REQUIREMENT_TYPES = [A.REQUIREMENT, A.EPIC, A.FEATURE, A.USER_STORY, A.ACCEPTANCE_CRITERION]


class StageBlocked(Exception):
    """A quality gate failed after bounded remediation; the project is BLOCKED
    with this message and waits for a human decision."""


def project_dict(project: Project) -> dict[str, Any]:
    return {
        "key": project.key, "name": project.name, "problem_statement": project.problem_statement,
        "desired_outcome": project.desired_outcome, "target_users": project.target_users,
        "constraints": project.constraints, "systems": project.systems,
        "success_measures": project.success_measures,
    }


def answered_questions(ctx: StageContext) -> list[dict[str, Any]]:
    rows = ctx.session.scalars(
        select(ClarificationQuestion)
        .where(ClarificationQuestion.project_id == ctx.project.id, ClarificationQuestion.status == "ANSWERED")
        .order_by(ClarificationQuestion.key)
    )
    return [{"key": q.key, "category": q.category, "question": q.question, "answer": q.answer} for q in rows]


def input_ref(type_: str, key: str, version: int) -> dict[str, Any]:
    return {"kind": "artefact", "type": type_, "key": key, "version": version}


def refs_for(ctx: StageContext, types: list[str]) -> list[dict[str, Any]]:
    artefacts = store.list_artefacts(ctx.session, ctx.project.id, types)
    return [input_ref(a.type, a.key, a.current_version) for a in artefacts]


# --------------------------------------------------------------------------- packages


def load_requirements(ctx: StageContext) -> RequirementsPackage:
    return requirements_package(ctx.session, ctx.project.id)


def requirements_package(session, pid: str) -> RequirementsPackage:
    return RequirementsPackage(
        requirements=store.contents(session, pid, A.REQUIREMENT),
        epics=store.contents(session, pid, A.EPIC),
        features=store.contents(session, pid, A.FEATURE),
        stories=store.contents(session, pid, A.USER_STORY),
        acceptance_criteria=store.contents(session, pid, A.ACCEPTANCE_CRITERION),
    )


def load_architecture(ctx: StageContext) -> ArchitecturePackage:
    return architecture_package(ctx.session, ctx.project.id)


def architecture_package(session, pid: str) -> ArchitecturePackage:
    return ArchitecturePackage(
        architecture=store.contents(session, pid, A.ARCHITECTURE_DOCUMENT)[0],
        components=store.contents(session, pid, A.COMPONENT_SPECIFICATION),
        data_model=store.contents(session, pid, A.DATA_MODEL)[0],
        api_specification=store.contents(session, pid, A.API_SPECIFICATION)[0],
        workflow=store.contents(session, pid, A.WORKFLOW_SPECIFICATION)[0],
        decisions=store.contents(session, pid, A.ARCHITECTURE_DECISION_RECORD),
    )


def load_plan(ctx: StageContext) -> DeliveryPlan:
    return plan_package(ctx.session, ctx.project)


def plan_package(session, project: Project) -> DeliveryPlan:
    return DeliveryPlan(
        tasks=store.contents(session, project.id, A.ENGINEERING_TASK),
        stories_without_tasks=project.planning_notes.get("stories_without_tasks", []),
    )


def current_increment_tasks(plan: DeliveryPlan, active_milestone: int | None = None) -> list[EngineeringTask]:
    """Tasks of the milestone being built, in dependency order: the first milestone, or the milestone of the
    change request in progress (``active_milestone``). For autonomous builds the planner is instructed to
    place every must/should story in milestone 1."""
    first = active_milestone if active_milestone is not None else min(
        t.milestone_order for t in plan.tasks if t.milestone_order < 1000)
    tasks = {t.key: t for t in plan.tasks if t.milestone_order == first}
    order = topological_order({k: [d for d in t.depends_on if d in tasks] for k, t in tasks.items()})
    if order is None:
        raise StageBlocked("milestone task dependencies contain a cycle")
    return [tasks[k] for k in order]


def increment_scope(ctx: StageContext) -> tuple[list[Any], list[Any], list[Any]]:
    """(tasks, stories, acceptance criteria) in scope for the current increment."""
    plan = load_plan(ctx)
    tasks = current_increment_tasks(plan, ctx.project.planning_notes.get("active_milestone"))
    requirements = load_requirements(ctx)
    story_keys = {ref for t in tasks for ref in t.story_refs}
    stories = [s for s in requirements.stories if s.key in story_keys]
    criteria = [a for a in requirements.acceptance_criteria if a.story_ref in story_keys]
    return tasks, stories, criteria


def persist_items(ctx: StageContext, type_: str, items: list[Any], *, owner: str, execution_id: str,
                  note: str | None = None) -> list[dict[str, Any]]:
    outputs = []
    for item in items:
        artefact, _ = store.upsert_artefact(
            ctx.session, project_id=ctx.project.id, type_=type_, content=item.model_dump(mode="json"),
            created_by_type=ActorType.AGENT, created_by=owner, owner=owner,
            agent_execution_id=execution_id, change_note=note,
        )
        outputs.append(input_ref(type_, artefact.key, artefact.current_version))
    store.supersede_missing(ctx.session, ctx.project.id, type_, [i.key for i in items], ctx.actor)
    return outputs


def mark_validated(ctx: StageContext, types: list[str]) -> None:
    for artefact in store.list_artefacts(ctx.session, ctx.project.id, types):
        if artefact.status == ArtefactStatus.GENERATED:
            store.set_status(ctx.session, artefact, ArtefactStatus.VALIDATED, actor_type=ActorType.SYSTEM,
                             actor_id=ctx.actor)


def request_approval(ctx: StageContext, gate: ApprovalGate, summary: str) -> Approval:
    return create_approval(ctx.session, ctx.project, gate, summary)


def create_approval(session, project: Project, gate: ApprovalGate, summary: str) -> Approval:
    definition = GATES[gate]
    for pending in session.scalars(select(Approval).where(
        Approval.project_id == project.id, Approval.gate == gate.value, Approval.status == ApprovalStatus.PENDING
    )):
        pending.status = ApprovalStatus.SUPERSEDED
        record_audit(session, action=AuditAction.APPROVAL_SUPERSEDED, actor_type=ActorType.SYSTEM,
                     actor_id="orchestrator", project_id=project.id, entity_type="Approval", entity_id=pending.id,
                     details={"gate": gate.value})
    approval = Approval(
        project_id=project.id, gate=gate.value, status=ApprovalStatus.PENDING,
        required_role=definition.required_role.value, summary=summary,
        snapshot=store.snapshot(session, project.id, definition.artefact_types),
    )
    session.add(approval)
    session.flush()
    record_audit(session, action=AuditAction.APPROVAL_REQUESTED, actor_type=ActorType.SYSTEM,
                 actor_id="orchestrator", project_id=project.id, entity_type="Approval", entity_id=approval.id,
                 details={"gate": gate.value, "required_role": definition.required_role.value,
                          "artefacts": len(approval.snapshot)})
    return approval


def feedback_and_previous(ctx: StageContext, types: list[str]) -> tuple[str | None, str | None]:
    """Revision inputs. ``changes`` revisions pass the previous version as a
    base; ``rejected`` revisions regenerate from scratch with the feedback."""
    feedback = ctx.job.payload.get("feedback")
    mode = ctx.job.payload.get("revision_mode")
    previous = None
    if mode == "changes":
        previous_items = {t: store.contents(ctx.session, ctx.project.id, t) for t in types}
        if any(previous_items.values()):
            previous = json.dumps(previous_items, indent=2)
    return feedback, previous


# --------------------------------------------------------------------------- repository


def origin_path(ctx: StageContext) -> Path:
    return ctx.services.settings.repositories_dir / f"{ctx.project.key.lower()}.git"


def branch_name(ctx: StageContext) -> str:
    return f"coworker/increment-{ctx.project.increment}"


def prepare_workspace(ctx: StageContext, *, branch: str | None, create_from_main: bool = False) -> GitRepository:
    """Clone the system-of-record repository into a fresh job workspace.

    ``branch=None`` checks out ``main``. ``create_from_main`` (re)creates the
    branch from ``main``; otherwise the existing remote branch is checked out.
    """
    origin = origin_path(ctx)
    workspace = ctx.services.settings.workspaces_dir / ctx.project.key.lower() / ctx.job.id

    def _prepare() -> GitRepository:
        GitRepository.init_origin(origin)
        repo = GitRepository.clone(origin, workspace)
        if not repo.has_commits():
            repo.checkout_new_branch("main")
            repo.commit_all(f"Initialise repository for {ctx.project.key}", allow_empty=True)
            repo.push("main")
        if branch is None:
            repo.checkout_remote_branch("main")
        elif create_from_main or not repo.remote_branch_exists(branch):
            repo.checkout_new_branch(branch, "origin/main" if repo.remote_branch_exists("main") else None)
        else:
            repo.checkout_remote_branch(branch)
        return repo

    return ctx.timed_tool("git.prepare_workspace", {"branch": branch or "main"}, _prepare,
                          summary=f"workspace for {branch or 'main'}")


def file_tree(repo: GitRepository) -> str:
    skip = {".git", ".coworker", "__pycache__", "node_modules", "dist", ".pytest_cache", ".ruff_cache"}
    files = [p.relative_to(repo.workdir).as_posix() for p in sorted(repo.workdir.rglob("*"))
             if p.is_file() and not skip.intersection(p.relative_to(repo.workdir).parts)]
    return "\n".join(files) or "(empty repository)"


def file_contents(repo: GitRepository, prefixes: tuple[str, ...]) -> str:
    """Concatenate current file contents for prompts, bounded in size."""
    blocks, total = [], 0
    for path in sorted(repo.workdir.rglob("*")):
        rel = path.relative_to(repo.workdir).as_posix()
        if (not path.is_file() or not rel.startswith(prefixes) or "__pycache__" in rel
                or "node_modules" in path.parts or "/dist/" in f"/{rel}"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        block = f"### {rel}\n```\n{text}\n```"
        if total + len(block) > MAX_CONTEXT_FILE_BYTES:
            blocks.append(f"### {rel}\n(omitted: context budget reached)")
            continue
        blocks.append(block)
        total += len(block)
    return "\n\n".join(blocks) or "(no files)"
