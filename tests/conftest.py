from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.triage_service import TriageService
from app.knowledge import get_knowledge_base
from app.main import create_app
from app.nlp.extractor import SymptomExtractor
from app.nlp.normalizer import normalize
from app.schemas import TriageRequest

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="session")
def kb():
    return get_knowledge_base()


@pytest.fixture(scope="session")
def service(kb):
    return TriageService(kb, Settings())


@pytest.fixture(scope="session")
def extractor(kb):
    return SymptomExtractor(kb)


@pytest.fixture(scope="session")
def extract(extractor):
    """Run lexicon extraction on raw text."""
    return lambda text: extractor.extract(normalize(text))


@pytest.fixture(scope="session")
def assess(service):
    def _assess(text: str, **patient):
        return service.assess(TriageRequest(text=text, patient=patient))
    return _assess


@pytest.fixture(scope="session")
def corpus():
    with open(DATA / "cross_lingual_cases.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@pytest.fixture()
def client():
    with TestClient(create_app(Settings())) as c:
        yield c
