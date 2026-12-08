"""Request dependencies: database session, services, authentication and
project-level authorisation (README section 10: RBAC and project-level access
boundaries)."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from coworker_contracts.enums import ActorType
from coworker_contracts.events import AuditAction
from coworker_core.audit import record_audit
from coworker_core.db import Project, User
from coworker_identity import InvalidToken, verify_token
from coworker_orchestrator.commands import user_roles
from coworker_orchestrator.context import Services
from coworker_orchestrator.engine import drain

bearer = HTTPBearer(auto_error=False)


def get_services(request: Request) -> Services:
    return request.app.state.services


def get_session(services: Services = Depends(get_services)) -> Iterator[Session]:
    session = services.session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    services: Services = Depends(get_services),
    session: Session = Depends(get_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    secret = services.settings.jwt_secret.get_secret_value()  # type: ignore[union-attr]
    try:
        user_id = verify_token(credentials.credentials, secret)
    except InvalidToken as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"}) from exc
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown or inactive user")
    return user


class ProjectAccess:
    def __init__(self, project: Project, user: User, roles: set[str]) -> None:
        self.project, self.user, self.roles = project, user, roles

    def require_any(self, *roles: str) -> None:
        if not self.roles & set(roles) and not self.user.is_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"requires one of the project roles: {', '.join(roles)}")


def project_access(
    project_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> ProjectAccess:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    roles = user_roles(session, project, user)
    if not roles and not user.is_admin:
        record_audit(session, action=AuditAction.ACCESS_DENIED, actor_type=ActorType.USER, actor_id=user.id,
                     project_id=project.id, entity_type="Project", entity_id=project.id)
        session.commit()
        # 404 rather than 403 so project existence is not disclosed across boundaries.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    return ProjectAccess(project, user, roles)


def commit_and_dispatch(session: Session, services: Services, project_id: str) -> None:
    """Commit the request transaction; in inline mode, run queued jobs now."""
    session.commit()
    if services.settings.orchestrator_inline:
        drain(services, project_id)
