"""Team memory: lessons learned from fixing problems, recalled by later work.

Plain functions over the ``lessons`` table. A lesson is written only after a fix was *verified* (the problem it describes
disappeared in the next test round). Before an agent fixes something or implements a task, the most relevant lessons are
looked up by word overlap and added to its prompt. Nothing here talks to a model.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_core.db import Lesson

MIN_RELEVANCE = 0.06  # word overlap below this is noise
DUPLICATE_OVERLAP = 0.6  # a new lesson this similar to an existing one confirms it instead of adding a copy
_STOP = frozenset("that this with from have been were when then than into only also should would could their there "
                  "which about after before while where error failed failure expected assert line file".split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]{4,}", text.lower()) if w not in _STOP}


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _lesson_words(lesson: Lesson) -> set[str]:
    return _words(f"{lesson.symptom} {lesson.fix}")


def learn(session: Session, *, capability: str, project_key: str, symptom: str, fix: str,
          failed_attempts: list[str] | None = None) -> Lesson:
    """Remember that ``fix`` resolved ``symptom``. A near-identical lesson is confirmed rather than duplicated."""
    new_words = _words(f"{symptom} {fix}")
    for existing in session.scalars(select(Lesson).where(Lesson.capability == capability)):
        if _overlap(new_words, _lesson_words(existing)) >= DUPLICATE_OVERLAP:
            existing.times_helped += 1
            return existing
    lesson = Lesson(capability=capability, source_project=project_key, symptom=symptom.strip()[:800],
                    fix=fix.strip()[:800], failed_attempts=[a[:300] for a in (failed_attempts or [])][:5])
    session.add(lesson)
    session.flush()
    return lesson


def recall(session: Session, *, capability: str, query: str, limit: int = 3) -> list[Lesson]:
    """The lessons most relevant to ``query`` (pinned and proven ones rank higher); counts them as used."""
    wanted = _words(query)
    scored = []
    for lesson in session.scalars(select(Lesson).where(Lesson.capability == capability, Lesson.disabled.is_(False))):
        relevance = _overlap(wanted, _lesson_words(lesson))
        if relevance < MIN_RELEVANCE and not lesson.pinned:
            continue
        scored.append((relevance + (0.2 if lesson.pinned else 0) + 0.02 * min(lesson.times_helped, 5), lesson))
    chosen = [lesson for _, lesson in sorted(scored, key=lambda pair: pair[0], reverse=True)[:limit]]
    for lesson in chosen:
        lesson.times_used += 1
    return chosen


def mark_helped(lessons: list[Lesson]) -> None:
    """These lessons were recalled for a fix that then worked."""
    for lesson in lessons:
        lesson.times_helped += 1


def as_prompt(lessons: list[Lesson]) -> str:
    """The recalled lessons as a block to add to a prompt (empty when there are none)."""
    if not lessons:
        return ""
    lines = ["Lessons from earlier builds that may apply (verified fixes; adapt, do not copy blindly):"]
    for lesson in lessons:
        lines.append(f"- Problem: {lesson.symptom}\n  What fixed it: {lesson.fix}")
        if lesson.failed_attempts:
            lines.append("  Did not work: " + "; ".join(lesson.failed_attempts[:3]))
    return "\n".join(lines)
