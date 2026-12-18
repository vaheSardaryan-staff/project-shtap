"""Priority router, alert queue, escalation, persistence and booking interception."""
from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
import pytest_asyncio

from app.domain.alerts import Alert, AlertPriority, AlertStatus, Outcome, utcnow
from app.domain.booking import BookingStatus, RouteAction
from app.domain.ports import ConcurrencyError
from app.domain.staff import StaffMember
from app.domain.triage import PatientInfo
from app.orchestration.booking import BookingInput, BookingService
from app.orchestration.events import DomainEvent, EventBus
from app.orchestration.notifications import MAX_REMINDERS, AlertService, AlertStateError, InboxChannel
from app.orchestration.router import PriorityRouter
from app.orchestration.staff import DEFAULT_ROSTER, select_responder

TIMEOUTS = {"CRITICAL": 60, "HIGH": 300, "NORMAL": 1800}


def make_alert(priority, lang=None, title="t"):
    return Alert(priority=priority, title=title, summary="s", triage_level=1,
                 assessment_id="A", language=lang)


@pytest.fixture()
def inbox():
    return InboxChannel()


@pytest_asyncio.fixture()
async def alerts(repos, inbox):
    svc = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS,
                       escalation_interval=3600)
    await svc.start(run_workers=False)   # drained manually for determinism
    yield svc
    await svc.stop()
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
        decision = PriorityRouter().decide(assess("I keep thinking about suicide"))
        assert decision.alert_priority <= AlertPriority.HIGH
class TestResponderSelection:
    def roster(self, **duty):
        return [StaffMember(**{**vars(m), "on_duty": duty.get(m.staff_id.replace("-", ""), m.on_duty)})
                for m in DEFAULT_ROSTER]

    def test_language_preference(self):
        assert select_responder(self.roster(), 0, "ru").staff_id in {"N-01", "N-02"}
        assert select_responder(self.roster(N01=False), 0, "hy").staff_id == "N-02"  # only rank 1 left

    def test_escalation_walks_ranks(self):
        roster = self.roster()
        assert [select_responder(roster, step).escalation_rank for step in (0, 1, 2, 9)] == [1, 2, 3, 3]

    def test_min_rank(self):
        assert select_responder(self.roster(), 0, min_rank=2).escalation_rank == 2

    def test_nobody_on_duty(self):
        assert select_responder([StaffMember("X", "x", "physician", ["en"], False, 1)], 0) is None
