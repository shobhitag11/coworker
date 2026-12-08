"""Routing of complete requests to the configured data owner (US-003).

Routing uses the active rule for the request's category. A request whose
category has no active rule is placed in the administrator queue.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataRequest, RequestStatus, RoutingRule
from app.services import audit

ADMIN_QUEUE = "Administrator"


def find_rule(session: Session, category: str | None) -> RoutingRule | None:
    if not category:
        return None
    return session.scalar(
        select(RoutingRule).where(RoutingRule.category == category, RoutingRule.active.is_(True))
    )


def route(session: Session, request: DataRequest, actor: str) -> DataRequest:
    """Assign the request to an owner and queue, or to the administrator queue."""
    previous = request.status
    rule = find_rule(session, request.category)
    if rule is None:
        request.assigned_owner = None
        request.assigned_queue = ADMIN_QUEUE
        request.status = RequestStatus.ADMIN_QUEUE
        details = f"no active routing rule for category '{request.category}'"
    else:
        request.assigned_owner = rule.owner
        request.assigned_queue = rule.queue
        request.status = RequestStatus.AWAITING_APPROVAL
        details = f"routed by rule for category '{rule.category}' to {rule.owner}"
    audit.record(session, request, actor=actor, action="routed", from_status=previous,
                 to_status=request.status, details=details)
    return request
