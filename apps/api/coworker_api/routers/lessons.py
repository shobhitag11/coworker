"""The team's memory: lessons learned from verified fixes, and whether the team needs fewer rework rounds over time."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_contracts.enums import JobStatus, JobType
from coworker_core.db import Job, Lesson, Project, User

from ..deps import current_user, get_session

router = APIRouter(prefix="/api/lessons", tags=["team memory"])


class LessonOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    capability: str
    source_project: str
    symptom: str
    fix: str
    failed_attempts: list[str]
    times_used: int
    times_helped: int
    pinned: bool
    disabled: bool
    created_at: datetime


class LessonPatch(BaseModel):
    pinned: bool | None = None
    disabled: bool | None = None


@router.get("", response_model=list[LessonOut])
def list_lessons(capability: str | None = None, session: Session = Depends(get_session),
                 _user: User = Depends(current_user)) -> list[Lesson]:
    query = select(Lesson).order_by(Lesson.pinned.desc(), Lesson.times_helped.desc(), Lesson.created_at.desc())
    if capability:
        query = query.where(Lesson.capability == capability)
    return list(session.scalars(query))


@router.get("/summary")
def summary(session: Session = Depends(get_session), _user: User = Depends(current_user)) -> dict:
    """Totals, and the rework rounds each finished build needed (oldest first) to show whether the team improves."""
    lessons = list(session.scalars(select(Lesson)))
    latest: dict[str, tuple[datetime, int]] = {}
    for job in session.scalars(select(Job).where(Job.job_type == JobType.QA, Job.status == JobStatus.SUCCEEDED)
                               .order_by(Job.created_at)):
        latest[job.project_id] = (job.created_at, max(int((job.result or {}).get("iterations", 1)) - 1, 0))
    keys = {p.id: p.key for p in session.scalars(select(Project).where(Project.id.in_(list(latest))))} if latest else {}
    builds = [{"project": keys.get(pid, pid[:8]), "rework_rounds": rounds}
              for pid, (_, rounds) in sorted(latest.items(), key=lambda item: item[1][0])][-12:]
    return {
        "total": len(lessons), "pinned": sum(x.pinned for x in lessons), "helped": sum(x.times_helped for x in lessons),
        "by_capability": {c: sum(1 for x in lessons if x.capability == c) for c in sorted({x.capability for x in lessons})},
        "builds": builds,
    }


@router.patch("/{lesson_id}", response_model=LessonOut)
def update_lesson(lesson_id: str, body: LessonPatch, session: Session = Depends(get_session),
                  _user: User = Depends(current_user)) -> Lesson:
    lesson = session.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "lesson not found")
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(lesson, name, value)
    session.commit()
    return lesson


@router.delete("/{lesson_id}", status_code=204)
def delete_lesson(lesson_id: str, session: Session = Depends(get_session), user: User = Depends(current_user)) -> None:
    if not user.is_admin:
        raise HTTPException(403, "only an administrator can delete a lesson; pin or disable it instead")
    lesson = session.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "lesson not found")
    session.delete(lesson)
    session.commit()
