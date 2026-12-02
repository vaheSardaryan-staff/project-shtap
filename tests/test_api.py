"""HTTP contract tests."""
from __future__ import annotations

import time

API = "/api/v1"


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["concepts"] >= 50 and body["rules"] >= 40


def test_demo_console_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Triage" in r.text


def test_openapi_available(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert f"{API}/triage" in paths and f"{API}/bookings" in paths


class TestTriageEndpoint:
    def test_full_response_shape(self, client):
        r = client.post(f"{API}/triage", json={
            "text": "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք",
            "patient": {"age_years": 58, "comorbidities": ["diabetes"]},
        })
        assert r.status_code == 200
        body = r.json()
        assert body["priority"]["level"] == 1
        assert body["priority"]["color"] == "RED"
        assert body["language"]["detected"] == "hy"
        chest = next(f for f in body["findings"] if f["key"] == "chest_pain")
        assert chest["sctid"] == "29857009"
        assert chest["fsn"] == "Chest pain (finding)"
        assert "radiating" in chest["modifiers"]
        assert {"CARDIO_ACS_SUSPECTED", "CARDIO_CHEST_PAIN_COMORBID"} <= {x["id"] for x in body["fired_rules"]}
        assert body["score_breakdown"]

    def test_validation_errors(self, client):
        assert client.post(f"{API}/triage", json={"text": ""}).status_code == 422
        assert client.post(f"{API}/triage", json={"text": "cough", "patient": {"age_years": 200}}).status_code == 422
        assert client.post(f"{API}/triage", json={"text": "cough", "patient": {"comorbidities": ["vampirism"]}}).status_code == 422
        assert client.post(f"{API}/triage", json={"text": "cough", "unknown": 1}).status_code == 422

    def test_batch(self, client):
        r = client.post(f"{API}/triage/batch", json={"items": [
            {"text": "не дышит"}, {"text": "насморк"}, {"text": "գլխացավ"}]})
        assert [x["priority"]["level"] for x in r.json()] == [1, 5, 4]


class TestBookingFlow:
    def test_emergency_booking_intercepted_and_alerted(self, client):
        r = client.post(f"{API}/bookings", json={
            "patient_id": "P-77", "text": "My grandmother collapsed and is not breathing",
            "contact_phone": "+374 00 000000"})
        assert r.status_code == 201
        booking = r.json()
        assert booking["status"] == "INTERCEPTED_EMERGENCY"
        assert booking["routing"]["intercepted"] is True
        assert booking["appointment"] is None

        alert_id = booking["alert_id"]
        alert = client.get(f"{API}/alerts/{alert_id}").json()
        assert alert["priority"] == "CRITICAL"
        assert alert["booking_id"] == booking["booking_id"]

        # background dispatcher assigns the alert
        for _ in range(100):
            alert = client.get(f"{API}/alerts/{alert_id}").json()
            if alert["status"] == "DISPATCHED":
                break
            time.sleep(0.01)
        assert alert["status"] == "DISPATCHED" and alert["assigned_to"]

        ack = client.post(f"{API}/alerts/{alert_id}/acknowledge", json={"staff_id": "D-01"}).json()
        assert ack["status"] == "ACKNOWLEDGED"
        assert client.get(f"{API}/alerts", params={"status": "ACKNOWLEDGED"}).json()[0]["alert_id"] == alert_id

    def test_routine_booking(self, client):
        r = client.post(f"{API}/bookings", json={"patient_id": "P-1", "text": "Насморк второй день"})
        body = r.json()
        assert body["status"] == "CONFIRMED"
        assert body["appointment"]["slot_type"] == "routine_or_telemedicine"
        assert body["alert_id"] is None
        assert client.get(f"{API}/bookings/{body['booking_id']}").json()["booking_id"] == body["booking_id"]

    def test_alerts_sorted_by_priority(self, client):
        client.post(f"{API}/bookings", json={"patient_id": "a", "text": "Temperature 39.8 and chills"})
        client.post(f"{API}/bookings", json={"patient_id": "b", "text": "не дышит"})
        priorities = [a["priority"] for a in client.get(f"{API}/alerts").json()]
        assert priorities == sorted(priorities, key=["CRITICAL", "HIGH", "NORMAL"].index)

    def test_not_found(self, client):
        assert client.get(f"{API}/bookings/none").status_code == 404
        assert client.get(f"{API}/alerts/none").status_code == 404
        assert client.post(f"{API}/alerts/none/acknowledge", json={"staff_id": "D-01"}).status_code == 404

    def test_ack_requires_known_staff(self, client):
        alert_id = client.post(f"{API}/bookings", json={"patient_id": "x", "text": "не дышит"}).json()["alert_id"]
        r = client.post(f"{API}/alerts/{alert_id}/acknowledge", json={"staff_id": "nobody"})
        assert r.status_code == 403


class TestStaffAndKnowledge:
    def test_staff_duty_toggle(self, client):
        assert any(s["staff_id"] == "D-02" for s in client.get(f"{API}/staff").json())
        r = client.patch(f"{API}/staff/D-02", json={"on_duty": True})
        assert r.json()["on_duty"] is True
        assert "D-02" in {s["staff_id"] for s in client.get(f"{API}/staff", params={"on_duty": True}).json()}
        assert client.patch(f"{API}/staff/ZZZ", json={"on_duty": True}).status_code == 404

    def test_concepts(self, client):
        concepts = client.get(f"{API}/ontology/concepts", params={"lang": "ru"}).json()
        fever = next(c for c in concepts if c["key"] == "fever")
        assert fever["sctid"] == "386661006" and fever["term"] == "Лихорадка"
        detail = client.get(f"{API}/ontology/concepts/386661006").json()
        assert detail["lexicon_matchers"] and "INF_MENINGISM" in detail["referenced_by_rules"]
        assert client.get(f"{API}/ontology/concepts/nope").status_code == 404

    def test_rules_endpoint(self, client):
        body = client.get(f"{API}/rules").json()
        assert len(body["levels"]) == 5 and body["rules"]

    def test_stats(self, client):
        client.post(f"{API}/triage", json={"text": "cough"})
        assert client.get(f"{API}/stats").json()["total"] >= 1
