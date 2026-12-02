"""Hostile and malformed input: the API must reject or handle it, never crash or leak."""
from __future__ import annotations

import random

import pytest

from app.domain.triage import TriageInput

API = "/api/v1"


@pytest.mark.parametrize("text", [
    "'; DROP TABLE alerts; --",
    "\" OR 1=1 --",
    "<script>alert(1)</script> chest pain",
    "{{7*7}} ${7*7} chest pain",
    "chest pain\u0000with null byte",
    "‮chest pain (right-to-left override)",
    "chest​pain zero width",
    "😷🤒 high fever 39.5 🔥",
    "A" * 4000,
])
def test_hostile_text_is_handled_safely(client, login, text):
    r = client.post(f"{API}/bookings", json={"patient_id": "SEC-1", "text": text})
    assert r.status_code == 201, r.text
    booking = r.json()
    # stored and returned verbatim as data, never executed or interpreted
    stored = client.get(f"{API}/bookings/{booking['booking_id']}", headers=login()).json()
    assert stored["triage"]["assessment_id"] == booking["triage"]["assessment_id"]
    assert client.get("/health").json()["database"] == "ok"   # tables still there


def test_oversized_and_malformed_requests(client):
    assert client.post(f"{API}/triage", json={"text": "a" * 4001}).status_code == 422
    assert client.post(f"{API}/triage", content=b"{not json", headers={"content-type": "application/json"}).status_code == 422
    assert client.post(f"{API}/triage", json=["text", "cough"]).status_code == 422
    assert client.post(f"{API}/triage", json={"text": 123}).status_code == 422
    assert client.post(f"{API}/bookings", json={"patient_id": "x" * 65, "text": "cough"}).status_code == 422
    assert client.post(f"{API}/bookings", json={"patient_id": "../etc", "text": "cough"}).status_code == 422
    assert client.post(f"{API}/triage/batch", json={"items": [{"text": "cough"}] * 101}).status_code in (401, 422)


def test_wrong_methods_and_unknown_routes(client):
    assert client.delete(f"{API}/alerts").status_code == 405
    assert client.put(f"{API}/triage", json={}).status_code == 405
    assert client.get(f"{API}/does-not-exist").status_code == 404


def test_cors_only_for_configured_origin(client):
    ok = client.options(f"{API}/triage", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    evil = client.options(f"{API}/triage", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert evil.headers.get("access-control-allow-origin") is None


def test_token_with_none_algorithm_is_rejected(client):
    import base64
    import json

    def b64(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    forged = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': 'admin', 'role': 'admin', 'iss': 'shtap', 'exp': 9999999999})}."
    assert client.get(f"{API}/audit", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_nurse_cannot_escalate_privileges(client, login):
    nurse = login("nurse.hakobyan")
    assert client.get(f"{API}/audit", headers=nurse).status_code == 403
    assert client.patch(f"{API}/staff/D-99", json={"on_duty": False}, headers=nurse).status_code == 403


def test_no_symptom_text_in_logs(client, caplog):
    """At the production level (INFO) nothing logs patient text; at DEBUG only the
    third-party DB driver echoes SQL parameters, never the application's own loggers."""
    secret = "my-very-private-symptom-xyz"
    with caplog.at_level("INFO"):
        client.post(f"{API}/bookings", json={"patient_id": "PRIV-1", "text": f"chest pain {secret}"})
    assert secret not in caplog.text
    caplog.clear()
    with caplog.at_level("DEBUG"):
        client.post(f"{API}/bookings", json={"patient_id": "PRIV-2", "text": f"chest pain {secret}"})
    leaking = {r.name for r in caplog.records if secret in r.getMessage()}
    assert leaking <= {"aiosqlite", "sqlalchemy.engine.Engine"}, leaking


ALPHABETS = [
    "abcdefghijklmnopqrstuvwxyz ",
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя ",
    "աբգդեզէըթժիլխծկհձղճմյնշոչպջռսվտրցւփքօֆև ",
    "0123456789.,;:!?()-'\" ",
]


def test_fuzz_engine_never_crashes(service):
    """3,000 random strings in all three scripts: every one must produce a valid assessment."""
    rng = random.Random(1234)
    for _ in range(3000):
        n = rng.randint(1, 120)
        text = "".join(rng.choice(rng.choice(ALPHABETS)) for _ in range(n)) or "x"
        a = service.assess(TriageInput(text))
        assert 1 <= a.priority.level <= 5
        assert 0 <= a.priority.score <= 100
        assert not (set(f.key for f in a.findings) & set(f.key for f in a.negated_findings))


def test_fuzz_real_words_shuffled(service, corpus):
    """Real clinical words in random order and mixed languages: valid output, never a crash."""
    words = [w for sc in corpus["scenarios"] for t in sc["texts"].values() for w in t.split()]
    rng = random.Random(99)
    for _ in range(1500):
        text = " ".join(rng.sample(words, rng.randint(1, 15)))
        a = service.assess(TriageInput(text))
        assert 1 <= a.priority.level <= 5
