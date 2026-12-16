"""Triage use case: text → language → findings → inference → explainable Assessment."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence, Tuple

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
    TextHighlight,
    TriageInput,
)
from app.engine.inference import InferenceEngine, InferenceResult, PatientContext
from app.engine.messages import (
    CONFLICT_NOTE,
    DISCLAIMER,
    LEVEL_LABELS,
    NOT_UNDERSTOOD,
    RECOMMENDATIONS,
    REVIEW_NOTE,
    localized,
)
from app.knowledge import KnowledgeBase
from app.nlp.extractor import ExtractionResult, Finding, SymptomExtractor
from app.nlp.language import LanguageResult, detect_language
from app.nlp.normalizer import Offsets, normalize_with_offsets
from app.nlp.romanized import LatinReader
from app.nlp.semantic import SemanticMatcher

log = logging.getLogger("triage")

# A pregnancy or a recent birth outside this age range (years) is treated as a conflict to check, not a fact.
PREGNANCY_AGE = (10.0, 60.0)


class TriageService:
    def __init__(self, kb: KnowledgeBase, settings: Optional[Settings] = None):
        self.kb = kb
        self.settings = settings or Settings()
        semantic = None
        if self.settings.semantic_backend != "none":
            # Polarity guard of the fuzzy layer: real negation cues plus "can't"-type words
            # ("i can breathe" must not match "can't breathe").
            negation_cues = ({seq[0] for seq in kb.lexicon.negation.pre if len(seq) == 1}
                             | kb.lexicon.negation.fuzzy_polarity)
            semantic = SemanticMatcher(kb.lexicon.exemplars, self.settings.semantic_backend,
                                       self.settings.semantic_threshold,
                                       stopwords=kb.lexicon.semantic_stopwords,
                                       negation_cues=negation_cues,
                                       model_dir=self.settings.transformer_dir or None)
        self.semantic_backend = semantic.backend_name if semantic else "none"
        self.extractor = SymptomExtractor(kb, semantic, spelling=self.settings.spelling)
        # Latin-script text may be English or Armenian / Russian typed in Latin letters (see app.nlp.romanized).
        self.latin = LatinReader(kb, semantic, spelling=self.settings.spelling)
        self.engine = InferenceEngine(kb.rules)
        self._stats: Counter = Counter()
        self._stats_lock = threading.Lock()

    @property
    def stats(self) -> Dict[str, int]:
        with self._stats_lock:
            return dict(self._stats)
    def assess(self, request: TriageInput) -> Assessment:
        t0 = time.perf_counter()
        source, text, offsets = normalize_with_offsets(request.text)
        lang = detect_language(text, request.language)
        extractor, romanized = self.extractor, False
        if lang.primary == "en" and not lang.is_mixed:
            reading = self.latin.read(text)
            if reading.romanized:
                text, romanized = reading.text, True
                # native character → Latin word in the normalised text → characters of the source text
                offsets = [(offsets[a][0], offsets[b - 1][1]) for a, b in reading.offsets]
                lang = LanguageResult(reading.lang, reading.confidence, False, dict(lang.distribution))
                extractor = self.latin.extractors[reading.lang]
        response_lang = request.language or (lang.primary if lang.primary in ("hy", "ru", "en") else "en")

        extraction = extractor.extract(text)
        ctx, demographics = self._patient_context(request.patient, extraction)
        result = self.engine.evaluate(extraction.findings, ctx)
        confidence = self._confidence(extraction, result)
        review, reasons = self._review_policy(extraction, result, confidence, lang.primary, demographics.conflicts)

        num = self.settings.emergency_number
        if "no_recognised_symptoms" in reasons:
            recommendation = localized(NOT_UNDERSTOOD, response_lang).format(num=num)
        else:
            recommendation = localized(RECOMMENDATIONS[result.level.level], response_lang).format(num=num)
            if review:
                note = CONFLICT_NOTE if reasons == ["conflicting_patient_details"] else REVIEW_NOTE
                recommendation += " " + localized(note, response_lang)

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
                distribution=dict(lang.distribution), response_language=response_lang, romanized=romanized),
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
                floor=r.rule.then.floor, flags=list(r.rule.then.flags), rationale=r.rule.rationale,
                patient_factors=list(r.patient_factors))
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
            source_text=source,
            highlights=self._highlights(extraction, offsets, response_lang),
        )
    @staticmethod
    def _conflicts(sex: Optional[str], pregnant: bool, postpartum: bool, age: Optional[float]) -> List[str]:
        """Patient details that contradict each other once the form and the text are combined.

        Nothing is dropped to resolve them: a pregnancy or a recent birth can only raise urgency, so the result
        keeps it, and the request is held for a nurse to check (review reason conflicting_patient_details).
        """
        conflicts: List[str] = []
        if sex == "male" and pregnant:
            conflicts.append("male_pregnant")
        if sex == "male" and postpartum:
            conflicts.append("male_postpartum")
        if pregnant and postpartum:
            conflicts.append("pregnant_and_postpartum")
        if (pregnant or postpartum) and age is not None and not PREGNANCY_AGE[0] <= age <= PREGNANCY_AGE[1]:
            conflicts.append("age_pregnancy")
        return conflicts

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
                            comorbidities=sorted(comorbidities), sources=sources,
                            conflicts=TriageService._conflicts(sex, pregnant, postpartum, age))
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
    def _highlights(extraction: ExtractionResult, offsets: Offsets, lang: str) -> List[TextHighlight]:
        """Map every mention back to the patient's own words. Overlaps go to present, then negated, then past."""
        candidates: List[TextHighlight] = []
        for status, group in (("present", extraction.findings), ("negated", extraction.negated),
                              ("historical", extraction.historical)):
            for f in group:
                mentions = [m for m in f.mentions if m.negation.negated == f.negated] or f.mentions
                for m in mentions:
                    if not 0 <= m.start < m.end <= len(offsets):
                        continue
                    candidates.append(TextHighlight(
                        start=offsets[m.start][0], end=offsets[m.end - 1][1], status=status, key=f.key,
                        term=f.concept.term(lang),
                        # A fuzzy match or a corrected typo is shown as approximate.
                        approximate=m.kind == "semantic" or m.matcher.startswith("spelling(")))
        rank = {"present": 0, "negated": 1, "historical": 2}
        chosen: List[TextHighlight] = []
        for h in sorted(candidates, key=lambda h: (rank[h.status], h.start - h.end, h.start)):
            if all(h.end <= c.start or h.start >= c.end for c in chosen):
                chosen.append(h)
        return sorted(chosen, key=lambda h: h.start)

    @staticmethod
    def _confidence(extraction: ExtractionResult, result: InferenceResult) -> float:
        if not extraction.findings:
            return 0.3
        weights = result.finding_scores
        total = sum(weights.values()) or 1.0
        return round(sum(f.confidence * weights[f.key] for f in extraction.findings) / total, 3)

    def _review_policy(self, extraction: ExtractionResult, result: InferenceResult,
                       confidence: float, lang: str, conflicts: Sequence[str] = ()) -> Tuple[bool, List[str]]:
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
        if conflicts:
            reasons.append("conflicting_patient_details")
        return bool(reasons), reasons
