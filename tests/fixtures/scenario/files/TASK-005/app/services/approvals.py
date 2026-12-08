"""Approval decisions (US-004).

Only the approver role may decide; a non-empty reason is mandatory; every
decision is timestamped and written to the audit trail.
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.identity import Identity, require_role
from app.models import DataRequest, Decision, RequestStatus
from app.services import audit

DECIDABLE_STATUSES = {RequestStatus.AWAITING_APPROVAL}
OUTCOME = {"approve": RequestStatus.APPROVED, "reject": RequestStatus.REJECTED}


def decide(session: Session, request: DataRequest, identity: Identity, decision: str, reason: str) -> Decision:
    require_role(identity, "approver")
    if request.status not in DECIDABLE_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, f"a request in status {request.status} cannot be decided")
    reason = reason.strip()
    if not reason:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "a reason is required")
    if decision not in OUTCOME:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "decision must be approve or reject")
    record = Decision(request_id=request.id, decision=decision, reason=reason, decided_by=identity.user)
    session.add(record)
    previous = request.status
    request.status = OUTCOME[decision]
    audit.record(session, request, actor=identity.user, action=f"decision_{decision}", from_status=previous,
                 to_status=request.status, details=reason)
    session.commit()
    session.refresh(request)
    return record
