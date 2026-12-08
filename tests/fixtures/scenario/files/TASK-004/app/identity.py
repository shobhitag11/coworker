"""Demo identity for the pilot (catalogue entry ``header-demo-identity``).

Enterprise identity federation is out of scope for the pilot (README 3.4).
API callers identify themselves with the ``X-User`` and ``X-Role`` headers.
This is a development-only mechanism and must be replaced by the approved
identity provider before any shared deployment.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Header, HTTPException, status

ROLES = ("requester", "data_owner", "approver", "administrator", "auditor")


@dataclass(frozen=True)
class Identity:
    user: str
    role: str


def parse_identity(user: str | None, role: str | None) -> Identity:
    if not user or not role:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "X-User and X-Role headers are required")
    if role not in ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"unknown role '{role}'")
    return Identity(user=user.strip().lower(), role=role)


def api_identity(
    x_user: Annotated[str | None, Header()] = None,
    x_role: Annotated[str | None, Header()] = None,
) -> Identity:
    return parse_identity(x_user, x_role)


def require_role(identity: Identity, *roles: str) -> None:
    if identity.role not in roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"this action requires role: {', '.join(roles)}")
