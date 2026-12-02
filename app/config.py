"""Runtime configuration (12-factor: everything overridable via environment)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Optional


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "Multilingual Medical Triage Classifier"
    api_prefix: str = "/api/v1"
    # charngram (default, dependency-free) | transformer | none
    semantic_backend: str = field(default_factory=lambda: os.environ.get("TRIAGE_SEMANTIC_BACKEND", "charngram"))
    semantic_threshold: Optional[float] = field(
        default_factory=lambda: float(os.environ["TRIAGE_SEMANTIC_THRESHOLD"])
        if os.environ.get("TRIAGE_SEMANTIC_THRESHOLD") else None)
    emergency_number: str = field(default_factory=lambda: os.environ.get("TRIAGE_EMERGENCY_NUMBER", "911 / 103"))
    review_confidence_threshold: float = field(
        default_factory=lambda: _env_float("TRIAGE_REVIEW_CONFIDENCE", 0.75))
    # Seconds a dispatched alert may stay unacknowledged before escalation.
    ack_timeouts: Dict[str, float] = field(default_factory=lambda: {
        "CRITICAL": _env_float("TRIAGE_ACK_TIMEOUT_CRITICAL", 60),
        "HIGH": _env_float("TRIAGE_ACK_TIMEOUT_HIGH", 300),
        "NORMAL": _env_float("TRIAGE_ACK_TIMEOUT_NORMAL", 1800),
    })
    escalation_check_interval: float = field(
        default_factory=lambda: _env_float("TRIAGE_ESCALATION_INTERVAL", 5))
    webhook_url: Optional[str] = field(default_factory=lambda: os.environ.get("TRIAGE_ALERT_WEBHOOK_URL"))
    log_level: str = field(default_factory=lambda: os.environ.get("TRIAGE_LOG_LEVEL", "INFO"))