class TestAlertQueue:
    @pytest.mark.asyncio
    async def test_priority_ordering(self, alerts):
        low = await alerts.publish(make_alert(AlertPriority.NORMAL, title="low"))
        high = await alerts.publish(make_alert(AlertPriority.HIGH, title="high"))
        crit = await alerts.publish(make_alert(AlertPriority.CRITICAL, title="crit"))
        order = []
        while not alerts._queue.empty():
            order.append(alerts._queue.get_nowait()[2])
        assert order == [crit.alert_id, high.alert_id, low.alert_id]

    @pytest.mark.asyncio
    async def test_dispatch_critical_goes_to_physician(self, alerts, repos):
        crit = await alerts.publish(make_alert(AlertPriority.CRITICAL, lang="hy"))
        await alerts.process_pending()
        stored = await alerts.get(crit.alert_id)
        assert stored.status is AlertStatus.DISPATCHED
        assert (await repos.staff.get(stored.assigned_to)).escalation_rank >= 2
        assert stored.ack_deadline is not None

    @pytest.mark.asyncio
    async def test_background_worker_dispatches(self, repos, inbox):
        svc = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS, 3600)
        await svc.start()
        try:
            alert = await svc.publish(make_alert(AlertPriority.HIGH, lang="ru"))
            # The alert is saved as DISPATCHED before the channels send it, so wait for both.
            for _ in range(500):
                stored = await svc.get(alert.alert_id)
                if stored.status is AlertStatus.DISPATCHED and \
                        alert.alert_id in inbox.messages.get(stored.assigned_to, []):
                    break
                await asyncio.sleep(0.01)
            assert stored.status is AlertStatus.DISPATCHED
            assert alert.alert_id in inbox.messages[stored.assigned_to]
        finally:
            await svc.stop()

    @pytest.mark.asyncio
    async def test_acknowledge_stops_escalation(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        await alerts.acknowledge(alert.alert_id, "D-01", "on it")
        assert await alerts.run_escalation_check(now=utcnow() + timedelta(hours=1)) == 0
        stored = await alerts.get(alert.alert_id)
        assert stored.status is AlertStatus.ACKNOWLEDGED and stored.acknowledged_by == "D-01"

    @pytest.mark.asyncio
    async def test_acknowledge_is_idempotent(self, alerts, repos):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.acknowledge(alert.alert_id, "D-01")
        again = await alerts.acknowledge(alert.alert_id, "N-01")
        assert again.acknowledged_by == "D-01"
        acks = [e for e in await repos.audit.list() if e.action == "alert.acknowledged"]
        assert len(acks) == 1

    @pytest.mark.asyncio
    async def test_unacknowledged_alert_escalates(self, alerts, repos):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        first = (await alerts.get(alert.alert_id)).assigned_to
        assert await alerts.run_escalation_check() == 0           # before the deadline
        assert await alerts.run_escalation_check(now=utcnow() + timedelta(seconds=301)) == 1
        stored = await alerts.get(alert.alert_id)
        assert stored.status is AlertStatus.ESCALATED and stored.escalation_step == 1
        assert (await repos.staff.get(stored.assigned_to)).escalation_rank > \
            (await repos.staff.get(first)).escalation_rank
        assert any(e.event == "escalated" for e in stored.history)

    @pytest.mark.asyncio
    async def test_top_of_the_chain_reminds_a_few_times_then_stops(self, alerts, repos):
        """v2 bug: past the senior on-call the alert "escalated" to the same person every timeout, forever
        (step 141, history 284 after two hours)."""
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        later = lambda: utcnow() + timedelta(seconds=301)          # noqa: E731 - past each new deadline
        assert await alerts.run_escalation_check(now=later()) == 1   # nurse → physician
        assert await alerts.run_escalation_check(now=later()) == 1   # physician → senior on-call
        top = await alerts.get(alert.alert_id)
        assert top.assigned_to == "D-99" and top.escalation_step == 2
        for _ in range(MAX_REMINDERS + 3):
            await alerts.run_escalation_check(now=later())
        stored = await alerts.get(alert.alert_id)
        assert stored.escalation_step == 2 and stored.assigned_to == "D-99"      # the step stops at the top
        assert sum(e.event == "reminded" for e in stored.history) == MAX_REMINDERS
        assert sum(e.event == "escalated" for e in stored.history) == 2
        assert stored.status is AlertStatus.ESCALATED                            # still open, still overdue
        reminders = [e for e in await repos.audit.list() if e.action == "alert.reminded"]
        assert len(reminders) == MAX_REMINDERS

    @pytest.mark.asyncio
    async def test_unknown_staff_cannot_acknowledge(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.NORMAL))
        with pytest.raises(PermissionError):
            await alerts.acknowledge(alert.alert_id, "intruder")

    @pytest.mark.asyncio
    async def test_unknown_alert(self, alerts):
        with pytest.raises(KeyError):
            await alerts.acknowledge("ALR-NOPE", "D-01")


class TestNoStaffOnDuty:
    """v1 bug: an alert raised while nobody was on duty was never delivered."""

    @pytest_asyncio.fixture()
    async def empty_shift(self, repos, alerts):
        for m in DEFAULT_ROSTER:
            await repos.staff.set_on_duty(m.staff_id, False)
        return alerts

    @pytest.mark.asyncio
    async def test_unassigned_then_delivered_when_someone_comes_on_duty(self, empty_shift, repos):
        alerts = empty_shift
        alert = await alerts.publish(make_alert(AlertPriority.CRITICAL))
        await alerts.process_pending()
        assert (await alerts.get(alert.alert_id)).status is AlertStatus.UNASSIGNED

        await alerts.run_escalation_check()             # still nobody: no change, no spam
        stored = await alerts.get(alert.alert_id)
        assert stored.status is AlertStatus.UNASSIGNED
        assert sum(e.event == "unassigned" for e in stored.history) == 1

        await repos.staff.set_on_duty("D-99", True)
        assert await alerts.retry_unassigned() == 1
        stored = await alerts.get(alert.alert_id)
        assert stored.status is AlertStatus.DISPATCHED and stored.assigned_to == "D-99"


