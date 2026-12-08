"""Server-rendered pages for submission, list/detail, clarification and approval.

The browser identity is held in a SameSite=Strict cookie set on the identity
page (development-only demo identity; see app/identity.py).
"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity import ROLES, Identity, parse_identity
from app.schemas import RequestFields
from app.seed import CATEGORIES
from app.services import approvals
from app.services import requests as service

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
COOKIE = "demo_identity"
FIELDS = ("title", "business_purpose", "data_subject", "category", "geography", "date_range_start",
          "date_range_end", "granularity", "urgency", "requested_format")

Db = Annotated[Session, Depends(get_db)]


def browser_identity(request: Request) -> Identity | None:
    raw = request.cookies.get(COOKIE, "")
    user, _, role = raw.partition("|")
    try:
        return parse_identity(user or None, role or None)
    except HTTPException:
        return None


def _page(request: Request, template: str, identity: Identity | None, status_code: int = 200, **context):
    return templates.TemplateResponse(request, template, {"identity": identity, "categories": CATEGORIES,
                                                          **context}, status_code=status_code)


def _fields(form: dict[str, str], only_present: bool = False) -> RequestFields:
    cleaned = {}
    for name in FIELDS:
        value = (form.get(name) or "").strip()
        if value:
            cleaned[name] = value
        elif not only_present:
            cleaned[name] = None
    return RequestFields(**cleaned)


def _error_text(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return str(exc.detail)
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
    return "the request could not be processed"


@router.get("/", response_class=HTMLResponse)
def home() -> Response:
    return RedirectResponse("/requests", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/identity", response_class=HTMLResponse)
def identity_page(request: Request) -> Response:
    return _page(request, "identity.html", browser_identity(request), roles=ROLES)


@router.post("/identity")
def set_identity(user: Annotated[str, Form()], role: Annotated[str, Form()]) -> Response:
    parse_identity(user, role)
    response = RedirectResponse("/requests", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(COOKIE, f"{user.strip().lower()}|{role}", httponly=True, samesite="strict")
    return response


@router.get("/requests", response_class=HTMLResponse)
def list_page(request: Request, db: Db) -> Response:
    identity = browser_identity(request)
    if identity is None:
        return RedirectResponse("/identity", status_code=status.HTTP_303_SEE_OTHER)
    items = service.visible_requests(db, identity.user, identity.role)
    return _page(request, "list.html", identity, items=items)


@router.get("/requests/new", response_class=HTMLResponse)
def new_page(request: Request) -> Response:
    identity = browser_identity(request)
    if identity is None:
        return RedirectResponse("/identity", status_code=status.HTTP_303_SEE_OTHER)
    return _page(request, "new.html", identity, form={}, error=None)


@router.post("/requests/new", response_class=HTMLResponse)
async def submit_page(request: Request, db: Db) -> Response:
    identity = browser_identity(request)
    if identity is None or identity.role != "requester":
        return _page(request, "new.html", identity, status_code=403, form={},
                     error="Only a requester can submit requests.")
    form = {k: str(v) for k, v in (await request.form()).items()}
    try:
        created = service.submit(db, identity.user, _fields(form))
    except (HTTPException, ValidationError) as exc:
        db.rollback()
        return _page(request, "new.html", identity, status_code=422, form=form, error=_error_text(exc))
    return RedirectResponse(f"/requests/{created.reference}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/requests/{reference}", response_class=HTMLResponse)
def detail_page(request: Request, reference: str, db: Db) -> Response:
    identity = browser_identity(request)
    if identity is None:
        return RedirectResponse("/identity", status_code=status.HTTP_303_SEE_OTHER)
    item = service.get_by_reference(db, reference)
    if not service.can_view(item, identity.user, identity.role):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "request not found")
    return _page(request, "detail.html", identity, item=item, missing=service.missing_fields(item), error=None)


@router.post("/requests/{reference}/details", response_class=HTMLResponse)
async def details_page(request: Request, reference: str, db: Db) -> Response:
    identity = browser_identity(request)
    item = service.get_by_reference(db, reference)
    form = {k: str(v) for k, v in (await request.form()).items()}
    try:
        if identity is None or identity.role != "requester":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "only the requester can supply details")
        service.supply_details(db, item, identity.user, _fields(form, only_present=True))
    except (HTTPException, ValidationError) as exc:
        db.rollback()
        return _page(request, "detail.html", identity, status_code=422, item=item,
                     missing=service.missing_fields(item), error=_error_text(exc))
    return RedirectResponse(f"/requests/{reference}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/requests/{reference}/decision", response_class=HTMLResponse)
def decision_page(request: Request, reference: str, db: Db, decision: Annotated[str, Form()],
                  reason: Annotated[str, Form()] = "") -> Response:
    identity = browser_identity(request)
    item = service.get_by_reference(db, reference)
    try:
        if identity is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "choose an identity first")
        approvals.decide(db, item, identity, decision, reason)
    except HTTPException as exc:
        db.rollback()
        return _page(request, "detail.html", identity, status_code=exc.status_code, item=item,
                     missing=service.missing_fields(item), error=_error_text(exc))
    return RedirectResponse(f"/requests/{reference}", status_code=status.HTTP_303_SEE_OTHER)
