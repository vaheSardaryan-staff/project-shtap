"""Clinical staff, user accounts and the audit trail."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional

from app.domain.alerts import utcnow


@dataclass
class StaffMember:
    staff_id: str
    name: str
    role: str                     # triage_nurse | physician | senior_physician
    languages: List[str] = field(default_factory=list)
    on_duty: bool = True
    escalation_rank: int = 1      # 1 = first responder; higher = escalation target


class UserRole(str, Enum):
    NURSE = "nurse"
    PHYSICIAN = "physician"
    ADMIN = "admin"


@dataclass
class User:
    username: str
    display_name: str
    role: UserRole
    password_hash: str
    staff_id: Optional[str] = None
    active: bool = True


@dataclass
class TelegramLink:
    """A clinician's Telegram chat, linked by the clinician through a one-time code (Connect Telegram)."""
    staff_id: str
    chat_id: str
    display: str                     # the Telegram name shown back to the clinician, e.g. "Vahe S. @vahe"
    linked_at: datetime


@dataclass
class AuditEvent:
    actor: str                       # username, "system" or "public"
    action: str
    entity_type: str
    entity_id: str
    detail: str = ""
    at: datetime = field(default_factory=utcnow)
    id: Optional[int] = None