class TestDurabilityAndConcurrency:
    @pytest.mark.asyncio
    async def test_queued_alerts_survive_restart(self, repos, inbox):
        first = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS)
        await first.start(run_workers=False)
        alert = await first.publish(make_alert(AlertPriority.HIGH))
        await first.stop()                               # "crash" before dispatch

        second = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS)
        await second.start(run_workers=False)            # recovery re-queues from the DB
        assert await second.process_pending() == 1
        assert (await second.get(alert.alert_id)).status is AlertStatus.DISPATCHED

    @pytest.mark.asyncio
    async def test_stale_write_is_rejected(self, alerts, repos):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        copy_a = await repos.alerts.get(alert.alert_id)
        copy_b = await repos.alerts.get(alert.alert_id)
        copy_a.status = AlertStatus.ACKNOWLEDGED
        await repos.alerts.save(copy_a)
        copy_b.status = AlertStatus.DISPATCHED
        with pytest.raises(ConcurrencyError):
            await repos.alerts.save(copy_b)
        assert (await repos.alerts.get(alert.alert_id)).status is AlertStatus.ACKNOWLEDGED

    @pytest.mark.asyncio
    async def test_dispatch_never_overwrites_a_concurrent_acknowledgement(self, alerts):
        """Ack lands between the dispatcher's read and write: the ack must win."""
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        real_get = alerts.repo.get
        raced = False

        async def racing_get(alert_id):
            nonlocal raced
            loaded = await real_get(alert_id)
            if not raced:
                raced = True
                await alerts.acknowledge(alert_id, "D-01")
            return loaded

        alerts.repo.get = racing_get
        try:
            await alerts.process_pending()
        finally:
            alerts.repo.get = real_get
        stored = await alerts.get(alert.alert_id)
        assert stored.status is AlertStatus.ACKNOWLEDGED and stored.acknowledged_by == "D-01"

    @pytest.mark.asyncio
    async def test_history_is_persisted_in_order(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        await alerts.acknowledge(alert.alert_id, "D-01")
        events = [e.event for e in (await alerts.get(alert.alert_id)).history]
        assert events == ["queued", "dispatched", "acknowledged"]


class TestEventBus:
    @pytest.mark.asyncio
    async def test_publish_reaches_subscribers_and_slow_clients_get_resync(self):
        bus = EventBus(queue_size=2)
        q = bus.subscribe()
        for i in range(3):
            bus.publish(DomainEvent("alert", i))
        received = [q.get_nowait().type for _ in range(q.qsize())]
        assert received[-1] == "resync"
        bus.unsubscribe(q)
        assert bus.subscriber_count == 0

    @pytest.mark.asyncio
    async def test_alert_changes_are_published(self, alerts, repos):
        q = repos.bus.subscribe()
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        statuses = [q.get_nowait().payload.status for _ in range(q.qsize())]
        assert statuses == [AlertStatus.QUEUED, AlertStatus.DISPATCHED]
        assert alert.alert_id
class TestBookingInterception:
    @pytest_asyncio.fixture()
    async def bookings(self, service, alerts, repos):
        return BookingService(service, PriorityRouter(), alerts, repos.bookings, repos.audit)

    @pytest.mark.asyncio
    async def test_emergency_intercepts_booking(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="P1", text="Муж без сознания"))
        assert b.status is BookingStatus.INTERCEPTED_EMERGENCY
        assert b.appointment is None
        alert = await alerts.get(b.alert_id)
        assert alert.priority is AlertPriority.CRITICAL
        assert "419045004" in alert.summary   # SNOMED code travels with the alert
        assert alert.details["findings"][0] == {"sctid": "419045004", "term": "Loss of consciousness", "modifiers": []}
        assert alert.details["patient_text"] == "Муж без сознания"
        assert "скорую" in b.message

    @pytest.mark.asyncio
    async def test_emergent_requests_callback(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="P2", text="Տղաս ցնցումներ է ունեցել"))
        assert b.status is BookingStatus.INTERCEPTED_CALLBACK
        assert (await alerts.get(b.alert_id)).priority is AlertPriority.HIGH

    @pytest.mark.asyncio
    async def test_urgent_is_fast_tracked_with_staff_notice(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="P3", text="Temperature 39.8, chills and body aches"))
        assert b.status is BookingStatus.FAST_TRACKED
        assert b.appointment.slot_type == "urgent_same_day"
        assert (await alerts.get(b.alert_id)).priority is AlertPriority.NORMAL

    @pytest.mark.asyncio
    async def test_routine_booking_confirmed_without_alert(self, bookings):
        b = await bookings.request(BookingInput(patient_id="P4", text="насморк и немного болит горло"))
        assert b.status is BookingStatus.CONFIRMED
        assert b.alert_id is None and b.appointment is not None

    @pytest.mark.asyncio
    async def test_conflicting_details_hold_a_routine_booking_for_review(self, bookings):
        b = await bookings.request(BookingInput(patient_id="P8", text="runny nose",
                                                patient=PatientInfo(sex="male", postpartum=True)))
        assert b.status is BookingStatus.PENDING_NURSE_REVIEW and b.appointment is None

    @pytest.mark.asyncio
    async def test_past_preferred_time_is_ignored(self, bookings):
        past = utcnow() - timedelta(days=2)
        b = await bookings.request(BookingInput(patient_id="P7", text="runny nose", preferred_time=past))
        assert b.appointment.slot_start > utcnow()

    @pytest.mark.asyncio
    async def test_nurse_review_alert_is_clearly_titled(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="P6", text="Hello, I need an appointment"))
        assert b.status is BookingStatus.PENDING_NURSE_REVIEW
        title = (await alerts.get(b.alert_id)).title
        assert title.startswith("Nurse review needed") and "no recognised symptoms" in title

    @pytest.mark.asyncio
    async def test_booking_round_trips_through_the_database(self, bookings):
        b = await bookings.request(BookingInput(patient_id="P5", text="cough", contact_phone="+374 00 000000"))
        stored = await bookings.get(b.booking_id)
        assert stored is not b                             # really reloaded
        assert stored.assessment == b.assessment           # full assessment preserved
        assert stored.decision == b.decision and stored.status is b.status
        assert await bookings.get("nope") is None
        assert [x.booking_id for x in await bookings.list_recent()] == [b.booking_id]


