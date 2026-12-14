"""Public HTTP contract (Pydantic v2 DTOs) and their mapping to and from the domain."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.alerts import Alert, Outcome
from app.domain.booking import Booking, BookingProgress, RouteAction
from app.domain.staff import AuditEvent, StaffMember
from app.domain.triage import COMORBIDITY_KEYS, PatientInfo, TriageInput
from app.orchestration.booking import BookingInput

Language = Literal["hy", "ru", "en"]
class PatientInfoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age_years: Optional[float] = Field(None, ge=0, le=120, description="Age in years (0.25 = 3 months)")
    sex: Optional[Literal["female", "male"]] = None
    pregnant: Optional[bool] = None
    postpartum: Optional[bool] = Field(None, description="Gave birth within the last 6 weeks")
    comorbidities: List[str] = Field(default_factory=list, description=f"Any of {list(COMORBIDITY_KEYS)}")

    @field_validator("comorbidities")
    @classmethod
    def _known_comorbidities(cls, value: List[str]) -> List[str]:
        unknown = sorted(set(value) - set(COMORBIDITY_KEYS))
        if unknown:
            raise ValueError(f"unknown comorbidities {unknown}; allowed: {list(COMORBIDITY_KEYS)}")
        return sorted(set(value))

    def to_domain(self) -> PatientInfo:
        return PatientInfo(self.age_years, self.sex, self.pregnant, self.postpartum,
                           tuple(self.comorbidities))


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "text": "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք",
        "patient": {"age_years": 58, "sex": "male", "comorbidities": ["diabetes"]},
    }]})

    text: str = Field(..., min_length=2, max_length=4000, description="Free-text symptom description")
    language: Optional[Language] = Field(None, description="Optional UI language hint")
    patient: PatientInfoIn = Field(default_factory=PatientInfoIn)

    def to_domain(self) -> TriageInput:
        return TriageInput(self.text, self.language, self.patient.to_domain())


class BatchTriageRequest(BaseModel):
    items: List[TriageRequest] = Field(..., min_length=1, max_length=100)


class BookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "patient_id": "P-1001",
        "text": "У меня болит горло и насморк уже 3 дня",
        "patient": {"age_years": 34},
    }]})

    patient_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[\w\-.]+$")
    text: str = Field(..., min_length=2, max_length=4000)
    language: Optional[Language] = None
    patient: PatientInfoIn = Field(default_factory=PatientInfoIn)
    contact_phone: Optional[str] = Field(None, max_length=32, pattern=r"^\+?[\d\s\-()]{5,32}$")
    contact_name: Optional[str] = Field(None, max_length=100, description="How staff should address the patient")
    preferred_time: Optional[datetime] = None

    @field_validator("contact_name")
    @classmethod
    def _name(cls, value: Optional[str]) -> Optional[str]:
        return " ".join(value.split()) or None if value is not None else None

    @field_validator("preferred_time")
    @classmethod
    def _aware(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None and value.tzinfo is None:
            raise ValueError("preferred_time must include a timezone offset")
        return value

    def to_domain(self) -> BookingInput:
        return BookingInput(self.patient_id, self.text, self.language, self.patient.to_domain(),
                            self.contact_phone, self.preferred_time, contact_name=self.contact_name)


class AcknowledgeRequest(BaseModel):
    """The acknowledging clinician is taken from the access token, never from the body."""
    model_config = ConfigDict(extra="forbid")
    note: Optional[str] = Field(None, max_length=500)


class ContactAttemptRequest(BaseModel):
    """An unanswered call to the patient. The caller is taken from the access token."""
    model_config = ConfigDict(extra="forbid")
    note: Optional[str] = Field(None, max_length=500, description="e.g. 'voicemail left'")


class ResolveRequest(BaseModel):
    """How the request ended (closed-loop communication). The clinician is taken from the access token."""
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [
        {"outcome": "EMERGENCY_CARE", "note": "Ambulance called; patient on the way to the ED"}]})
    outcome: Outcome
    note: Optional[str] = Field(None, max_length=500)
    safety_net: bool = Field(False, description="The patient was told to call again, or 103 / 112, if worse")

    @model_validator(mode="after")
    def _other_needs_a_note(self) -> "ResolveRequest":
        if self.outcome is Outcome.OTHER and not (self.note and self.note.strip()):
            raise ValueError("explain an 'other' outcome in the note")
        return self


class DutyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on_duty: bool


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)
class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LanguageOut(_Out):
    detected: str
    confidence: float
    mixed: bool
    distribution: Dict[str, float]
    response_language: str
    romanized: bool = False


class PriorityOut(_Out):
    level: int = Field(..., ge=1, le=5)
    code: str
    color: str
    label: str
    score: float
    max_wait_minutes: int
    raised_by_rule: bool


class FindingOut(_Out):
    sctid: str
    key: str
    fsn: str
    term: str
    body_system: str
    evidence: str
    span: List[int]
    modifiers: List[str]
    source: str
    confidence: float
    negation_cue: Optional[str] = None
    temporal_cue: Optional[str] = None


class HighlightOut(_Out):
    start: int = Field(..., description="Start in source_text (Unicode code points)")
    end: int
    status: str = Field(..., description="present | negated | historical")
    key: str
    term: str
    approximate: bool


class FiredRuleOut(_Out):
    id: str
    title: str
    category: str
    add: float
    floor: Optional[int]
    flags: List[str]
    rationale: str
    patient_factors: List[str] = Field(default_factory=list,
                                       description="Patient details the rule needed: age, sex, pregnant, postpartum, "
                                                   "temperature or a comorbidity key")


class ScoreComponentOut(_Out):
    component: str
    reference: str
    points: float
    detail: str = ""


class DemographicsOut(_Out):
    age_years: Optional[float]
    sex: Optional[str]
    pregnant: bool
    postpartum: bool
    comorbidities: List[str]
    sources: Dict[str, str]
    conflicts: List[str] = Field(default_factory=list,
                                 description="Details that cannot all be true: male_pregnant, male_postpartum, "
                                             "pregnant_and_postpartum, age_pregnancy (the request is held for review)")


class TriageResponse(_Out):
    assessment_id: str
    created_at: datetime
    language: LanguageOut
    normalized_text: str
    priority: PriorityOut
    findings: List[FindingOut]
    negated_findings: List[FindingOut]
    historical_findings: List[FindingOut]
    fired_rules: List[FiredRuleOut]
    flags: List[str]
    score_breakdown: List[ScoreComponentOut]
    demographics: DemographicsOut
    vitals: Dict[str, Optional[float]]
    recommendation: str
    requires_human_review: bool
    review_reasons: List[str]
    confidence: float
    processing_ms: float
    versions: Dict[str, str]
    disclaimer: str
    source_text: str = Field("", description="The text as received (Unicode NFC); highlights index into it")
    highlights: List[HighlightOut] = Field(default_factory=list,
                                           description="Words each finding was read from, without overlaps")


class RoutingOut(BaseModel):
    action: RouteAction
    intercepted: bool
    alert_priority: Optional[str]
    reason: str


class AppointmentOut(_Out):
    slot_start: datetime
    slot_type: str
    clinician_role: str


class BookingResponse(BaseModel):
    booking_id: str
    patient_id: str
    status: str
    created_at: datetime
    routing: RoutingOut
    appointment: Optional[AppointmentOut]
    alert_id: Optional[str]
    message: str
    triage: TriageResponse

    @classmethod
    def from_domain(cls, b: Booking) -> "BookingResponse":
        d = b.decision
        return cls(
            booking_id=b.booking_id, patient_id=b.patient_id, status=b.status.value,
            created_at=b.created_at,
            routing=RoutingOut(action=d.action, intercepted=d.intercept_booking,
                               alert_priority=d.alert_priority.name if d.alert_priority is not None else None,
                               reason=d.reason),
            appointment=AppointmentOut.model_validate(b.appointment) if b.appointment else None,
            alert_id=b.alert_id, message=b.message,
            triage=TriageResponse.model_validate(b.assessment),
        )


class BookingLookupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"reference": "BKG-1A2B3C4D5E6F"}]})

    reference: str = Field(..., min_length=1, max_length=40)

    @field_validator("reference")
    @classmethod
    def _reference(cls, value: str) -> str:
        """Forgiving about case, spaces and dashes: "bkg 1a2b 3c4d 5e6f" is the same reference."""
        compact = re.sub(r"[\s\-_]", "", value).upper().removeprefix("BKG")
        if not re.fullmatch(r"[0-9A-F]{12}", compact):
            raise ValueError("not a request reference (they look like BKG-1A2B3C4D5E6F)")
        return f"BKG-{compact}"


class ProgressStepOut(_Out):
    key: Literal["received", "appointment", "notified", "escalated", "handling", "resolved"]
    done: bool
    at: Optional[datetime]


class BookingProgressOut(BaseModel):
    """Public status of a request: its stage only. No name, phone, symptoms or staff names."""
    reference: str
    status: str
    action: RouteAction
    triage_level: int
    created_at: datetime
    stage: str = Field(..., description="The first step still to happen, or 'complete'")
    steps: List[ProgressStepOut]
    appointment: Optional[AppointmentOut]
    handled_by: Optional[str] = Field(None, description="Role of the clinician handling it, e.g. triage_nurse")

    @classmethod
    def from_domain(cls, p: BookingProgress) -> "BookingProgressOut":
        return cls(reference=p.booking_id, status=p.status.value, action=p.action, triage_level=p.triage_level,
                   created_at=p.created_at, stage=p.stage,
                   steps=[ProgressStepOut.model_validate(s) for s in p.steps],
                   appointment=AppointmentOut.model_validate(p.appointment) if p.appointment else None,
                   handled_by=p.handled_by)


class BookingSummaryOut(BaseModel):
    """List view for staff: no free text, no full assessment."""
    booking_id: str
    patient_id: str
    status: str
    created_at: datetime
    triage_level: int
    action: RouteAction
    alert_id: Optional[str]

    @classmethod
    def from_domain(cls, b: Booking) -> "BookingSummaryOut":
        return cls(booking_id=b.booking_id, patient_id=b.patient_id, status=b.status.value,
                   created_at=b.created_at, triage_level=b.assessment.priority.level,
                   action=b.decision.action, alert_id=b.alert_id)


class AlertEventOut(_Out):
    at: datetime
    event: str
    detail: str = ""


class AlertPolicyOut(BaseModel):
    """The server's escalation timing, so the dashboard shows the real values (they differ in demo mode)."""
    ack_timeouts: Dict[str, float] = Field(description="Seconds to acknowledge, per alert priority")
    max_reminders: int = Field(description="Re-sends at the top of the chain before the alert just stays overdue")
    min_contact_attempts: int = Field(3, description="Unanswered calls required before closing as 'not reached'")


