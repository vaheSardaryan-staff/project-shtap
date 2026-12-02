"""Public API contracts (Pydantic v2)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Language = Literal["hy", "ru", "en"]
COMORBIDITY_KEYS = ("diabetes", "hypertension", "heart_disease", "asthma", "copd", "immunocompromised")


# --------------------------------------------------------------------------- requests
class PatientInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age_years: Optional[float] = Field(None, ge=0, le=120, description="Age in years (0.25 = 3 months)")
    sex: Optional[Literal["female", "male"]] = None
    pregnant: Optional[bool] = None
    comorbidities: List[str] = Field(default_factory=list, description=f"Any of {list(COMORBIDITY_KEYS)}")

    @field_validator("comorbidities")
    @classmethod
    def _known_comorbidities(cls, value: List[str]) -> List[str]:
        unknown = sorted(set(value) - set(COMORBIDITY_KEYS))
        if unknown:
            raise ValueError(f"unknown comorbidities {unknown}; allowed: {list(COMORBIDITY_KEYS)}")
        return sorted(set(value))


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "text": "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք",
        "patient": {"age_years": 58, "sex": "male", "comorbidities": ["diabetes"]},
    }]})

    text: str = Field(..., min_length=2, max_length=4000, description="Free-text symptom description")
    language: Optional[Language] = Field(None, description="Optional UI language hint")
    patient: PatientInfo = Field(default_factory=PatientInfo)


class BatchTriageRequest(BaseModel):
    items: List[TriageRequest] = Field(..., min_length=1, max_length=100)


class BookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "patient_id": "P-1001",
        "text": "У меня болит горло и насморк уже 3 дня",
        "patient": {"age_years": 34},
    }]})

    patient_id: str = Field(..., min_length=1, max_length=64)
    text: str = Field(..., min_length=2, max_length=4000)
    language: Optional[Language] = None
    patient: PatientInfo = Field(default_factory=PatientInfo)
    contact_phone: Optional[str] = Field(None, max_length=32)
    preferred_time: Optional[datetime] = None


class AcknowledgeRequest(BaseModel):
    staff_id: str
    note: Optional[str] = Field(None, max_length=500)


class DutyUpdate(BaseModel):
    on_duty: bool


# --------------------------------------------------------------------------- responses
class LanguageInfo(BaseModel):
    detected: str
    confidence: float
    mixed: bool
    distribution: Dict[str, float]
    response_language: str


class PriorityInfo(BaseModel):
    level: int = Field(..., ge=1, le=5)
    code: str
    color: str
    label: str
    score: float
    max_wait_minutes: int
    raised_by_rule: bool


class FindingOut(BaseModel):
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


class FiredRuleOut(BaseModel):
    id: str
    title: str
    category: str
    add: float
    floor: Optional[int]
    flags: List[str]
    rationale: str


class ScoreComponentOut(BaseModel):
    component: str
    reference: str
    points: float
    detail: str = ""


class DemographicsOut(BaseModel):
    age_years: Optional[float]
    sex: Optional[str]
    pregnant: bool
    comorbidities: List[str]
    sources: Dict[str, str]


class TriageResponse(BaseModel):
    assessment_id: str
    created_at: datetime
    language: LanguageInfo
    normalized_text: str
    priority: PriorityInfo
    findings: List[FindingOut]
    negated_findings: List[FindingOut]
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


class RouteAction(str, Enum):
    EMERGENCY_INTERCEPT = "EMERGENCY_INTERCEPT"
    CLINICIAN_CALLBACK = "CLINICIAN_CALLBACK"
    NURSE_REVIEW = "NURSE_REVIEW"
    FAST_TRACK = "FAST_TRACK"
    STANDARD_BOOKING = "STANDARD_BOOKING"
    ROUTINE_BOOKING = "ROUTINE_BOOKING"


class RoutingOut(BaseModel):
    action: RouteAction
    intercepted: bool
    alert_priority: Optional[str]
    reason: str


class AppointmentOut(BaseModel):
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


class AlertEventOut(BaseModel):
    at: datetime
    event: str
    detail: str = ""


class AlertOut(BaseModel):
    alert_id: str
    priority: str
    status: str
    title: str
    summary: str
    triage_level: int
    flags: List[str]
    booking_id: Optional[str]
    patient_id: Optional[str]
    assessment_id: str
    assigned_to: Optional[str]
    escalation_step: int
    created_at: datetime
    ack_deadline: Optional[datetime]
    acknowledged_by: Optional[str]
    history: List[AlertEventOut]


class StaffOut(BaseModel):
    staff_id: str
    name: str
    role: str
    languages: List[str]
    on_duty: bool
    escalation_rank: int