class TestBookingProgress:
    """What a patient sees when they look up their reference: stages only."""

    @pytest_asyncio.fixture()
    async def bookings(self, service, alerts, repos):
        return BookingService(service, PriorityRouter(), alerts, repos.bookings, repos.audit)

    @staticmethod
    def steps(progress):
        return [(s.key, s.done) for s in progress.steps]

    @pytest.mark.asyncio
    async def test_routine_request_is_complete_at_once(self, bookings):
        b = await bookings.request(BookingInput(patient_id="T1", text="runny nose"))
        p = await bookings.progress(b.booking_id)
        assert self.steps(p) == [("received", True), ("appointment", True)]
        assert p.stage == "complete" and p.appointment == b.appointment and p.handled_by is None
        assert p.triage_level == 5 and p.action is RouteAction.ROUTINE_BOOKING

    @pytest.mark.asyncio
    async def test_callback_moves_through_the_stages(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="T2", text="My son had a seizure"))
        p = await bookings.progress(b.booking_id)
        assert self.steps(p) == [("received", True), ("notified", False), ("handling", False)]
        assert p.stage == "notified" and p.appointment is None and p.steps[1].at is None

        await alerts.process_pending()
        p = await bookings.progress(b.booking_id)
        assert p.stage == "handling" and p.steps[1].at is not None

        await alerts.acknowledge(b.alert_id, "N-01")
        p = await bookings.progress(b.booking_id)
        assert p.stage == "complete" and p.handled_by == "triage_nurse"     # a role, never a name
        assert p.steps[-1].at >= p.steps[1].at

    @pytest.mark.asyncio
    async def test_fast_track_has_a_slot_and_a_staff_notice(self, bookings):
        b = await bookings.request(BookingInput(patient_id="T3", text="Temperature 39.8, chills and body aches"))
        p = await bookings.progress(b.booking_id)
        assert [s.key for s in p.steps] == ["received", "appointment", "notified", "handling"]
        assert p.appointment.slot_type == "urgent_same_day"

    @pytest.mark.asyncio
    async def test_escalation_is_shown(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="T4", text="My son had a seizure"))
        await alerts.process_pending()
        assert await alerts.run_escalation_check(now=utcnow() + timedelta(seconds=301)) == 1
        p = await bookings.progress(b.booking_id)
        assert self.steps(p) == [("received", True), ("notified", True), ("escalated", True), ("handling", False)]

    @pytest.mark.asyncio
    async def test_picked_up_while_nobody_was_on_duty(self, bookings, alerts, repos):
        for m in DEFAULT_ROSTER:
            await repos.staff.set_on_duty(m.staff_id, False)
        b = await bookings.request(BookingInput(patient_id="T5", text="Муж без сознания"))
        await alerts.process_pending()
        assert (await bookings.progress(b.booking_id)).stage == "notified"    # unassigned: still waiting
        await alerts.acknowledge(b.alert_id, "D-01")
        p = await bookings.progress(b.booking_id)
        assert p.stage == "complete" and all(s.done for s in p.steps) and p.handled_by == "physician"

    @pytest.mark.asyncio
    async def test_a_resolved_request_shows_that_the_loop_is_closed(self, bookings, alerts):
        b = await bookings.request(BookingInput(patient_id="T6", text="My son had a seizure"))
        await alerts.process_pending()
        await alerts.acknowledge(b.alert_id, "N-01")
        assert "resolved" not in [s.key for s in (await bookings.progress(b.booking_id)).steps]
        await alerts.resolve(b.alert_id, "N-01", Outcome.SEEN_TODAY, "Seen at 14:30")
        p = await bookings.progress(b.booking_id)
        assert self.steps(p)[-2:] == [("handling", True), ("resolved", True)] and p.stage == "complete"
        assert p.handled_by == "triage_nurse"
        assert "14:30" not in repr(p)                      # the clinical outcome never reaches the patient view

    @pytest.mark.asyncio
    async def test_unknown_reference(self, bookings):
        assert await bookings.progress("BKG-000000000000") is None


