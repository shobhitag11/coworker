"""Bring the database schema up to date (what ``alembic upgrade head`` does), from code."""

from __future__ import annotations

import time

from alembic import command
from alembic.config import Config

from ..settings import REPO_ROOT

ALEMBIC_INI = REPO_ROOT / "apps" / "api" / "alembic.ini"


def upgrade_database(url: str) -> None:
    """Create or upgrade the tables of the database at ``url``. Safe to repeat.

    The API and the worker may start at the same moment on a new SQLite file; if one of them loses the race the
    other has already created the tables, so a second attempt succeeds."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = url
    for attempt in (1, 2):
        try:
            command.upgrade(config, "head")
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1.5)
