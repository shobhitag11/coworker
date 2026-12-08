"""Data request API (US-001, US-002)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity import Identity, api_identity, require_role
from app.models import DataRequest
from app.schemas import RequestFields, RequestOut
from app.services import requests as service

router = APIRouter(prefix="/api/requests", tags=["requests"])

Db = Annotated[Session, Depends(get_db)]
Caller = Annotated[Identity, Depends(api_identity)]


def to_out(request: DataRequest) -> RequestOut:
    out = RequestOut.model_validate(request)
    out.missing_fields = service.missing_fields(request)
    return out


@router.post("", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def submit_request(fields: RequestFields, db: Db, caller: Caller) -> RequestOut:
    """Submit a data request. Incomplete requests are kept in clarification."""
    require_role(caller, "requester")
    return to_out(service.submit(db, caller.user, fields))


@router.get("", response_model=list[RequestOut])
def list_requests(db: Db, caller: Caller, urgency: str | None = None) -> list[RequestOut]:
    """Requests visible to the caller, optionally filtered by urgency (low, normal, high)."""
    items = service.visible_requests(db, caller.user, caller.role)
    if urgency is not None:
        items = [r for r in items if r.urgency == urgency]
    return [to_out(r) for r in items]


@router.get("/{reference}", response_model=RequestOut)
def get_request(reference: str, db: Db, caller: Caller) -> RequestOut:
    request = service.get_by_reference(db, reference)
    if not service.can_view(request, caller.user, caller.role):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "request not found")
    return to_out(request)


@router.patch("/{reference}", response_model=RequestOut)
def supply_details(reference: str, fields: RequestFields, db: Db, caller: Caller) -> RequestOut:
    """Supply missing details for a request awaiting clarification."""
    require_role(caller, "requester")
    request = service.get_by_reference(db, reference)
    return to_out(service.supply_details(db, request, caller.user, fields))
