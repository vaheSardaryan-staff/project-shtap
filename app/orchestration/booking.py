"""Appointment booking loop with triage-driven interception."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from app.engine.messages import localized
from app.engine.triage_service import TriageService
from app.orchestration.notifications import Alert, AlertService
from app.orchestration.router import PriorityRouter, RoutingDecision
from app.schemas import (
    AppointmentOut, BookingRequest, BookingResponse, RouteAction, RoutingOut, TriageRequest,
    TriageResponse,
)


class BookingStatus:
    CONFIRMED = "CONFIRMED"
    FAST_TRACKED = "FAST_TRACKED"
    INTERCEPTED_EMERGENCY = "INTERCEPTED_EMERGENCY"
    INTERCEPTED_CALLBACK = "INTERCEPTED_CALLBACK"
    PENDING_NURSE_REVIEW = "PENDING_NURSE_REVIEW"


_STATUS_BY_ACTION = {
    RouteAction.EMERGENCY_INTERCEPT: BookingStatus.INTERCEPTED_EMERGENCY,
    RouteAction.CLINICIAN_CALLBACK: BookingStatus.INTERCEPTED_CALLBACK,
    RouteAction.NURSE_REVIEW: BookingStatus.PENDING_NURSE_REVIEW,
    RouteAction.FAST_TRACK: BookingStatus.FAST_TRACKED,
    RouteAction.STANDARD_BOOKING: BookingStatus.CONFIRMED,
    RouteAction.ROUTINE_BOOKING: BookingStatus.CONFIRMED,
}

# action → (lead time, slot type, clinician role)
_SLOT_POLICY = {
    RouteAction.FAST_TRACK: (timedelta(minutes=30), "urgent_same_day", "physician"),
    RouteAction.STANDARD_BOOKING: (timedelta(hours=3), "standard", "general_practitioner"),
    RouteAction.ROUTINE_BOOKING: (timedelta(days=1), "routine_or_telemedicine", "general_practitioner"),
}

_BOOKING_MESSAGES = {
    BookingStatus.INTERCEPTED_EMERGENCY: {
        "en": "Booking stopped: your symptoms may be an emergency.",
        "ru": "Запись остановлена: ваши симптомы могут указывать на неотложное состояние.",
        "hy": "Հերթագրումը դադարեցված է․ ձեր ախտանիշները կարող են վկայել շտապ վիճակի մասին։",
    },
    BookingStatus.INTERCEPTED_CALLBACK: {
        "en": "Booking paused: a clinician will call you back urgently.",
        "ru": "Запись приостановлена: врач срочно перезвонит вам.",
        "hy": "Հերթագրումը կասեցված է․ բժիշկը շտապ հետ կզանգի ձեզ։",
    },
    BookingStatus.PENDING_NURSE_REVIEW: {
        "en": "Your request is being reviewed by a triage nurse before booking.",
        "ru": "Перед записью ваш запрос проверит медсестра.",
        "hy": "Հերթագրումից առաջ ձեր հայտը կվերանայի բուժքույրը։",
    },
    BookingStatus.FAST_TRACKED: {
        "en": "Urgent same-day appointment booked.",
        "ru": "Срочный приём на сегодня забронирован.",
        "hy": "Նույն օրվա հրատապ ընդունելությունն ամրագրված է։",
    },
    BookingStatus.CONFIRMED: {
        "en": "Appointment booked.",
        "ru": "Приём забронирован.",
        "hy": "Ընդունելությունն ամրագրված է։",
    },
}


@dataclass
class Booking:
    booking_id: str
    patient_id: str
    status: str
    created_at: datetime
    decision: RoutingDecision
    assessment: TriageResponse
    appointment: Optional[AppointmentOut] = None
    alert_id: Optional[str] = None
    message: str = ""
    extra: Dict[str, str] = field(default_factory=dict)

    def to_response(self) -> BookingResponse:
        return BookingResponse(
            booking_id=self.booking_id, patient_id=self.patient_id, status=self.status,
            created_at=self.created_at,
            routing=RoutingOut(
                action=self.decision.action, intercepted=self.decision.intercept_booking,
                alert_priority=self.decision.alert_priority.name if self.decision.alert_priority is not None else None,
                reason=self.decision.reason),
            appointment=self.appointment, alert_id=self.alert_id, message=self.message,
            triage=self.assessment,
        )


class BookingService:
    def __init__(self, triage: TriageService, router: PriorityRouter, alerts: AlertService):
        self.triage = triage
        self.router = router
        self.alerts = alerts
        self._bookings: Dict[str, Booking] = {}
        self._lock = threading.Lock()

    def request(self, req: BookingRequest) -> Booking:
        assessment = self.triage.assess(
            TriageRequest(text=req.text, language=req.language, patient=req.patient))
        decision = self.router.decide(assessment)
        lang = assessment.language.response_language
        status = _STATUS_BY_ACTION[decision.action]

        booking = Booking(
            booking_id=f"BKG-{uuid.uuid4().hex[:10].upper()}", patient_id=req.patient_id,
            status=status, created_at=datetime.now(timezone.utc), decision=decision,
            assessment=assessment,
        )

        if not decision.intercept_booking:
            lead, slot_type, role = _SLOT_POLICY[decision.action]
            start = req.preferred_time if (req.preferred_time and decision.action != RouteAction.FAST_TRACK) \
                else booking.created_at + lead
            booking.appointment = AppointmentOut(slot_start=start, slot_type=slot_type, clinician_role=role)

        if decision.alert_priority is not None:
            alert = self.alerts.publish(Alert(
                priority=decision.alert_priority,
                title=self._alert_title(assessment, decision),
                summary=self._alert_summary(assessment, req),
                triage_level=assessment.priority.level,
                assessment_id=assessment.assessment_id,
                flags=list(assessment.flags),
                booking_id=booking.booking_id,
                patient_id=req.patient_id,
                language=assessment.language.detected,
            ))
            booking.alert_id = alert.alert_id

        booking.message = f"{localized(_BOOKING_MESSAGES[status], lang)} {assessment.recommendation}"
        with self._lock:
            self._bookings[booking.booking_id] = booking
        return booking

    def get(self, booking_id: str) -> Optional[Booking]:
        return self._bookings.get(booking_id)

    # ------------------------------------------------------------------
    @staticmethod
    def _alert_title(a: TriageResponse, decision: RoutingDecision) -> str:
        if decision.action == RouteAction.NURSE_REVIEW:
            reasons = ", ".join(r.replace("_", " ") for r in a.review_reasons)
            return f"Nurse review needed · {reasons} (provisional P{a.priority.level})"
        pathway = f" · {', '.join(a.flags)}" if a.flags else ""
        return f"P{a.priority.level} {a.priority.code}{pathway}"

    @staticmethod
    def _alert_summary(a: TriageResponse, req: BookingRequest) -> str:
        findings = "; ".join(f"{f.term} [SCTID {f.sctid}]" for f in a.findings) or "no coded findings"
        age = f"{a.demographics.age_years:g} y" if a.demographics.age_years is not None else "age n/a"
        contact = f" · phone {req.contact_phone}" if req.contact_phone else ""
        rules = ", ".join(r.id for r in a.fired_rules) or "score only"
        return (f"Patient {req.patient_id} ({age}, lang {a.language.detected}){contact}. "
                f"Findings: {findings}. Score {a.priority.score:g}; rules: {rules}.")
