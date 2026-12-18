"""Rule inference tables: typed model + validation of ``inference_rules.yaml``."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import yaml

from app.knowledge.ontology import OntologyError, SnomedOntology

CONTEXT_CATEGORIES = frozenset({"demographic", "vital"})
KNOWN_MODIFIERS = frozenset({"severe", "mild", "sudden", "worsening", "chronic", "radiating", "ongoing",
                             "penetrating", "high_energy", "vte_risk", "malaria_risk",
                             "worst_ever", "uncontrolled", "allergen_exposure",
                             "tearing", "bilious", "airway_compromise", "deformity"})
_CONDITION_KEYS = frozenset({
    "all", "any", "min_any", "none", "any_groups", "modifiers_all", "modified_any",
    "age_min", "age_max", "sex", "pregnant", "postpartum", "comorbidities_any", "temperature_min",
    "any_finding",
})
_EFFECT_KEYS = frozenset({"add", "floor", "flags"})


class RuleBaseError(ValueError):
    """Raised when rule tables are inconsistent with the ontology."""


@dataclass(frozen=True)
class TriageLevel:
    level: int
    code: str
    color: str
    min_score: float
    max_wait_minutes: int


@dataclass(frozen=True)
class Condition:
    all: Tuple[str, ...] = ()
    any: Tuple[str, ...] = ()
    min_any: int = 1
    none: Tuple[str, ...] = ()
    any_groups: Tuple[Tuple[str, ...], ...] = ()
    modifiers_all: Tuple[Tuple[str, Tuple[str, ...]], ...] = ()
    modified_any: Tuple[Tuple[str, Tuple[str, ...]], ...] = ()
    age_min: Optional[float] = None
    age_max: Optional[float] = None
    sex: Optional[str] = None
    pregnant: Optional[bool] = None
    postpartum: Optional[bool] = None
    comorbidities_any: Tuple[str, ...] = ()
    temperature_min: Optional[float] = None
    any_finding: bool = False
    # SNOMED CT subsumption constraints (e.g. "<< 131148009 |Bleeding|") as written in the rule table;
    # they are expanded through the IS-A hierarchy into the concept lists above at load time.
    constraints: Tuple[str, ...] = ()

    def referenced_concepts(self) -> List[str]:
        refs = list(self.all) + list(self.any) + list(self.none)
        refs += [c for group in self.any_groups for c in group]
        refs += [c for c, _ in self.modifiers_all]
        refs += [c for _, cs in self.modified_any for c in cs]
        return refs

    def referenced_modifiers(self) -> List[str]:
        mods = [m for _, ms in self.modifiers_all for m in ms]
        return mods + [m for m, _ in self.modified_any]


@dataclass(frozen=True)
class Effect:
    add: float = 0.0
    floor: Optional[int] = None
    flags: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    category: str
    when: Condition
    then: Effect
    rationale: str = ""


@dataclass
class RuleBase:
    version: str
    levels: List[TriageLevel]
    concept_weights: Dict[str, float]
    modifier_adjustments: Dict[str, float]
    rules: List[Rule]
    burden_factor: float = 0.15
    burden_cap: float = 15.0
    context_add_cap: float = 10.0
    regex_confidence: float = 0.95
    semantic_weight_factor: float = 0.85
    _by_level: Dict[int, TriageLevel] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.levels = sorted(self.levels, key=lambda lv: lv.level)
        self._by_level = {lv.level: lv for lv in self.levels}

    def level(self, number: int) -> TriageLevel:
        return self._by_level[number]

    def level_for_score(self, score: float) -> TriageLevel:
        for lv in self.levels:
            if score >= lv.min_score:
                return lv
        return self.levels[-1]

    def rule(self, rule_id: str) -> Rule:
        for r in self.rules:
            if r.id == rule_id:
                return r
        raise KeyError(rule_id)
    @classmethod
    def from_yaml(cls, path: Path, ontology: SnomedOntology) -> "RuleBase":
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)

        levels = [TriageLevel(**lv) for lv in data["levels"]]
        if sorted(lv.level for lv in levels) != [1, 2, 3, 4, 5]:
            raise RuleBaseError("Exactly five triage levels (1-5) are required")
        thresholds = [lv.min_score for lv in sorted(levels, key=lambda x: x.level)]
        if thresholds != sorted(thresholds, reverse=True):
            raise RuleBaseError("Level thresholds must decrease from level 1 to 5")

        weights = {k: float(v) for k, v in data["concept_weights"].items()}
        for key in weights:
            if not ontology.has(key):
                raise RuleBaseError(f"Weight for unknown concept {key!r}")
        unweighted = [c.key for c in ontology.concepts if c.key not in weights]
        if unweighted:
            raise RuleBaseError(f"Concepts without acuity weight: {unweighted}")

        adjustments = {k: float(v) for k, v in data["modifier_adjustments"].items()}
        unknown_mods = set(adjustments) - KNOWN_MODIFIERS
        if unknown_mods:
            raise RuleBaseError(f"Unknown modifiers: {unknown_mods}")

        rules: List[Rule] = []
        seen = set()
        for raw in data["rules"]:
            rule = _parse_rule(raw, ontology)
            if rule.id in seen:
                raise RuleBaseError(f"Duplicate rule id {rule.id}")
            seen.add(rule.id)
            _validate_rule(rule, ontology)
            rules.append(rule)

        scoring = data.get("scoring", {})
        return cls(
            version=str(data["version"]), levels=levels, concept_weights=weights,
            modifier_adjustments=adjustments, rules=rules,
            burden_factor=float(scoring.get("burden_factor", 0.15)),
            burden_cap=float(scoring.get("burden_cap", 15)),
            context_add_cap=float(scoring.get("context_add_cap", 10)),
            regex_confidence=float(scoring.get("regex_confidence", 0.95)),
            semantic_weight_factor=float(scoring.get("semantic_weight_factor", 0.85)),
        )


def _parse_rule(raw: dict, ontology: SnomedOntology) -> Rule:
    when = raw.get("when", {}) or {}
    then = raw.get("then", {}) or {}
    unknown = set(when) - _CONDITION_KEYS
    if unknown:
        raise RuleBaseError(f"Rule {raw.get('id')}: unknown condition keys {unknown}")
    unknown = set(then) - _EFFECT_KEYS
    if unknown:
        raise RuleBaseError(f"Rule {raw.get('id')}: unknown effect keys {unknown}")

    constraints: List[str] = []

    def concepts(items: Iterable[str], ecl: bool = True) -> Tuple[str, ...]:
        """Concept keys, with SNOMED CT constraints ("<< sctid |term|") expanded via the IS-A hierarchy."""
        keys: List[str] = []
        for item in items:
            item = str(item)
            if item.lstrip().startswith("<"):
                if not ecl:
                    raise RuleBaseError(f"Rule {raw.get('id')}: a SNOMED CT constraint is not allowed in 'all'")
                try:
                    keys += ontology.expand(item)
                except OntologyError as exc:
                    raise RuleBaseError(f"Rule {raw.get('id')}: {exc}") from exc
                constraints.append(item.strip())
            else:
                keys.append(item)
        return tuple(dict.fromkeys(keys))

    cond = Condition(
        all=concepts(when.get("all", ()), ecl=False),
        any=concepts(when.get("any", ())),
        min_any=int(when.get("min_any", 1)),
        none=concepts(when.get("none", ())),
        any_groups=tuple(concepts(g) for g in when.get("any_groups", ())),
        modifiers_all=tuple((k, tuple(v)) for k, v in (when.get("modifiers_all") or {}).items()),
        modified_any=tuple((k, concepts(v)) for k, v in (when.get("modified_any") or {}).items()),
        age_min=when.get("age_min"),
        age_max=when.get("age_max"),
        sex=when.get("sex"),
        pregnant=when.get("pregnant"),
        postpartum=when.get("postpartum"),
        comorbidities_any=tuple(when.get("comorbidities_any", ())),
        temperature_min=when.get("temperature_min"),
        any_finding=bool(when.get("any_finding", False)),
        constraints=tuple(constraints),
    )
    effect = Effect(
        add=float(then.get("add", 0)),
        floor=then.get("floor"),
        flags=tuple(then.get("flags", ())),
    )
    return Rule(
        id=raw["id"], title=raw.get("title", raw["id"]), category=raw.get("category", "general"),
        when=cond, then=effect, rationale=raw.get("rationale", ""),
    )


def _validate_rule(rule: Rule, ontology: SnomedOntology) -> None:
    for ref in rule.when.referenced_concepts():
        if not ontology.has(ref):
            raise RuleBaseError(f"Rule {rule.id} references unknown concept {ref!r}")
    for mod in rule.when.referenced_modifiers():
        if mod not in KNOWN_MODIFIERS:
            raise RuleBaseError(f"Rule {rule.id} references unknown modifier {mod!r}")
    for key in rule.when.comorbidities_any:
        if key not in ontology.comorbidities:
            raise RuleBaseError(f"Rule {rule.id} references unknown comorbidity {key!r}")
    if rule.then.floor is not None and rule.then.floor not in (1, 2, 3, 4, 5):
        raise RuleBaseError(f"Rule {rule.id} has invalid floor {rule.then.floor}")
    if rule.when.any and rule.when.min_any > len(rule.when.any):
        raise RuleBaseError(f"Rule {rule.id}: min_any exceeds the 'any' list")
    if rule.then.add == 0 and rule.then.floor is None and not rule.then.flags:
        raise RuleBaseError(f"Rule {rule.id} has no effect")