class TelegramStatusOut(BaseModel):
    """The signed-in clinician's Telegram connection (no chat ID: only the name it was linked to)."""
    enabled: bool = Field(description="Telegram paging is configured on this server")
    can_link: bool = Field(False, description="The account is a rostered clinician")
    linked: bool = False
    display: Optional[str] = Field(None, description="The Telegram name it is linked to, to check it is yours")
    linked_at: Optional[datetime] = None


class TelegramLinkOut(BaseModel):
    url: str = Field(description="https://t.me/<bot>?start=<one-time code>")
    expires_at: datetime


class AlertOutcomeOut(BaseModel):
    code: Outcome
    by: str = Field(description="Staff ID of the clinician who recorded it")
    at: datetime
    note: Optional[str] = None
    safety_net: bool = False


class TimeSummaryOut(BaseModel):
    median: Optional[float] = Field(None, description="Seconds")
    p90: Optional[float] = Field(None, description="Seconds; 90% of alerts were faster")


class PriorityMetricsOut(BaseModel):
    raised: int
    waiting: int = Field(description="Not yet acknowledged")
    in_progress: int = Field(description="Acknowledged, outcome not yet recorded")
    resolved: int
    escalated: int = Field(description="Moved up the on-call chain at least once")
    overdue: int = Field(description="Waiting past the acknowledgement deadline right now")
    target_seconds: float = Field(description="Acknowledgement window for this priority")
    acknowledged_within_target: int
    time_to_acknowledge: TimeSummaryOut
    time_to_first_contact: TimeSummaryOut = Field(description="To the first call to the patient, answered or not")
    time_to_resolve: TimeSummaryOut


