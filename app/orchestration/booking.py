"""Appointment booking loop with triage-driven interception."""
from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from app.domain.alerts import Alert, AlertStatus
from app.domain.booking import (
    Appointment,
    Booking,
    BookingProgress,
    BookingStatus,
    ProgressStep,
    RouteAction,
    RoutingDecision,
)
from app.domain.ports import AuditLog, BookingRepository
from app.domain.staff import AuditEvent
from app.domain.triage import Assessment, PatientInfo, TriageInput
from app.engine.messages import HUMAN_REVIEW, localized
from app.engine.triage_service import TriageService
from app.orchestration.notifications import AlertService
from app.orchestration.router import PriorityRouter


@dataclass(frozen=True)
class BookingInput:
    patient_id: str
    text: str
    language: Optional[str] = None
    patient: PatientInfo = field(default_factory=PatientInfo)
    contact_phone: Optional[str] = None
    preferred_time: Optional[datetime] = None
    contact_name: Optional[str] = None


_STATUS_BY_ACTION = {
    RouteAction.EMERGENCY_INTERCEPT: BookingStatus.INTERCEPTED_EMERGENCY,
    RouteAction.CLINICIAN_CALLBACK: BookingStatus.INTERCEPTED_CALLBACK,
    RouteAction.NURSE_REVIEW: BookingStatus.PENDING_NURSE_REVIEW,
    RouteAction.FAST_TRACK: BookingStatus.FAST_TRACKED,
    RouteAction.STANDARD_BOOKING: BookingStatus.CONFIRMED,
    RouteAction.ROUTINE_BOOKING: BookingStatus.CONFIRMED,
}

# action → (lead time, slot type, clinician role)
_SLOT_POLICY: Dict[RouteAction, Tuple[timedelta, str, str]] = {
    RouteAction.FAST_TRACK: (timedelta(minutes=30), "urgent_same_day", "physician"),
    RouteAction.STANDARD_BOOKING: (timedelta(hours=3), "standard", "general_practitioner"),
    RouteAction.ROUTINE_BOOKING: (timedelta(days=1), "routine_or_telemedicine", "general_practitioner"),
}

_BOOKING_MESSAGES = {
    BookingStatus.INTERCEPTED_EMERGENCY: {
        "en": "Booking stopped: no appointment was made.",
        "ru": "Запись остановлена: приём не назначен.",
        "hy": "Հերթագրումը դադարեցված է․ ընդունելություն չի նշանակվել։",
    },
    BookingStatus.INTERCEPTED_CALLBACK: {
        "en": "Booking paused: no appointment was made. Clinic staff have been alerted to your request.",
        "ru": "Запись приостановлена: приём не назначен. Персонал клиники уведомлён о вашем запросе.",
        "hy": ("Հերթագրումը կասեցված է․ ընդունելություն չի նշանակվել։ "
               "Կլինիկայի անձնակազմը տեղեկացված է ձեր հայտի մասին։"),
    },
    BookingStatus.PENDING_NURSE_REVIEW: {
        "en": "Your request is on hold for nurse review. No appointment has been scheduled.",
        "ru": "Ваш запрос ожидает проверки медсестрой. Приём не назначен.",
        "hy": "Ձեր հայտը սպասում է բուժքրոջ վերանայմանը։ Ընդունելություն չի նշանակվել։",
    },
    BookingStatus.FAST_TRACKED: {
        "en": "Same-day appointment request recorded; staff have been notified.",
        "ru": "Заявка на приём сегодня зарегистрирована; персонал уведомлён.",
        "hy": "Նույն օրվա ընդունելության հայտը գրանցված է․ անձնակազմը տեղեկացված է։",
    },
    BookingStatus.CONFIRMED: {
        "en": "Appointment request recorded.",
        "ru": "Заявка на приём зарегистрирована.",
        "hy": "Ընդունելության հայտը գրանցված է։",
    },
}


def _english_term(fsn: str) -> str:
    """'Chest pain (finding)' -> 'Chest pain': staff see one language regardless of the patient's."""
    return re.sub(r"\s*\([^()]+\)\s*$", "", fsn)


