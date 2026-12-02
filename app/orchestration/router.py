"""Priority router: maps a triage assessment onto an orchestration action.

The routing policy is an explicit, auditable table.  High-urgency
classifications *intercept* the self-service booking loop: no appointment
slot is offered and on-duty staff are alerted through the priority queue.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from app.orchestration.notifications import AlertPriority
from app.schemas import RouteAction, TriageResponse

# level → (action, intercept booking?, alert priority)
ROUTING_POLICY: Dict[int, Tuple[RouteAction, bool, Optional[AlertPriority]]] = {
    1: (RouteAction.EMERGENCY_INTERCEPT, True, AlertPriority.CRITICAL),
    2: (RouteAction.CLINICIAN_CALLBACK, True, AlertPriority.HIGH),
    3: (RouteAction.FAST_TRACK, False, AlertPriority.NORMAL),
    4: (RouteAction.STANDARD_BOOKING, False, None),
    5: (RouteAction.ROUTINE_BOOKING, False, None),
}

# Pathway flags that always notify staff at least at HIGH priority.
ALWAYS_ALERT_FLAGS = frozenset({"MENTAL_HEALTH_CRISIS", "STROKE_PATHWAY", "SEPSIS_SCREEN"})


@dataclass(frozen=True)
class RoutingDecision:
    action: RouteAction
    intercept_booking: bool
    alert_priority: Optional[AlertPriority]
    reason: str


class PriorityRouter:
    def decide(self, assessment: TriageResponse) -> RoutingDecision:
        level = assessment.priority.level
        action, intercept, priority = ROUTING_POLICY[level]
        reason = f"Triage level {level} ({assessment.priority.code})"

        if assessment.requires_human_review and level >= 3:
            # Uncertain assessments are never silently auto-booked.
            action, intercept = RouteAction.NURSE_REVIEW, True
            priority = priority if priority is not None else AlertPriority.NORMAL
            reason += f"; human review required ({', '.join(assessment.review_reasons)})"

        critical_flags = sorted(ALWAYS_ALERT_FLAGS & set(assessment.flags))
        if critical_flags and (priority is None or priority > AlertPriority.HIGH):
            priority = AlertPriority.HIGH
            reason += f"; pathway flags {critical_flags}"
        return RoutingDecision(action, intercept, priority, reason)
