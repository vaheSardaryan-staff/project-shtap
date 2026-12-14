"""Staff alert aggregate: priority, lifecycle state and an append-only history."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum
from typing import Any, Dict, List, Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AlertPriority(IntEnum):
    """Lower value = more urgent, so it sorts first in a priority queue."""
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2


class AlertStatus(str, Enum):
    QUEUED = "QUEUED"
    DISPATCHED = "DISPATCHED"
    ESCALATED = "ESCALATED"
    ACKNOWLEDGED = "ACKNOWLEDGED"  # a clinician is handling it; escalation stops
    UNASSIGNED = "UNASSIGNED"      # nobody on duty; retried
    RESOLVED = "RESOLVED"          # the outcome is recorded: the loop is closed

    @property
    def is_open(self) -> bool:
        """Still waiting for someone to take it (escalation runs only while open)."""
        return self not in (AlertStatus.ACKNOWLEDGED, AlertStatus.RESOLVED)


class Outcome(str, Enum):
    """How a clinician closed the loop on a call-back or review (closed-loop communication)."""
    EMERGENCY_CARE = "EMERGENCY_CARE"            # ambulance called, or sent to an emergency department
    SEEN_TODAY = "SEEN_TODAY"                    # seen or booked the same day
    APPOINTMENT_BOOKED = "APPOINTMENT_BOOKED"    # a later, routine appointment
    ADVICE_GIVEN = "ADVICE_GIVEN"                # advice or self-care; no appointment needed
    NOT_REACHED = "NOT_REACHED"                  # unanswered after the required number of attempts
    OTHER = "OTHER"                              # explained in the note (duplicate, handled elsewhere…)


@dataclass
class AlertEvent:
    at: datetime
    event: str
    detail: str = ""
    id: Optional[int] = None


@dataclass
class Alert:
    priority: AlertPriority
    title: str
    summary: str
    triage_level: int
    assessment_id: str
    flags: List[str] = field(default_factory=list)
    # Structured context for the clinician: coded findings, age, phone, patient's own words.
    details: Dict[str, Any] = field(default_factory=dict)
    booking_id: Optional[str] = None
    patient_id: Optional[str] = None
    language: Optional[str] = None
    alert_id: str = field(default_factory=lambda: f"ALR-{uuid.uuid4().hex[:12].upper()}")
    status: AlertStatus = AlertStatus.QUEUED
    created_at: datetime = field(default_factory=utcnow)
    assigned_to: Optional[str] = None
    escalation_step: int = 0
    ack_deadline: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    history: List[AlertEvent] = field(default_factory=list)
    # Optimistic-locking token.
    version: int = 0

    def log(self, event: str, detail: str = "") -> None:
        self.history.append(AlertEvent(utcnow(), event, detail))

    @property
    def contact_attempts(self) -> int:
        """Unanswered calls to the patient so far."""
        return sum(e.event == "contact_attempt" for e in self.history)

    def first(self, event: str) -> Optional[datetime]:
        """When ``event`` first happened, if it has."""
        return next((e.at for e in self.history if e.event == event), None)
