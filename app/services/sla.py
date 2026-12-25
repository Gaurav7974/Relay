from datetime import UTC, datetime, timedelta

TARGETS = {
    "P1": {"first_response": 15, "resolution": 240},
    "P2": {"first_response": 30, "resolution": 480},
    "P3": {"first_response": 240, "resolution": 4320},
    "P4": {"first_response": 1440, "resolution": 7200},
}
AT_RISK_RATIO = 0.75
OPEN_STATUSES = ("NEW", "IN_PROGRESS", "WAITING_ON_CUSTOMER", "ESCALATED")
DONE_STATUSES = ("RESOLVED", "CLOSED")


def now():
    return datetime.now(UTC)


def as_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def target_minutes(priority):
    if priority not in TARGETS:
        raise ValueError("Unknown priority: " + str(priority))
    return TARGETS[priority]


def state(created_at, minutes, done_at, moment):
    due = created_at + timedelta(minutes=minutes)
    if done_at is not None:
        return ("met" if done_at <= due else "breached"), due, 0
    if moment > due:
        return "breached", due, 0
    elapsed = (moment - created_at).total_seconds()
    used = AT_RISK_RATIO * minutes * 60
    left = int((due - moment).total_seconds() // 60)
    return ("at_risk" if elapsed >= used else "on_track"), due, left


def used_percent(created_at, minutes, done_at, is_open, moment):
    if done_at is not None:
        used = (done_at - created_at).total_seconds()
    elif is_open:
        used = (moment - created_at).total_seconds()
    else:
        used = minutes * 60
    return round(max(0.0, min(1.0, used / (minutes * 60))) * 100, 1)


def compute(ticket, moment=None):
    moment = as_utc(moment or now())
    created_at = as_utc(ticket["created_at"])
    limits = target_minutes(ticket["priority"])
    responded_at = as_utc(ticket.get("first_response_at"))
    resolved_at = as_utc(ticket.get("resolved_at"))
    closed_at = as_utc(ticket.get("closed_at"))
    resolution_done = resolved_at or closed_at
    is_open = ticket["status"] in OPEN_STATUSES

    response_state, response_due, response_left = state(
        created_at, limits["first_response"], responded_at, moment
    )
    resolution_state, resolution_due, resolution_left = state(
        created_at, limits["resolution"], resolution_done, moment
    )
    if not is_open:
        # A finished ticket with no matching timestamp counts as breached, not met.
        if responded_at is None:
            response_state = "breached"
        if resolution_done is None:
            resolution_state = "breached"

    if "breached" in (response_state, resolution_state):
        overall = "breached"
    elif is_open:
        overall = (
            "at_risk" if "at_risk" in (response_state, resolution_state) else "on_track"
        )
    else:
        overall = "met"

    return {
        "priority": ticket["priority"],
        "is_open": is_open,
        "response_target_minutes": limits["first_response"],
        "resolution_target_minutes": limits["resolution"],
        "response_due": response_due,
        "resolution_due": resolution_due,
        "response_state": response_state,
        "resolution_state": resolution_state,
        "overall_state": overall,
        "response_minutes_left": response_left,
        "resolution_minutes_left": resolution_left,
        "response_progress": used_percent(
            created_at, limits["first_response"], responded_at, is_open, moment
        ),
        "resolution_progress": used_percent(
            created_at, limits["resolution"], resolution_done, is_open, moment
        ),
        "elapsed_minutes": int((moment - created_at).total_seconds() // 60),
    }
