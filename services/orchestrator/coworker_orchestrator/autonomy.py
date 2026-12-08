"""Autonomous mode: the platform decides gates whose validation passed.

For projects with ``autonomy == "autonomous"`` every stage still requests its
approval and runs its deterministic validators, so the record is identical to
a supervised run. Then, instead of waiting for a person:

* validation passed  -> the approval is recorded as APPROVED by the system
  (``decided_by`` empty, reason states it was automatic), artefacts become
  APPROVED, the project advances and the next job is scheduled;
* validation failed  -> the stage is re-run once with the blocking findings as
  feedback (``auto_revision``);
* still failing      -> ``StageBlocked``: a person must revise or retry.

Supervised projects are unaffected.
"""

from __future__ import annotations

from sqlalchemy import select

from coworker_contracts.enums import (
    ActorType,
    ApprovalGate,
    ApprovalStatus,
    ArtefactStatus,
    ArtefactType,
    JobType,
    ProjectState,
)
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Approval, Artefact, QualityGateResult, utcnow

from . import artefact_store as store
from .approval_matrix import GATES
from .context import StageContext
from .stages.common import StageBlocked
from .state_machine import transition

AUTONOMOUS = "autonomous"

#: gate -> (state after approval, next job)
ADVANCE: dict[ApprovalGate, tuple[ProjectState | None, JobType | None]] = {
    ApprovalGate.DISCOVERY_BRIEF: (None, JobType.BUSINESS_ANALYSIS),
    ApprovalGate.REQUIREMENTS_BASELINE: (ProjectState.REQUIREMENTS_APPROVED, JobType.ARCHITECTURE),
    ApprovalGate.ARCHITECTURE: (ProjectState.ARCHITECTURE_APPROVED, JobType.PLANNING),
    ApprovalGate.DELIVERY_PLAN: (ProjectState.DEVELOPMENT, JobType.DEVELOPMENT),
    ApprovalGate.CODE_MERGE: (None, JobType.RELEASE_PACKAGING),
    ApprovalGate.RELEASE: (ProjectState.RELEASE_READY, None),
    ApprovalGate.CHANGE_IMPACT: (ProjectState.DEVELOPMENT, JobType.DEVELOPMENT),
}


def is_autonomous(ctx: StageContext) -> bool:
    return ctx.project.autonomy == AUTONOMOUS


def schedule_next(ctx: StageContext, job_type: JobType, payload: dict | None = None) -> None:
    """Ask the engine to enqueue ``job_type`` after this job succeeds."""
    ctx.job.result = {**(ctx.job.result or {}), "next_job": job_type.value, "next_payload": payload or {}}


def settle_gate(ctx: StageContext, approval: Approval) -> bool:
    """Decide ``approval`` automatically for autonomous projects.

    Returns True when the gate was approved (or the project is supervised and
    nothing was done), False when an automatic revision was scheduled.
    """
    if not is_autonomous(ctx):
        return True
    gate = ApprovalGate(approval.gate)
    definition = GATES[gate]
    validation = ctx.session.scalar(
        select(QualityGateResult).where(QualityGateResult.project_id == ctx.project.id,
                                        QualityGateResult.gate == definition.validation_gate)
        .order_by(QualityGateResult.created_at.desc()).limit(1))
    if validation is None or not validation.passed:
        findings = [f"{f['code']}: {f['message']}" for f in (validation.findings if validation else [])
                    if f["severity"] == "blocking"]
        if ctx.job.payload.get("auto_revision"):
            raise StageBlocked(f"{definition.validation_gate} still has blocking findings after an automatic "
                               f"revision: " + "; ".join(findings[:5]))
        ctx.emit("warning", f"{definition.validation_gate} found {len(findings)} blocking issue(s); "
                            f"revising automatically", findings=findings[:20])
        schedule_next(ctx, JobType(ctx.job.job_type), {
            "feedback": "Fix these blocking validation findings:\n" + "\n".join(f"- {f}" for f in findings),
            "revision_mode": "changes", "auto_revision": True,
        })
        return False

    approval.status = ApprovalStatus.APPROVED
    approval.decided_at = utcnow()
    approval.decision_reason = (f"Approved automatically (autonomous mode): {definition.validation_gate} passed "
                                f"with no blocking findings.")
    record_audit(ctx.session, action=AuditAction.APPROVAL_DECIDED, actor_type=ActorType.SYSTEM,
                 actor_id="orchestrator", project_id=ctx.project.id, entity_type="Approval", entity_id=approval.id,
                 details={"gate": gate.value, "decision": "APPROVED", "automatic": True})
    final = ArtefactStatus.RELEASED if gate == ApprovalGate.RELEASE else ArtefactStatus.APPROVED
    for item in approval.snapshot:
        artefact = ctx.session.get(Artefact, item["artefact_id"])
        if artefact is not None:
            store.set_status(ctx.session, artefact, final, actor_type=ActorType.SYSTEM, actor_id="orchestrator")
    if gate == ApprovalGate.RELEASE:
        for type_ in (ArtefactType.SOURCE_CHANGE, ArtefactType.TEST_EXECUTION, ArtefactType.TEST_CASE,
                      ArtefactType.TEST_PLAN):
            for artefact in store.list_artefacts(ctx.session, ctx.project.id, [type_]):
                store.set_status(ctx.session, artefact, ArtefactStatus.RELEASED, actor_type=ActorType.SYSTEM,
                                 actor_id="orchestrator")
    state, next_job = ADVANCE[gate]
    if state is not None and ctx.project.state != state.value:
        transition(ctx.session, ctx.project, state, actor_type=ActorType.SYSTEM, actor_id="orchestrator",
                   reason="autonomous approval")
    ctx.emit("approval", f"{gate.value.replace('_', ' ').title()} approved automatically "
                         f"({definition.validation_gate} passed)", gate=gate.value)
    if next_job is not None:
        schedule_next(ctx, next_job)
    return True
