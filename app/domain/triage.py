"""Triage domain model: the input to and the explainable output of one assessment."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

COMORBIDITY_KEYS = ("diabetes", "hypertension", "heart_disease", "asthma", "copd", "immunocompromised")
SUPPORTED_LANGUAGES = ("hy", "ru", "en")


@dataclass(frozen=True)
class PatientInfo:
    age_years: Optional[float] = None
    sex: Optional[str] = None
    pregnant: Optional[bool] = None
    postpartum: Optional[bool] = None
    comorbidities: Tuple[str, ...] = ()


@dataclass(frozen=True)
class TriageInput:
    text: str
    language: Optional[str] = None
    patient: PatientInfo = field(default_factory=PatientInfo)


@dataclass
class LanguageAssessment:
    detected: str
    confidence: float
    mixed: bool
    distribution: Dict[str, float]
    response_language: str


@dataclass
class Priority:
    level: int
    code: str
    color: str
    label: str
    score: float
    max_wait_minutes: int
    raised_by_rule: bool


@dataclass
class AssessedFinding:
    sctid: str
    key: str
    fsn: str
    term: str
    body_system: str
    evidence: str
    span: List[int]
    modifiers: List[str]
    source: str                         # lexicon | semantic | vital
    confidence: float
    negation_cue: Optional[str] = None
    temporal_cue: Optional[str] = None


@dataclass
class RuleTrace:
    id: str
    title: str
    category: str
    add: float
    floor: Optional[int]
    flags: List[str]
    rationale: str


@dataclass
class ScoreLine:
    component: str
    reference: str
    points: float
    detail: str = ""


@dataclass
class Demographics:
    age_years: Optional[float]
    sex: Optional[str]
    pregnant: bool
    postpartum: bool
    comorbidities: List[str]
    sources: Dict[str, str]


@dataclass
class Assessment:
    assessment_id: str
    created_at: datetime
    language: LanguageAssessment
    normalized_text: str
    priority: Priority
    findings: List[AssessedFinding]
    negated_findings: List[AssessedFinding]
    historical_findings: List[AssessedFinding]
    fired_rules: List[RuleTrace]
    flags: List[str]
    score_breakdown: List[ScoreLine]
    demographics: Demographics
    vitals: Dict[str, Optional[float]]
    recommendation: str
    requires_human_review: bool
    review_reasons: List[str]
    confidence: float
    processing_ms: float
    versions: Dict[str, str]
    disclaimer: str
