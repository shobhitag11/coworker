"""Approval requests and human decisions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ApprovalGate, ApprovalStatus
from coworker_core.db import Approval
from coworker_orchestrator import commands, jobs
from coworker_orchestrator.approval_matrix import GATES
from coworker_orchestrator.context import Services

from ..deps import ProjectAccess, commit_and_dispatch, get_services, get_session, project_access
from ..schemas import ApprovalOut, DecisionIn

router = APIRouter(prefix="/api/projects/{project_id}/approvals", tags=["approvals"])


def _out(session: Session, access: ProjectAccess, approval: Approval) -> ApprovalOut:
    out = ApprovalOut.model_validate(approval)
    definition = GATES[ApprovalGate(approval.gate)]
    out.description = definition.description
    out.validation_gate = definition.validation_gate
    result = commands.latest_gate_result(session, access.project.id, definition.validation_gate)
    if result is not None:
        out.validation_passed, out.validation_findings = result.passed, result.findings
    out.can_decide = (approval.status == ApprovalStatus.PENDING and approval.required_role in access.roles
                      and access.project.state == definition.review_state.value
                      and jobs.active_job(session, access.project.id) is None)
    return out


@router.get("", response_model=list[ApprovalOut])
def list_approvals(access: ProjectAccess = Depends(project_access),
                   session: Session = Depends(get_session)) -> list[ApprovalOut]:
    rows = session.scalars(select(Approval).where(Approval.project_id == access.project.id)
                           .order_by(Approval.created_at.desc()))
    return [_out(session, access, a) for a in rows]


@router.post("/{approval_id}/decision", response_model=ApprovalOut)
def decide(approval_id: str, body: DecisionIn, access: ProjectAccess = Depends(project_access),
           session: Session = Depends(get_session), services: Services = Depends(get_services)) -> ApprovalOut:
    approval = session.get(Approval, approval_id)
    if approval is None or approval.project_id != access.project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "approval not found")
    try:
        commands.decide_approval(session, services.settings, access.project, approval, access.user,
                                 ApprovalStatus(body.decision), body.reason)
    except commands.CommandError as exc:
        if exc.status_code == 403:
            # Persist the access-denied audit event; the role check runs
            # before any state change, so nothing else is committed.
            session.commit()
        raise
    commit_and_dispatch(session, services, access.project.id)
    session.refresh(approval)
    session.refresh(access.project)
    return _out(session, access, approval)


RECHECKABLE = {ApprovalGate.DISCOVERY_BRIEF, ApprovalGate.REQUIREMENTS_BASELINE, ApprovalGate.ARCHITECTURE,
               ApprovalGate.DELIVERY_PLAN}


@router.post("/{approval_id}/recheck", response_model=ApprovalOut)
def recheck(approval_id: str, access: ProjectAccess = Depends(project_access),
            session: Session = Depends(get_session), services: Services = Depends(get_services)) -> ApprovalOut:
    """Re-run the deterministic validation for a pending approval.

    Useful when the validation rules changed since the artefacts were generated, or after fixing a finding by
    editing an artefact: the stored validation result is refreshed without regenerating anything."""
    access.require_any("product_owner", "contributor", "technical_lead", "engineer", "architect", "qa", "release_owner")
    approval = session.get(Approval, approval_id)
    if approval is None or approval.project_id != access.project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "approval not found")
    gate = ApprovalGate(approval.gate)
    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"approval is already {approval.status}")
    if gate == ApprovalGate.RELEASE:
        commands.recheck_release(session, services.settings, access.project, approval, access.user)
        commit_and_dispatch(session, services, access.project.id)
        session.refresh(access.project)
        return _out(session, access, session.get(Approval, approval_id))
    if gate not in RECHECKABLE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "this approval is validated from test and build evidence, "
                                                         "which cannot be re-run here")
    if gate != ApprovalGate.RELEASE and (access.project.state != GATES[gate].review_state.value
                                         or jobs.active_job(session, access.project.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "the project is not waiting on this approval right now")
    commands.revalidate(session, access.project, gate)
    session.commit()
    return _out(session, access, approval)
