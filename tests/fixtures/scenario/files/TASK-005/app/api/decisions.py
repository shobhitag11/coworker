"""Approval decision API (US-004)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.requests import to_out
from app.database import get_db
from app.identity import Identity, api_identity
from app.schemas import DecisionIn, RequestOut
from app.services import approvals
from app.services import requests as request_service

router = APIRouter(prefix="/api/requests", tags=["decisions"])

Db = Annotated[Session, Depends(get_db)]
Caller = Annotated[Identity, Depends(api_identity)]


@router.post("/{reference}/decision", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def decide(reference: str, body: DecisionIn, db: Db, caller: Caller) -> RequestOut:
    """Approve or reject a routed request. Requires the approver role and a reason."""
    request = request_service.get_by_reference(db, reference)
    approvals.decide(db, request, caller, body.decision, body.reason)
    return to_out(request)