class AlertMetricsOut(BaseModel):
    """Response times measured from the moment each alert was raised."""
    hours: float
    since: datetime
    priorities: Dict[str, PriorityMetricsOut]
    outcomes: Dict[str, int]


class AlertOut(BaseModel):
    alert_id: str
    priority: str
    status: str
    title: str
    summary: str
    triage_level: int
    flags: List[str]
    details: Dict[str, Any]
    booking_id: Optional[str]
    patient_id: Optional[str]
    language: Optional[str]
    assessment_id: str
    assigned_to: Optional[str]
    escalation_step: int
    created_at: datetime
    ack_deadline: Optional[datetime]
    acknowledged_by: Optional[str]
    contact_attempts: int = Field(0, description="Unanswered calls to the patient so far")
    outcome: Optional[AlertOutcomeOut] = Field(None, description="Set once the request is resolved")
    history: List[AlertEventOut]

    @classmethod
    def from_domain(cls, a: Alert) -> "AlertOut":
        outcome = a.details.get("outcome")
        return cls(
            alert_id=a.alert_id, priority=a.priority.name, status=a.status.value, title=a.title,
            summary=a.summary, triage_level=a.triage_level, flags=list(a.flags), details=dict(a.details),
            booking_id=a.booking_id, patient_id=a.patient_id, language=a.language,
            assessment_id=a.assessment_id, assigned_to=a.assigned_to,
            escalation_step=a.escalation_step, created_at=a.created_at,
            ack_deadline=a.ack_deadline, acknowledged_by=a.acknowledged_by,
            contact_attempts=a.contact_attempts,
            outcome=AlertOutcomeOut.model_validate(outcome) if outcome else None,
            history=[AlertEventOut.model_validate(e) for e in a.history],
        )


class StaffOut(_Out):
    staff_id: str
    name: str
    role: str
    languages: List[str]
    on_duty: bool
    escalation_rank: int

    @classmethod
    def from_domain(cls, m: StaffMember) -> "StaffOut":
        return cls.model_validate(m)


class UserOut(BaseModel):
    username: str
    display_name: str
    role: str
    staff_id: Optional[str]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - not a secret
    expires_in: int
    user: UserOut


class AuditEventOut(_Out):
    id: Optional[int]
    at: datetime
    actor: str
    action: str
    entity_type: str
    entity_id: str
    detail: str

    @classmethod
    def from_domain(cls, e: AuditEvent) -> "AuditEventOut":
        return cls.model_validate(e)
