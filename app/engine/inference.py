"""Forward-chaining rule inference over SNOMED CT findings."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from app.knowledge.rules import CONTEXT_CATEGORIES, Condition, Rule, RuleBase, TriageLevel
from app.nlp.extractor import Finding


@dataclass(frozen=True)
class PatientContext:
    age_years: Optional[float] = None
    sex: Optional[str] = None
    pregnant: bool = False
    postpartum: bool = False
    comorbidities: frozenset = frozenset()
    temperature_c: Optional[float] = None


@dataclass(frozen=True)
class ScoreComponent:
    component: str        # finding | modifier | burden | rule
    reference: str
    points: float
    detail: str = ""


@dataclass(frozen=True)
class FiredRule:
    rule: Rule
    # The patient details this rule needed (age, sex, pregnant, postpartum, temperature, comorbidity keys),
    # so the result can say which of them changed the outcome.
    patient_factors: Tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return self.rule.id


@dataclass
class InferenceResult:
    score: float
    level: TriageLevel
    score_level: TriageLevel
    dominant_finding: Optional[str]
    components: List[ScoreComponent] = field(default_factory=list)
    fired_rules: List[FiredRule] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)
    finding_scores: Dict[str, float] = field(default_factory=dict)

    @property
    def raised_by_rule(self) -> bool:
        return self.level.level < self.score_level.level


class InferenceEngine:
    def __init__(self, rules: RuleBase):
        self.rb = rules
    def evaluate(self, findings: Sequence[Finding], ctx: PatientContext) -> InferenceResult:
        components: List[ScoreComponent] = []
        finding_scores: Dict[str, float] = {}

        for f in findings:
            weight = self.rb.concept_weights[f.key]
            if f.source == "semantic":
                weight = round(weight * self.rb.semantic_weight_factor, 1)
            components.append(ScoreComponent("finding", f.key, weight, f.concept.fsn))
            total = weight
            for mod in sorted(f.modifiers):
                adj = self.rb.modifier_adjustments.get(mod, 0.0)
                if adj:
                    components.append(ScoreComponent("modifier", f"{f.key}:{mod}", adj))
                    total += adj
            finding_scores[f.key] = _clamp(total)

        dominant = max(finding_scores, key=lambda k: finding_scores[k]) if finding_scores else None
        base = finding_scores.get(dominant, 0.0) if dominant else 0.0
        others = sum(v for k, v in finding_scores.items() if k != dominant)
        burden = round(min(self.rb.burden_cap, self.rb.burden_factor * others), 1)
        if burden:
            components.append(ScoreComponent(
                "burden", "multi_symptom", burden,
                f"{self.rb.burden_factor} × {others:g} (cap {self.rb.burden_cap:g})"))

        present = {f.key: f for f in findings}
        fired: List[FiredRule] = []
        added = 0.0
        context_added = 0.0
        floor = 5
        flags: List[str] = []
        for rule in self.rb.rules:
            if self._matches(rule.when, present, ctx):
                fired.append(FiredRule(rule, self._patient_factors(rule.when, ctx)))
                points = rule.then.add
                if points and rule.category in CONTEXT_CATEGORIES:
                    # demographic/vital adds share one capped budget
                    points = max(0.0, min(points, self.rb.context_add_cap - context_added))
                    context_added += points
                if points:
                    added += points
                    detail = rule.title if points == rule.then.add else \
                        f"{rule.title} (capped: context budget {self.rb.context_add_cap:g})"
                    components.append(ScoreComponent("rule", rule.id, points, detail))
                if rule.then.floor is not None:
                    floor = min(floor, rule.then.floor)
                for flag in rule.then.flags:
                    if flag not in flags:
                        flags.append(flag)

        score = _clamp(base + burden + added) if findings else 0.0
        score_level = self.rb.level_for_score(score)
        level = score_level
        if floor < level.level:
            level = self.rb.level(floor)
            score = max(score, level.min_score)
        return InferenceResult(
            score=round(score, 1), level=level, score_level=score_level,
            dominant_finding=dominant, components=components, fired_rules=fired,
            flags=flags, finding_scores=finding_scores,
        )
    @staticmethod
    def _patient_factors(c: Condition, ctx: PatientContext) -> Tuple[str, ...]:
        factors: List[str] = []
        if c.age_min is not None or c.age_max is not None:
            factors.append("age")
        if c.sex is not None:
            factors.append("sex")
        if c.pregnant:
            factors.append("pregnant")
        if c.postpartum:
            factors.append("postpartum")
        if c.temperature_min is not None:
            factors.append("temperature")
        factors += sorted(set(c.comorbidities_any) & ctx.comorbidities)
        return tuple(factors)

    @staticmethod
    def _matches(c: Condition, present: Dict[str, Finding], ctx: PatientContext) -> bool:
        keys: Set[str] = set(present)
        if c.any_finding and not keys:
            return False
        if c.all and not all(k in keys for k in c.all):
            return False
        if c.any and sum(1 for k in c.any if k in keys) < c.min_any:
            return False
        if c.none and any(k in keys for k in c.none):
            return False
        for group in c.any_groups:
            if not any(k in keys for k in group):
                return False
        for concept, mods in c.modifiers_all:
            f = present.get(concept)
            if f is None or not set(mods) <= f.modifiers:
                return False
        for mod, concepts in c.modified_any:
            if not any(k in present and mod in present[k].modifiers for k in concepts):
                return False
        if c.age_min is not None and (ctx.age_years is None or ctx.age_years < c.age_min):
            return False
        if c.age_max is not None and (ctx.age_years is None or ctx.age_years > c.age_max):
            return False
        if c.sex is not None and ctx.sex != c.sex:
            return False
        if c.pregnant is not None and bool(ctx.pregnant) != c.pregnant:
            return False
        if c.postpartum is not None and bool(ctx.postpartum) != c.postpartum:
            return False
        if c.comorbidities_any and not (set(c.comorbidities_any) & ctx.comorbidities):
            return False
        if c.temperature_min is not None and (
                ctx.temperature_c is None or ctx.temperature_c < c.temperature_min):
            return False
        return True


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))
