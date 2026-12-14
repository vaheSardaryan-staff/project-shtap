"""High-priority staff notification queue with acknowledgement and escalation."""
from __future__ import annotations

import asyncio
import itertools
import logging
import statistics
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Dict, List, Optional, Protocol, Tuple

from app.domain.alerts import Alert, AlertPriority, AlertStatus, Outcome, utcnow
from app.domain.ports import AlertRepository, AuditLog, ConcurrencyError, StaffRepository
from app.domain.staff import AuditEvent, StaffMember
from app.orchestration.events import DomainEvent, EventBus
from app.orchestration.staff import select_responder
from app.orchestration.telegram import TelegramLinks

log = logging.getLogger("alerts")

MAX_RETRIES = 5
# At the top of the on-call chain there is nobody further to escalate to: the last responder is
# re-paged this many times, then the alert stays overdue at the top of the dashboard queue.
MAX_REMINDERS = 3
# Unanswered calls required before a request may be closed as "could not reach the patient": NHS 111
# and GP call-back policies try three times before recording a failed contact (closed-loop communication).
MIN_CONTACT_ATTEMPTS = 3
# Changes the alert in place; returns the event name, or None for no write.
Mutation = Callable[[Alert], Awaitable[Optional[str]]]


class AlertStateError(ValueError):
    """The requested change does not fit the alert's state (e.g. closing it as not reached too early)."""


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


class TelegramChannel:
    """Pages the on-call clinician on Telegram, so an alert reaches someone away from the dashboard.

    Chosen for a small Armenian clinic because its Bot API is free and needs no business verification
    (Viber bots are paid; WhatsApp needs Meta-approved templates). Privacy by design: a message carries
    the priority, how long is left, a link and the alert reference, never the patient's name, phone,
    words or findings; acknowledging still happens on the signed-in dashboard, so identity comes from
    the clinician's account, not from a chat. NORMAL alerts are not pushed (alarm fatigue). A clinician
    links their own chat with Connect Telegram (``TelegramLinks``); an administrator's mapping in
    TRIAGE_TELEGRAM_CHAT_IDS is the fallback.
    """
    name = "telegram"
    API = "https://api.telegram.org"

    def __init__(self, token: str, chat_ids: Dict[str, str], public_url: str,
                 transport: Optional[Any] = None, timeout: float = 5.0, links: Optional[TelegramLinks] = None):
        self._token = token
        self.chat_ids = chat_ids
        self.links = links
        self.public_url = public_url.rstrip("/")
        self._transport = transport
        self._timeout = timeout

    async def send(self, alert: Alert, recipient: StaffMember) -> None:
        if alert.priority is AlertPriority.NORMAL:
            return
        chat_id = (await self.links.chat_for(recipient.staff_id) if self.links is not None
                   else self.chat_ids.get(recipient.staff_id))
        if chat_id is None:
            return
        import httpx

        payload = {"chat_id": chat_id, "text": telegram_text(alert, self.public_url),
                   "disable_web_page_preview": True}
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                r = await client.post(f"{self.API}/bot{self._token}/sendMessage", json=payload)
                r.raise_for_status()
        except httpx.HTTPStatusError as exc:
            # The token is part of the URL: never let it reach a log line or the audit trail.
            raise RuntimeError(f"Telegram refused the message (HTTP {exc.response.status_code})") from None
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Telegram unreachable ({type(exc).__name__})") from None


