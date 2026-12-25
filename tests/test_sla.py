from datetime import UTC, datetime, timedelta, timezone

from app.services import sla

CREATED = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
IST = timezone(timedelta(hours=5, minutes=30))


def ticket(**fields):
    row = {
        "priority": "P2",
        "status": "NEW",
        "created_at": CREATED,
        "first_response_at": None,
        "resolved_at": None,
        "closed_at": None,
    }
    row.update(fields)
    return row


def test_targets_match_the_spec():
    assert sla.TARGETS["P1"] == {"first_response": 15, "resolution": 240}
    assert sla.TARGETS["P2"] == {"first_response": 30, "resolution": 480}
    assert sla.TARGETS["P3"] == {"first_response": 240, "resolution": 4320}
    assert sla.TARGETS["P4"] == {"first_response": 1440, "resolution": 7200}


def test_new_ticket_is_on_track():
    result = sla.compute(ticket(), CREATED + timedelta(minutes=1))
    assert result["response_state"] == "on_track"
    assert result["resolution_state"] == "on_track"
    assert result["overall_state"] == "on_track"
    assert result["response_due"] == CREATED + timedelta(minutes=30)
    assert result["resolution_due"] == CREATED + timedelta(hours=8)


def test_ticket_becomes_at_risk_at_three_quarters():
    # 75% of the 30 minute first response target is 22.5 minutes.
    just_before = sla.compute(ticket(), CREATED + timedelta(minutes=22, seconds=29))
    at_threshold = sla.compute(ticket(), CREATED + timedelta(minutes=22, seconds=30))
    assert just_before["response_state"] == "on_track"
    assert at_threshold["response_state"] == "at_risk"
    assert at_threshold["overall_state"] == "at_risk"


def test_ticket_is_breached_after_the_deadline():
    at_deadline = sla.compute(ticket(), CREATED + timedelta(minutes=30))
    after_deadline = sla.compute(ticket(), CREATED + timedelta(minutes=31))
    assert at_deadline["response_state"] == "at_risk"
    assert after_deadline["response_state"] == "breached"
    assert after_deadline["overall_state"] == "breached"


def test_recorded_answer_inside_the_target_is_met():
    row = ticket(first_response_at=CREATED + timedelta(minutes=12))
    result = sla.compute(row, CREATED + timedelta(hours=2))
    assert result["response_state"] == "met"
    assert result["overall_state"] == "on_track"


def test_recorded_answer_after_the_target_is_breached():
    row = ticket(first_response_at=CREATED + timedelta(minutes=45))
    result = sla.compute(row, CREATED + timedelta(hours=2))
    assert result["response_state"] == "breached"
    assert result["overall_state"] == "breached"


def test_resolved_ticket_reports_met_targets():
    row = ticket(
        status="RESOLVED",
        first_response_at=CREATED + timedelta(minutes=20),
        resolved_at=CREATED + timedelta(hours=3),
    )
    result = sla.compute(row, CREATED + timedelta(hours=3))
    assert result["response_state"] == "met"
    assert result["resolution_state"] == "met"
    assert result["overall_state"] == "met"
    assert result["is_open"] is False


def test_closed_ticket_uses_the_closure_time_as_the_resolution_time():
    # Rule 3 in docs/sla-rules.md: a closed ticket measures against its closure time.
    row = ticket(
        status="CLOSED",
        first_response_at=CREATED + timedelta(minutes=10),
        closed_at=CREATED + timedelta(hours=1),
    )
    result = sla.compute(row, CREATED + timedelta(hours=1))
    assert result["resolution_state"] == "met"
    assert result["overall_state"] == "met"


def test_finished_ticket_without_any_timestamps_is_breached():
    row = ticket(status="CLOSED", first_response_at=CREATED + timedelta(minutes=10))
    result = sla.compute(row, CREATED + timedelta(hours=1))
    assert result["resolution_state"] == "breached"
    assert result["overall_state"] == "breached"


def test_missing_first_response_on_an_open_ticket_follows_the_clock():
    result = sla.compute(ticket(), CREATED + timedelta(minutes=40))
    assert result["response_state"] == "breached"
    assert result["resolution_state"] == "on_track"


def test_missing_first_response_on_a_finished_ticket_is_breached():
    row = ticket(status="CLOSED", closed_at=CREATED + timedelta(minutes=10))
    result = sla.compute(row, CREATED + timedelta(minutes=10))
    assert result["response_state"] == "breached"


def test_deadline_can_cross_midnight():
    # 18:00 UTC is 23:30 IST, so a four hour target ends at 03:30 IST the next day.
    created = datetime(2026, 12, 22, 18, 0, tzinfo=UTC)
    result = sla.compute(ticket(priority="P3", created_at=created), created)
    due_ist = result["response_due"].astimezone(IST)
    assert due_ist.date() == datetime(2026, 12, 23).date()
    assert (due_ist.hour, due_ist.minute) == (3, 30)


def test_every_priority_uses_its_own_target():
    for priority, minutes in (("P1", 15), ("P2", 30), ("P3", 240), ("P4", 1440)):
        result = sla.compute(ticket(priority=priority), CREATED)
        assert result["response_target_minutes"] == minutes
    p1 = sla.compute(ticket(priority="P1"), CREATED + timedelta(minutes=20))
    p4 = sla.compute(ticket(priority="P4"), CREATED + timedelta(minutes=20))
    assert p1["response_state"] == "breached"
    assert p4["response_state"] == "on_track"


def test_priority_change_moves_the_deadline_from_the_original_creation():
    row = ticket(priority="P4")
    before = sla.compute(row, CREATED + timedelta(hours=2))
    row["priority"] = "P1"
    after = sla.compute(row, CREATED + timedelta(hours=2))
    assert before["response_due"] == CREATED + timedelta(minutes=1440)
    assert after["response_due"] == CREATED + timedelta(minutes=15)
    assert after["response_state"] == "breached"


def test_naive_database_timestamps_are_read_as_utc():
    naive = datetime(2026, 12, 22, 10, 0)
    result = sla.compute(ticket(created_at=naive), CREATED + timedelta(minutes=1))
    assert result["response_due"] == CREATED + timedelta(minutes=30)


def test_progress_reports_the_share_of_each_window_used():
    open_ticket = sla.compute(ticket(), CREATED + timedelta(minutes=7, seconds=30))
    assert open_ticket["response_progress"] == 25.0
    assert open_ticket["resolution_progress"] == 1.6
    resolved = sla.compute(
        ticket(
            status="RESOLVED",
            first_response_at=CREATED + timedelta(minutes=10),
            resolved_at=CREATED + timedelta(minutes=180),
        ),
        CREATED + timedelta(minutes=180),
    )
    assert resolved["response_progress"] == 33.3
    assert resolved["resolution_progress"] == 37.5
    late = sla.compute(
        ticket(first_response_at=CREATED + timedelta(minutes=45)),
        CREATED + timedelta(hours=2),
    )
    assert late["response_progress"] == 100.0
    finished = sla.compute(
        ticket(status="CLOSED", closed_at=CREATED + timedelta(minutes=10)),
        CREATED + timedelta(minutes=10),
    )
    assert finished["response_progress"] == 100.0
    assert finished["resolution_progress"] == 2.1
