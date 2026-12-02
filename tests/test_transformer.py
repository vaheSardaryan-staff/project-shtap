"""HuggingFace sentence-transformer backend (skipped unless requirements-ml.txt is installed)."""
from __future__ import annotations

import pytest

pytest.importorskip("sentence_transformers")

from app.core.config import Settings
from app.domain.triage import TriageInput
from app.engine.triage_service import TriageService
from app.nlp.semantic import SemanticMatcher


@pytest.fixture(scope="module")
def hf(kb):
    return TriageService(kb, Settings(env="test", semantic_backend="transformer"))


def test_backend_is_really_the_transformer(hf):
    assert hf.semantic_backend == "transformer"
    assert hf.assess(TriageInput("cough")).versions["semantic_backend"] == "transformer"


def test_cross_lingual_embeddings(hf):
    backend = hf.extractor.semantic.backend
    (label, score, _), = backend.best(["не дышит"])
    assert label == "respiratory_arrest" and score > 0.9


def test_polarity_guard_applies_to_transformer(hf):
    assert "respiratory_arrest" not in {f.key for f in hf.assess(TriageInput("Ասթմայի նոպա, հազիվ եմ շնչում")).findings}


@pytest.mark.parametrize("text,level", [
    ("У отца внезапно перекосило лицо и нарушена речь", 1),
    ("Իմ 2 ամսական երեխան ունի 38.5 ջերմություն", 2),
    ("Runny nose and a mild sore throat for two days, no fever", 5),
])
def test_same_decisions_as_default_engine(hf, service, text, level):
    assert hf.assess(TriageInput(text)).priority.level == service.assess(TriageInput(text)).priority.level == level


def test_strict_default_threshold(kb):
    matcher = SemanticMatcher(kb.lexicon.exemplars, "transformer")
    assert matcher.threshold == 0.93
