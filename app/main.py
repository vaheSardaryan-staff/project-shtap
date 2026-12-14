"""FastAPI application factory."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.routers import alerts, auth, bookings, events, knowledge, ops, staff, telegram, triage
from app.container import Services, build_services, start_services, stop_services
from app.core import logsafety
from app.core.config import Settings
from app.core.middleware import RequestContextMiddleware

log = logging.getLogger("app")

_API_ROUTERS = (auth.router, triage.router, bookings.router, alerts.router, staff.router,
                events.router, knowledge.router, ops.router, telegram.router)
# Paths the SPA fallback must never swallow.
_RESERVED_PREFIXES = ("api/", "docs", "redoc", "openapi.json", "health")


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings()
    settings.validate()
    logging.basicConfig(level=settings.log_level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logsafety.install()          # the Telegram bot token is part of request URLs: never let it reach a log

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        svc: Services = app.state.services
        await start_services(svc)
        log.info("started: env=%s db=%s kb=%s", settings.env,
                 settings.database_url.split("://")[0], svc.kb.versions)
        yield
        await stop_services(svc)

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "Trilingual (Armenian · Russian · English) symptom triage engine built on a SNOMED CT "
            "knowledge layer with explainable rule inference, plus a priority router that "
            "intercepts high-urgency bookings and alerts on-duty staff.\n\n"
            "**Staff endpoints** need a bearer token from `POST /api/v1/auth/login`."
        ),
        lifespan=lifespan,
    )
    app.state.services = build_services(settings)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Request-ID"])
    app.add_middleware(RequestContextMiddleware)
    for router in _API_ROUTERS:
        app.include_router(router, prefix=settings.api_prefix)

    @app.get("/health", tags=["ops"], summary="Liveness and readiness (database reachable)")
    async def health() -> JSONResponse:
        svc: Services = app.state.services
        body: Dict[str, Any] = {
            "status": "ok", "version": settings.version,
            "versions": {**svc.kb.versions, "semantic_backend": svc.triage.semantic_backend},
            "concepts": len(svc.kb.ontology), "rules": len(svc.kb.rules.rules),
            "lexicon_matchers": len(svc.kb.lexicon.matchers),
            "live_subscribers": svc.bus.subscriber_count,
        }
        try:
            async with svc.db.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            body["database"] = "ok"
        except Exception as exc:  # pragma: no cover - exercised only when the DB is down
            log.error("health check: database unavailable: %s", exc)
            body.update(status="degraded", database="unavailable")
            return JSONResponse(body, status_code=503)
        return JSONResponse(body)

    _mount_frontend(app, settings)
    return app


def _mount_frontend(app: FastAPI, settings: Settings) -> None:
    """Serve the built React app (``frontend/dist``) with client-side routing fallback."""
    dist = settings.frontend_dist
    index = dist / "index.html"
    if not index.is_file():
        @app.get("/", include_in_schema=False)
        async def no_frontend() -> JSONResponse:
            return JSONResponse({"message": "API is running. Frontend not built: "
                                            "run `make frontend` (or use the Vite dev server).",
                                 "docs": "/docs"})
        return

    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        if path.startswith(_RESERVED_PREFIXES):
            raise HTTPException(404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


app = create_app()