class TestClosedLoop:
    """After "I'm handling this": unanswered calls, the outcome, and why a request is never closed silently."""

    @pytest.mark.asyncio
    async def test_resolve_records_the_outcome_and_closes_the_loop(self, alerts, repos):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.process_pending()
        await alerts.acknowledge(alert.alert_id, "N-01")
        live = repos.bus.subscribe()                       # what an open dashboard receives
        done = await alerts.resolve(alert.alert_id, "N-01", Outcome.SEEN_TODAY, "booked 14:30")
        pushed = live.get_nowait()
        assert pushed.type == "alert" and pushed.payload.status is AlertStatus.RESOLVED
        assert done.status is AlertStatus.RESOLVED and not done.status.is_open
        assert done.details["outcome"]["code"] == "SEEN_TODAY" and done.details["outcome"]["by"] == "N-01"
        assert done.details["outcome"]["note"] == "booked 14:30"
        assert [e.event for e in done.history][-1] == "resolved"
        stored = await alerts.get(alert.alert_id)          # survives a reload (details are persisted)
        assert stored.status is AlertStatus.RESOLVED and stored.details["outcome"]["code"] == "SEEN_TODAY"
        actions = [e.action for e in await repos.audit.list(entity_id=alert.alert_id)]
        assert "alert.resolved" in actions

    @pytest.mark.asyncio
    async def test_resolving_an_open_alert_acknowledges_it_and_stops_escalation(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.CRITICAL))
        await alerts.process_pending()
        done = await alerts.resolve(alert.alert_id, "D-01", Outcome.EMERGENCY_CARE)
        assert done.acknowledged_by == "D-01" and done.ack_deadline is None
        assert [e.event for e in done.history][-2:] == ["acknowledged", "resolved"]
        assert await alerts.run_escalation_check(now=utcnow() + timedelta(hours=2)) == 0

    @pytest.mark.asyncio
    async def test_resolve_is_idempotent(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.resolve(alert.alert_id, "N-01", Outcome.ADVICE_GIVEN)
        again = await alerts.resolve(alert.alert_id, "D-01", Outcome.EMERGENCY_CARE)
        assert again.details["outcome"]["code"] == "ADVICE_GIVEN" and again.details["outcome"]["by"] == "N-01"
        assert sum(e.event == "resolved" for e in again.history) == 1

    @pytest.mark.asyncio
    async def test_not_reached_needs_three_attempts_and_a_note_when_urgent(self, alerts):
        """NHS 111 / GP call-back practice: three tries, then a failed contact with what was done next."""
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        with pytest.raises(AlertStateError, match="at least 3"):
            await alerts.resolve(alert.alert_id, "N-01", Outcome.NOT_REACHED)
        first = await alerts.record_attempt(alert.alert_id, "N-01", "voicemail")
        assert first.status is AlertStatus.ACKNOWLEDGED and first.contact_attempts == 1   # calling = handling
        with pytest.raises(AlertStateError, match="1 so far"):
            await alerts.resolve(alert.alert_id, "N-01", Outcome.NOT_REACHED)
        for _ in range(2):
            await alerts.record_attempt(alert.alert_id, "N-01")
        with pytest.raises(AlertStateError, match="what was done next"):
            await alerts.resolve(alert.alert_id, "N-01", Outcome.NOT_REACHED)            # urgent: say what next
        done = await alerts.resolve(alert.alert_id, "N-01", Outcome.NOT_REACHED, "SMS sent; passed to Dr. G.")
        assert done.status is AlertStatus.RESOLVED and done.contact_attempts == 3

    @pytest.mark.asyncio
    async def test_routine_not_reached_needs_no_note(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.NORMAL))
        for _ in range(3):
            await alerts.record_attempt(alert.alert_id, "N-01")
        assert (await alerts.resolve(alert.alert_id, "N-01", Outcome.NOT_REACHED)).status is AlertStatus.RESOLVED

    @pytest.mark.asyncio
    async def test_safety_net_advice_is_recorded(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        done = await alerts.resolve(alert.alert_id, "N-01", Outcome.ADVICE_GIVEN, safety_net=True)
        assert done.details["outcome"]["safety_net"] is True

    @pytest.mark.asyncio
    async def test_attempt_threshold_is_configurable(self, repos, inbox):
        svc = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS, 3600,
                           min_contact_attempts=1)
        await svc.start(run_workers=False)
        alert = await svc.publish(make_alert(AlertPriority.NORMAL))
        await svc.record_attempt(alert.alert_id, "N-01")
        assert (await svc.resolve(alert.alert_id, "N-01", Outcome.NOT_REACHED)).status is AlertStatus.RESOLVED
        await svc.stop()

    @pytest.mark.asyncio
    async def test_other_needs_a_note(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.NORMAL))
        with pytest.raises(AlertStateError, match="note"):
            await alerts.resolve(alert.alert_id, "N-01", Outcome.OTHER, "   ")
        done = await alerts.resolve(alert.alert_id, "N-01", Outcome.OTHER, "duplicate of an earlier request")
        assert done.details["outcome"]["note"] == "duplicate of an earlier request"

    @pytest.mark.asyncio
    async def test_closed_requests_refuse_attempts_and_ignore_acknowledgement(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.resolve(alert.alert_id, "N-01", Outcome.ADVICE_GIVEN)
        with pytest.raises(AlertStateError, match="already closed"):
            await alerts.record_attempt(alert.alert_id, "N-01")
        assert (await alerts.acknowledge(alert.alert_id, "D-01")).status is AlertStatus.RESOLVED

    @pytest.mark.asyncio
    async def test_a_resolved_alert_is_never_paged(self, alerts, inbox):
        alert = await alerts.publish(make_alert(AlertPriority.CRITICAL))   # queued, not yet dispatched
        await alerts.resolve(alert.alert_id, "D-01", Outcome.EMERGENCY_CARE)
        await alerts.process_pending()
        assert all(alert.alert_id not in msgs for msgs in inbox.messages.values())
        assert (await alerts.get(alert.alert_id)).status is AlertStatus.RESOLVED

    @pytest.mark.asyncio
    async def test_unknown_staff_or_alert(self, alerts):
        alert = await alerts.publish(make_alert(AlertPriority.HIGH))
        with pytest.raises(PermissionError):
            await alerts.resolve(alert.alert_id, "X-00", Outcome.ADVICE_GIVEN)
        with pytest.raises(PermissionError):
            await alerts.record_attempt(alert.alert_id, "X-00")
        with pytest.raises(KeyError):
            await alerts.resolve("ALR-000000000000", "N-01", Outcome.ADVICE_GIVEN)
        with pytest.raises(KeyError):
            await alerts.record_attempt("ALR-000000000000", "N-01")

    @pytest.mark.asyncio
    async def test_metrics(self, alerts):
        fast = await alerts.publish(make_alert(AlertPriority.HIGH))
        slow = await alerts.publish(make_alert(AlertPriority.HIGH))
        await alerts.publish(make_alert(AlertPriority.CRITICAL))
        await alerts.process_pending()
        await alerts.acknowledge(fast.alert_id, "N-01")
        await alerts.resolve(fast.alert_id, "N-01", Outcome.SEEN_TODAY)
        assert await alerts.run_escalation_check(now=utcnow() + timedelta(seconds=61)) == 1   # crit moves up
        m = await alerts.metrics(hours=1)
        high, critical, normal = (m["priorities"][p] for p in ("HIGH", "CRITICAL", "NORMAL"))
        assert high["raised"] == 2 and high["resolved"] == 1 and high["waiting"] == 1
        assert high["acknowledged_within_target"] == 1 and high["time_to_acknowledge"]["median"] < 60
        assert high["time_to_resolve"]["median"] is not None and high["target_seconds"] == 300
        assert high["time_to_first_contact"]["median"] is not None                  # resolved = first contact
        assert critical["escalated"] == 1 and critical["time_to_acknowledge"]["median"] is None
        later = await alerts.metrics(hours=1, now=utcnow() + timedelta(minutes=10))
        assert later["priorities"]["HIGH"]["overdue"] == 1 and later["priorities"]["CRITICAL"]["overdue"] == 1
        assert normal["raised"] == 0 and normal["time_to_acknowledge"] == {"median": None, "p90": None}
        assert m["outcomes"]["SEEN_TODAY"] == 1 and sum(m["outcomes"].values()) == 1
        assert slow.alert_id    # still waiting: counted, never in the time summaries


class TestBookingAlertAtomicity:
    """An intercepted booking and its alert must be stored together or not at all."""

    @pytest_asyncio.fixture()
    async def bookings(self, service, alerts, repos):
        return BookingService(service, PriorityRouter(), alerts, repos.bookings, repos.audit)

    @pytest.mark.asyncio
    async def test_failure_while_storing_alert_leaves_no_orphan_booking(self, bookings, repos, monkeypatch):
        import app.persistence.repositories as sql

        def boom(alert):
            raise RuntimeError("simulated crash while writing the alert")

        monkeypatch.setattr(sql, "_alert_fields", boom)
        with pytest.raises(RuntimeError):
            await bookings.request(BookingInput(patient_id="ATOM-1", text="Бабушка упала и не дышит"))
        assert await repos.bookings.list_recent() == []          # nothing half-written
        assert await repos.alerts.list() == []
        assert not [e for e in await repos.audit.list() if e.action in ("booking.created", "alert.created")]

    @pytest.mark.asyncio
    async def test_crash_after_commit_but_before_dispatch_is_recovered(self, service, repos, inbox):
        first = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS)
        await first.start(run_workers=False)
        svc = BookingService(service, PriorityRouter(), first, repos.bookings, repos.audit)
        first.schedule = lambda alert: None                       # process "dies" before queueing
        b = await svc.request(BookingInput(patient_id="ATOM-2", text="Бабушка упала и не дышит"))
        await first.stop()

        second = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [inbox], TIMEOUTS)
        await second.start(run_workers=False)                     # restart: recovery from the DB
        assert await second.process_pending() == 1
        assert (await second.get(b.alert_id)).status is AlertStatus.DISPATCHED



