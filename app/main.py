"""FastAPI application factory."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.routes import router
from app.config import Settings
from app.engine.triage_service import TriageService
from app.knowledge import KnowledgeBase, get_knowledge_base
from app.orchestration.booking import BookingService
from app.orchestration.notifications import AlertService, InboxChannel, LogChannel, WebhookChannel
from app.orchestration.router import PriorityRouter
from app.orchestration.staff import StaffRoster

STATIC_DIR = Path(__file__).parent / "static"


@dataclass
class Services:
    settings: Settings
    kb: KnowledgeBase
    triage: TriageService
    roster: StaffRoster
    alerts: AlertService
    inbox: InboxChannel
    bookings: BookingService


def build_services(settings: Optional[Settings] = None) -> Services:
    settings = settings or Settings()
    kb = get_knowledge_base()
    triage = TriageService(kb, settings)
    roster = StaffRoster()
    inbox = InboxChannel()
    channels = [LogChannel(), inbox]
    if settings.webhook_url:
        channels.append(WebhookChannel(settings.webhook_url))
    alerts = AlertService(roster, channels, settings.ack_timeouts, settings.escalation_check_interval)
    bookings = BookingService(triage, PriorityRouter(), alerts)
    return Services(settings, kb, triage, roster, alerts, inbox, bookings)


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await app.state.services.alerts.start()
        yield
        await app.state.services.alerts.stop()

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "Trilingual (Armenian · Russian · English) symptom triage engine built on a SNOMED CT "
            "knowledge layer with explainable rule inference, plus a priority router that "
            "intercepts high-urgency bookings and alerts on-duty staff."
        ),
        lifespan=lifespan,
    )
    app.state.services = build_services(settings)
    app.include_router(router, prefix=settings.api_prefix)

    @app.get("/health", tags=["ops"])
    async def health():
        svc = app.state.services
        return {"status": "ok", "versions": {**svc.kb.versions,
                                             "semantic_backend": svc.triage.semantic_backend},
                "concepts": len(svc.kb.ontology), "rules": len(svc.kb.rules.rules),
                "lexicon_matchers": len(svc.kb.lexicon.matchers)}

    @app.get("/", include_in_schema=False)
    async def demo_console():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
