"""FastAPI application factory: ``uvicorn coworker_api.main:create_app --factory``."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from coworker_core.catalogue import load_catalogue
from coworker_core.db import session_scope
from coworker_execution.sandbox import SandboxUnavailable
from coworker_identity import ensure_dev_users
from coworker_model_gateway import provider_status
from coworker_orchestrator.bootstrap import build_services
from coworker_orchestrator.commands import CommandError
from coworker_orchestrator.context import Services

from .routers import activity, approvals, artefacts, auth, builds, chat, knowledge, lessons, projects, tickets

logger = logging.getLogger("coworker.api")


def create_app(services: Services | None = None) -> FastAPI:
    services = services or build_services()
    app = FastAPI(
        title="EY Digital Co-worker API",
        version="0.1.0",
        description="Governed software-delivery co-worker: projects, artefacts, approvals and audit.",
    )
    app.state.services = services

    if services.settings.auth_mode == "dev":
        with session_scope(services.session_factory) as session:
            ensure_dev_users(session, services.settings.environment)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=services.settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        response.headers["x-content-type-options"] = "nosniff"
        return response

    @app.exception_handler(CommandError)
    async def command_error(_request: Request, exc: CommandError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    @app.get("/api/health", tags=["operations"])
    def health() -> dict:
        check = getattr(services.sandbox, "ensure_available", None)
        problem = None
        if check is not None:
            try:
                check()
            except SandboxUnavailable as exc:
                problem = str(exc)
        builder = {"ready": problem is None, "problem": problem}
        return {"status": "ok", "model": provider_status(services.settings), "builder": builder}

    @app.get("/api/catalogue", tags=["knowledge"])
    def catalogue() -> dict:
        data = load_catalogue()
        return {"version": data.version, "entries": list(data.entries.values()),
                "scaffold_templates": list(data.scaffold_templates.values())}

    for module in (auth, builds, chat, projects, knowledge, artefacts, approvals, activity, tickets, lessons):
        app.include_router(module.router)
    return app
