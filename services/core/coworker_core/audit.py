"""Append-only audit recording."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType

from .db import AuditEvent
from .security import redact_secrets


def _sanitize(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)[:4000]
    if isinstance(value, dict):
        return {k: _sanitize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize(v) for v in value[:200]]
    return value


def record_audit(
    session: Session,
    *,
    action: str,
    actor_type: ActorType | str,
    actor_id: str,
    project_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        project_id=project_id,
        actor_type=str(actor_type),
        actor_id=actor_id,
        action=str(action),
        entity_type=entity_type,
        entity_id=entity_id,
        details=_sanitize(details or {}),
    )
    session.add(event)
    return event
