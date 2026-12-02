"""Booking aggregate and the routing decision that produced it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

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
