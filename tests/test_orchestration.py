"""Priority router, notification queue, escalation and booking interception."""
from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest

from app.orchestration.booking import BookingService, BookingStatus
from app.orchestration.notifications import (
    Alert, AlertPriority, AlertService, AlertStatus, InboxChannel, _now,
)
from app.orchestration.router import PriorityRouter
from app.orchestration.staff import StaffMember, StaffRoster
from app.schemas import BookingRequest, RouteAction

TIMEOUTS = {"CRITICAL": 60, "HIGH": 300, "NORMAL": 1800}


def make_alert(priority, lang=None, title="t"):
    return Alert(priority=priority, title=title, summary="s", triage_level=1,
                 assessment_id="A", language=lang)


@pytest.fixture()
def roster():
    return StaffRoster()


@pytest.fixture()
def inbox():
    return InboxChannel()


@pytest.fixture()
def alerts(roster, inbox):
    return AlertService(roster, [inbox], TIMEOUTS, escalation_interval=3600)


class TestRouter:
    @pytest.mark.parametrize("text,action,intercept,priority", [
        ("He is not breathing", RouteAction.EMERGENCY_INTERCEPT, True, AlertPriority.CRITICAL),
        ("My son had a seizure", RouteAction.CLINICIAN_CALLBACK, True, AlertPriority.HIGH),
        ("Temperature 39.8 and chills", RouteAction.FAST_TRACK, False, AlertPriority.NORMAL),
        ("I have had a headache since yesterday", RouteAction.STANDARD_BOOKING, False, None),
        ("runny nose", RouteAction.ROUTINE_BOOKING, False, None),
    ])
    def test_policy_table(self, assess, text, action, intercept, priority):
        decision = PriorityRouter().decide(assess(text))
        assert decision.action == action
        assert decision.intercept_booking is intercept
        assert decision.alert_priority == priority

    def test_unrecognised_text_goes_to_nurse_review(self, assess):
        decision = PriorityRouter().decide(assess("Hello, I need an appointment"))
        assert decision.action == RouteAction.NURSE_REVIEW
        assert decision.intercept_booking
        assert decision.alert_priority == AlertPriority.NORMAL

    def test_pathway_flag_upgrades_alert(self, assess):
        a = assess("I keep thinking about suicide")
        decision = PriorityRouter().decide(a)
        assert decision.alert_priority <= AlertPriority.HIGH


class TestStaffRoster:
    def test_language_preference(self, roster):
        assert roster.responder_for(0, "ru").staff_id in {"N-01", "N-02"}
        roster.set_on_duty("N-01", False)
        assert roster.responder_for(0, "hy").staff_id == "N-02"  # only rank-1 left

    def test_escalation_walks_ranks(self, roster):
        assert roster.responder_for(0).escalation_rank == 1
        assert roster.responder_for(1).escalation_rank == 2
        assert roster.responder_for(2).escalation_rank == 3
        assert roster.responder_for(9).escalation_rank == 3  # saturates at top

    def test_nobody_on_duty(self):
        empty = StaffRoster([StaffMember("X", "x", "physician", ["en"], False, 1)])
        assert empty.responder_for(0) is None