@pytest.mark.asyncio
async def test_schema_adds_columns_to_an_existing_database(tmp_path):
    """A database created before contact_name existed gains the column at start-up and keeps its rows."""
    import sqlite3
    from contextlib import closing

    from app.persistence.db import Database

    path = tmp_path / "old.db"
    # sqlite3's own context manager only commits; closing() also closes the connection.
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE bookings (booking_id VARCHAR(32) PRIMARY KEY, patient_id VARCHAR(64))")
        conn.execute("INSERT INTO bookings VALUES ('BKG-1', 'P-1')")
    for _ in range(2):                                   # idempotent
        db = Database(f"sqlite+aiosqlite:///{path}")
        await db.create_schema()
        await db.dispose()
    with closing(sqlite3.connect(path)) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(bookings)")}
        assert "contact_name" in columns
        assert conn.execute("SELECT patient_id FROM bookings").fetchall() == [("P-1",)]


class TestTelegramChannel:
    """Paging on Telegram: urgent alerts only, no patient details, and the bot token never leaks."""

    TOKEN = "123456:SECRET-bot-token"

    @staticmethod
    def channel(handler, chats=None):
        import httpx

        from app.orchestration.notifications import TelegramChannel
        return TelegramChannel(TestTelegramChannel.TOKEN, chats or {"D-01": "42"}, "https://shtap.example/",
                               transport=httpx.MockTransport(handler))

    @staticmethod
    def patient_alert(priority=AlertPriority.CRITICAL):
        a = make_alert(priority)
        a.details = {"contact_name": "Aram Petrosyan", "contact_phone": "+374 10 000101",
                     "patient_text": "Chest pain spreading to my left arm"}
        a.ack_deadline = utcnow() + timedelta(seconds=55)
        return a

    @pytest.mark.asyncio
    async def test_urgent_page_has_no_patient_details(self):
        import json as _json

        import httpx
        sent = []

        def handler(request):
            sent.append((str(request.url), _json.loads(request.content)))
            return httpx.Response(200, json={"ok": True})

        alert = self.patient_alert()
        await self.channel(handler).send(alert, DEFAULT_ROSTER[2])       # D-01
        url, body = sent[0]
        assert url.endswith("/sendMessage") and body["chat_id"] == "42"
        text = body["text"]
        assert "CRITICAL alert · P1" in text and "https://shtap.example/staff" in text and alert.alert_id in text
        assert "Acknowledge within" in text
        for secret in ("Aram", "Petrosyan", "+374", "Chest", "arm"):
            assert secret not in text

    @pytest.mark.asyncio
    async def test_normal_alerts_and_unlinked_staff_are_not_paged(self):
        import httpx
        sent = []

        def handler(request):
            sent.append(request)
            return httpx.Response(200, json={"ok": True})

        await self.channel(handler).send(self.patient_alert(AlertPriority.NORMAL), DEFAULT_ROSTER[2])
        await self.channel(handler).send(self.patient_alert(), DEFAULT_ROSTER[0])   # N-01 has no chat
        assert sent == []

    @pytest.mark.asyncio
    async def test_errors_never_contain_the_token(self):
        import httpx

        def refuse(request):
            return httpx.Response(401, json={"ok": False})

        def unreachable(request):
            raise httpx.ConnectError("boom", request=request)

        for handler, message in ((refuse, "HTTP 401"), (unreachable, "ConnectError")):
            with pytest.raises(RuntimeError) as err:
                await self.channel(handler).send(self.patient_alert(), DEFAULT_ROSTER[2])
            assert message in str(err.value) and self.TOKEN not in str(err.value)
            assert err.value.__cause__ is None and err.value.__suppress_context__

    @pytest.mark.asyncio
    async def test_a_failing_channel_does_not_stop_delivery(self, repos):
        import httpx

        def refuse(request):
            return httpx.Response(500)

        inbox = InboxChannel()
        svc = AlertService(repos.alerts, repos.staff, repos.audit, repos.bus, [self.channel(refuse), inbox],
                           TIMEOUTS, 3600)
        await svc.start(run_workers=False)
        alert = await svc.publish(make_alert(AlertPriority.CRITICAL, lang="hy"))
        await svc.process_pending()
        assert alert.alert_id in inbox.messages["D-01"]                    # the dashboard still got it
        errors = [e for e in await repos.audit.list(entity_id=alert.alert_id) if e.action == "alert.channel_error"]
        assert errors and "HTTP 500" in errors[0].detail and self.TOKEN not in errors[0].detail
        await svc.stop()

    def test_text_mentions_escalation_and_minutes(self):
        from app.orchestration.notifications import telegram_text
        a = make_alert(AlertPriority.HIGH)
        a.escalation_step = 1
        now = utcnow()
        a.ack_deadline = now + timedelta(minutes=5)
        text = telegram_text(a, "https://x", now=now)
        assert text.startswith("🟠 HIGH alert") and "Moved up to you" in text and "within 5 min" in text

    def test_chat_ids_parse(self):
        from app.core.config import parse_chat_ids
        assert parse_chat_ids(" N-01=123, D-01=-100789 ,bad, =5, X= ") == {"N-01": "123", "D-01": "-100789"}
