"""Audit recording for request state changes and decisions."""

from sqlalchemy.orm import Session

from app.models import AuditRecord, DataRequest


def record(session: Session, request: DataRequest, *, actor: str, action: str, from_status: str | None,
           to_status: str | None, details: str | None = None) -> AuditRecord:
    """Append an audit record (actor, action, timestamp, status transition)."""
    entry = AuditRecord(request_id=request.id, actor=actor, action=action, from_status=from_status,
                        to_status=to_status, details=details)
    session.add(entry)
    return entry
