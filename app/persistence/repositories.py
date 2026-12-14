"""SQL implementations of the repository ports in ``app.domain.ports``."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from pydantic import TypeAdapter
from sqlalchemy import delete, func, select, update

from app.domain.alerts import Alert, AlertEvent, AlertPriority, AlertStatus
from app.domain.booking import Appointment, Booking, BookingStatus, RouteAction, RoutingDecision
from app.domain.ports import ConcurrencyError
from app.domain.staff import AuditEvent, StaffMember, TelegramLink, User, UserRole
from app.domain.triage import Assessment
from app.persistence.db import (
    AlertEventRow,
    AlertRow,
    AuditRow,
    BookingRow,
    Database,
    StaffRow,
    TelegramCodeRow,
    TelegramLinkRow,
    UserRow,
)

_ASSESSMENT = TypeAdapter(Assessment)
_OPEN = (AlertStatus.DISPATCHED.value, AlertStatus.ESCALATED.value)


class SqlBookingRepository:
    def __init__(self, db: Database):
        self.db = db

    async def add(self, b: Booking, alert: Optional[Alert] = None,
                  audit: Sequence[AuditEvent] = ()) -> None:
        # One transaction: an intercepted booking can never exist without its alert.
        async with self.db.session() as s, s.begin():
            s.add(BookingRow(
                booking_id=b.booking_id, patient_id=b.patient_id, status=b.status.value,
                created_at=b.created_at, action=b.decision.action.value,
                intercepted=b.decision.intercept_booking,
                alert_priority=int(b.decision.alert_priority) if b.decision.alert_priority is not None else None,
                reason=b.decision.reason,
                slot_start=b.appointment.slot_start if b.appointment else None,
                slot_type=b.appointment.slot_type if b.appointment else None,
                clinician_role=b.appointment.clinician_role if b.appointment else None,
                alert_id=b.alert_id, message=b.message, contact_phone=b.contact_phone, contact_name=b.contact_name,
                triage_level=b.assessment.priority.level,
                assessment=_ASSESSMENT.dump_python(b.assessment, mode="json"),
            ))
            if alert is not None:
                s.add(AlertRow(alert_id=alert.alert_id, version=0, **_alert_fields(alert)))
                await s.flush()
                SqlAlertRepository._add_new_events(s, alert)
            for event in audit:
                s.add(_audit_row(event))

    async def get(self, booking_id: str) -> Optional[Booking]:
        async with self.db.session() as s:
            row = await s.get(BookingRow, booking_id)
            return _booking(row) if row else None

    async def list_recent(self, limit: int = 50) -> List[Booking]:
        async with self.db.session() as s:
            rows = (await s.scalars(
                select(BookingRow).order_by(BookingRow.created_at.desc()).limit(limit))).all()
            return [_booking(r) for r in rows]


def _booking(r: BookingRow) -> Booking:
    appointment = None
    if r.slot_start is not None:
        appointment = Appointment(r.slot_start, r.slot_type or "", r.clinician_role or "")
    return Booking(
        booking_id=r.booking_id, patient_id=r.patient_id, status=BookingStatus(r.status),
        created_at=r.created_at,
        decision=RoutingDecision(
            action=RouteAction(r.action), intercept_booking=r.intercepted,
            alert_priority=AlertPriority(r.alert_priority) if r.alert_priority is not None else None,
            reason=r.reason),
        assessment=_ASSESSMENT.validate_python(r.assessment),
        appointment=appointment, alert_id=r.alert_id, message=r.message,
        contact_phone=r.contact_phone, contact_name=r.contact_name,
    )


class SqlAlertRepository:
    def __init__(self, db: Database):
        self.db = db

    async def add(self, a: Alert) -> None:
        async with self.db.session() as s, s.begin():
            row = AlertRow(alert_id=a.alert_id, version=0, **_alert_fields(a))
            s.add(row)
            await s.flush()
            self._add_new_events(s, a)

    async def save(self, a: Alert) -> None:
        """Optimistic concurrency: the UPDATE only matches the version we loaded."""
        async with self.db.session() as s, s.begin():
            result = await s.execute(
                update(AlertRow)
                .where(AlertRow.alert_id == a.alert_id, AlertRow.version == a.version)
                .values(version=a.version + 1, **_alert_fields(a)))
            if result.rowcount != 1:  # type: ignore[attr-defined]  # CursorResult
                raise ConcurrencyError(f"alert {a.alert_id} was modified concurrently")
            self._add_new_events(s, a)
        a.version += 1

    @staticmethod
    def _add_new_events(s, a: Alert) -> None:
        for e in a.history:
            if e.id is None:
                row = AlertEventRow(alert_id=a.alert_id, at=e.at, event=e.event, detail=e.detail)
                s.add(row)
                e.id = -1   # marks "persisted"; the real id is reloaded on next read

    async def get(self, alert_id: str) -> Optional[Alert]:
        async with self.db.session() as s:
            row = await s.get(AlertRow, alert_id)
            return _alert(row) if row else None

    async def list(self, status: Optional[AlertStatus] = None, limit: int = 200) -> List[Alert]:
        q = select(AlertRow)
        if status is not None:
            q = q.where(AlertRow.status == status.value)
        async with self.db.session() as s:
            rows = (await s.scalars(q.order_by(AlertRow.created_at.desc()).limit(limit))).all()
        alerts = [_alert(r) for r in rows]
        return sorted(alerts, key=lambda a: (not a.status.is_open, a.priority, a.created_at))

    async def list_due_for_escalation(self, now: datetime) -> List[Alert]:
        async with self.db.session() as s:
            rows = (await s.scalars(select(AlertRow).where(
                AlertRow.status.in_(_OPEN), AlertRow.ack_deadline <= now))).all()
            return [_alert(r) for r in rows]

    async def list_by_status(self, *statuses: AlertStatus) -> List[Alert]:
        async with self.db.session() as s:
            rows = (await s.scalars(select(AlertRow).where(
                AlertRow.status.in_([st.value for st in statuses]))
                .order_by(AlertRow.priority, AlertRow.created_at))).all()
            return [_alert(r) for r in rows]

    async def list_since(self, since: datetime) -> List[Alert]:
        async with self.db.session() as s:
            rows = (await s.scalars(select(AlertRow).where(AlertRow.created_at >= since)
                                    .order_by(AlertRow.created_at))).all()
            return [_alert(r) for r in rows]


def _alert_fields(a: Alert) -> dict:
    return dict(
        priority=int(a.priority), status=a.status.value, title=a.title, summary=a.summary,
        triage_level=a.triage_level, assessment_id=a.assessment_id, flags=list(a.flags), details=dict(a.details),
        booking_id=a.booking_id, patient_id=a.patient_id, language=a.language,
        created_at=a.created_at, assigned_to=a.assigned_to, escalation_step=a.escalation_step,
        ack_deadline=a.ack_deadline, acknowledged_by=a.acknowledged_by,
    )


def _alert(r: AlertRow) -> Alert:
    return Alert(
        priority=AlertPriority(r.priority), title=r.title, summary=r.summary,
        triage_level=r.triage_level, assessment_id=r.assessment_id, flags=list(r.flags or []),
        details=dict(r.details or {}),
        booking_id=r.booking_id, patient_id=r.patient_id, language=r.language,
        alert_id=r.alert_id, status=AlertStatus(r.status), created_at=r.created_at,
        assigned_to=r.assigned_to, escalation_step=r.escalation_step,
        ack_deadline=r.ack_deadline, acknowledged_by=r.acknowledged_by,
        history=[AlertEvent(e.at, e.event, e.detail, e.id) for e in r.events],
        version=r.version,
    )
class SqlStaffRepository:
    def __init__(self, db: Database):
        self.db = db

    async def all(self) -> List[StaffMember]:
        async with self.db.session() as s:
            rows = (await s.scalars(
                select(StaffRow).order_by(StaffRow.escalation_rank, StaffRow.staff_id))).all()
            return [_staff(r) for r in rows]

    async def get(self, staff_id: str) -> Optional[StaffMember]:
        async with self.db.session() as s:
            row = await s.get(StaffRow, staff_id)
            return _staff(row) if row else None

    async def set_on_duty(self, staff_id: str, on_duty: bool) -> Optional[StaffMember]:
        async with self.db.session() as s, s.begin():
            row = await s.get(StaffRow, staff_id)
            if row is None:
                return None
            row.on_duty = on_duty
            return _staff(row)

    async def upsert(self, m: StaffMember) -> None:
        async with self.db.session() as s, s.begin():
            await s.merge(StaffRow(staff_id=m.staff_id, name=m.name, role=m.role,
                                   languages=list(m.languages), on_duty=m.on_duty,
                                   escalation_rank=m.escalation_rank))


def _staff(r: StaffRow) -> StaffMember:
    return StaffMember(r.staff_id, r.name, r.role, list(r.languages or []), r.on_duty, r.escalation_rank)


class SqlUserRepository:
    def __init__(self, db: Database):
        self.db = db

    async def get(self, username: str) -> Optional[User]:
        async with self.db.session() as s:
            r = await s.get(UserRow, username)
            if r is None:
                return None
            return User(r.username, r.display_name, UserRole(r.role), r.password_hash, r.staff_id, r.active)

    async def add(self, u: User) -> None:
        async with self.db.session() as s, s.begin():
            s.add(UserRow(username=u.username, display_name=u.display_name, role=u.role.value,
                          password_hash=u.password_hash, staff_id=u.staff_id, active=u.active))

    async def count(self) -> int:
        async with self.db.session() as s:
            return int(await s.scalar(select(func.count()).select_from(UserRow)) or 0)

    async def all(self) -> List[User]:
        async with self.db.session() as s:
            rows = (await s.scalars(select(UserRow).order_by(UserRow.username))).all()
            return [User(r.username, r.display_name, UserRole(r.role), r.password_hash, r.staff_id, r.active)
                    for r in rows]

    async def set_password(self, username: str, password_hash: str) -> bool:
        async with self.db.session() as s, s.begin():
            row = await s.get(UserRow, username)
            if row is None:
                return False
            row.password_hash = password_hash
            return True

    async def set_active(self, username: str, active: bool) -> bool:
        async with self.db.session() as s, s.begin():
            row = await s.get(UserRow, username)
            if row is None:
                return False
            row.active = active
            return True
class SqlTelegramLinkRepository:
    def __init__(self, db: Database):
        self.db = db

    async def replace_code(self, staff_id: str, code_hash: str, expires_at: datetime) -> None:
        async with self.db.session() as s, s.begin():
            await s.execute(delete(TelegramCodeRow).where(TelegramCodeRow.staff_id == staff_id))
            s.add(TelegramCodeRow(code_hash=code_hash, staff_id=staff_id, expires_at=expires_at))

    async def pop_code(self, code_hash: str) -> Optional[Tuple[str, datetime]]:
        async with self.db.session() as s, s.begin():
            row = await s.get(TelegramCodeRow, code_hash)
            if row is None:
                return None
            found = (row.staff_id, row.expires_at)
            await s.delete(row)
            return found

    async def link(self, link: TelegramLink) -> None:
        async with self.db.session() as s, s.begin():
            await s.merge(TelegramLinkRow(staff_id=link.staff_id, chat_id=link.chat_id, display=link.display,
                                          linked_at=link.linked_at))

    async def get(self, staff_id: str) -> Optional[TelegramLink]:
        async with self.db.session() as s:
            row = await s.get(TelegramLinkRow, staff_id)
            return _telegram(row) if row else None

    async def unlink(self, staff_id: str) -> Optional[TelegramLink]:
        async with self.db.session() as s, s.begin():
            row = await s.get(TelegramLinkRow, staff_id)
            if row is None:
                return None
            link = _telegram(row)
            await s.delete(row)
            return link

    async def unlink_chat(self, chat_id: str) -> List[str]:
        async with self.db.session() as s, s.begin():
            rows = (await s.scalars(select(TelegramLinkRow).where(TelegramLinkRow.chat_id == chat_id))).all()
            staff_ids = [r.staff_id for r in rows]
            for r in rows:
                await s.delete(r)
            return staff_ids


def _telegram(r: TelegramLinkRow) -> TelegramLink:
    return TelegramLink(r.staff_id, r.chat_id, r.display, r.linked_at)


class SqlAuditLog:
    def __init__(self, db: Database):
        self.db = db

    async def record(self, e: AuditEvent) -> None:
        async with self.db.session() as s, s.begin():
            s.add(_audit_row(e))

    async def list(self, limit: int = 200, entity_id: Optional[str] = None) -> List[AuditEvent]:
        q = select(AuditRow)
        if entity_id:
            q = q.where(AuditRow.entity_id == entity_id)
        async with self.db.session() as s:
            rows = (await s.scalars(q.order_by(AuditRow.id.desc()).limit(limit))).all()
            return [AuditEvent(r.actor, r.action, r.entity_type, r.entity_id, r.detail, r.at, r.id)
                    for r in rows]


def _audit_row(e: AuditEvent) -> AuditRow:
    return AuditRow(at=e.at, actor=e.actor, action=e.action, entity_type=e.entity_type,
                    entity_id=e.entity_id, detail=e.detail)
