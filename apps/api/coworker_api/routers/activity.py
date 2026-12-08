"""Project activity: audit trail, agent executions, tool invocations,
quality gates, traceability and metrics."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_core.db import AgentExecution, AuditEvent, QualityGateResult, ToolInvocation
from coworker_orchestrator.reporting import coworker_metrics, traceability_matrix

from ..deps import ProjectAccess, get_session, project_access
from ..schemas import AgentExecutionOut, AuditOut, GateResultOut, ToolInvocationOut

router = APIRouter(prefix="/api/projects/{project_id}", tags=["activity"])


@router.get("/audit", response_model=list[AuditOut])
def audit(limit: int = Query(default=200, ge=1, le=2000), access: ProjectAccess = Depends(project_access),
          session: Session = Depends(get_session)) -> list[AuditEvent]:
    return list(session.scalars(select(AuditEvent).where(AuditEvent.project_id == access.project.id)
                                .order_by(AuditEvent.created_at.desc()).limit(limit)))


@router.get("/agent-executions", response_model=list[AgentExecutionOut])
def agent_executions(access: ProjectAccess = Depends(project_access),
                     session: Session = Depends(get_session)) -> list[AgentExecution]:
    return list(session.scalars(select(AgentExecution).where(AgentExecution.project_id == access.project.id)
                                .order_by(AgentExecution.started_at.desc())))


@router.get("/tool-invocations", response_model=list[ToolInvocationOut])
def tool_invocations(access: ProjectAccess = Depends(project_access),
                     session: Session = Depends(get_session)) -> list[ToolInvocation]:
    return list(session.scalars(select(ToolInvocation).where(ToolInvocation.project_id == access.project.id)
                                .order_by(ToolInvocation.started_at.desc())))


@router.get("/quality-gates", response_model=list[GateResultOut])
def quality_gates(access: ProjectAccess = Depends(project_access),
                  session: Session = Depends(get_session)) -> list[QualityGateResult]:
    return list(session.scalars(select(QualityGateResult).where(QualityGateResult.project_id == access.project.id)
                                .order_by(QualityGateResult.created_at.desc())))


@router.get("/traceability")
def traceability(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> dict:
    return traceability_matrix(session, access.project.id)


@router.get("/metrics")
def metrics(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> dict:
    return coworker_metrics(session, access.project.id)
