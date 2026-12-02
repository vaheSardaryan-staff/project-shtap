"""High-priority staff notification queue with acknowledgement and escalation."""
from __future__ import annotations

import asyncio
import itertools
import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Dict, List, Optional, Protocol, Tuple

from app.domain.alerts import Alert, AlertPriority, AlertStatus, utcnow
from app.domain.ports import AlertRepository, AuditLog, ConcurrencyError, StaffRepository
from app.domain.staff import AuditEvent, StaffMember
from app.orchestration.events import DomainEvent, EventBus
from app.orchestration.staff import select_responder

log = logging.getLogger("alerts")

MAX_RETRIES = 5
# At the top of the on-call chain there is nobody further to escalate to: the last responder is
# re-paged this many times, then the alert stays overdue at the top of the dashboard queue.
MAX_REMINDERS = 3
# Changes the alert in place; returns the event name, or None for no write.
Mutation = Callable[[Alert], Awaitable[Optional[str]]]


class NotificationChannel(Protocol):
    name: str

    async def send(self, alert: Alert, recipient: StaffMember) -> None: ...


class LogChannel:
    name = "log"

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        log.warning("[%s] %s → %s (%s): %s", alert.priority.name, alert.alert_id,
                    recipient.staff_id, recipient.role, alert.title)


class InboxChannel:
    """In-app inbox per staff member (kept for the CLI demo and tests)."""
    name = "inbox"

    def __init__(self) -> None:
        self.messages: Dict[str, List[str]] = {}

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        self.messages.setdefault(recipient.staff_id, []).append(alert.alert_id)


class WebhookChannel:  # pragma: no cover - network side effect
    """POSTs alerts to a pager / messaging integration (Slack, Telegram bot, SMS gateway)."""
    name = "webhook"

    def __init__(self, url: str, timeout: float = 3.0, retries: int = 2):
        self.url = url
        self.timeout = timeout
        self.retries = retries

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        import httpx

        payload = {
            "alert_id": alert.alert_id, "priority": alert.priority.name, "title": alert.title,
            "triage_level": alert.triage_level, "flags": alert.flags,
            "recipient": recipient.staff_id, "escalation_step": alert.escalation_step,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.retries + 1):
                try:
                    r = await client.post(self.url, json=payload)
                    r.raise_for_status()
                    return
                except httpx.HTTPError:
                    if attempt == self.retries:
                        raise
                    await asyncio.sleep(0.5 * 2 ** attempt)


