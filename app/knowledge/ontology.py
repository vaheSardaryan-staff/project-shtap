"""SNOMED CT ontology layer.

Loads the curated SNOMED CT subset, validates every identifier (Verhoeff
check digit + concept partition) and exposes lookups by SCTID or by the
human-readable key used throughout the lexicon and rule tables.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import yaml

SUPPORTED_LANGUAGES = ("en", "ru", "hy")

# --- Verhoeff check digit (used by SNOMED CT identifiers) -------------------
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(number: str) -> bool:
    """Return True when ``number`` carries a valid Verhoeff check digit."""
    if not number.isdigit():
        return False
    check = 0
    for i, ch in enumerate(reversed(number)):
        check = _D[check][_P[i % 8][int(ch)]]
    return check == 0


def is_valid_concept_id(sctid: str) -> bool:
    """Validate a SNOMED CT *concept* identifier.

    Rules (SNOMED CT TIG §6.6): 6–18 digits, no leading zero, valid Verhoeff
    check digit, and partition identifier ``00`` (short-format concept).
    """
    return (
        bool(re.fullmatch(r"[1-9]\d{5,17}", sctid))
        and sctid[-3:-1] == "00"
        and verhoeff_valid(sctid)
    )


class OntologyError(ValueError):
    """Raised when the ontology data is inconsistent."""


@dataclass(frozen=True)
class Concept:
    sctid: str
    key: str
    fsn: str
    body_system: str
    terms: Dict[str, str] = field(default_factory=dict)

    @property
    def semantic_tag(self) -> str:
        match = re.search(r"\(([^()]+)\)\s*$", self.fsn)
        return match.group(1) if match else ""

    @property
    def preferred_term(self) -> str:
        return re.sub(r"\s*\([^()]+\)\s*$", "", self.fsn)

    def term(self, lang: str) -> str:
        return self.terms.get(lang) or self.terms.get("en") or self.preferred_term


@dataclass(frozen=True)
class Comorbidity:
    sctid: str
    key: str
    fsn: str
    terms: Dict[str, str] = field(default_factory=dict)


class SnomedOntology:
    """In-memory SNOMED CT subset with integrity validation."""

    def __init__(self, version: str, root: str, concepts: Iterable[Concept],
                 comorbidities: Iterable[Comorbidity]):
        self.version = version
        self.root = root
        self._by_key: Dict[str, Concept] = {}
        self._by_id: Dict[str, Concept] = {}
        self._comorbidities: Dict[str, Comorbidity] = {}

        for concept in concepts:
            self._register(concept)
        for item in comorbidities:
            if not is_valid_concept_id(item.sctid):
                raise OntologyError(f"Invalid SCTID for comorbidity {item.key}: {item.sctid}")
            if item.key in self._comorbidities:
                raise OntologyError(f"Duplicate comorbidity key: {item.key}")
            self._comorbidities[item.key] = item
        if not is_valid_concept_id(root):
            raise OntologyError(f"Invalid root SCTID: {root}")

    def _register(self, concept: Concept) -> None:
        if not is_valid_concept_id(concept.sctid):
            raise OntologyError(f"Invalid SCTID for {concept.key}: {concept.sctid}")
        if concept.key in self._by_key:
            raise OntologyError(f"Duplicate concept key: {concept.key}")
        if concept.sctid in self._by_id:
            raise OntologyError(f"Duplicate SCTID: {concept.sctid}")
        missing = [lang for lang in SUPPORTED_LANGUAGES if lang not in concept.terms]
        if missing:
            raise OntologyError(f"Concept {concept.key} lacks terms for {missing}")
        self._by_key[concept.key] = concept
        self._by_id[concept.sctid] = concept

    # --- lookups ----------------------------------------------------------
    def get(self, ref: str) -> Concept:
        """Resolve a concept by key or SCTID."""
        concept = self._by_key.get(ref) or self._by_id.get(ref)
        if concept is None:
            raise KeyError(ref)
        return concept

    def find(self, ref: str) -> Optional[Concept]:
        return self._by_key.get(ref) or self._by_id.get(ref)

    def has(self, ref: str) -> bool:
        return ref in self._by_key or ref in self._by_id

    @property
    def concepts(self) -> List[Concept]:
        return list(self._by_key.values())

    @property
    def comorbidities(self) -> Dict[str, Comorbidity]:
        return dict(self._comorbidities)

    def __len__(self) -> int:
        return len(self._by_key)

    # --- loading ----------------------------------------------------------
    @classmethod
    def from_yaml(cls, path: Path) -> "SnomedOntology":
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        concepts = [
            Concept(
                sctid=str(c["sctid"]), key=c["key"], fsn=c["fsn"],
                body_system=c.get("body_system", "general"), terms=dict(c["terms"]),
            )
            for c in data["concepts"]
        ]
        comorbidities = [
            Comorbidity(sctid=str(c["sctid"]), key=c["key"], fsn=c["fsn"], terms=dict(c["terms"]))
            for c in data.get("comorbidities", [])
        ]
        return cls(str(data["version"]), str(data["root"]), concepts, comorbidities)
