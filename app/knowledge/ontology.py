"""SNOMED CT ontology layer."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import yaml

SUPPORTED_LANGUAGES = ("en", "ru", "hy")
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

    The partition identifier (2nd and 3rd digits from the right) is ``00`` for a concept in the short
    format and ``10`` for one in the long format, which carries a 7-digit namespace. The International
    Edition contains a few long-format concepts promoted from national extensions, such as
    154091000119106 |Decline in functional status|.
    """
    if not re.fullmatch(r"[1-9]\d{5,17}", sctid) or not verhoeff_valid(sctid):
        return False
    partition = sctid[-3:-1]
    return partition == "00" or (partition == "10" and len(sctid) >= 11)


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


@dataclass(frozen=True)
class Ancestry:
    """A concept's place in the SNOMED CT IS-A hierarchy (from snomed_ct_hierarchy.yaml)."""
    fsn: str                    # FSN in the release, which must equal the subset's
    parents: Tuple[str, ...]    # direct IS-A parents
    ancestors: Tuple[str, ...]  # transitive closure up to 138875005 |SNOMED CT Concept|


@dataclass(frozen=True)
class Hierarchy:
    edition: str
    concepts: Dict[str, Ancestry]
    names: Dict[str, str]       # preferred term of every ancestor

    @classmethod
    def from_yaml(cls, path: Path) -> "Hierarchy":
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        concepts = {
            str(k): Ancestry(fsn=v["fsn"], parents=tuple(str(x) for x in v["parents"]),
                             ancestors=tuple(str(x) for x in v["ancestors"]))
            for k, v in data["concepts"].items()
        }
        names = {str(k): v for k, v in data["names"].items()}
        return cls(edition=str(data["edition"]), concepts=concepts, names=names)


# A small, standard piece of SNOMED CT Expression Constraint Language:
#   << 131148009 |Bleeding|   descendant-or-self      < 131148009   descendant only
_ECL = re.compile(r"^\s*(<<|<)\s*(\d{6,18})\s*(?:\|\s*([^|]+?)\s*\|)?\s*$")


class SnomedOntology:
    """In-memory SNOMED CT subset with integrity validation and IS-A subsumption."""

    def __init__(self, version: str, root: str, concepts: Iterable[Concept],
                 comorbidities: Iterable[Comorbidity], hierarchy: Optional[Hierarchy] = None):
        self.version = version
        self.root = root
        self.hierarchy = hierarchy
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
        if hierarchy is not None:
            self._check_hierarchy(hierarchy)

    def _check_hierarchy(self, h: Hierarchy) -> None:
        """Every concept must sit under the root, with the release's FSN and a closed ancestor set."""
        items = [(c.sctid, c.key, c.fsn) for c in self._by_key.values()]
        items += [(c.sctid, c.key, c.fsn) for c in self._comorbidities.values()]
        for sctid, key, fsn in items:
            entry = h.concepts.get(sctid)
            if entry is None:
                raise OntologyError(f"{key} ({sctid}) is missing from the hierarchy: run scripts/snomed_sync.py")
            if entry.fsn != fsn:
                raise OntologyError(f"{key} ({sctid}): FSN {fsn!r} differs from the release's {entry.fsn!r}")
            if self.root not in entry.ancestors:
                raise OntologyError(f"{key} ({sctid}) is not a descendant of the root {self.root}")
            if not set(entry.parents) <= set(entry.ancestors):
                raise OntologyError(f"{key} ({sctid}): parents outside the ancestor closure")
            unnamed = [a for a in entry.ancestors if a not in h.names]
            if unnamed:
                raise OntologyError(f"{key} ({sctid}): ancestors without a name {unnamed}")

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

    # --- IS-A hierarchy ---------------------------------------------------
    def _ancestry(self, ref: str) -> Ancestry:
        if self.hierarchy is None:
            raise OntologyError("No SNOMED CT hierarchy loaded (snomed_ct_hierarchy.yaml)")
        concept = self.find(ref)
        sctid = concept.sctid if concept else ref
        if ref in self._comorbidities:
            sctid = self._comorbidities[ref].sctid
        entry = self.hierarchy.concepts.get(sctid)
        if entry is None:
            raise KeyError(ref)
        return entry

    def parents(self, ref: str) -> List[Tuple[str, str]]:
        """Direct IS-A parents of a subset concept as (SCTID, preferred term)."""
        assert self.hierarchy is not None
        return [(p, self.hierarchy.names.get(p, "")) for p in self._ancestry(ref).parents]

    def ancestors(self, ref: str) -> List[str]:
        """SCTIDs of every proper ancestor, up to |SNOMED CT Concept|."""
        return list(self._ancestry(ref).ancestors)

    def is_a(self, ref: str, ancestor: str) -> bool:
        """Subsumption: is ``ref`` the concept ``ancestor`` or one of its descendants?"""
        concept = self.get(ref)
        return concept.sctid == ancestor or ancestor in self._ancestry(concept.key).ancestors

    def name(self, sctid: str) -> str:
        """Preferred term of a concept in the subset or among its ancestors."""
        concept = self._by_id.get(sctid)
        if concept is not None:
            return concept.preferred_term
        return self.hierarchy.names.get(sctid, "") if self.hierarchy else ""

    def expand(self, constraint: str) -> List[str]:
        """Concept keys of the subset matching an ECL constraint such as ``<< 131148009 |Bleeding|``."""
        match = _ECL.match(constraint)
        if not match:
            raise OntologyError(f"Unsupported ECL constraint {constraint!r} (use '<< sctid |term|' or '< sctid')")
        op, sctid, term = match.groups()
        if self.hierarchy is None:
            raise OntologyError(f"{constraint!r} needs the SNOMED CT hierarchy (snomed_ct_hierarchy.yaml)")
        known = self.name(sctid)
        if not known:
            raise OntologyError(f"{constraint!r}: {sctid} is neither in the subset nor an ancestor of it")
        if term and term != known:
            raise OntologyError(f"{constraint!r}: {sctid} is |{known}| in the release, not |{term}|")
        keys = [c.key for c in self._by_key.values()
                if self.is_a(c.key, sctid) and not (op == "<" and c.sctid == sctid)]
        if not keys:
            raise OntologyError(f"{constraint!r} matches no concept in the subset")
        return keys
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
        hierarchy_path = path.with_name("snomed_ct_hierarchy.yaml")
        hierarchy = Hierarchy.from_yaml(hierarchy_path) if hierarchy_path.exists() else None
        return cls(str(data["version"]), str(data["root"]), concepts, comorbidities, hierarchy)
