"""Construct the service container from settings."""

from __future__ import annotations

from coworker_core.db import build_engine, build_session_factory
from coworker_core.db.migrate import upgrade_database
from coworker_core.object_store import LocalObjectStore
from coworker_core.settings import Settings, get_settings
from coworker_execution import build_sandbox
from coworker_execution.preview import PreviewManager
from coworker_model_gateway import build_gateway

from .context import Services


def build_services(settings: Settings | None = None) -> Services:
    settings = settings or get_settings()
    for directory in (settings.object_store_dir, settings.repositories_dir, settings.workspaces_dir,
                      settings.previews_dir):
        directory.mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite"):  # a local database creates its own tables; PostgreSQL is migrated explicitly
        upgrade_database(settings.database_url)
    engine = build_engine(settings.database_url)
    return Services(
        settings=settings,
        session_factory=build_session_factory(engine),
        gateway=build_gateway(settings),
        sandbox=build_sandbox(settings),
        object_store=LocalObjectStore(settings.object_store_dir),
        preview=PreviewManager(settings.toolchain_dir, settings.previews_dir),
    )