class AlertService:
    def __init__(self, alerts: AlertRepository, staff: StaffRepository, audit: AuditLog,
                 bus: EventBus, channels: List[NotificationChannel],
                 ack_timeouts: Dict[str, float], escalation_interval: float = 5.0):
        self.repo = alerts
        self.staff = staff
        self.audit = audit
        self.bus = bus
        self.channels = channels
        self.ack_timeouts = ack_timeouts
        self.escalation_interval = escalation_interval
        self._seq = itertools.count()
        self._queue: Optional[asyncio.PriorityQueue] = None
        self._tasks: List[asyncio.Task] = []
    async def start(self, run_workers: bool = True) -> None:
        self._queue = asyncio.PriorityQueue()
        for alert in await self.repo.list_by_status(AlertStatus.QUEUED, AlertStatus.UNASSIGNED):
            self._enqueue(alert)
        if run_workers:
            self._tasks = [asyncio.create_task(self._dispatch_loop(), name="alert-dispatcher"),
                           asyncio.create_task(self._watchdog_loop(), name="alert-watchdog")]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
    async def publish(self, alert: Alert) -> Alert:
        """Store and schedule a standalone alert."""
        created = self.prepare(alert)
        await self.repo.add(alert)
        await self.audit.record(created)
        self.schedule(alert)
        return alert

    @staticmethod
    def prepare(alert: Alert) -> AuditEvent:
        """Initialise a new alert; returns its audit entry. The caller persists both."""
        alert.log("queued", f"priority={alert.priority.name}")
        return AuditEvent("system", "alert.created", "alert", alert.alert_id,
                          f"{alert.priority.name} P{alert.triage_level}")

    def schedule(self, alert: Alert) -> None:
        """After the alert is committed: notify dashboards and queue it for dispatch.

        If the process dies before this runs, start-up recovery re-queues the
        alert from the database (it is stored as QUEUED).
        """
        self.bus.publish(DomainEvent("alert", alert))
        self._enqueue(alert)

    async def acknowledge(self, alert_id: str, staff_id: str, note: Optional[str] = None,
                          actor: Optional[str] = None) -> Alert:
        """Acknowledge an alert. Idempotent: a second acknowledgement changes nothing."""
        if await self.staff.get(staff_id) is None:
            raise PermissionError(f"Unknown staff member {staff_id}")

        async def ack(alert: Alert) -> Optional[str]:
            if alert.status is AlertStatus.ACKNOWLEDGED:
                return None
            alert.status = AlertStatus.ACKNOWLEDGED
            alert.acknowledged_by = staff_id
            alert.ack_deadline = None
            alert.log("acknowledged", f"by {staff_id}" + (f": {note}" if note else ""))
            return "alert.acknowledged"

        alert, outcome = await self._mutate(alert_id, ack)
        if alert is None:
            raise KeyError(alert_id)
        if outcome:
            await self._record(actor or staff_id, outcome, alert, note or "")
            self.bus.publish(DomainEvent("alert", alert))
        return alert

    async def get(self, alert_id: str) -> Optional[Alert]:
        return await self.repo.get(alert_id)

    async def list(self, status: Optional[AlertStatus] = None) -> List[Alert]:
        return await self.repo.list(status)

    async def process_pending(self) -> int:
        """Drain the dispatch queue synchronously (tests, CLI demo)."""
        count = 0
        while self._queue is not None and not self._queue.empty():
            _, _, alert_id = self._queue.get_nowait()
            await self._dispatch(alert_id)
            count += 1
        return count

    async def run_escalation_check(self, now: Optional[datetime] = None) -> int:
        """Escalate overdue alerts and retry undelivered ones. Returns escalations."""
        now = now or utcnow()
        escalated = 0
        for alert in await self.repo.list_due_for_escalation(now):
            if await self._dispatch(alert.alert_id, escalate_before=now):
                escalated += 1
        await self.retry_unassigned()
        return escalated

    async def retry_unassigned(self) -> int:
        """Re-dispatch alerts that found nobody on duty (also called on duty changes)."""
        delivered = 0
        for alert in await self.repo.list_by_status(AlertStatus.UNASSIGNED):
            if await self._dispatch(alert.alert_id):
                delivered += 1
        return delivered
    def _enqueue(self, alert: Alert) -> None:
        if self._queue is not None:
            self._queue.put_nowait((int(alert.priority), next(self._seq), alert.alert_id))

    async def _dispatch_loop(self) -> None:
        assert self._queue is not None
        while True:
            _, _, alert_id = await self._queue.get()
            try:
                await self._dispatch(alert_id)
            except Exception:  # pragma: no cover - keep the worker alive
                log.exception("dispatch failed for %s", alert_id)

    async def _watchdog_loop(self) -> None:
        while True:
            await asyncio.sleep(self.escalation_interval)
            try:
                await self.run_escalation_check()
            except Exception:  # pragma: no cover
                log.exception("escalation check failed")

    async def _dispatch(self, alert_id: str, escalate_before: Optional[datetime] = None) -> bool:
        """Assign (or escalate) an alert, persist it, then notify. Returns True if delivered."""
        recipient: Optional[StaffMember] = None
        members = await self.staff.all()

        async def assign(alert: Alert) -> Optional[str]:
            nonlocal recipient
            if alert.status is AlertStatus.ACKNOWLEDGED:
                return None
            escalating = escalate_before is not None
            if escalate_before is not None:
                if alert.status not in (AlertStatus.DISPATCHED, AlertStatus.ESCALATED) \
                        or alert.ack_deadline is None or alert.ack_deadline > escalate_before:
                    return None
            elif alert.status in (AlertStatus.DISPATCHED, AlertStatus.ESCALATED):
                return None

            # CRITICAL alerts skip nurses.
            min_rank = 2 if alert.priority is AlertPriority.CRITICAL else 1

            def responder(step: int) -> Optional[StaffMember]:
                return select_responder(members, step, alert.language, min_rank) \
                    or select_responder(members, step, alert.language)

            step = alert.escalation_step + 1 if escalating else alert.escalation_step
            recipient = responder(step)
            if escalating and recipient is not None and recipient.staff_id == alert.assigned_to:
                # Top of the chain: nobody further up. Remind, don't "escalate" to the same person forever.
                reminders = sum(e.event == "reminded" for e in alert.history)
                if reminders >= MAX_REMINDERS:
                    return None
                alert.ack_deadline = utcnow() + timedelta(seconds=self.ack_timeouts.get(alert.priority.name, 300))
                alert.log("reminded", f"no acknowledgement from {recipient.staff_id}; "
                                      f"reminder {reminders + 1} of {MAX_REMINDERS}")
                return "alert.reminded"
            alert.escalation_step = step
            if recipient is None:
                if alert.status is AlertStatus.UNASSIGNED:
                    return None
                alert.status = AlertStatus.UNASSIGNED
                alert.assigned_to = None
                alert.ack_deadline = None
                alert.log("unassigned", "no staff on duty – will retry")
                return "alert.unassigned"

            previous = alert.assigned_to
            alert.assigned_to = recipient.staff_id
            alert.status = AlertStatus.ESCALATED if escalating else AlertStatus.DISPATCHED
            timeout = self.ack_timeouts.get(alert.priority.name, 300)
            alert.ack_deadline = utcnow() + timedelta(seconds=timeout)
            if escalating:
                alert.log("escalated", f"no acknowledgement from {previous}; now {recipient.staff_id}")
            alert.log("dispatched", f"to {recipient.staff_id} ({recipient.role}) via "
                                    f"{', '.join(c.name for c in self.channels)}")
            return "alert.escalated" if escalating else "alert.dispatched"

        alert, outcome = await self._mutate(alert_id, assign)
        if alert is None or outcome is None:
            return False
        await self._record("system", outcome, alert,
                           f"to {alert.assigned_to}" if alert.assigned_to else "no staff on duty")
        self.bus.publish(DomainEvent("alert", alert))
        if outcome == "alert.unassigned":
            log.error("No on-duty staff for %s alert %s", alert.priority.name, alert.alert_id)
            return False
        assert recipient is not None
        for channel in self.channels:
            try:
                await channel.send(alert, recipient)
            except Exception as exc:  # pragma: no cover - channel isolation
                log.error("channel %s failed for %s: %s", channel.name, alert.alert_id, exc)
                await self._record("system", "alert.channel_error", alert, f"{channel.name}: {exc}")
        return True

    async def _mutate(self, alert_id: str, fn: Mutation) -> Tuple[Optional[Alert], Optional[str]]:
        """Optimistic read-modify-write with retry on version conflict."""
        for _ in range(MAX_RETRIES):
            alert = await self.repo.get(alert_id)
            if alert is None:
                return None, None
            outcome = await fn(alert)
            if outcome is None:
                return alert, None
            try:
                await self.repo.save(alert)
                return alert, outcome
            except ConcurrencyError:
                log.info("version conflict on %s, retrying", alert_id)
        raise ConcurrencyError(f"could not update {alert_id} after {MAX_RETRIES} attempts")

    async def _record(self, actor: str, action: str, alert: Alert, detail: str) -> None:
        await self.audit.record(AuditEvent(actor, action, "alert", alert.alert_id, detail))
