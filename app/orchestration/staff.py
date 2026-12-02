"""On-duty medical staff roster and escalation chain."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class StaffMember:
    staff_id: str
    name: str
    role: str                     # triage_nurse | physician | senior_physician
    languages: List[str] = field(default_factory=list)
    on_duty: bool = True
    escalation_rank: int = 1      # 1 = first responder; higher = escalation target


DEFAULT_ROSTER = [
    StaffMember("N-01", "Triage Nurse A. Hakobyan", "triage_nurse", ["hy", "ru", "en"], True, 1),
    StaffMember("N-02", "Triage Nurse M. Ivanova", "triage_nurse", ["ru", "en"], True, 1),
    StaffMember("D-01", "Dr. S. Grigoryan (ED physician)", "physician", ["hy", "ru", "en"], True, 2),
    StaffMember("D-02", "Dr. K. Petrosyan (ED physician)", "physician", ["hy", "ru"], False, 2),
    StaffMember("D-99", "Dr. L. Sargsyan (Senior on-call)", "senior_physician", ["hy", "ru", "en"], True, 3),
]


class StaffRoster:
    """Thread-safe in-memory roster (swap for HR / rota system in production)."""

    def __init__(self, members: Optional[List[StaffMember]] = None):
        self._lock = threading.Lock()
        self._members: Dict[str, StaffMember] = {
            m.staff_id: StaffMember(**vars(m)) for m in (members or DEFAULT_ROSTER)
        }

    def all(self) -> List[StaffMember]:
        with self._lock:
            return sorted(self._members.values(), key=lambda m: (m.escalation_rank, m.staff_id))

    def get(self, staff_id: str) -> Optional[StaffMember]:
        return self._members.get(staff_id)

    def set_on_duty(self, staff_id: str, on_duty: bool) -> StaffMember:
        with self._lock:
            member = self._members[staff_id]
            member.on_duty = on_duty
            return member

    def on_duty(self) -> List[StaffMember]:
        return [m for m in self.all() if m.on_duty]

    def responder_for(self, step: int, language: Optional[str] = None,
                      min_rank: int = 1) -> Optional[StaffMember]:
        """Pick the responder for escalation ``step`` (0-based).

        Ranks are walked upward from ``min_rank``; within a rank, staff who
        speak the patient's language are preferred.
        """
        on_duty = [m for m in self.on_duty() if m.escalation_rank >= min_rank]
        if not on_duty:
            return None
        ranks = sorted({m.escalation_rank for m in on_duty})
        rank = ranks[min(step, len(ranks) - 1)]
        candidates = [m for m in on_duty if m.escalation_rank == rank]
        if language:
            candidates.sort(key=lambda m: language not in m.languages)
        return candidates[0]
