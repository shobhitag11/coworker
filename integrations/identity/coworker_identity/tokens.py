"""Signed access tokens (HS256 JWT).

The signing secret comes from ``COWORKER_JWT_SECRET`` and is never logged.
Tokens carry only the user id; roles are always read from the database so a
revoked role takes effect immediately.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt

ISSUER = "ey-digital-coworker"
AUDIENCE = "coworker-api"


class InvalidToken(Exception):
    pass


def issue_token(user_id: str, secret: str, ttl_minutes: int) -> str:
    now = datetime.now(UTC)
    payload = {"sub": user_id, "iss": ISSUER, "aud": AUDIENCE, "iat": now,
               "exp": now + timedelta(minutes=ttl_minutes)}
    return jwt.encode(payload, secret, algorithm="HS256")


def verify_token(token: str, secret: str) -> str:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                             options={"require": ["sub", "exp", "iat"]})
    except jwt.PyJWTError as exc:
        raise InvalidToken(str(exc)) from exc
    return str(payload["sub"])
