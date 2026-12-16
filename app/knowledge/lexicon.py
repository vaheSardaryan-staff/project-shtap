"""Multilingual lexicon compiler."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Pattern, Tuple, Union

import yaml

from app.knowledge.ontology import SUPPORTED_LANGUAGES, SnomedOntology


class LexiconError(ValueError):
    """Raised when lexicon data is malformed or references unknown concepts."""


_BOUND_OPEN, _BOUND_CLOSE = r"(?<!\w)(?:", r")(?!\w)"


def compile_bounded(pattern: str) -> Pattern[str]:
    """Compile ``pattern`` wrapped in Unicode-aware word boundaries."""
    try:
        return re.compile(f"{_BOUND_OPEN}{pattern}{_BOUND_CLOSE}", re.UNICODE)
    except re.error as exc:  # pragma: no cover - surfaced by tests
        raise LexiconError(f"Invalid regex {pattern!r}: {exc}") from exc


@dataclass(frozen=True)
class PhraseMatcher:
    concept_key: str
    lang: str
    regex: Pattern[str]

    @property
    def description(self) -> str:
        # Strip the boundary wrapper added by compile_bounded: "(?<!\w)(?:" and ")(?!\w)".
        return f"phrase:{self.lang}:{self.regex.pattern[len(_BOUND_OPEN):-len(_BOUND_CLOSE)]}"


@dataclass(frozen=True)
class ProximityMatcher:
    concept_key: str
    lang: str
    stem_a: str
    stem_b: str
    regex_a: Pattern[str]
    regex_b: Pattern[str]
    window: int

    @property
    def description(self) -> str:
        return f"near:{self.lang}:{self.stem_a}~{self.stem_b}/{self.window}"


Matcher = Union[PhraseMatcher, ProximityMatcher]


@dataclass
class NegationConfig:
    pre_window: int
    post_window: int
    pre: List[Tuple[str, ...]]
    post: List[Tuple[str, ...]]
    pseudo: List[Pattern[str]]
    terminators: frozenset
    # Negated lists and filler words (lexicon 2.3); see lexicon.yaml → negation.
    fillers: frozenset = frozenset()
    list_coordinators: frozenset = frozenset()
    disjunctions: frozenset = frozenset()
    conjunctions_need_case: frozenset = frozenset()
    nominative_blockers: frozenset = frozenset()
    list_window: int = 0
    list_pre_window: int = 0
    relative_pronouns: frozenset = frozenset()
    short_scope: frozenset = frozenset()
    # Lexicon 2.4: words that flip a phrase's meaning for the fuzzy layer's polarity guard only.
    fuzzy_polarity: frozenset = frozenset()

    def is_pseudo(self, token: str) -> bool:
        return any(p.fullmatch(token) for p in self.pseudo)


@dataclass
class TemporalityConfig:
    historical: List[Pattern[str]]
    current: List[Pattern[str]]
    scope_breakers: frozenset
    event_anchors: List[Pattern[str]] = field(default_factory=list)   # births, operations
    event_recent: List[Pattern[str]] = field(default_factory=list)    # units read as "recent"
    # Lexicon 2.5, ConText "experiencer": family history and a relative's past illness.
    family_history: List[Pattern[str]] = field(default_factory=list)
    relative_history: List[Pattern[str]] = field(default_factory=list)
    relative_targets: frozenset = frozenset()
    # Lexicon 2.6: "now it is back" makes the findings of earlier clauses current again.
    recurrence: List[Pattern[str]] = field(default_factory=list)


@dataclass
class Lexicon:
    version: str
    matchers: List[Matcher]
    exemplars: Dict[str, Dict[str, List[str]]]
    modifiers: Dict[str, List[Tuple[str, Pattern[str]]]]
    modifier_attach_window: int
    modifier_sentence_scoped: frozenset
    modifier_targets: Dict[str, frozenset]
    negation: NegationConfig
    demographics: Dict[str, List[Tuple[str, Pattern[str]]]]
    temperature_context: List[Pattern[str]]
    temporality: TemporalityConfig
    semantic_stopwords: frozenset = frozenset()
    stems: Dict[str, Dict[str, str]] = field(default_factory=dict)
    modifier_document_scoped: frozenset = frozenset()

    def concept_keys(self) -> List[str]:
        return sorted({m.concept_key for m in self.matchers})
    @classmethod
    def from_yaml(cls, path: Path, ontology: SnomedOntology) -> "Lexicon":
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)

        stems: Dict[str, Dict[str, str]] = data.get("stems", {})
        matchers: List[Matcher] = []
        exemplars: Dict[str, Dict[str, List[str]]] = {}

        for key, spec in data["concepts"].items():
            if not ontology.has(key):
                raise LexiconError(f"Lexicon concept {key!r} is not in the ontology")
            for lang in SUPPORTED_LANGUAGES:
                for item in spec.get(lang, []) or []:
                    matchers.append(_build_matcher(key, lang, item, stems))
            ex = spec.get("exemplars", {})
            concept = ontology.get(key)
            exemplars[key] = {
                lang: list(dict.fromkeys([concept.term(lang).lower(), *ex.get(lang, [])]))
                for lang in SUPPORTED_LANGUAGES
            }
        missing = [c.key for c in ontology.concepts if c.key not in exemplars]
        if missing:
            raise LexiconError(f"Ontology concepts without lexicon entries: {missing}")

        mod = data["modifiers"]
        modifiers = {
            name: [(lang, compile_bounded(p)) for lang, pats in per_lang.items() for p in pats]
            for name, per_lang in mod["cues"].items()
        }

        for _name, keys in (mod.get("targets") or {}).items():
            for key in keys:
                if not ontology.has(key):
                    raise LexiconError(f"Modifier target {key!r} is not in the ontology")

        neg = data["negation"]
        negation = NegationConfig(
            pre_window=int(neg["pre_window"]),
            post_window=int(neg["post_window"]),
            pre=_cue_sequences(neg["pre"]),
            post=_cue_sequences(neg["post"]),
            pseudo=[re.compile(p) for pats in neg["pseudo"].values() for p in pats],
            terminators=frozenset(t for terms in neg["terminators"].values() for t in terms),
            fillers=_flat(neg.get("fillers")),
            list_coordinators=_flat(neg.get("list_coordinators")),
            disjunctions=_flat(neg.get("disjunctions")),
            conjunctions_need_case=_flat(neg.get("conjunctions_need_case")),
            nominative_blockers=_flat(neg.get("nominative_blockers")),
            list_window=int(neg.get("list_window", 0)),
            list_pre_window=int(neg.get("list_pre_window", 0)),
            relative_pronouns=_flat(neg.get("relative_pronouns")),
            short_scope=_flat(neg.get("short_scope")),
            fuzzy_polarity=_flat(neg.get("fuzzy_polarity")),
        )

        demographics = {
            name: [(lang, compile_bounded(p)) for lang, pats in per_lang.items() for p in pats]
            for name, per_lang in data["demographics"].items()
        }
        temperature_context = [
            re.compile(p) for pats in data["vitals"]["temperature_context"].values() for p in pats
        ]
        temp = data.get("temporality") or {}
        relative_targets = frozenset(temp.get("relative_targets") or ())
        for key in relative_targets:
            if not ontology.has(key):
                raise LexiconError(f"Temporality relative target {key!r} is not in the ontology")
        temporality = TemporalityConfig(
            historical=[compile_bounded(p) for pats in (temp.get("historical") or {}).values() for p in pats],
            current=[compile_bounded(p) for pats in (temp.get("current") or {}).values() for p in pats],
            scope_breakers=frozenset(
                w for words in (temp.get("scope_breakers") or {}).values() for w in words),
            event_anchors=[compile_bounded(p) for pats in (temp.get("event_anchors") or {}).values()
                           for p in pats],
            event_recent=[compile_bounded(p) for pats in (temp.get("event_recent") or {}).values()
                          for p in pats],
            family_history=[compile_bounded(p) for pats in (temp.get("family_history") or {}).values()
                            for p in pats],
            relative_history=[compile_bounded(p) for pats in (temp.get("relative_history") or {}).values()
                              for p in pats],
            relative_targets=relative_targets,
            recurrence=[compile_bounded(p) for pats in (temp.get("recurrence") or {}).values() for p in pats],
        )
        return cls(
            version=str(data["version"]), matchers=matchers, exemplars=exemplars,
            modifiers=modifiers, modifier_attach_window=int(mod["attach_window"]),
            modifier_sentence_scoped=frozenset(mod.get("sentence_scoped", [])),
            modifier_targets={k: frozenset(v) for k, v in (mod.get("targets") or {}).items()},
            modifier_document_scoped=frozenset(mod.get("document_scoped", [])),
            negation=negation, demographics=demographics,
            temperature_context=temperature_context, temporality=temporality,
            semantic_stopwords=frozenset(
                w for words in (data.get("semantic_stopwords") or {}).values() for w in words),
            stems=stems,
        )


def _build_matcher(key: str, lang: str, item, stems: Dict[str, Dict[str, str]]) -> Matcher:
    if isinstance(item, str):
        return PhraseMatcher(key, lang, compile_bounded(item))
    if isinstance(item, dict) and "near" in item:
        stem_a, stem_b = item["near"]
        try:
            pat_a, pat_b = stems[stem_a][lang], stems[stem_b][lang]
        except KeyError as exc:
            raise LexiconError(f"{key}/{lang}: unknown stem {exc} for language") from exc
        return ProximityMatcher(
            key, lang, stem_a, stem_b, compile_bounded(pat_a), compile_bounded(pat_b),
            int(item.get("window", 4)),
        )
    raise LexiconError(f"{key}/{lang}: unsupported matcher {item!r}")


def _flat(per_lang: Optional[Dict[str, List[str]]]) -> frozenset:
    return frozenset(w for words in (per_lang or {}).values() for w in words)


def _cue_sequences(per_lang: Dict[str, List[str]]) -> List[Tuple[str, ...]]:
    seqs = {tuple(cue.split()) for cues in per_lang.values() for cue in cues}
    # Longest first so multi-word cues win over their prefixes.
    return sorted(seqs, key=len, reverse=True)