class BookingService:
    def __init__(self, triage: TriageService, router: PriorityRouter, alerts: AlertService,
                 bookings: BookingRepository, audit: AuditLog):
        self.triage = triage
        self.router = router
        self.alerts = alerts
        self.repo = bookings
        self.audit = audit

    async def request(self, req: BookingInput) -> Booking:
        assessment = await asyncio.to_thread(
            self.triage.assess, TriageInput(text=req.text, language=req.language, patient=req.patient))
        decision = self.router.decide(assessment)
        status = _STATUS_BY_ACTION[decision.action]
        now = datetime.now(timezone.utc)
        booking = Booking(
            booking_id=f"BKG-{uuid.uuid4().hex[:12].upper()}", patient_id=req.patient_id,
            status=status, created_at=now, decision=decision, assessment=assessment,
            contact_phone=req.contact_phone, contact_name=req.contact_name,
        )
        if not decision.intercept_booking:
            lead, slot_type, role = _SLOT_POLICY[decision.action]
            start = req.preferred_time if (req.preferred_time and decision.action != RouteAction.FAST_TRACK
                                           and req.preferred_time > now) else now + lead
            booking.appointment = Appointment(slot_start=start, slot_type=slot_type, clinician_role=role)

        lang = assessment.language.response_language
        booking.message = f"{localized(_BOOKING_MESSAGES[status], lang)} {self._advice(assessment, status, lang)}"

        alert: Optional[Alert] = None
        if decision.alert_priority is not None:
            alert = Alert(
                priority=decision.alert_priority,
                title=self._alert_title(assessment, decision),
                summary=self._alert_summary(assessment, req),
                triage_level=assessment.priority.level,
                assessment_id=assessment.assessment_id,
                flags=list(assessment.flags),
                details={**self._alert_details(assessment, req), "booking_status": status.value},
                booking_id=booking.booking_id,
                patient_id=req.patient_id,
                language=assessment.language.detected,
            )
            booking.alert_id = alert.alert_id

        audit = [AuditEvent("public", "booking.created", "booking", booking.booking_id,
                            f"{status.value} P{assessment.priority.level} {decision.action.value}")]
        if alert is not None:
            audit.append(self.alerts.prepare(alert))
        # Booking, alert and audit entries are committed together, then the alert is queued.
        await self.repo.add(booking, alert, audit)
        if alert is not None:
            self.alerts.schedule(alert)
        return booking

    async def get(self, booking_id: str) -> Optional[Booking]:
        return await self.repo.get(booking_id)

    async def list_recent(self, limit: int = 50) -> List[Booking]:
        return await self.repo.list_recent(limit)

    async def progress(self, booking_id: str) -> Optional[BookingProgress]:
        """The patient-facing stages of a request, read from its alert's history."""
        booking = await self.repo.get(booking_id)
        if booking is None:
            return None
        steps = [ProgressStep("received", True, booking.created_at)]
        if booking.appointment is not None:
            steps.append(ProgressStep("appointment", True, booking.created_at))
        handled_by: Optional[str] = None
        alert = await self.alerts.get(booking.alert_id) if booking.alert_id else None
        if alert is not None:
            first: Dict[str, datetime] = {}
            for event in alert.history:
                first.setdefault(event.event, event.at)
            acknowledged = alert.status in (AlertStatus.ACKNOWLEDGED, AlertStatus.RESOLVED)
            # A clinician can pick up an alert before it reaches anyone (e.g. nobody was on duty).
            steps.append(ProgressStep("notified", "dispatched" in first or acknowledged,
                                      first.get("dispatched", first.get("acknowledged"))))
            if "escalated" in first:
                steps.append(ProgressStep("escalated", True, first["escalated"]))
            steps.append(ProgressStep("handling", acknowledged, first.get("acknowledged")))
            if alert.status is AlertStatus.RESOLVED:
                # The loop is closed. The patient sees that, never the clinical outcome itself.
                steps.append(ProgressStep("resolved", True, first.get("resolved")))
            if acknowledged and alert.acknowledged_by:
                member = await self.alerts.staff.get(alert.acknowledged_by)
                handled_by = member.role if member else None
        return BookingProgress(
            booking_id=booking.booking_id, status=booking.status, action=booking.decision.action,
            triage_level=booking.assessment.priority.level, created_at=booking.created_at,
            steps=steps, appointment=booking.appointment, handled_by=handled_by,
        )
    @staticmethod
    def _advice(a: Assessment, status: BookingStatus, lang: str) -> str:
        """A held P4/P5 request gets only the review notice: routine or self-care advice would contradict the hold."""
        if status == BookingStatus.PENDING_NURSE_REVIEW and a.priority.level >= 4:
            return localized(HUMAN_REVIEW, lang)
        return a.recommendation

    @staticmethod
    def _alert_title(a: Assessment, decision: RoutingDecision) -> str:
        if decision.action == RouteAction.NURSE_REVIEW:
            reasons = ", ".join(r.replace("_", " ") for r in a.review_reasons)
            return f"Nurse review needed · {reasons} (provisional P{a.priority.level})"
        pathway = f" · {', '.join(a.flags)}" if a.flags else ""
        return f"P{a.priority.level} {a.priority.code}{pathway}"

    @staticmethod
    def _alert_details(a: Assessment, req: BookingInput) -> Dict[str, object]:
        return {
            "findings": [{"sctid": f.sctid, "term": _english_term(f.fsn), "modifiers": f.modifiers}
                         for f in a.findings],
            "age_years": a.demographics.age_years,
            "pregnant": a.demographics.pregnant,
            "postpartum": a.demographics.postpartum,
            **({"conflicts": list(a.demographics.conflicts)} if a.demographics.conflicts else {}),
            "contact_phone": req.contact_phone,
            "contact_name": req.contact_name,
            "patient_text": req.text,
            "language": a.language.detected,
            # Typed in Latin letters: show staff how the text was read, so a misreading is easy to spot.
            **({"romanized": True, "read_as": a.normalized_text} if a.language.romanized else {}),
            "score": a.priority.score,
            "rules": [r.id for r in a.fired_rules],
        }

    @staticmethod
    def _alert_summary(a: Assessment, req: BookingInput) -> str:
        findings = "; ".join(f"{_english_term(f.fsn)} [SCTID {f.sctid}]" for f in a.findings) or "no coded findings"
        age = f"{a.demographics.age_years:g} y" if a.demographics.age_years is not None else "age n/a"
        contact = (f" · {req.contact_name}" if req.contact_name else "") + (
            f" · phone {req.contact_phone}" if req.contact_phone else "")
        rules = ", ".join(r.id for r in a.fired_rules) or "score only"
        return (f"Patient {req.patient_id} ({age}, lang {a.language.detected}){contact}. "
                f"Findings: {findings}. Score {a.priority.score:g}; rules: {rules}.")
