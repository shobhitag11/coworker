"""Request submission, completeness validation and clarification (US-001, US-002)."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataRequest, RequestStatus
from app.schemas import MissingField, RequestFields
from app.seed import CATEGORIES
from app.services import audit, routing

#: Required fields and the explanation shown when one is missing.
REQUIRED_FIELDS: dict[str, str] = {
    "title": "Give the request a short title so it can be identified in queues.",
    "business_purpose": "Explain why the data is needed and how it will be used so the approver can assess it.",
    "data_subject": "Describe what the data is about, for example half-hourly consumption.",
    "category": f"Choose a category ({', '.join(CATEGORIES)}) so the request can be routed to its data owner.",
    "date_range_start": "State the first date the data should cover.",
    "date_range_end": "State the last date the data should cover.",
    "requested_format": "Choose the format of the response: csv, xlsx or json.",
}


def missing_fields(request: DataRequest) -> list[MissingField]:
    missing = []
    for field, explanation in REQUIRED_FIELDS.items():
        value = getattr(request, field)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(MissingField(field=field, explanation=explanation))
    return missing


def _apply(request: DataRequest, fields: RequestFields) -> None:
    for name, value in fields.model_dump(exclude_unset=True).items():
        if isinstance(value, str):
            value = value.strip() or None
        if name == "urgency" and value is None:
            continue
        setattr(request, name, value)
    if request.category and request.category not in CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"category must be one of: {', '.join(CATEGORIES)}")
    if request.date_range_start and request.date_range_end and request.date_range_end < request.date_range_start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "date_range_end must not be before date_range_start")


def _evaluate(session: Session, request: DataRequest, actor: str) -> None:
    """Keep the request in clarification until complete; then route it."""
    if missing_fields(request):
        if request.status != RequestStatus.CLARIFICATION_REQUIRED:
            audit.record(session, request, actor=actor, action="clarification_required",
                         from_status=request.status, to_status=RequestStatus.CLARIFICATION_REQUIRED)
            request.status = RequestStatus.CLARIFICATION_REQUIRED
        return
    routing.route(session, request, actor)


def submit(session: Session, requester: str, fields: RequestFields) -> DataRequest:
    request = DataRequest(requester=requester, status="NEW", urgency="normal")
    _apply(request, fields)
    session.add(request)
    session.flush()
    request.reference = f"DR-{request.id:06d}"
    audit.record(session, request, actor=requester, action="submitted", from_status=None, to_status="NEW")
    _evaluate(session, request, requester)
    session.commit()
    return request


def supply_details(session: Session, request: DataRequest, requester: str, fields: RequestFields) -> DataRequest:
    if request.requester != requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only the requester can update this request")
    if request.status != RequestStatus.CLARIFICATION_REQUIRED:
        raise HTTPException(status.HTTP_409_CONFLICT, "only requests awaiting clarification can be updated")
    _apply(request, fields)
    audit.record(session, request, actor=requester, action="details_supplied", from_status=request.status,
                 to_status=request.status, details=", ".join(sorted(fields.model_dump(exclude_unset=True))))
    _evaluate(session, request, requester)
    session.commit()
    return request


def get_by_reference(session: Session, reference: str) -> DataRequest:
    request = session.scalar(select(DataRequest).where(DataRequest.reference == reference))
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "request not found")
    return request


def visible_requests(session: Session, user: str, role: str) -> list[DataRequest]:
    query = select(DataRequest).order_by(DataRequest.id.desc())
    if role == "requester":
        query = query.where(DataRequest.requester == user)
    elif role == "data_owner":
        query = query.where(DataRequest.assigned_owner == user)
    return list(session.scalars(query))


def can_view(request: DataRequest, user: str, role: str) -> bool:
    if role == "requester":
        return request.requester == user
    if role == "data_owner":
        return request.assigned_owner == user
    return True
