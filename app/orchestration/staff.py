"""Escalation chain: who gets an alert. Pure functions plus the demo roster seed."""
from __future__ import annotations

from typing import List, Optional, Sequence

from app.domain.staff import StaffMember

DEFAULT_ROSTER: List[StaffMember] = [
    StaffMember("N-01", "Triage Nurse A. Hakobyan", "triage_nurse", ["hy", "ru", "en"], True, 1),
    StaffMember("N-02", "Triage Nurse M. Ivanova", "triage_nurse", ["ru", "en"], True, 1),
    StaffMember("D-01", "Dr. S. Grigoryan (ED physician)", "physician", ["hy", "ru", "en"], True, 2),
    StaffMember("D-02", "Dr. K. Petrosyan (ED physician)", "physician", ["hy", "ru"], False, 2),
    StaffMember("D-99", "Dr. L. Sargsyan (Senior on-call)", "senior_physician", ["hy", "ru", "en"], True, 3),
]


def select_responder(members: Sequence[StaffMember], step: int, language: Optional[str] = None,
                     min_rank: int = 1) -> Optional[StaffMember]:
    """Pick the responder for escalation ``step`` (0-based)."""
    on_duty = sorted((m for m in members if m.on_duty and m.escalation_rank >= min_rank),
                     key=lambda m: (m.escalation_rank, m.staff_id))
    if not on_duty:
        return None
    ranks = sorted({m.escalation_rank for m in on_duty})
    rank = ranks[min(step, len(ranks) - 1)]
    candidates = [m for m in on_duty if m.escalation_rank == rank]
    if language:
        candidates.sort(key=lambda m: language not in m.languages)
    return candidates[0]
