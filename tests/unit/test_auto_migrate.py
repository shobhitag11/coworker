"""A new local database gets its tables when the services start, with no separate migration step."""

from __future__ import annotations

from sqlalchemy import select

from coworker_core.db import User
from coworker_core.settings import Settings
from coworker_orchestrator.bootstrap import build_services


def test_starting_the_services_creates_the_tables_of_a_new_database(tmp_path):
    settings = Settings(environment="test", database_url=f"sqlite:///{tmp_path / 'fresh' / 'coworker.db'}",
                        data_dir=tmp_path / "var", jwt_secret="test-secret-" + "x" * 32)
    services = build_services(settings)
    with services.session_factory() as session:
        assert session.scalars(select(User)).all() == []  # "no such table: users" before this fix
    build_services(settings)  # starting again (the worker after the API) is harmless
