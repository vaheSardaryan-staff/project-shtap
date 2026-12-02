"""High-priority staff notification queue with acknowledgement & escalation.

* :class:`AlertService` – single entry point: ``publish`` / ``acknowledge``.
* An ``asyncio.PriorityQueue`` orders alerts CRITICAL → HIGH → NORMAL, FIFO
  within a priority, so a resuscitation alert can never wait behind routine
  traffic.
* A dispatcher worker assigns each alert to the right on-duty responder and
  fans it out to every configured channel (log, in-app inbox, webhook).
* A watchdog re-escalates alerts that are not acknowledged within the
  priority's deadline to the next rank of the escalation chain.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import IntEnum
from typing import Dict, List, Optional, Protocol

from app.orchestration.staff import StaffMember, StaffRoster

log = logging.getLogger("alerts")


class AlertPriority(IntEnum):
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2


class AlertStatus:
    QUEUED = "QUEUED"
    DISPATCHED = "DISPATCHED"
    ESCALATED = "ESCALATED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    UNASSIGNED = "UNASSIGNED"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class AlertEvent:
    at: datetime
    event: str
    detail: str = ""


@dataclass
class Alert:
    priority: AlertPriority
    title: str
    summary: str
    triage_level: int
    assessment_id: str
    flags: List[str] = field(default_factory=list)
    booking_id: Optional[str] = None
    patient_id: Optional[str] = None
    language: Optional[str] = None
    alert_id: str = field(default_factory=lambda: f"ALR-{uuid.uuid4().hex[:10].upper()}")
    status: str = AlertStatus.QUEUED
    created_at: datetime = field(default_factory=_now)
    assigned_to: Optional[str] = None
    escalation_step: int = 0
    ack_deadline: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    history: List[AlertEvent] = field(default_factory=list)

    def log(self, event: str, detail: str = "") -> None:
        self.history.append(AlertEvent(_now(), event, detail))


class NotificationChannel(Protocol):
    name: str

    async def send(self, alert: Alert, recipient: StaffMember) -> None: ...


class LogChannel:
    name = "log"

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        log.warning("[%s] %s → %s (%s): %s", alert.priority.name, alert.alert_id,
                    recipient.staff_id, recipient.role, alert.title)


class InboxChannel:
    """In-app staff inbox (what the dashboard polls)."""
    name = "inbox"

    def __init__(self) -> None:
        self.messages: Dict[str, List[str]] = {}

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        self.messages.setdefault(recipient.staff_id, []).append(alert.alert_id)


class WebhookChannel:  # pragma: no cover - network side effect
    """POSTs alerts to a pager / messaging integration (e.g. Slack, Telegram bot, SMS gateway)."""
    name = "webhook"

    def __init__(self, url: str, timeout: float = 3.0):
        self.url = url
        self.timeout = timeout

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        import httpx

        payload = {
            "alert_id": alert.alert_id, "priority": alert.priority.name, "title": alert.title,
            "summary": alert.summary, "triage_level": alert.triage_level, "flags": alert.flags,
            "recipient": recipient.staff_id, "booking_id": alert.booking_id,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            await client.post(self.url, json=payload)


class AlertService:
    def __init__(self, roster: StaffRoster, channels: List[NotificationChannel],
                 ack_timeouts: Dict[str, float], escalation_interval: float = 5.0):
        self.roster = roster
        self.channels = channels
        self.ack_timeouts = ack_timeouts
        self.escalation_interval = escalation_interval
        self._alerts: Dict[str, Alert] = {}
        self._seq = itertools.count()
        self._queue: Optional[asyncio.PriorityQueue] = None
        self._tasks: List[asyncio.Task] = []

    # ---------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        self._queue = asyncio.PriorityQueue()
        self._tasks = [asyncio.create_task(self._dispatch_loop(), name="alert-dispatcher"),
                       asyncio.create_task(self._watchdog_loop(), name="alert-watchdog")]
        # Re-queue anything published before the loop started.
        for alert in self._alerts.values():
            if alert.status == AlertStatus.QUEUED:
                self._enqueue(alert)

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    # ---------------------------------------------------------------- public API
    def publish(self, alert: Alert) -> Alert:
        alert.log("queued", f"priority={alert.priority.name}")
        self._alerts[alert.alert_id] = alert
        self._enqueue(alert)
        return alert

    def acknowledge(self, alert_id: str, staff_id: str, note: Optional[str] = None) -> Alert:
        alert = self._alerts[alert_id]
        if self.roster.get(staff_id) is None:
            raise PermissionError(f"Unknown staff member {staff_id}")
        if alert.status != AlertStatus.ACKNOWLEDGED:
            alert.status = AlertStatus.ACKNOWLEDGED
            alert.acknowledged_by = staff_id
            alert.ack_deadline = None
            alert.log("acknowledged", f"by {staff_id}" + (f": {note}" if note else ""))
        return alert

    def get(self, alert_id: str) -> Optional[Alert]:
        return self._alerts.get(alert_id)

    def list(self, status: Optional[str] = None) -> List[Alert]:
        alerts = [a for a in self._alerts.values() if status is None or a.status == status]
        return sorted(alerts, key=lambda a: (a.status == AlertStatus.ACKNOWLEDGED,
                                             a.priority, a.created_at))

    async def process_pending(self) -> int:
        """Synchronously drain the queue (used by tests / CLI demo)."""
        count = 0
        while self._queue is not None and not self._queue.empty():
            _, _, alert_id = self._queue.get_nowait()
            await self._dispatch(self._alerts[alert_id])
            count += 1
        return count

    async def run_escalation_check(self, now: Optional[datetime] = None) -> int:
        now = now or _now()
        escalated = 0
        for alert in list(self._alerts.values()):
            if alert.status in (AlertStatus.DISPATCHED, AlertStatus.ESCALATED) \
                    and alert.ack_deadline and now >= alert.ack_deadline:
                alert.escalation_step += 1
                alert.status = AlertStatus.ESCALATED
                alert.log("escalated", f"no acknowledgement from {alert.assigned_to}")
                await self._dispatch(alert, escalation=True)
                escalated += 1
        return escalated

    # ---------------------------------------------------------------- internals
    def _enqueue(self, alert: Alert) -> None:
        if self._queue is not None:
            self._queue.put_nowait((int(alert.priority), next(self._seq), alert.alert_id))

    async def _dispatch_loop(self) -> None:
        assert self._queue is not None
        while True:
            _, _, alert_id = await self._queue.get()
            try:
                await self._dispatch(self._alerts[alert_id])
            except Exception:  # pragma: no cover - keep the worker alive
                log.exception("dispatch failed for %s", alert_id)

    async def _watchdog_loop(self) -> None:
        while True:
            await asyncio.sleep(self.escalation_interval)
            try:
                await self.run_escalation_check()
            except Exception:  # pragma: no cover
                log.exception("escalation check failed")

    async def _dispatch(self, alert: Alert, escalation: bool = False) -> None:
        if alert.status == AlertStatus.ACKNOWLEDGED:
            return
        # CRITICAL alerts go straight to physicians (rank ≥ 2), never only to a nurse.
        min_rank = 2 if alert.priority == AlertPriority.CRITICAL else 1
        recipient = self.roster.responder_for(alert.escalation_step, alert.language, min_rank) \
            or self.roster.responder_for(alert.escalation_step, alert.language)
        if recipient is None:
            alert.status = AlertStatus.UNASSIGNED
            alert.log("unassigned", "no staff on duty")
            log.error("No on-duty staff for alert %s", alert.alert_id)
            return
        alert.assigned_to = recipient.staff_id
        if not escalation:
            alert.status = AlertStatus.DISPATCHED
        timeout = self.ack_timeouts.get(alert.priority.name, 300)
        alert.ack_deadline = _now() + timedelta(seconds=timeout)
        for channel in self.channels:
            try:
                await channel.send(alert, recipient)
            except Exception as exc:  # pragma: no cover - channel isolation
                alert.log("channel_error", f"{channel.name}: {exc}")
        alert.log("dispatched", f"to {recipient.staff_id} ({recipient.role}) via "
                                f"{', '.join(c.name for c in self.channels)}")
