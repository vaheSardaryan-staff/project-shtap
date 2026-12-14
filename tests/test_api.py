"""HTTP contract: validation, authentication, authorisation and end-to-end flows."""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.api.routers.events import format_sse
from app.core.config import ConfigurationError, Settings
from app.core.ratelimit import RateLimiter
from app.core.security import hash_password, verify_password
from app.domain.alerts import Alert, AlertPriority
from app.main import create_app
from app.orchestration.events import DomainEvent
from tests.conftest import make_settings

API = "/api/v1"


def wait_for_status(client, headers, alert_id, status, tries=200):
    for _ in range(tries):
        alert = client.get(f"{API}/alerts/{alert_id}", headers=headers).json()
        if alert["status"] == status:
            return alert
        time.sleep(0.01)
    raise AssertionError(f"alert {alert_id} never reached {status}: {alert['status']}")
def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["database"] == "ok"
    assert body["concepts"] >= 60 and body["rules"] >= 60


def test_security_headers_and_request_id(client):
    r = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "content-security-policy" not in client.get("/docs").headers


def test_openapi_available(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {f"{API}/triage", f"{API}/bookings", f"{API}/auth/login", f"{API}/events"} <= set(paths)


def test_root_without_frontend_build(client):
    assert "Frontend not built" in client.get("/").json()["message"]


def test_spa_fallback_serves_index(tmp_path):
    (tmp_path / "index.html").write_text("<div id=root></div>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    with TestClient(create_app(make_settings(frontend_dist=tmp_path))) as c:
        assert "root" in c.get("/staff/alerts").text            # client-side route
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get(f"{API}/nope").status_code == 404           # API 404 stays JSON
        assert c.get("/../../etc/passwd").status_code in (200, 404)
        assert "root:" not in c.get("/../../etc/passwd").text


def test_prod_refuses_insecure_configuration():
    with pytest.raises(ConfigurationError):
        Settings(env="prod", jwt_secret="short", seed_demo_users=True).validate()
    Settings(env="prod", jwt_secret="y" * 40, seed_demo_users=False,
             database_url="postgresql+asyncpg://db/triage").validate()
class TestAuth:
    def test_login_and_me(self, client, login):
        me = client.get(f"{API}/auth/me", headers=login("nurse.hakobyan")).json()
        assert me == {"username": "nurse.hakobyan", "display_name": "Triage Nurse A. Hakobyan",
                      "role": "nurse", "staff_id": "N-01"}

    def test_bad_credentials_are_indistinguishable(self, client):
        wrong_pw = client.post(f"{API}/auth/login", json={"username": "admin", "password": "nope"})
        no_user = client.post(f"{API}/auth/login", json={"username": "ghost", "password": "nope"})
        assert wrong_pw.status_code == no_user.status_code == 401
        assert wrong_pw.json() == no_user.json()

    @pytest.mark.parametrize("path", ["/alerts", "/staff", "/bookings", "/stats", "/audit", "/events"])
    def test_staff_endpoints_require_a_token(self, client, path):
        assert client.get(API + path).status_code == 401

    def test_tampered_token_rejected(self, client, login):
        token = login()["Authorization"]
        assert client.get(f"{API}/alerts", headers={"Authorization": token[:-3] + "abc"}).status_code == 401

    def test_token_from_another_key_rejected(self, login):
        other = create_app(make_settings(jwt_secret="z" * 40))
        with TestClient(other) as c:
            r = c.post(f"{API}/auth/login", json={"username": "admin", "password": "test-password"})
            foreign = {"Authorization": f"Bearer {r.json()['access_token']}"}
        with TestClient(create_app(make_settings())) as c:
            assert c.get(f"{API}/alerts", headers=foreign).status_code == 401

    def test_audit_is_admin_only(self, client, login):
        assert client.get(f"{API}/audit", headers=login("dr.grigoryan")).status_code == 403
        entries = client.get(f"{API}/audit", headers=login("admin")).json()
        assert any(e["action"] == "auth.login" for e in entries)

    def test_password_hashing(self):
        stored = hash_password("s3cret")
        assert stored.startswith("scrypt$") and "s3cret" not in stored
        assert verify_password("s3cret", stored) and not verify_password("S3cret", stored)
        assert hash_password("s3cret") != stored        # random salt
        assert not verify_password("x", "garbage")


def test_rate_limiter():
    rl = RateLimiter(limit=2, window_seconds=60)
    assert rl.hit("ip", now=0) is None and rl.hit("ip", now=1) is None
    assert rl.hit("ip", now=2) == 58
    assert rl.hit("ip", now=61) is None     # window slid


def test_public_endpoint_is_rate_limited():
    with TestClient(create_app(make_settings(public_rate_limit=2))) as c:
        codes = [c.post(f"{API}/triage", json={"text": "cough"}).status_code for _ in range(3)]
        assert codes == [200, 200, 429]
class TestTriageEndpoint:
    def test_full_response_shape(self, client):
        r = client.post(f"{API}/triage", json={
            "text": "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք",
            "patient": {"age_years": 58, "comorbidities": ["diabetes"]},
        })
        assert r.status_code == 200
        body = r.json()
        assert body["priority"]["level"] == 1 and body["priority"]["color"] == "RED"
        assert body["language"]["detected"] == "hy"
        chest = next(f for f in body["findings"] if f["key"] == "chest_pain")
        assert chest["sctid"] == "29857009" and chest["fsn"] == "Chest pain (finding)"
        assert "radiating" in chest["modifiers"]
        assert {"CARDIO_ACS_SUSPECTED", "CARDIO_CHEST_PAIN_COMORBID"} <= {x["id"] for x in body["fired_rules"]}
        assert body["score_breakdown"] and body["historical_findings"] == []

    def test_historical_findings_reported_separately(self, client):
        body = client.post(f"{API}/triage", json={"text": "I had chest pain last year"}).json()
        assert body["findings"] == []
        assert body["historical_findings"][0]["key"] == "chest_pain"
        assert body["historical_findings"][0]["temporal_cue"] == "last year"

    def test_validation_errors(self, client):
        for bad in ({"text": ""}, {"text": "cough", "patient": {"age_years": 200}},
                    {"text": "cough", "patient": {"comorbidities": ["vampirism"]}},
                    {"text": "cough", "unknown": 1}):
            assert client.post(f"{API}/triage", json=bad).status_code == 422

    def test_batch_requires_staff(self, client, login):
        payload = {"items": [{"text": "не дышит"}, {"text": "насморк"}, {"text": "գլխացավ"}]}
        assert client.post(f"{API}/triage/batch", json=payload).status_code == 401
        r = client.post(f"{API}/triage/batch", json=payload, headers=login())
        assert [x["priority"]["level"] for x in r.json()] == [1, 5, 4]
def test_fired_rules_report_the_patient_details_they_used(client):
    body = client.post(f"{API}/triage", json={"text": "I have a fever",
                                              "patient": {"comorbidities": ["immunocompromised"]}}).json()
    rule = next(r for r in body["fired_rules"] if r["id"] == "INF_FEVER_IMMUNOCOMPROMISED")
    assert rule["patient_factors"] == ["immunocompromised"] and body["priority"]["level"] == 2


class TestBookingFlow:
    def test_emergency_booking_intercepted_alerted_and_acknowledged(self, client, login):
        r = client.post(f"{API}/bookings", json={
            "patient_id": "P-77", "text": "My grandmother collapsed and is not breathing",
            "contact_phone": "+374 00 000000"})
        assert r.status_code == 201
        booking = r.json()
        assert booking["status"] == "INTERCEPTED_EMERGENCY" and booking["routing"]["intercepted"]
        assert booking["appointment"] is None

        doctor = login("dr.grigoryan")
        alert = wait_for_status(client, doctor, booking["alert_id"], "DISPATCHED")
        assert alert["priority"] == "CRITICAL" and alert["assigned_to"] == "D-01"
        assert alert["booking_id"] == booking["booking_id"]

        ack = client.post(f"{API}/alerts/{alert['alert_id']}/acknowledge",
                          json={"note": "calling"}, headers=doctor).json()
        assert ack["status"] == "ACKNOWLEDGED" and ack["acknowledged_by"] == "D-01"
        acked = client.get(f"{API}/alerts", params={"status": "ACKNOWLEDGED"}, headers=doctor).json()
        assert acked[0]["alert_id"] == alert["alert_id"]

        trail = client.get(f"{API}/audit", params={"entity_id": alert["alert_id"]},
                           headers=login("admin")).json()
        assert {"alert.created", "alert.dispatched", "alert.acknowledged"} <= {e["action"] for e in trail}

    def test_cannot_acknowledge_as_someone_else(self, client, login):
        alert_id = client.post(f"{API}/bookings", json={"patient_id": "x", "text": "не дышит"}).json()["alert_id"]
        r = client.post(f"{API}/alerts/{alert_id}/acknowledge", json={"staff_id": "D-99"}, headers=login())
        assert r.status_code == 422                       # identity comes from the token only
        r = client.post(f"{API}/alerts/{alert_id}/acknowledge", json={}, headers=login("admin"))
        assert r.status_code == 403                       # admin is not a rostered clinician

    def test_call_back_closed_loop(self, client, login):
        """Unanswered calls, then the outcome; the patient's tracker shows only that it was dealt with."""
        booking = client.post(f"{API}/bookings", json={
            "patient_id": "P-88", "text": "My son had a seizure", "contact_phone": "+374 00 000001"}).json()
        nurse = login("nurse.hakobyan")
        alert = wait_for_status(client, nurse, booking["alert_id"], "DISPATCHED")
        url = f"{API}/alerts/{alert['alert_id']}"

        first = client.post(f"{url}/attempts", json={"note": "voicemail"}, headers=nurse).json()
        assert first["status"] == "ACKNOWLEDGED" and first["contact_attempts"] == 1 and first["outcome"] is None
        early = client.post(f"{url}/resolve", json={"outcome": "NOT_REACHED"}, headers=nurse)
        assert early.status_code == 409 and "at least 3" in early.json()["detail"]
        for _ in range(2):
            client.post(f"{url}/attempts", json={}, headers=nurse)
        done = client.post(f"{url}/resolve", json={"outcome": "NOT_REACHED", "note": "two calls", "safety_net": True},
                           headers=nurse)
        assert done.status_code == 200
        body = done.json()
        assert body["status"] == "RESOLVED" and body["contact_attempts"] == 3
        assert body["outcome"]["code"] == "NOT_REACHED" and body["outcome"]["by"] == "N-01"
        assert body["outcome"]["safety_net"] is True
        assert client.post(f"{url}/attempts", json={}, headers=nurse).status_code == 409   # closed

        trail = {e["action"] for e in client.get(f"{API}/audit", params={"entity_id": alert["alert_id"]},
                                                 headers=login("admin")).json()}
        assert {"alert.acknowledged", "alert.contact_attempt", "alert.resolved"} <= trail
        track = client.post(f"{API}/bookings/track", json={"reference": booking["booking_id"]}).json()
        assert track["steps"][-1]["key"] == "resolved" and track["steps"][-1]["done"]
        assert "two calls" not in json.dumps(track) and "NOT_REACHED" not in json.dumps(track)

    def test_outcome_validation_and_identity(self, client, login):
        alert_id = client.post(f"{API}/bookings", json={"patient_id": "x", "text": "не дышит"}).json()["alert_id"]
        url = f"{API}/alerts/{alert_id}/resolve"
        doctor = login()
        assert client.post(url, json={"outcome": "OTHER"}, headers=doctor).status_code == 422       # needs a note
        assert client.post(url, json={"outcome": "CURED"}, headers=doctor).status_code == 422
        assert client.post(url, json={"outcome": "ADVICE_GIVEN", "staff_id": "D-99"},
                           headers=doctor).status_code == 422                                    # token only
        assert client.post(url, json={"outcome": "ADVICE_GIVEN"}, headers=login("admin")).status_code == 403
        assert client.post(url, json={"outcome": "ADVICE_GIVEN"}).status_code == 401
        assert client.post(f"{API}/alerts/ALR-000000000000/resolve", json={"outcome": "ADVICE_GIVEN"},
                           headers=doctor).status_code == 404
        assert client.post(f"{API}/alerts/ALR-000000000000/attempts", json={},
                           headers=doctor).status_code == 404
        assert client.post(f"{API}/alerts/{alert_id}/attempts", json={},
                           headers=login("admin")).status_code == 403
        ok = client.post(url, json={"outcome": "EMERGENCY_CARE"}, headers=doctor).json()
        assert ok["status"] == "RESOLVED" and ok["acknowledged_by"] == "D-01"

    def test_policy_and_metrics(self, client, login):
        staff = login("nurse.ivanova")
        assert client.get(f"{API}/alerts/policy", headers=staff).json()["min_contact_attempts"] == 3
        alert_id = client.post(f"{API}/bookings", json={"patient_id": "m", "text": "My son had a seizure"}).json()["alert_id"]
        wait_for_status(client, staff, alert_id, "DISPATCHED")
        client.post(f"{API}/alerts/{alert_id}/resolve", json={"outcome": "SEEN_TODAY"}, headers=staff)
        m = client.get(f"{API}/alerts/metrics", params={"hours": 1}, headers=staff).json()
        assert set(m["priorities"]) == {"CRITICAL", "HIGH", "NORMAL"} and m["hours"] == 1
        assert m["priorities"]["HIGH"]["resolved"] >= 1 and m["outcomes"]["SEEN_TODAY"] >= 1
        assert m["priorities"]["HIGH"]["time_to_acknowledge"]["median"] is not None
        assert m["priorities"]["HIGH"]["time_to_first_contact"]["median"] is not None
        assert client.get(f"{API}/alerts/metrics", params={"hours": 0}, headers=staff).status_code == 422
        assert client.get(f"{API}/alerts/metrics").status_code == 401

    def test_routine_booking(self, client, login):
        body = client.post(f"{API}/bookings", json={"patient_id": "P-1", "text": "Насморк второй день"}).json()
        assert body["status"] == "CONFIRMED" and body["alert_id"] is None
        assert body["appointment"]["slot_type"] == "routine_or_telemedicine"
        staff = login()
        assert client.get(f"{API}/bookings/{body['booking_id']}", headers=staff).json()["booking_id"] == body["booking_id"]
        summary = client.get(f"{API}/bookings", headers=staff).json()[0]
        assert summary["booking_id"] == body["booking_id"] and "triage" not in summary

    def test_booking_validation(self, client):
        assert client.post(f"{API}/bookings", json={"patient_id": "a b", "text": "cough"}).status_code == 422
        assert client.post(f"{API}/bookings", json={"patient_id": "a", "text": "cough",
                                                    "contact_phone": "<script>"}).status_code == 422
        assert client.post(f"{API}/bookings", json={"patient_id": "a", "text": "cough",
                                                    "preferred_time": "2030-01-01T10:00:00"}).status_code == 422

    def test_contact_name_reaches_staff(self, client, login):
        r = client.post(f"{API}/bookings", json={
            "patient_id": "P-78", "text": "My grandmother collapsed and is not breathing",
            "contact_name": "  Anna   Petrosyan ", "contact_phone": "+374 10 123456"})
        assert r.status_code == 201
        doctor = login("dr.grigoryan")
        alert = wait_for_status(client, doctor, r.json()["alert_id"], "DISPATCHED")
        assert alert["details"]["contact_name"] == "Anna Petrosyan"            # whitespace tidied
        assert "Anna Petrosyan" in alert["summary"] and "+374 10 123456" in alert["summary"]

    def test_patient_can_track_a_request_by_reference(self, client, login):
        booking = client.post(f"{API}/bookings", json={
            "patient_id": "P-79", "text": "My son had a seizure",
            "contact_name": "Anna Petrosyan", "contact_phone": "+374 10 123456"}).json()
        ref = booking["booking_id"]
        nurse = login("nurse.hakobyan")
        wait_for_status(client, nurse, booking["alert_id"], "DISPATCHED")

        r = client.post(f"{API}/bookings/track", json={"reference": ref})     # no login needed
        assert r.status_code == 200
        body = r.json()
        assert body["reference"] == ref and body["stage"] == "handling" and body["triage_level"] == 2
        assert [s["key"] for s in body["steps"]] == ["received", "notified", "handling"]
        # Stage only: nothing personal or clinical, and no staff names.
        for leak in ("Anna", "123456", "seizure", "Hakobyan", "N-01", "P-79", booking["alert_id"]):
            assert leak not in r.text

        client.post(f"{API}/alerts/{booking['alert_id']}/acknowledge", json={}, headers=nurse)
        body = client.post(f"{API}/bookings/track", json={"reference": ref.lower().replace("-", " ")}).json()
        assert body["stage"] == "complete" and body["handled_by"] == "triage_nurse"

    def test_tracking_errors(self, client):
        track = lambda ref: client.post(f"{API}/bookings/track", json={"reference": ref})  # noqa: E731
        assert track("BKG-000000000000").status_code == 404
        assert track("hello").status_code == 422
        assert track("BKG-12345").status_code == 422
        assert track("x" * 41).status_code == 422
        assert client.post(f"{API}/bookings/track", json={"reference": "BKG-000000000000", "x": 1}).status_code == 422
        # Staff-only booking details stay staff-only.
        assert client.get(f"{API}/bookings/BKG-000000000000").status_code == 401

    def test_contact_name_validation(self, client):
        too_long = {"patient_id": "a", "text": "cough", "contact_name": "x" * 101}
        assert client.post(f"{API}/bookings", json=too_long).status_code == 422
        blank = client.post(f"{API}/bookings", json={"patient_id": "a", "text": "cough", "contact_name": "   "})
        assert blank.status_code == 201                                         # optional: blank means not given

    def test_alerts_sorted_by_priority(self, client, login):
        client.post(f"{API}/bookings", json={"patient_id": "a", "text": "Temperature 39.8 and chills"})
        client.post(f"{API}/bookings", json={"patient_id": "b", "text": "не дышит"})
        priorities = [a["priority"] for a in client.get(f"{API}/alerts", headers=login()).json()]
        assert priorities == sorted(priorities, key=["CRITICAL", "HIGH", "NORMAL"].index)

    def test_not_found(self, client, login):
        h = login()
        assert client.get(f"{API}/bookings/none", headers=h).status_code == 404
        assert client.get(f"{API}/alerts/none", headers=h).status_code == 404
        assert client.post(f"{API}/alerts/none/acknowledge", json={}, headers=h).status_code == 404
class TestStaffAndKnowledge:
    def test_duty_filter(self, client, login):
        h = login()
        on = {s["staff_id"] for s in client.get(f"{API}/staff", params={"on_duty": True}, headers=h).json()}
        off = {s["staff_id"] for s in client.get(f"{API}/staff", params={"on_duty": False}, headers=h).json()}
        assert "D-02" in off and "D-02" not in on and not (on & off)

    def test_clinicians_change_only_their_own_duty(self, client, login):
        assert client.patch(f"{API}/staff/D-02", json={"on_duty": True}, headers=login("dr.grigoryan")).status_code == 403
        assert client.patch(f"{API}/staff/D-02", json={"on_duty": True}, headers=login("dr.petrosyan")).json()["on_duty"]
        admin = login("admin")
        assert client.patch(f"{API}/staff/N-02", json={"on_duty": False}, headers=admin).status_code == 200
        assert client.patch(f"{API}/staff/ZZZ", json={"on_duty": True}, headers=admin).status_code == 404

    def test_concepts(self, client):
        concepts = client.get(f"{API}/ontology/concepts", params={"lang": "ru"}).json()
        fever = next(c for c in concepts if c["key"] == "fever")
        assert fever["sctid"] == "386661006" and fever["term"] == "Лихорадка"
        detail = client.get(f"{API}/ontology/concepts/386661006").json()
        assert detail["lexicon_matchers"] and "INF_MENINGISM" in detail["referenced_by_rules"]
        assert fever["is_a"] == detail["is_a"] and detail["is_a"]                       # SNOMED IS-A parents
        assert {"sctid": "404684003", "term": "Clinical finding"} in detail["ancestors"]
        assert "/version/" in detail["edition"]
        assert client.get(f"{API}/ontology/concepts/nope").status_code == 404

    def test_rules_endpoint(self, client):
        body = client.get(f"{API}/rules").json()
        assert len(body["levels"]) == 5 and body["rules"]
        shock = next(r for r in body["rules"] if r["id"] == "GI_BLEED_SHOCK_SIGNS")
        assert "<< 131148009 |Bleeding|" in shock["snomed_constraints"] and "hemoptysis" in shock["concepts"]

    def test_alert_policy_is_staff_only_and_matches_the_dispatcher(self, client, login):
        assert client.get(f"{API}/alerts/policy").status_code == 401
        body = client.get(f"{API}/alerts/policy", headers=login()).json()
        dispatcher = client.app.state.services.alerts
        assert body["ack_timeouts"] == {k: float(v) for k, v in dispatcher.ack_timeouts.items()}
        assert body["max_reminders"] >= 1

    def test_stats(self, client, login):
        client.post(f"{API}/triage", json={"text": "cough"})
        assert client.get(f"{API}/stats", headers=login()).json()["total"] >= 1
def test_sse_formatting():
    alert = Alert(priority=AlertPriority.HIGH, title="P2", summary="s", triage_level=2, assessment_id="A")
    frame = format_sse(DomainEvent("alert", alert))
    head, data = frame.strip().split("\n")
    assert head == "event: alert"
    assert json.loads(data.removeprefix("data: "))["priority"] == "HIGH"
    assert format_sse(DomainEvent("resync")) == "event: resync\ndata: {}\n\n"


def test_sse_stream_requires_auth_and_opens(client, login):
    assert client.get(f"{API}/events").status_code == 401
    with client.stream("GET", f"{API}/events", headers=login()) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        first = next(r.iter_lines())
        assert first == "retry: 3000"


def test_telegram_channel_is_wired_only_when_configured():
    from app.container import build_services
    plain = build_services(make_settings())
    paged = build_services(make_settings(telegram_bot_token="1:t", telegram_chat_ids={"D-01": "42"},
                                         public_url="https://shtap.example"))
    assert "telegram" not in [c.name for c in plain.alerts.channels]
    telegram = next(c for c in paged.alerts.channels if c.name == "telegram")
    assert telegram.chat_ids == {"D-01": "42"} and telegram.public_url == "https://shtap.example"
