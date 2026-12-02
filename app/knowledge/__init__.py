"""Knowledge-engineering layer: SNOMED CT ontology, lexicon and rule tables."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.knowledge.lexicon import Lexicon
from app.knowledge.ontology import SnomedOntology
from app.knowledge.rules import RuleBase

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class KnowledgeBase:
    ontology: SnomedOntology
    lexicon: Lexicon
    rules: RuleBase

    @property
    def versions(self) -> dict:
        return {
            "ontology": self.ontology.version,
            "lexicon": self.lexicon.version,
            "rules": self.rules.version,
        }


def load_knowledge_base(data_dir: Optional[Path] = None) -> KnowledgeBase:
    """Load and cross-validate all knowledge artefacts (fails fast on errors)."""
    base = Path(data_dir) if data_dir else DATA_DIR
    ontology = SnomedOntology.from_yaml(base / "snomed_ct_subset.yaml")
    lexicon = Lexicon.from_yaml(base / "lexicon.yaml", ontology)
    rules = RuleBase.from_yaml(base / "inference_rules.yaml", ontology)
    return KnowledgeBase(ontology=ontology, lexicon=lexicon, rules=rules)


@lru_cache(maxsize=1)
def get_knowledge_base() -> KnowledgeBase:
    return load_knowledge_base()
