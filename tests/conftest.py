from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Dict

import pytest
import pytest_asyncio
import yaml
from fastapi.testclient import TestClient

os.environ.setdefault("TRIAGE_LOG_LEVEL", "WARNING")

from app.core.config import Settings
from app.domain.triage import PatientInfo, TriageInput
from app.engine.triage_service import TriageService
from app.knowledge import get_knowledge_base
from app.main import create_app
from app.nlp.extractor import SymptomExtractor
from app.nlp.normalizer import normalize
from app.orchestration.events import EventBus
from app.orchestration.staff import DEFAULT_ROSTER
from app.persistence.db import Database
from app.persistence.repositories import (
    SqlAlertRepository,
    SqlAuditLog,
    SqlBookingRepository,
    SqlStaffRepository,
    SqlUserRepository,
)

DATA = Path(__file__).parent / "data"
DEMO_PASSWORD = "test-password"


def temp_db_url() -> str:
    # File, not :memory:, so concurrent sessions behave as in production.
    return f"sqlite+aiosqlite:///{tempfile.mkdtemp(prefix='triage-test-')}/test.db"


def make_settings(**overrides) -> Settings:
    base = dict(env="test", database_url=temp_db_url(), jwt_secret="x" * 40, demo_password=DEMO_PASSWORD,
                seed_demo_users=True, public_rate_limit=1000, frontend_dist=Path("/nonexistent"))
    base.update(overrides)
    return Settings(**base)


def patient(**fields) -> PatientInfo:
    if "comorbidities" in fields:
        fields["comorbidities"] = tuple(fields["comorbidities"])
    return PatientInfo(**fields)


@pytest.fixture(scope="session")
def kb():
    return get_knowledge_base()


@pytest.fixture(scope="session")
def service(kb):
    return TriageService(kb, Settings(env="test"))


@pytest.fixture(scope="session")
def extractor(kb):
    return SymptomExtractor(kb)


@pytest.fixture(scope="session")
def extract(extractor):
    """Run lexicon extraction on raw text."""
    return lambda text: extractor.extract(normalize(text))


@pytest.fixture(scope="session")
def assess(service):
    def _assess(text: str, **fields):
        return service.assess(TriageInput(text=text, patient=patient(**fields)))
    return _assess


@pytest.fixture(scope="session")
def corpus():
    with open(DATA / "cross_lingual_cases.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
class Repos:
    def __init__(self, db: Database):
        self.db = db
        self.alerts = SqlAlertRepository(db)
        self.bookings = SqlBookingRepository(db)
        self.staff = SqlStaffRepository(db)
        self.users = SqlUserRepository(db)
        self.audit = SqlAuditLog(db)
        self.bus = EventBus()


@pytest_asyncio.fixture()
async def repos():
    db = Database(temp_db_url())
    await db.create_schema()
    r = Repos(db)
    for member in DEFAULT_ROSTER:
        await r.staff.upsert(member)
    yield r
    await db.dispose()
@pytest.fixture()
def client():
    with TestClient(create_app(make_settings())) as c:
        yield c


@pytest.fixture()
def login(client):
    def _login(username: str = "dr.grigoryan") -> Dict[str, str]:
        r = client.post("/api/v1/auth/login", json={"username": username, "password": DEMO_PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _login