class TestAlertQueue:
    @pytest.mark.asyncio
    async def test_priority_ordering(self, alerts, inbox):
        await alerts.start()
        await alerts.stop()  # keep the queue, drain manually for determinism
        low = alerts.publish(make_alert(AlertPriority.NORMAL, title="low"))
        high = alerts.publish(make_alert(AlertPriority.HIGH, title="high"))
        crit = alerts.publish(make_alert(AlertPriority.CRITICAL, title="crit"))
        order = []
        while not alerts._queue.empty():
            _, _, alert_id = alerts._queue.get_nowait()
            order.append(alert_id)
        assert order == [crit.alert_id, high.alert_id, low.alert_id]

    @pytest.mark.asyncio
    async def test_dispatch_critical_goes_to_physician(self, alerts, roster):
        await alerts.start()
        await alerts.stop()
        crit = alerts.publish(make_alert(AlertPriority.CRITICAL, lang="hy"))
        await alerts.process_pending()
        assert crit.status == AlertStatus.DISPATCHED
        assert roster.get(crit.assigned_to).escalation_rank >= 2
        assert crit.ack_deadline is not None

    @pytest.mark.asyncio
    async def test_background_worker_dispatches(self, alerts, inbox):
        await alerts.start()
        try:
            alert = alerts.publish(make_alert(AlertPriority.HIGH, lang="ru"))
            for _ in range(50):
                if alert.status == AlertStatus.DISPATCHED:
                    break
                await asyncio.sleep(0.01)
            assert alert.status == AlertStatus.DISPATCHED
            assert alert.alert_id in inbox.messages[alert.assigned_to]
        finally:
            await alerts.stop()

    @pytest.mark.asyncio
    async def test_acknowledge_stops_escalation(self, alerts):
        await alerts.start()
        await alerts.stop()
        alert = alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        alerts.acknowledge(alert.alert_id, "D-01", "on it")
        escalated = await alerts.run_escalation_check(now=_now() + timedelta(hours=1))
        assert escalated == 0
        assert alert.status == AlertStatus.ACKNOWLEDGED and alert.acknowledged_by == "D-01"

    @pytest.mark.asyncio
    async def test_unacknowledged_alert_escalates(self, alerts, roster):
        await alerts.start()
        await alerts.stop()
        alert = alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        first = alerts.get(alert.alert_id).assigned_to
        # Before the deadline nothing happens …
        assert await alerts.run_escalation_check() == 0
        # … after it, the alert moves up the chain.
        assert await alerts.run_escalation_check(now=_now() + timedelta(seconds=301)) == 1
        assert alert.status == AlertStatus.ESCALATED
        assert alert.escalation_step == 1
        assert roster.get(alert.assigned_to).escalation_rank > roster.get(first).escalation_rank
        assert any(e.event == "escalated" for e in alert.history)

    @pytest.mark.asyncio
    async def test_unknown_staff_cannot_acknowledge(self, alerts):
        alert = alerts.publish(make_alert(AlertPriority.NORMAL))
        with pytest.raises(PermissionError):
            alerts.acknowledge(alert.alert_id, "intruder")

    @pytest.mark.asyncio
    async def test_unassigned_when_no_staff(self, inbox):
        roster = StaffRoster([StaffMember("X", "x", "physician", ["en"], False, 2)])
        svc = AlertService(roster, [inbox], TIMEOUTS)
        await svc.start()
        await svc.stop()
        alert = svc.publish(make_alert(AlertPriority.CRITICAL))
        await svc.process_pending()
        assert alert.status == AlertStatus.UNASSIGNED


class TestBookingInterception:
    @pytest.fixture()
    def bookings(self, service, alerts):
        return BookingService(service, PriorityRouter(), alerts)

    def test_emergency_intercepts_booking(self, bookings, alerts):
        b = bookings.request(BookingRequest(patient_id="P1", text="Муж без сознания"))
        assert b.status == BookingStatus.INTERCEPTED_EMERGENCY
        assert b.appointment is None
        alert = alerts.get(b.alert_id)
        assert alert.priority == AlertPriority.CRITICAL
        assert "419045004" in alert.summary  # SNOMED code travels with the alert
        assert "скорую" in b.message

    def test_emergent_requests_callback(self, bookings, alerts):
        b = bookings.request(BookingRequest(patient_id="P2", text="Տղաս ցնցումներ է ունեցել"))
        assert b.status == BookingStatus.INTERCEPTED_CALLBACK
        assert alerts.get(b.alert_id).priority == AlertPriority.HIGH

    def test_urgent_is_fast_tracked_with_staff_notice(self, bookings, alerts):
        b = bookings.request(BookingRequest(patient_id="P3", text="Temperature 39.8, chills and body aches"))
        assert b.status == BookingStatus.FAST_TRACKED
        assert b.appointment.slot_type == "urgent_same_day"
        assert alerts.get(b.alert_id).priority == AlertPriority.NORMAL

    def test_routine_booking_confirmed_without_alert(self, bookings):
        b = bookings.request(BookingRequest(patient_id="P4", text="насморк и немного болит горло"))
        assert b.status == BookingStatus.CONFIRMED
        assert b.alert_id is None
        assert b.appointment is not None

    def test_nurse_review_alert_is_clearly_titled(self, bookings, alerts):
        b = bookings.request(BookingRequest(patient_id="P6", text="Hello, I need an appointment"))
        assert b.status == BookingStatus.PENDING_NURSE_REVIEW
        title = alerts.get(b.alert_id).title
        assert title.startswith("Nurse review needed")
        assert "no recognised symptoms" in title

    def test_lookup(self, bookings):
        b = bookings.request(BookingRequest(patient_id="P5", text="cough"))
        assert bookings.get(b.booking_id) is b
        assert bookings.get("nope") is None
