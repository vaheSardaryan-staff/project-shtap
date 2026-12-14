"""Booking aggregate and the routing decision that produced it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import List, Optional

from app.domain.alerts import AlertPriority
from app.domain.triage import Assessment


class RouteAction(str, Enum):
    EMERGENCY_INTERCEPT = "EMERGENCY_INTERCEPT"
    CLINICIAN_CALLBACK = "CLINICIAN_CALLBACK"
    NURSE_REVIEW = "NURSE_REVIEW"
    FAST_TRACK = "FAST_TRACK"
    STANDARD_BOOKING = "STANDARD_BOOKING"
    ROUTINE_BOOKING = "ROUTINE_BOOKING"


class BookingStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    FAST_TRACKED = "FAST_TRACKED"
    INTERCEPTED_EMERGENCY = "INTERCEPTED_EMERGENCY"
    INTERCEPTED_CALLBACK = "INTERCEPTED_CALLBACK"
    PENDING_NURSE_REVIEW = "PENDING_NURSE_REVIEW"


@dataclass(frozen=True)
class RoutingDecision:
    action: RouteAction
    intercept_booking: bool
    alert_priority: Optional[AlertPriority]
    reason: str


@dataclass
class Appointment:
    slot_start: datetime
    slot_type: str
    clinician_role: str


@dataclass
class Booking:
    booking_id: str
    patient_id: str
    status: BookingStatus
    created_at: datetime
    decision: RoutingDecision
    assessment: Assessment
    appointment: Optional[Appointment] = None
    alert_id: Optional[str] = None
    message: str = ""
    contact_phone: Optional[str] = None
    contact_name: Optional[str] = None


@dataclass(frozen=True)
class ProgressStep:
    """One stage of a request as the patient sees it."""
    key: str                      # received | appointment | notified | escalated | handling | resolved
    done: bool
    at: Optional[datetime] = None


@dataclass(frozen=True)
class BookingProgress:
    """What anyone holding the reference may see: the stage of the request, never its content.

    No name, phone, symptom text or staff names, so a leaked reference reveals only how far the request got.
    """
    booking_id: str
    status: BookingStatus
    action: RouteAction
    triage_level: int
    created_at: datetime
    steps: List[ProgressStep]
    appointment: Optional[Appointment] = None
    handled_by: Optional[str] = None      # the clinician's role (triage_nurse, physician…), not who

    @property
    def stage(self) -> str:
        """The first step still to happen, or "complete"."""
        return next((s.key for s in self.steps if not s.done), "complete")
