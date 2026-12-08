"""Application factory."""

from fastapi import FastAPI

from app.api import decisions as decisions_api
from app.api import requests as requests_api
from app.config import get_settings
from app.database import build_session_factory
from app.seed import seed_routing_rules


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Data Request Management", version="0.1.0")
    app.state.session_factory = build_session_factory(settings.database_url)
    with app.state.session_factory() as session:
        seed_routing_rules(session)

    app.include_router(requests_api.router)
    app.include_router(decisions_api.router)

    @app.get("/health", tags=["operations"])
    @app.get("/api/health", tags=["operations"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
