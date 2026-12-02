"""Triage use case: text → language → findings → inference → explainable Assessment."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from app.core.config import Settings
from app.domain.triage import (
    AssessedFinding,
    Assessment,
    Demographics,
    LanguageAssessment,
    PatientInfo,
    Priority,
    RuleTrace,
    ScoreLine,
    TriageInput,
)
from app.engine.inference import InferenceEngine, InferenceResult, PatientContext
from app.engine.messages import DISCLAIMER, HUMAN_REVIEW, LEVEL_LABELS, RECOMMENDATIONS, localized
from app.knowledge import KnowledgeBase
from app.nlp.extractor import ExtractionResult, Finding, SymptomExtractor
from app.nlp.language import detect_language
from app.nlp.normalizer import normalize
from app.nlp.semantic import SemanticMatcher

log = logging.getLogger("triage")


class TriageService:
    def __init__(self, kb: KnowledgeBase, settings: Optional[Settings] = None):
        self.kb = kb
        self.settings = settings or Settings()
        semantic = None
        if self.settings.semantic_backend != "none":
            negation_cues = {seq[0] for seq in kb.lexicon.negation.pre if len(seq) == 1}
            semantic = SemanticMatcher(kb.lexicon.exemplars, self.settings.semantic_backend,
                                       self.settings.semantic_threshold,
                                       stopwords=kb.lexicon.semantic_stopwords,
                                       negation_cues=negation_cues)
        self.semantic_backend = semantic.backend_name if semantic else "none"
        self.extractor = SymptomExtractor(kb, semantic)
        self.engine = InferenceEngine(kb.rules)
        self._stats: Counter = Counter()
        self._stats_lock = threading.Lock()

    @property
    def stats(self) -> Dict[str, int]:
        with self._stats_lock:
            return dict(self._stats)
    def assess(self, request: TriageInput) -> Assessment:
        t0 = time.perf_counter()
        text = normalize(request.text)
        lang = detect_language(text, request.language)
        response_lang = request.language or (lang.primary if lang.primary in ("hy", "ru", "en") else "en")

        extraction = self.extractor.extract(text)
        ctx, demographics = self._patient_context(request.patient, extraction)
        result = self.engine.evaluate(extraction.findings, ctx)
        confidence = self._confidence(extraction, result)
        review, reasons = self._review_policy(extraction, result, confidence, lang.primary)

        recommendation = localized(RECOMMENDATIONS[result.level.level], response_lang).format(
            num=self.settings.emergency_number)
        if review:
            recommendation += " " + localized(HUMAN_REVIEW, response_lang)

        assessment_id = str(uuid.uuid4())
        with self._stats_lock:
            self._stats[f"level_{result.level.level}"] += 1
            self._stats[f"lang_{lang.primary}"] += 1
            self._stats["total"] += 1
        # Never log symptom text.
        log.info("assessment=%s lang=%s level=%s score=%.1f concepts=%s rules=%s review=%s",
                 assessment_id, lang.primary, result.level.code, result.score,
                 [f.concept.sctid for f in extraction.findings],
                 [r.id for r in result.fired_rules], review)

        return Assessment(
            assessment_id=assessment_id,
            created_at=datetime.now(timezone.utc),
            language=LanguageAssessment(
                detected=lang.primary, confidence=lang.confidence, mixed=lang.is_mixed,
                distribution=dict(lang.distribution), response_language=response_lang),
            normalized_text=text,
            priority=Priority(
                level=result.level.level, code=result.level.code, color=result.level.color,
                label=localized(LEVEL_LABELS[result.level.level], response_lang),
                score=result.score, max_wait_minutes=result.level.max_wait_minutes,
                raised_by_rule=result.raised_by_rule),
            findings=[self._finding(f, response_lang) for f in extraction.findings],
            negated_findings=[self._finding(f, response_lang) for f in extraction.negated],
            historical_findings=[self._finding(f, response_lang) for f in extraction.historical],
            fired_rules=[RuleTrace(
                id=r.rule.id, title=r.rule.title, category=r.rule.category, add=r.rule.then.add,
                floor=r.rule.then.floor, flags=list(r.rule.then.flags), rationale=r.rule.rationale)
                for r in result.fired_rules],
            flags=list(result.flags),
            score_breakdown=[ScoreLine(c.component, c.reference, c.points, c.detail)
                             for c in result.components],
            demographics=demographics,
            vitals={"temperature_c": extraction.vitals.temperature_c},
            recommendation=recommendation,
            requires_human_review=review,
            review_reasons=reasons,
            confidence=confidence,
            processing_ms=round((time.perf_counter() - t0) * 1000, 2),
            versions={**self.kb.versions, "semantic_backend": self.semantic_backend},
            disclaimer=DISCLAIMER,
        )
    @staticmethod
    def _patient_context(patient: PatientInfo,
                         extraction: ExtractionResult) -> Tuple[PatientContext, Demographics]:
        """Merge request fields with values inferred from text (request wins)."""
        inferred = extraction.demographics
        sources: Dict[str, str] = {}

        def pick(name: str, given, from_text):
            if given is not None:
                sources[name] = "request"
                return given
            if from_text is not None:
                sources[name] = f"text: {inferred.evidence.get(name, '')}"
            return from_text

        age = pick("age_years", patient.age_years, inferred.age_years)
        pregnant = bool(pick("pregnant", patient.pregnant, inferred.pregnant))
        postpartum = bool(pick("postpartum", patient.postpartum, inferred.postpartum))
        sex = patient.sex or ("female" if pregnant or postpartum else None)
        if patient.sex:
            sources["sex"] = "request"
        elif sex:
            sources["sex"] = "inferred from pregnancy / childbirth"

        comorbidities = frozenset(patient.comorbidities)
        ctx = PatientContext(age_years=age, sex=sex, pregnant=pregnant, postpartum=postpartum,
                             comorbidities=comorbidities,
                             temperature_c=extraction.vitals.temperature_c)
        demo = Demographics(age_years=age, sex=sex, pregnant=pregnant, postpartum=postpartum,
                            comorbidities=sorted(comorbidities), sources=sources)
        return ctx, demo

    @staticmethod
    def _finding(f: Finding, lang: str) -> AssessedFinding:
        m = f.primary
        return AssessedFinding(
            sctid=f.concept.sctid, key=f.key, fsn=f.concept.fsn, term=f.concept.term(lang),
            body_system=f.concept.body_system, evidence=m.text, span=[m.start, m.end],
            modifiers=sorted(f.modifiers), source=f.source, confidence=round(f.confidence, 3),
            negation_cue=m.negation.cue if f.negated else None,
            temporal_cue=f.historical_cue if f.historical else None,
        )

    @staticmethod
    def _confidence(extraction: ExtractionResult, result: InferenceResult) -> float:
        if not extraction.findings:
            return 0.3
        weights = result.finding_scores
        total = sum(weights.values()) or 1.0
        return round(sum(f.confidence * weights[f.key] for f in extraction.findings) / total, 3)

    def _review_policy(self, extraction: ExtractionResult, result: InferenceResult,
                       confidence: float, lang: str) -> Tuple[bool, List[str]]:
        reasons: List[str] = []
        if not extraction.findings:
            reasons.append("no_recognised_symptoms")
        if lang == "unknown":
            reasons.append("language_not_identified")
        if extraction.findings and confidence < self.settings.review_confidence_threshold:
            reasons.append("low_extraction_confidence")
        dominant = next((f for f in extraction.findings if f.key == result.dominant_finding), None)
        if dominant is not None and dominant.source == "semantic" and result.level.level <= 3:
            reasons.append("high_acuity_driven_by_fuzzy_match")
        return bool(reasons), reasons
