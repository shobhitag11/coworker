"""Development identity provider.

Enterprise SSO is an open decision (README section 16) and complex identity
federation is out of scope for the pilot (README 3.4). Until the approved
identity provider is integrated, development environments use a fixed
directory of synthetic users defined in ``infra/environments/dev-users.yaml``.
The demo account has a password (see the yaml file); the other identities are for automated tests. This provider is
only enabled when ``COWORKER_AUTH_MODE=dev`` and refuses to run when
``COWORKER_ENVIRONMENT=production``.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from coworker_contracts.enums import ProjectRole
from coworker_core.db import Project, ProjectMember, User
from coworker_core.settings import REPO_ROOT

DEV_USERS_FILE = REPO_ROOT / "infra" / "environments" / "dev-users.yaml"


class DevIdentityDisabled(RuntimeError):
    pass


def load_directory(path: Path = DEV_USERS_FILE) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["users"]


def ensure_dev_users(session: Session, environment: str, path: Path = DEV_USERS_FILE) -> list[User]:
    if environment == "production":
        raise DevIdentityDisabled("the development identity provider cannot be used in production")
    users = []
    for entry in load_directory(path):
        user = session.scalar(select(User).where(User.email == entry["email"]))
        if user is None:
            user = User(email=entry["email"], display_name=entry["display_name"],
                        is_admin=bool(entry.get("is_admin", False)))
            session.add(user)
        users.append(user)
        session.flush()
        if entry.get("member_of_all_projects"):
            _join_every_project(session, user)
    session.flush()
    return users


def _join_every_project(session: Session, user: User) -> None:
    """Give ``user`` every project role on every project, so one demo account can do everything."""
    held = set(session.execute(select(ProjectMember.project_id, ProjectMember.role)
                               .where(ProjectMember.user_id == user.id)).all())
    for project_id in session.scalars(select(Project.id)):
        for role in ProjectRole:
            if (project_id, role.value) not in held:
                session.add(ProjectMember(project_id=project_id, user_id=user.id, role=role.value))
