"""Composition root: the only place where concrete implementations are chosen and wired."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.core.config import Settings
from app.core.ratelimit import RateLimiter
from app.engine.triage_service import TriageService
from app.knowledge import KnowledgeBase, get_knowledge_base
from app.orchestration.accounts import AccountService
from app.orchestration.booking import BookingService
from app.orchestration.events import EventBus
from app.orchestration.notifications import (
    AlertService,
    LogChannel,
    NotificationChannel,
    TelegramChannel,
    WebhookChannel,
)
from app.orchestration.router import PriorityRouter
from app.orchestration.telegram import TelegramBot, TelegramLinks, TelegramPoller
from app.persistence.db import Database
from app.persistence.repositories import (
    SqlAlertRepository,
    SqlAuditLog,
    SqlBookingRepository,
    SqlStaffRepository,
    SqlTelegramLinkRepository,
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
    telegram: Optional[TelegramLinks] = None          # Connect Telegram (only with a bot token)
    telegram_poller: Optional[TelegramPoller] = None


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
    telegram: Optional[TelegramLinks] = None
    poller: Optional[TelegramPoller] = None
    if settings.telegram_bot_token:
        bot = TelegramBot(settings.telegram_bot_token)
        telegram = TelegramLinks(SqlTelegramLinkRepository(db), staff, audit, bot,
                                 settings.telegram_bot_username, settings.telegram_chat_ids)
        channels.append(TelegramChannel(settings.telegram_bot_token, settings.telegram_chat_ids, settings.public_url,
                                        links=telegram))
        poller = TelegramPoller(bot, telegram) if settings.telegram_poll else None
    alerts = AlertService(SqlAlertRepository(db), staff, audit, bus, channels,
                          settings.ack_timeouts, settings.escalation_check_interval,
                          settings.min_contact_attempts)
    bookings = BookingService(triage, PriorityRouter(), alerts, SqlBookingRepository(db), audit)
    accounts = AccountService(SqlUserRepository(db), staff, audit)
    return Services(settings, db, kb, triage, staff, audit, bus, alerts, bookings, accounts,
                    RateLimiter(settings.public_rate_limit), telegram, poller)


async def start_services(svc: Services) -> None:
    await svc.db.create_schema()
    if svc.settings.seed_demo_users:
        await svc.accounts.seed_demo(svc.settings.demo_password)
    await svc.alerts.start()
    if svc.telegram_poller is not None:
        await svc.telegram_poller.start()


async def stop_services(svc: Services) -> None:
    if svc.telegram_poller is not None:
        await svc.telegram_poller.stop()
    await svc.alerts.stop()
    await svc.db.dispose()
