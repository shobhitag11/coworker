"""Dependency container and per-job execution context."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from coworker_agents import (
    BusinessAnalystAgent,
    CallRecord,
    ChangeAnalystAgent,
    DeliveryLeadAgent,
    DiscoveryAgent,
    DocumentationAgent,
    EngineeringAgent,
    PlannerAgent,
    QaAgent,
    ReviewerAgent,
    SolutionArchitectAgent,
    VerifierAgent,
)
from coworker_contracts.enums import ActorType, ProjectState
from coworker_contracts.events import AuditAction
from coworker_contracts.tools import SandboxResult, SandboxStep
from coworker_core.audit import record_audit
from coworker_core.db import (
    AgentExecution,
    Job,
    Project,
    ProjectEvent,
    QualityGateResult,
    ToolInvocation,
    new_id,
    session_scope,
    utcnow,
)
from coworker_core.object_store import ObjectStore
from coworker_core.security import redact_secrets
from coworker_core.settings import Settings
from coworker_execution import Finding, SandboxRunner
from coworker_execution.preview import PreviewManager
from coworker_knowledge import render_untrusted, search
from coworker_model_gateway import ModelGateway

from . import tickets


@dataclass
class Services:
    settings: Settings
    session_factory: sessionmaker[Session]
    gateway: ModelGateway
    sandbox: SandboxRunner
    object_store: ObjectStore
    preview: PreviewManager | None = None


class JobCancelled(Exception):
    """Raised at a checkpoint when the project was cancelled while the job ran."""


@dataclass
class StageContext:
    services: Services
    session: Session
    project: Project
    job: Job
    _agents: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ agents

    def agent(self, cls):
        if cls.__name__ not in self._agents:
            self._agents[cls.__name__] = cls(self.services.gateway, self.record_agent_call)
        return self._agents[cls.__name__]

    # Each capability accessor sets the persona of the team member who owns that kind of
    # work, so the model works "as" that person (see tickets.persona_text).

    def team(self) -> list:
        if "_team" not in self._agents:
            self._agents["_team"] = tickets.roster(self.session, self.project.id)
        return self._agents["_team"]

    def refresh_team(self) -> None:
        self._agents.pop("_team", None)

    def lead(self, capability: str):
        return tickets.lead_for(self.team(), capability)

    def _as(self, cls, capability: str):
        agent = self.agent(cls)
        agent.persona = tickets.persona_text(self.lead(capability))
        return agent

    @property
    def discovery(self) -> DiscoveryAgent:
        return self._as(DiscoveryAgent, "analysis")

    @property
    def business_analyst(self) -> BusinessAnalystAgent:
        return self._as(BusinessAnalystAgent, "analysis")

    @property
    def architect(self) -> SolutionArchitectAgent:
        return self._as(SolutionArchitectAgent, "architecture")

    @property
    def planner(self) -> PlannerAgent:
        return self._as(PlannerAgent, "delivery")

    @property
    def engineering(self) -> EngineeringAgent:
        return self._as(EngineeringAgent, "engineering")

    @property
    def qa(self) -> QaAgent:
        return self._as(QaAgent, "testing")

    @property
    def documentation(self) -> DocumentationAgent:
        return self._as(DocumentationAgent, "documentation")

    @property
    def delivery_lead(self) -> DeliveryLeadAgent:
        return self.agent(DeliveryLeadAgent)

    @property
    def change_analyst(self) -> ChangeAnalystAgent:
        return self._as(ChangeAnalystAgent, "analysis")

    @property
    def verifier(self) -> VerifierAgent:
        return self._as(VerifierAgent, "testing")

    @property
    def reviewer(self) -> ReviewerAgent:
        return self.agent(ReviewerAgent)

    # ------------------------------------------------------------------ recording
    # Execution, tool and audit records are written in the job's transaction
    # and also buffered in memory. If the job fails, the engine rolls back the
    # transaction and replays the buffer (``replay_records``) so failed model
    # calls and tool invocations remain auditable. ``commit`` checkpoints
    # progress and clears the buffer.

    _buffer: list[Any] = field(default_factory=list)

    def _add(self, row: Any) -> Any:
        self.session.add(row)
        self.session.flush()
        self._buffer.append(row)
        return row

    def commit(self) -> None:
        self.session.commit()
        self._buffer.clear()

    def replay_records(self, session: Session) -> None:
        """Re-insert buffered records into a fresh session after a rollback."""
        for row in self._buffer:
            data = {c.key: getattr(row, c.key) for c in row.__mapper__.column_attrs}
            session.merge(type(row)(**data))
        self._buffer.clear()

    def emit(self, kind: str, message: str, **data: Any) -> None:
        """Publish a live progress event and commit so watchers see it now.

        Kinds: stage, info, agent, thought, file, command, test, gate,
        approval, success, warning, error.
        """
        self.session.add(ProjectEvent(project_id=self.project.id, job_id=self.job.id, stage=self.job.job_type,
                                      kind=kind, message=redact_secrets(message)[:2000], data=data))
        self.commit()

    def _audit(self, **kwargs: Any) -> None:
        event = record_audit(self.session, **kwargs)
        self.session.flush()
        self._buffer.append(event)

    def record_agent_call(self, record: CallRecord) -> str:
        execution = self._add(AgentExecution(
            project_id=self.project.id, job_id=self.job.id, capability=record.capability,
            template_id=record.template_id, template_version=record.template_version,
            template_hash=record.template_hash, provider=record.provider or "unknown",
            model=record.model or "unknown", input_refs=record.input_refs, status=record.status,
            prompt_tokens=record.prompt_tokens, completion_tokens=record.completion_tokens,
            latency_ms=record.latency_ms, error=record.error, finished_at=utcnow(),
        ))
        self._audit(
            action=AuditAction.AGENT_EXECUTED, actor_type=ActorType.AGENT, actor_id=record.capability,
            project_id=self.project.id, entity_type="AgentExecution", entity_id=execution.id,
            details={"template": f"{record.template_id}@{record.template_version}", "status": record.status,
                     "provider": record.provider, "model": record.model, "warnings": record.warnings,
                     "error": record.error},
        )
        if record.status == "SUCCEEDED":
            self.emit("agent", f"{record.capability} finished {record.template_id} "
                      f"({record.prompt_tokens + record.completion_tokens} tokens, {record.latency_ms / 1000:.1f}s)",
                      capability=record.capability, model=record.model)
        return execution.id

    def set_execution_outputs(self, execution_id: str, output_refs: list[dict[str, Any]]) -> None:
        execution = self.session.get(AgentExecution, execution_id)
        if execution is not None:
            execution.output_refs = output_refs

    def record_tool(self, tool: str, arguments: dict[str, Any], *, ok: bool, duration_ms: int,
                    exit_code: int | None = None, output: str | None = None, summary: str | None = None) -> str:
        invocation = ToolInvocation(
            project_id=self.project.id, job_id=self.job.id, tool=tool, arguments=arguments,
            status="SUCCEEDED" if ok else "FAILED", exit_code=exit_code, duration_ms=duration_ms,
            summary=summary,
        )
        if output is not None:
            invocation.id = new_id()
            key = f"projects/{self.project.id}/jobs/{self.job.id}/tools/{invocation.id}.log"
            self.services.object_store.put(key, redact_secrets(output).encode("utf-8"))
            invocation.output_storage_key = key
        self._add(invocation)
        self._audit(
            action=AuditAction.TOOL_INVOKED, actor_type=ActorType.SYSTEM, actor_id="orchestrator",
            project_id=self.project.id, entity_type="ToolInvocation", entity_id=invocation.id,
            details={"tool": tool, "status": invocation.status, "exit_code": exit_code, "summary": summary},
        )
        return invocation.id

    def run_sandbox(self, step: SandboxStep, workspace) -> SandboxResult:
        result = self.services.sandbox.run(step, workspace)
        self.record_tool(
            "sandbox.run", {"step": step.value}, ok=result.ok, duration_ms=result.duration_ms,
            exit_code=result.exit_code, output=f"$ {step.value}\n--- stdout ---\n{result.stdout}\n"
                                               f"--- stderr ---\n{result.stderr}",
            summary=f"{step.value}: exit {result.exit_code}" + (" (timeout)" if result.timed_out else ""),
        )
        return result

    def timed_tool(self, tool: str, arguments: dict[str, Any], fn, *, summary: str | None = None):
        started = time.monotonic()
        try:
            value = fn()
        except Exception as exc:
            self.record_tool(tool, arguments, ok=False, duration_ms=int((time.monotonic() - started) * 1000),
                             summary=f"{type(exc).__name__}: {exc}"[:500])
            raise
        self.record_tool(tool, arguments, ok=True, duration_ms=int((time.monotonic() - started) * 1000),
                         summary=summary)
        return value

    def record_gate(self, gate: str, findings: list[Finding]) -> QualityGateResult:
        passed = not any(f.severity == "blocking" for f in findings)
        result = QualityGateResult(project_id=self.project.id, job_id=self.job.id, gate=gate, passed=passed,
                                   findings=[f.as_dict() for f in findings])
        self._add(result)
        self._audit(
            action=AuditAction.QUALITY_GATE_EVALUATED, actor_type=ActorType.SYSTEM,
            actor_id="orchestrator", project_id=self.project.id, entity_type="QualityGateResult",
            entity_id=result.id, details={"gate": gate, "passed": passed,
                                          "blocking": sum(f.severity == "blocking" for f in findings),
                                          "warnings": sum(f.severity == "warning" for f in findings)},
        )
        blocking = [f.message for f in findings if f.severity == "blocking"]
        self.emit("gate", f"{gate}: {'passed' if passed else 'failed'}"
                  + (f" ({len(blocking)} blocking finding(s))" if blocking else ""),
                  gate=gate, passed=passed, blocking=blocking[:10])
        return result

    # ------------------------------------------------------------------ helpers

    def retrieve(self, query: str) -> tuple[str, list[dict[str, Any]]]:
        passages = search(self.session, self.project.id, query, self.services.settings.retrieval_top_k)
        refs = [{"kind": "document", "ref": p.citation} for p in passages]
        return render_untrusted(passages), refs

    def checkpoint(self) -> None:
        """Abort cooperatively if the project was cancelled meanwhile."""
        with session_scope(self.services.session_factory) as session:
            state = session.get(Project, self.project.id).state
        if state == ProjectState.CANCELLED:
            raise JobCancelled("project was cancelled")

    @property
    def actor(self) -> str:
        return "orchestrator"
