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
    ACKNOWLEDGED = "ACKNOWLEDGED"
    UNASSIGNED = "UNASSIGNED"      # nobody on duty; retried

    @property
    def is_open(self) -> bool:
        return self is not AlertStatus.ACKNOWLEDGED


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
