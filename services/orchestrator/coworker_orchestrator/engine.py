"""Job execution engine.

``execute_job`` runs one claimed job to completion and applies the outcome:

* success            -> job SUCCEEDED; chained follow-up job enqueued if any
* ``StageBlocked``   -> evidence is kept, project -> BLOCKED (human decision)
* transient error    -> rolled back, re-queued with exponential backoff until
                        ``max_attempts`` (README 5.4: "Support retries for
                        transient tool failures")
* any other error    -> rolled back, project -> FAILED with the error message
                        (README 5.4: "escalation for persistent failures")
* ``JobCancelled``   -> rolled back, job CANCELLED (project already CANCELLED)
"""

from __future__ import annotations

import logging
from datetime import timedelta

from coworker_contracts.enums import ActorType, JobStatus, JobType, ProjectState
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Job, Project, ProjectEvent, session_scope, utcnow
from coworker_model_gateway import TransientModelError, demo_scenario

from . import jobs, tickets
from .accelerator import sample_of
from .context import JobCancelled, Services, StageContext
from .stages.change import run_change_analysis
from .stages.common import StageBlocked
from .stages.delivery import run_development, run_documentation, run_qa, run_release_packaging
from .stages.specification import run_architecture, run_business_analysis, run_discovery, run_planning
from .stages.teamwork import run_team_formation
from .state_machine import InvalidTransition, allowed_targets, transition

logger = logging.getLogger(__name__)

HANDLERS = {
    JobType.TEAM_FORMATION: run_team_formation,
    JobType.CHANGE_ANALYSIS: run_change_analysis,
    JobType.DISCOVERY: run_discovery,
    JobType.BUSINESS_ANALYSIS: run_business_analysis,
    JobType.ARCHITECTURE: run_architecture,
    JobType.PLANNING: run_planning,
    JobType.DEVELOPMENT: run_development,
    JobType.QA: run_qa,
    JobType.DOCUMENTATION: run_documentation,
    JobType.RELEASE_PACKAGING: run_release_packaging,
}

#: Work that continues automatically without a human gate in between.
CHAINED_JOBS = {
    JobType.DEVELOPMENT: JobType.QA,
    JobType.QA: JobType.DOCUMENTATION,
}

TRANSIENT_ERRORS: tuple[type[Exception], ...] = (TransientModelError,)

STAGE_TITLES = {
    JobType.TEAM_FORMATION: "Delivery Lead - forming the team and kickoff backlog",
    JobType.CHANGE_ANALYSIS: "Change analysis - impact and work breakdown",
    JobType.DISCOVERY: "Discovery - understanding the use case",
    JobType.BUSINESS_ANALYSIS: "Business analysis - requirements and user stories",
    JobType.ARCHITECTURE: "Solution architecture",
    JobType.PLANNING: "Delivery planning",
    JobType.DEVELOPMENT: "Engineering - writing the application",
    JobType.QA: "Quality assurance - acceptance tests and quality gates",
    JobType.DOCUMENTATION: "Documentation",
    JobType.RELEASE_PACKAGING: "Release",
}


def _escalate(session, project: Project, target: ProjectState, reason: str, job_type: str | None = None) -> None:
    if job_type in tickets.PHASE_BY_JOB:
        tickets.block_active(session, project, tickets.PHASE_BY_JOB[job_type], reason)
    if target in allowed_targets(project):
        transition(session, project, target, actor_type=ActorType.SYSTEM, actor_id="orchestrator",
                   reason=reason[:2000])
    else:  # pragma: no cover - defensive: state machine forbids it (e.g. terminal state)
        logger.error("cannot move project %s from %s to %s", project.id, project.state, target)


