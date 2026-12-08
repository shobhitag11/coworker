"""The project chat: talk to the assistant, which looks at the app and opens fixes for the team."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from coworker_core.db import Project
from coworker_orchestrator import assistant, tickets
from coworker_orchestrator.context import Services

from ..deps import ProjectAccess, get_services, get_session, project_access

router = APIRouter(prefix="/api/projects/{project_id}/chat", tags=["chat"])


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class TicketOut(BaseModel):
    key: str
    title: str
    status: str


class EntryOut(BaseModel):
    id: str
    role: str
    author: str
    content: str
    ticket: TicketOut | None = None
    created_at: datetime


class ChatOut(BaseModel):
    entries: list[EntryOut]
    busy: bool


def _chat(session: Session, project: Project) -> ChatOut:
    out = []
    for entry in assistant.entries(session, project.id):
        ticket = tickets.get_ticket(session, project.id, entry.ticket_key) if entry.ticket_key else None
        out.append(EntryOut(id=entry.id, role=entry.role, author=entry.author, content=entry.content,
                            created_at=entry.created_at,
                            ticket=TicketOut(key=ticket.key, title=ticket.title, status=ticket.status) if ticket else None))
    return ChatOut(entries=out, busy=assistant.is_busy(session, project.id))


@router.get("", response_model=ChatOut)
def read_chat(access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session)) -> ChatOut:
    return _chat(session, access.project)


@router.post("", response_model=ChatOut)
def send(body: MessageIn, access: ProjectAccess = Depends(project_access), session: Session = Depends(get_session),
         services: Services = Depends(get_services)) -> ChatOut:
    """Add a message; the assistant answers in the background (poll ``GET`` to follow what it does)."""
    if assistant.is_busy(session, access.project.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "the assistant is still answering the previous message")
    assistant.add_entry(session, access.project, "user", body.message, author=access.user.display_name)
    if not assistant.start_reply(services, access.project.id, access.user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "the assistant is still answering the previous message")
    session.expire_all()
    return _chat(session, access.project)
