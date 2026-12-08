"""Database-backed job queue.

* One active (QUEUED or RUNNING) job per project keeps the workflow strictly
  sequential and the project state consistent.
* ``idempotency_key`` is unique: re-submitting the same trigger returns the
  existing job instead of creating a duplicate (README 5.4, "Make actions
  idempotent where possible").
* Claiming uses ``SELECT ... FOR UPDATE SKIP LOCKED`` on PostgreSQL so that
  several workers can run safely.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType, JobStatus, JobType
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Job, Project, utcnow

ACTIVE_STATUSES = (JobStatus.QUEUED.value, JobStatus.RUNNING.value)


class ActiveJobExists(RuntimeError):
    pass


def active_job(session: Session, project_id: str) -> Job | None:
    return session.scalar(
        select(Job).where(Job.project_id == project_id, Job.status.in_(ACTIVE_STATUSES)).limit(1)
    )


def enqueue(
    session: Session,
    project: Project,
    job_type: JobType,
    *,
    trigger: str,
    requested_by: str,
    max_attempts: int,
    payload: dict[str, Any] | None = None,
    actor_type: ActorType = ActorType.USER,
) -> Job:
    key = f"{project.id}:{job_type.value}:{trigger}"
    existing = session.scalar(select(Job).where(Job.idempotency_key == key))
    if existing is not None:
        return existing
    running = active_job(session, project.id)
    if running is not None:
        raise ActiveJobExists(f"project already has an active {running.job_type} job")
    job = Job(project_id=project.id, job_type=job_type.value, payload=payload or {}, status=JobStatus.QUEUED,
              max_attempts=max_attempts, idempotency_key=key, requested_by=requested_by)
    session.add(job)
    session.flush()
    record_audit(session, action=AuditAction.JOB_ENQUEUED, actor_type=actor_type, actor_id=requested_by,
                 project_id=project.id, entity_type="Job", entity_id=job.id,
                 details={"job_type": job_type.value, "trigger": trigger})
    return job


def claim_next(session: Session, worker_id: str, *, project_id: str | None = None,
               ignore_schedule: bool = False) -> Job | None:
    query = (
        select(Job)
        .join(Project, Project.id == Job.project_id)
        .where(Job.status == JobStatus.QUEUED, Project.paused.is_(False))
        .order_by(Job.created_at)
        .limit(1)
    )
    if not ignore_schedule:
        query = query.where(Job.available_at <= utcnow())
    if project_id:
        query = query.where(Job.project_id == project_id)
    if session.get_bind().dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True, of=Job)
    job = session.scalar(query)
    if job is None:
        return None
    job.status = JobStatus.RUNNING
    job.attempts += 1
    job.locked_by = worker_id
    job.locked_at = utcnow()
    job.started_at = job.started_at or utcnow()
    return job


def recover_stale(session: Session, older_than: timedelta) -> int:
    """Return RUNNING jobs whose worker disappeared to the queue."""
    cutoff = utcnow() - older_than
    stale = list(session.scalars(select(Job).where(Job.status == JobStatus.RUNNING, Job.locked_at < cutoff)))
    for job in stale:
        job.status = JobStatus.QUEUED
        job.locked_by = None
        job.last_error = "worker lease expired; re-queued"
    return len(stale)