def execute_job(services: Services, job_id: str) -> str:
    """Run a job that has already been claimed (status RUNNING). Returns the final job status."""
    session = services.session_factory()
    try:
        job = session.get(Job, job_id)
        project = session.get(Project, job.project_id)
        assert job is not None and project is not None
        ctx = StageContext(services=services, session=session, project=project, job=job)
        job_type = JobType(job.job_type)
        record_audit(session, action=AuditAction.JOB_STARTED, actor_type=ActorType.SYSTEM, actor_id="orchestrator",
                     project_id=project.id, entity_type="Job", entity_id=job.id,
                     details={"job_type": job_type.value, "attempt": job.attempts})
        ctx.emit("stage", STAGE_TITLES[job_type] + (" (revision)" if job.payload.get("feedback") else ""),
                 job_type=job_type.value, started=True)
        try:
            with demo_scenario(sample_of(project)):
                HANDLERS[job_type](ctx)
        except StageBlocked as exc:
            # Keep evidence gathered so far; a human decides how to proceed.
            job.status, job.last_error, job.finished_at = JobStatus.FAILED, f"blocked: {exc}", utcnow()
            _escalate(session, project, ProjectState.BLOCKED, str(exc), job.job_type)
            session.add(ProjectEvent(project_id=project.id, job_id=job.id, stage=job.job_type, kind="error",
                                     message=f"Blocked: {exc}"[:2000], data={}))
            record_audit(session, action=AuditAction.JOB_FAILED, actor_type=ActorType.SYSTEM,
                         actor_id="orchestrator", project_id=project.id, entity_type="Job", entity_id=job.id,
                         details={"job_type": job_type.value, "blocked": True, "reason": str(exc)})
            session.commit()
            return JobStatus.FAILED
        except Exception as exc:
            session.rollback()
            return _handle_failure(services, ctx, job_id, exc)
        job.status, job.finished_at = JobStatus.SUCCEEDED, utcnow()
        record_audit(session, action=AuditAction.JOB_SUCCEEDED, actor_type=ActorType.SYSTEM,
                     actor_id="orchestrator", project_id=project.id, entity_type="Job", entity_id=job.id,
                     details={"job_type": job_type.value, "result": job.result})
        session.flush()  # the finished job must not count as active for the follow-up
        scheduled = (job.result or {}).get("next_job")
        follow_up = JobType(scheduled) if scheduled else CHAINED_JOBS.get(job_type)
        if follow_up is not None and project.state not in {ProjectState.CANCELLED, ProjectState.CLOSED}:
            jobs.enqueue(session, project, follow_up, trigger=f"after-{job.id}", requested_by="orchestrator",
                         max_attempts=services.settings.job_max_attempts, actor_type=ActorType.SYSTEM,
                         payload=(job.result or {}).get("next_payload") if scheduled else None)
        session.commit()
        return JobStatus.SUCCEEDED
    finally:
        session.close()


def _handle_failure(services: Services, ctx: StageContext, job_id: str, exc: Exception) -> str:
    message = f"{type(exc).__name__}: {exc}"[:4000]
    with session_scope(services.session_factory) as session:
        ctx.replay_records(session)
        job = session.get(Job, job_id)
        project = session.get(Project, job.project_id)
        if isinstance(exc, JobCancelled):
            job.status, job.finished_at, job.last_error = JobStatus.CANCELLED, utcnow(), message
            return JobStatus.CANCELLED
        job.last_error = message
        if isinstance(exc, TRANSIENT_ERRORS) and job.attempts < job.max_attempts:
            delay = services.settings.job_retry_base_seconds * (2 ** (job.attempts - 1))
            job.status, job.available_at, job.locked_by = JobStatus.QUEUED, utcnow() + timedelta(seconds=delay), None
            session.add(ProjectEvent(project_id=project.id, job_id=job.id, stage=job.job_type, kind="warning",
                                     message=f"Model temporarily unavailable; retrying in {delay:.0f}s", data={}))
            record_audit(session, action=AuditAction.JOB_RETRY_SCHEDULED, actor_type=ActorType.SYSTEM,
                         actor_id="orchestrator", project_id=project.id, entity_type="Job", entity_id=job.id,
                         details={"attempt": job.attempts, "delay_seconds": delay, "error": message})
            return JobStatus.QUEUED
        job.status, job.finished_at = JobStatus.FAILED, utcnow()
        logger.exception("job %s failed", job_id, exc_info=exc)
        session.add(ProjectEvent(project_id=project.id, job_id=job.id, stage=job.job_type, kind="error",
                                 message=f"Failed: {message}"[:2000], data={}))
        record_audit(session, action=AuditAction.JOB_FAILED, actor_type=ActorType.SYSTEM, actor_id="orchestrator",
                     project_id=project.id, entity_type="Job", entity_id=job.id,
                     details={"job_type": job.job_type, "attempts": job.attempts, "error": message})
        try:
            _escalate(session, project, ProjectState.FAILED, message, job.job_type)
        except InvalidTransition:  # pragma: no cover
            pass
        return JobStatus.FAILED


def run_next(services: Services, worker_id: str, *, project_id: str | None = None,
             ignore_schedule: bool = False) -> str | None:
    """Claim and execute one job. Returns the job id, or None if the queue is empty."""
    with session_scope(services.session_factory) as session:
        job = jobs.claim_next(session, worker_id, project_id=project_id, ignore_schedule=ignore_schedule)
        job_id = job.id if job else None
    if job_id is None:
        return None
    execute_job(services, job_id)
    return job_id


def drain(services: Services, project_id: str, *, max_jobs: int = 20) -> int:
    """Execute queued jobs for one project synchronously (inline mode and tests)."""
    executed = 0
    while executed < max_jobs and run_next(services, "inline", project_id=project_id, ignore_schedule=True):
        executed += 1
    return executed
