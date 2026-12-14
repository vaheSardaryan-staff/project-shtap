"""Setting up a real clinic's team without demo accounts (scripts/manage_staff.py, AccountService)."""
from __future__ import annotations

import asyncio
import io
import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from scripts.manage_staff import run
from tests.conftest import make_settings

API = "/api/v1"
PASSWORD = "correct-horse-battery"


@pytest.fixture()
def settings():
    return make_settings(seed_demo_users=False)      # as in production: nobody exists yet


def cli(settings, *argv, stdin="", prompts=()):
    lines, answers = [], iter(prompts)
    code = asyncio.run(run(list(argv), settings, stdin=io.StringIO(stdin), out=lines.append,
                           prompt=lambda _text: next(answers)))
    return code, "\n".join(lines)


def sign_in(client, username, password=PASSWORD):
    return client.post(f"{API}/auth/login", json={"username": username, "password": password})


def add_physician(settings, username="dr.avagyan", staff_id="D-03", *extra):
    return cli(settings, "add", "--username", username, "--name", "Dr. A. Avagyan", "--role", "physician",
               "--staff-id", staff_id, "--languages", "hy,ru", "--password-stdin", *extra, stdin=PASSWORD + "\n")


def test_empty_database_lists_nothing(settings):
    code, text = cli(settings, "list")
    assert code == 0 and "No accounts yet" in text


def test_added_clinician_signs_in_and_receives_alerts(settings):
    code, text = add_physician(settings, "dr.avagyan", "D-03", "--on-duty")
    assert code == 0 and "Added Dr. A. Avagyan (physician, D-03)" in text
    with TestClient(create_app(settings)) as client:
        r = sign_in(client, "dr.avagyan")
        assert r.status_code == 200
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        me = client.get(f"{API}/auth/me", headers=headers).json()
        assert me["staff_id"] == "D-03" and me["role"] == "physician"
        member = next(m for m in client.get(f"{API}/staff", headers=headers).json() if m["staff_id"] == "D-03")
        assert member["escalation_rank"] == 2 and member["languages"] == ["hy", "ru"] and member["on_duty"]

        alert_id = client.post(f"{API}/bookings", json={"patient_id": "P-1", "text": "Бабушка не дышит"}).json()["alert_id"]
        for _ in range(200):
            alert = client.get(f"{API}/alerts/{alert_id}", headers=headers).json()
            if alert["status"] == "DISPATCHED":
                break
            time.sleep(0.01)
        assert alert["assigned_to"] == "D-03"            # the only clinician on shift gets the page


def test_new_clinicians_start_off_shift(settings):
    add_physician(settings)
    code, text = cli(settings, "list")
    assert code == 0 and "dr.avagyan" in text and "off shift" in text and "rank 2" in text


@pytest.mark.parametrize("argv,message", [
    (["--username", "dr.x", "--name", "X", "--role", "physician", "--staff-id", "D-09", "--languages", "fr"],
     "languages"),
    (["--username", "Dr X", "--name", "X", "--role", "physician", "--staff-id", "D-09"], "username"),
    (["--username", "dr.x", "--name", "  ", "--role", "physician", "--staff-id", "D-09"], "display name"),
    (["--username", "dr.x", "--name", "X", "--role", "physician", "--staff-id", "D 09"], "staff ID"),
])
def test_invalid_input_is_refused(settings, argv, message):
    code, text = cli(settings, "add", *argv, "--password-stdin", stdin=PASSWORD + "\n")
    assert code == 2 and message in text
    assert "No accounts yet" in cli(settings, "list")[1]          # nothing half-created


def test_duplicates_are_refused(settings):
    add_physician(settings)
    code, text = add_physician(settings, "dr.avagyan", "D-04")
    assert code == 2 and "already exists" in text
    code, text = add_physician(settings, "dr.other", "D-03")
    assert code == 2 and "already on the roster" in text


@pytest.mark.parametrize("password,message", [("short", "at least 10"), ("dr.avagyan-2026!", "username")])
def test_weak_passwords_are_refused(settings, password, message):
    code, text = cli(settings, "add", "--username", "dr.avagyan", "--name", "Dr. A", "--role", "physician",
                     "--staff-id", "D-03", "--password-stdin", stdin=password + "\n")
    assert code == 2 and message in text


def test_prompted_password_must_be_typed_twice(settings):
    args = ("add", "--username", "nurse.sargsyan", "--name", "Nurse S", "--role", "triage_nurse", "--staff-id", "N-03")
    code, text = cli(settings, *args, prompts=(PASSWORD, PASSWORD + "x"))
    assert code == 2 and "differ" in text
    code, _ = cli(settings, *args, prompts=(PASSWORD, PASSWORD))
    assert code == 0
    assert "rank 1" in cli(settings, "list")[1]                  # nurses are first responders by default


def test_generated_password_is_shown_once_and_works(settings):
    code, text = cli(settings, "add", "--username", "dr.gen", "--name", "Dr. G", "--role", "senior_physician",
                     "--staff-id", "D-98", "--generate-password")
    assert code == 0
    password = text.split("in person): ")[1].split("\n")[0]
    assert len(password) >= 16
    with TestClient(create_app(settings)) as client:
        assert sign_in(client, "dr.gen", password).status_code == 200


def test_password_change_and_deactivation(settings):
    add_physician(settings, "dr.avagyan", "D-03", "--on-duty")
    assert cli(settings, "passwd", "--username", "dr.avagyan", "--password-stdin", stdin="a-new-long-secret\n")[0] == 0
    assert cli(settings, "passwd", "--username", "nobody", "--password-stdin", stdin="a-new-long-secret\n")[0] == 2
    with TestClient(create_app(settings)) as client:
        assert sign_in(client, "dr.avagyan").status_code == 401
        assert sign_in(client, "dr.avagyan", "a-new-long-secret").status_code == 200

    code, text = cli(settings, "deactivate", "--username", "dr.avagyan")
    assert code == 0 and "deactivated and off shift" in text
    listing = cli(settings, "list")[1]
    assert "DEACTIVATED" in listing and "off shift" in listing    # no alert is routed to someone who left
    with TestClient(create_app(settings)) as client:
        assert sign_in(client, "dr.avagyan", "a-new-long-secret").status_code == 401
    assert cli(settings, "activate", "--username", "dr.avagyan")[0] == 0
    assert cli(settings, "deactivate", "--username", "nobody")[0] == 2
    with TestClient(create_app(settings)) as client:
        assert sign_in(client, "dr.avagyan", "a-new-long-secret").status_code == 200


def test_admin_account_and_audit_trail(settings):
    add_physician(settings)
    code, _ = cli(settings, "add-admin", "--username", "clinic.admin", "--name", "Clinic administrator",
                  "--password-stdin", stdin=PASSWORD + "\n")
    assert code == 0
    assert "(no roster entry)" in cli(settings, "list")[1]
    with TestClient(create_app(settings)) as client:
        token = sign_in(client, "clinic.admin").json()["access_token"]
        trail = client.get(f"{API}/audit", headers={"Authorization": f"Bearer {token}"}).json()
    actions = {(e["actor"], e["action"]) for e in trail}
    assert {("cli", "staff.created"), ("cli", "user.created")} <= actions


def test_unknown_role_is_an_argument_error(settings):
    with pytest.raises(SystemExit):
        cli(settings, "add", "--username", "x.y", "--name", "X", "--role", "surgeon", "--staff-id", "S-1")
