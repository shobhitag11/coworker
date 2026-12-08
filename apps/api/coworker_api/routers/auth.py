"""Authentication endpoints (development identity provider)."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import User
from coworker_identity import issue_token, load_directory
from coworker_orchestrator.context import Services

from ..deps import current_user, get_services, get_session
from ..schemas import DevLoginRequest, LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _require_dev(services: Services) -> None:
    if services.settings.auth_mode != "dev" or services.settings.environment == "production":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "development sign-in is disabled")


def _password_of(email: str) -> str | None:
    return next((u.get("password") for u in load_directory() if u["email"] == email), None)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, services: Services = Depends(get_services),
          session: Session = Depends(get_session)) -> TokenResponse:
    """Sign in with email and password (the demo account is demo@ey.com / demo)."""
    _require_dev(services)
    email = body.email.strip().lower()
    expected = _password_of(email)
    user = session.scalar(select(User).where(User.email == email))
    if expected is None or not hmac.compare_digest(expected.encode(), body.password.encode()) or user is None \
            or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong email or password")
    return _token(user, services, session)


def _token(user: User, services: Services, session: Session) -> TokenResponse:
    record_audit(session, action=AuditAction.AUTH_LOGIN, actor_type=ActorType.USER, actor_id=user.id,
                 entity_type="User", entity_id=user.id, details={"mode": "dev"})
    session.commit()
    secret = services.settings.jwt_secret.get_secret_value()  # type: ignore[union-attr]
    return TokenResponse(access_token=issue_token(user.id, secret, services.settings.jwt_ttl_minutes))


@router.post("/dev-login", response_model=TokenResponse)
def dev_login(body: DevLoginRequest, services: Services = Depends(get_services),
              session: Session = Depends(get_session)) -> TokenResponse:
    """Passwordless sign-in for the synthetic test identities (accounts that have a password must use /login)."""
    _require_dev(services)
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is not None and _password_of(user.email) is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "this account needs its password")
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown development identity")
    return _token(user, services, session)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user
