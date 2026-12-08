"""Application factory.

All API routes are mounted under /api. When the built frontend exists
(frontend/dist), it is served at / so the backend and UI run as one service.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import models, seed
from app.api import router
from app.config import get_settings
from app.db import Base, make_session_factory


def create_app() -> FastAPI:
    settings = get_settings()
    sessions = make_session_factory(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(sessions.kw["bind"])
        with sessions() as session:
            seed.seed_if_empty(session)
            session.commit()
        yield

    app = FastAPI(title="Customer Complaint Management", version="1.0.0", lifespan=lifespan)
    app.state.sessions = sessions

    @app.get("/api/health", tags=["operations"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router, prefix="/api")
    _mount_frontend(app, settings.frontend_dist)
    return app


def _mount_frontend(app: FastAPI, dist) -> None:
    """Serve the single-page app; unknown non-API paths return index.html."""
    index = dist / "index.html"
    if not index.is_file():
        return
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(dist / "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


__all__ = ["create_app", "models"]
