"""Composition root: the only place where concrete implementations are chosen and wired."""
from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.ratelimit import RateLimiter
from app.engine.triage_service import TriageService
from app.knowledge import KnowledgeBase, get_knowledge_base
from app.orchestration.accounts import AccountService
from app.orchestration.booking import BookingService
from app.orchestration.events import EventBus
from app.orchestration.notifications import AlertService, LogChannel, NotificationChannel, WebhookChannel
from app.orchestration.router import PriorityRouter
from app.persistence.db import Database
from app.persistence.repositories import (
    SqlAlertRepository,
    SqlAuditLog,
    SqlBookingRepository,
    SqlStaffRepository,
    SqlUserRepository,
)


@dataclass
class Services:
    settings: Settings
    db: Database
    kb: KnowledgeBase
    triage: TriageService
    staff: SqlStaffRepository
    audit: SqlAuditLog
    bus: EventBus
    alerts: AlertService
    bookings: BookingService
    accounts: AccountService
    rate_limiter: RateLimiter


def build_services(settings: Settings) -> Services:
    db = Database(settings.database_url)
    kb = get_knowledge_base()
    triage = TriageService(kb, settings)
    staff = SqlStaffRepository(db)
    audit = SqlAuditLog(db)
    bus = EventBus()
    channels: list[NotificationChannel] = [LogChannel()]
    if settings.webhook_url:
        channels.append(WebhookChannel(settings.webhook_url))
    alerts = AlertService(SqlAlertRepository(db), staff, audit, bus, channels,
                          settings.ack_timeouts, settings.escalation_check_interval)
    bookings = BookingService(triage, PriorityRouter(), alerts, SqlBookingRepository(db), audit)
    accounts = AccountService(SqlUserRepository(db), staff, audit)
    return Services(settings, db, kb, triage, staff, audit, bus, alerts, bookings, accounts,
                    RateLimiter(settings.public_rate_limit))


async def start_services(svc: Services) -> None:
    await svc.db.create_schema()
    if svc.settings.seed_demo_users:
        await svc.accounts.seed_demo(svc.settings.demo_password)
    await svc.alerts.start()


async def stop_services(svc: Services) -> None:
    await svc.alerts.stop()
    await svc.db.dispose()
