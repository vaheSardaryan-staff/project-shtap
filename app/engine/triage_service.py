"""Triage orchestration: text → language → findings → inference → response."""
from __future__ import annotations

import logging
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import List, Optional

from app.config import Settings
from app.engine.inference import InferenceEngine, InferenceResult, PatientContext
from app.engine.messages import DISCLAIMER, HUMAN_REVIEW, LEVEL_LABELS, RECOMMENDATIONS, localized
from app.knowledge import KnowledgeBase
from app.nlp.extractor import ExtractionResult, Finding, SymptomExtractor
from app.nlp.language import detect_language
from app.nlp.normalizer import normalize
from app.nlp.semantic import SemanticMatcher
from app.schemas import (
    DemographicsOut, FindingOut, FiredRuleOut, LanguageInfo, PatientInfo, PriorityInfo,
    ScoreComponentOut, TriageRequest, TriageResponse,
)

log = logging.getLogger("triage")


class TriageService:
    def __init__(self, kb: KnowledgeBase, settings: Optional[Settings] = None):
        self.kb = kb
        self.settings = settings or Settings()
        semantic = None
        if self.settings.semantic_backend != "none":
            semantic = SemanticMatcher(kb.lexicon.exemplars, self.settings.semantic_backend,
                                       self.settings.semantic_threshold)
        self.semantic_backend = semantic.backend_name if semantic else "none"
        self.extractor = SymptomExtractor(kb, semantic)
        self.engine = InferenceEngine(kb.rules)
        self.stats: Counter = Counter()

    # ------------------------------------------------------------------
    def assess(self, request: TriageRequest) -> TriageResponse:
        t0 = time.perf_counter()
        text = normalize(request.text)
        lang = detect_language(text, request.language)
        response_lang = request.language or (lang.primary if lang.primary in ("hy", "ru", "en") else "en")

        extraction = self.extractor.extract(text)
        ctx, demo_out = self._patient_context(request.patient, extraction)
        result = self.engine.evaluate(extraction.findings, ctx)
        confidence = self._confidence(extraction, result)
        review, reasons = self._review_policy(extraction, result, confidence, lang.primary)

        recommendation = localized(RECOMMENDATIONS[result.level.level], response_lang).format(
            num=self.settings.emergency_number)
        if review:
            recommendation += " " + localized(HUMAN_REVIEW, response_lang)

        assessment_id = str(uuid.uuid4())
        self.stats[f"level_{result.level.level}"] += 1
        self.stats[f"lang_{lang.primary}"] += 1
        self.stats["total"] += 1
        # Privacy: never log raw symptom text — only codes and outcome.
        log.info("assessment=%s lang=%s level=%s score=%.1f concepts=%s rules=%s review=%s",
                 assessment_id, lang.primary, result.level.code, result.score,
                 [f.concept.sctid for f in extraction.findings],
                 [r.id for r in result.fired_rules], review)

        return TriageResponse(
            assessment_id=assessment_id,
            created_at=datetime.now(timezone.utc),
            language=LanguageInfo(detected=lang.primary, confidence=lang.confidence,
                                  mixed=lang.is_mixed, distribution=lang.distribution,
                                  response_language=response_lang),
            normalized_text=text,
            priority=PriorityInfo(
                level=result.level.level, code=result.level.code, color=result.level.color,
                label=localized(LEVEL_LABELS[result.level.level], response_lang),
                score=result.score, max_wait_minutes=result.level.max_wait_minutes,
                raised_by_rule=result.raised_by_rule),
            findings=[self._finding_out(f, response_lang) for f in extraction.findings],
            negated_findings=[self._finding_out(f, response_lang) for f in extraction.negated],
            fired_rules=[FiredRuleOut(
                id=r.rule.id, title=r.rule.title, category=r.rule.category, add=r.rule.then.add,
                floor=r.rule.then.floor, flags=list(r.rule.then.flags), rationale=r.rule.rationale)
                for r in result.fired_rules],
            flags=result.flags,
            score_breakdown=[ScoreComponentOut(component=c.component, reference=c.reference,
                                               points=c.points, detail=c.detail)
                             for c in result.components],
            demographics=demo_out,
            vitals={"temperature_c": extraction.vitals.temperature_c},
            recommendation=recommendation,
            requires_human_review=review,
            review_reasons=reasons,
            confidence=confidence,
            processing_ms=round((time.perf_counter() - t0) * 1000, 2),
            versions={**self.kb.versions, "semantic_backend": self.semantic_backend},
            disclaimer=DISCLAIMER,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _patient_context(patient: PatientInfo, extraction: ExtractionResult):
        inferred = extraction.demographics
        sources = {}
        age = patient.age_years
        if age is not None:
            sources["age_years"] = "request"
        elif inferred.age_years is not None:
            age = inferred.age_years
            sources["age_years"] = f"text: {inferred.evidence.get('age_years', '')}"

        pregnant = patient.pregnant
        if pregnant is not None:
            sources["pregnant"] = "request"
        elif inferred.pregnant is not None:
            pregnant = inferred.pregnant
            sources["pregnant"] = f"text: {inferred.evidence.get('pregnant', '')}"
        pregnant = bool(pregnant)

        sex = patient.sex or ("female" if pregnant else None)
        if patient.sex:
            sources["sex"] = "request"
        elif sex:
            sources["sex"] = "inferred from pregnancy"

        comorbidities = frozenset(patient.comorbidities)
        ctx = PatientContext(age_years=age, sex=sex, pregnant=pregnant,
                             comorbidities=comorbidities,
                             temperature_c=extraction.vitals.temperature_c)
        demo = DemographicsOut(age_years=age, sex=sex, pregnant=pregnant,
                               comorbidities=sorted(comorbidities), sources=sources)
        return ctx, demo

    def _finding_out(self, f: Finding, lang: str) -> FindingOut:
        m = f.primary
        return FindingOut(
            sctid=f.concept.sctid, key=f.key, fsn=f.concept.fsn, term=f.concept.term(lang),
            body_system=f.concept.body_system, evidence=m.text, span=[m.start, m.end],
            modifiers=sorted(f.modifiers), source=f.source, confidence=round(f.confidence, 3),
            negation_cue=m.negation.cue if f.negated else None,
        )

    @staticmethod
    def _confidence(extraction: ExtractionResult, result: InferenceResult) -> float:
        if not extraction.findings:
            return 0.3
        weights = result.finding_scores
        total = sum(weights.values()) or 1.0
        return round(sum(f.confidence * weights[f.key] for f in extraction.findings) / total, 3)

    def _review_policy(self, extraction: ExtractionResult, result: InferenceResult,
                       confidence: float, lang: str):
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
