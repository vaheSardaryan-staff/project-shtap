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
    distribution: Dict[str, float]     # share of letters per alphabet
    response_language: str
    romanized: bool = False            # Armenian / Russian typed in Latin letters, read after transliteration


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
class TextHighlight:
    """Words of the patient's own text that a finding was read from."""
    start: int                 # [start, end) in Assessment.source_text, counted in Unicode code points
    end: int
    status: str                # "present" | "negated" | "historical"
    key: str                   # concept key
    term: str                  # the concept's name in the response language
    approximate: bool          # matched by the typo-tolerant fallback, not by the lexicon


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
    # Patient details the rule depended on: "age", "sex", "pregnant", "postpartum", "temperature" or a comorbidity key.
    patient_factors: List[str] = field(default_factory=list)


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
    # Details that cannot all be true (form and text combined): male_pregnant, male_postpartum,
    # pregnant_and_postpartum, age_pregnancy. The urgent reading is kept and a nurse checks the request.
    conflicts: List[str] = field(default_factory=list)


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
    source_text: str = ""                                  # the text as received (Unicode NFC)
    highlights: List[TextHighlight] = field(default_factory=list)