def telegram_text(alert: Alert, public_url: str, now: Optional[datetime] = None) -> str:
    """The page itself: what to do and how fast, with no patient details."""
    now = now or utcnow()
    icon = "🔴" if alert.priority is AlertPriority.CRITICAL else "🟠"
    lines = [f"{icon} {alert.priority.name} alert · P{alert.triage_level}"]
    if alert.escalation_step:
        lines.append("Moved up to you: nobody acknowledged it in time.")
    if alert.ack_deadline is not None:
        seconds = max(0, int((alert.ack_deadline - now).total_seconds()))
        left = f"{seconds} s" if seconds < 120 else f"{seconds // 60} min"
        lines.append(f"Acknowledge within {left}.")
    lines += [f"Open Shtap: {public_url}/staff", f"Ref {alert.alert_id}"]
    return "\n".join(lines)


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
                 ack_timeouts: Dict[str, float], escalation_interval: float = 5.0,
                 min_contact_attempts: int = MIN_CONTACT_ATTEMPTS):
        self.repo = alerts
        self.staff = staff
        self.audit = audit
        self.bus = bus
        self.channels = channels
        self.ack_timeouts = ack_timeouts
        self.escalation_interval = escalation_interval
        self.min_contact_attempts = min_contact_attempts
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
        await self._require_staff(staff_id)

        async def ack(alert: Alert) -> Optional[str]:
            if not alert.status.is_open:
                return None
            self._take(alert, staff_id, note)
            return "alert.acknowledged"

        alert, outcome = await self._mutate(alert_id, ack)
        if alert is None:
            raise KeyError(alert_id)
        if outcome:
            await self._record(actor or staff_id, outcome, alert, note or "")
            self.bus.publish(DomainEvent("alert", alert))
        return alert

    async def record_attempt(self, alert_id: str, staff_id: str, note: Optional[str] = None,
                             actor: Optional[str] = None) -> Alert:
        """Log an unanswered call to the patient. Calling means handling: an open alert is acknowledged too."""
        await self._require_staff(staff_id)
        took = False

        async def attempt(alert: Alert) -> Optional[str]:
            nonlocal took
            if alert.status is AlertStatus.RESOLVED:
                raise AlertStateError("this request is already closed")
            took = alert.status.is_open
            if took:
                self._take(alert, staff_id, "calling the patient")
            alert.log("contact_attempt", f"by {staff_id}: no answer" + (f": {note}" if note else ""))
            return "alert.contact_attempt"

        alert, outcome = await self._mutate(alert_id, attempt)
        if alert is None:
            raise KeyError(alert_id)
        assert outcome is not None
        if took:
            await self._record(actor or staff_id, "alert.acknowledged", alert, "calling the patient")
        await self._record(actor or staff_id, outcome, alert,
                           f"attempt {alert.contact_attempts}" + (f": {note}" if note else ""))
        self.bus.publish(DomainEvent("alert", alert))
        return alert

    async def resolve(self, alert_id: str, staff_id: str, outcome: Outcome, note: Optional[str] = None,
                      actor: Optional[str] = None, safety_net: bool = False) -> Alert:
        """Record how the request ended and close the loop. Idempotent once closed.

        A request is never closed silently: "not reached" needs ``min_contact_attempts`` logged calls,
        and on an urgent (critical or high) request also a note saying what was done next; "other"
        needs a note. ``safety_net`` records that the patient was told to call again, or 103 / 112,
        if things get worse. Resolving an alert nobody took yet also acknowledges it.
        """
        await self._require_staff(staff_id)
        has_note = bool(note and note.strip())
        if outcome is Outcome.OTHER and not has_note:
            raise AlertStateError("explain an 'other' outcome in the note")
        took = False

        async def close(alert: Alert) -> Optional[str]:
            nonlocal took
            if alert.status is AlertStatus.RESOLVED:
                return None
            if outcome is Outcome.NOT_REACHED and alert.contact_attempts < self.min_contact_attempts:
                raise AlertStateError(
                    f"record at least {self.min_contact_attempts} unanswered calls before closing a request "
                    f"as not reached ({alert.contact_attempts} so far)")
            if outcome is Outcome.NOT_REACHED and alert.priority is not AlertPriority.NORMAL and not has_note:
                raise AlertStateError("an urgent request closed as not reached needs a note on what was done next "
                                      "(e.g. message sent, passed to the physician)")
            took = alert.status.is_open
            if took:
                self._take(alert, staff_id, None)
            alert.status = AlertStatus.RESOLVED
            alert.details = {**alert.details, "outcome": {
                "code": outcome.value, "by": staff_id, "at": utcnow().isoformat(), "note": note or None,
                "safety_net": safety_net}}
            alert.log("resolved", f"by {staff_id}: {outcome.value}" + (f": {note}" if note else ""))
            return "alert.resolved"

        alert, event = await self._mutate(alert_id, close)
        if alert is None:
            raise KeyError(alert_id)
        if event:
            if took:
                await self._record(actor or staff_id, "alert.acknowledged", alert, "")
            await self._record(actor or staff_id, event, alert, outcome.value + (f": {note}" if note else ""))
            self.bus.publish(DomainEvent("alert", alert))
        return alert

    async def metrics(self, hours: float = 24.0, now: Optional[datetime] = None) -> Dict[str, Any]:
        """Response times and outcomes for alerts raised in the last ``hours`` (time measured from creation)."""
        now = now or utcnow()
        alerts = await self.repo.list_since(now - timedelta(hours=hours))

        def summary(seconds: List[float]) -> Dict[str, Optional[float]]:
            if not seconds:
                return {"median": None, "p90": None}
            p90 = statistics.quantiles(seconds, n=10, method="inclusive")[-1] if len(seconds) > 1 else seconds[0]
            return {"median": round(statistics.median(seconds), 1), "p90": round(p90, 1)}

        per_priority: Dict[str, Dict[str, Any]] = {}
        outcomes: Dict[str, int] = {o.value: 0 for o in Outcome}
        for priority in AlertPriority:
            group = [a for a in alerts if a.priority is priority]
            ack_s, contact_s, resolve_s = [], [], []
            within = escalated = overdue = 0
            target = self.ack_timeouts.get(priority.name, 300)
            for a in group:
                acked = a.first("acknowledged")
                if acked is not None:
                    ack_s.append((acked - a.created_at).total_seconds())
                    within += ack_s[-1] <= target
                resolved = a.first("resolved")
                # First contact: the first call attempt, answered (then resolved) or not (the NHS 111 clock).
                contacts = [t for t in (a.first("contact_attempt"), resolved) if t is not None]
                if contacts:
                    contact_s.append((min(contacts) - a.created_at).total_seconds())
                if resolved is not None:
                    resolve_s.append((resolved - a.created_at).total_seconds())
                    outcomes[a.details.get("outcome", {}).get("code", Outcome.OTHER.value)] += 1
                escalated += a.first("escalated") is not None
                overdue += a.status.is_open and a.ack_deadline is not None and a.ack_deadline < now
            per_priority[priority.name] = {
                "raised": len(group),
                "waiting": sum(a.status.is_open for a in group),
                "in_progress": sum(a.status is AlertStatus.ACKNOWLEDGED for a in group),
                "resolved": sum(a.status is AlertStatus.RESOLVED for a in group),
                "escalated": escalated,
                "target_seconds": target,
                "acknowledged_within_target": within,
                "overdue": overdue,
                "time_to_acknowledge": summary(ack_s),
                "time_to_first_contact": summary(contact_s),
                "time_to_resolve": summary(resolve_s),
            }
        return {"hours": hours, "since": (now - timedelta(hours=hours)).isoformat(),
                "priorities": per_priority, "outcomes": outcomes}

    async def _require_staff(self, staff_id: str) -> None:
        if await self.staff.get(staff_id) is None:
            raise PermissionError(f"Unknown staff member {staff_id}")

    @staticmethod
    def _take(alert: Alert, staff_id: str, note: Optional[str]) -> None:
        """Acknowledge in place: the clinician owns it now, so escalation stops."""
        alert.status = AlertStatus.ACKNOWLEDGED
        alert.acknowledged_by = staff_id
        alert.ack_deadline = None
        alert.log("acknowledged", f"by {staff_id}" + (f": {note}" if note else ""))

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
            if not alert.status.is_open:      # acknowledged or resolved: nobody to page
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
