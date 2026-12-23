from datetime import UTC, datetime, timedelta

from app import db

from .logs import matches, p95, read_events

PAGE_SIZE = 30


def endpoints(calls):
    groups = {}
    for call in calls:
        key = (call.get("method", ""), call["path"])
        group = groups.setdefault(key, {"count": 0, "errors": 0, "slowest": call})
        group["count"] += 1
        group["errors"] += int(call["http_status"] >= 400)
        if call["duration_ms"] > group["slowest"]["duration_ms"]:
            group["slowest"] = call
    return sorted(
        groups.values(), key=lambda item: item["slowest"]["duration_ms"], reverse=True
    )


def identify(events):
    pending = {}
    for row in events:
        rid = row["request_id"]
        if "occurrence" not in row:
            if row["event"] == "request_start":
                pending[rid] = f"line-{row['line']}"
            row["occurrence"] = pending.setdefault(rid, f"line-{row['line']}")
            if row["event"] == "request_end":
                pending.pop(rid)
        row["key"] = (rid, row["occurrence"])


def parse_window(since, until):
    try:
        first = (
            datetime.strptime(since, "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)
            if since
            else None
        )
        last = (
            datetime.strptime(until, "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)
            + timedelta(minutes=1)
            if until
            else None
        )
    except (ValueError, OverflowError) as err:
        raise db.Problem(400, "INVALID_WINDOW", "Enter a UTC date and time") from err

    if first and last and first >= last:
        raise db.Problem(400, "INVALID_WINDOW", "Start time must precede end time")
    return first, last


def inside_window(first, last):

    def inside(row):
        stamp = row["timestamp"]
        return (not first or stamp >= first) and (not last or stamp < last)

    return inside


def belongs_to(row, rid, run):
    return (not run or row["occurrence"] == run) and (
        not rid or row["request_id"] == rid
    )


def requested_details(events, rid, run):
    if not rid:
        return [], False
    requested = [
        row
        for row in events
        if row["request_id"] == rid and (not run or row["occurrence"] == run)
    ]
    ambiguous = len({row["key"] for row in requested}) > 1
    if ambiguous:
        return [], True

    first_stamp = requested[0]["timestamp"] if requested else None
    for row in requested:
        if first_stamp is not None:
            row["elapsed"] = round(
                (row["timestamp"] - first_stamp).total_seconds() * 1000
            )
    return requested, False


def visible_keys(completed, section, narrowed, method, code, probes, views):
    keys = set()
    for key, row in completed.items():
        path = row["path"]
        if section == "activity" and not path.startswith("/api/"):
            continue
        if not narrowed:
            if path == "/health" and not probes:
                continue
            if (
                not views
                and row.get("method") == "GET"
                and row["http_status"] < 400
                and not path.startswith("/api/")
                and path != "/health"
            ):
                continue
        if method and row.get("method") != method:
            continue
        if code and not str(row["http_status"]).startswith(code):
            continue
        keys.add(key)
    return keys


def log_lines(events, completed, visible, inside, rid, run, level, event, q):
    return [
        row
        for row in reversed(events)
        if belongs_to(row, rid, run)
        and inside(row)
        and (row["key"] in visible or row["key"] not in completed)
        and (not level or row["level"] == level)
        and (not event or row["event"] == event)
        and matches(row, q)
    ]


def activity_rows(
    events, completed, visible, inside, rid, run, q, booking, payment, order
):
    for selected, field in ((booking, "reservation_id"), (payment, "payment_id")):
        if selected is not None:
            visible.intersection_update(
                row["key"] for row in events if row.get(field) == selected
            )

    relevant = {
        row["key"] for row in events if belongs_to(row, rid, run) and matches(row, q)
    }
    rows = [
        row
        for key, row in reversed(completed.items())
        if key in visible and key in relevant and inside(row)
    ]
    if order == "slow":
        rows.sort(key=lambda row: row["duration_ms"], reverse=True)
    return rows


def select(
    section,
    *,
    q,
    level,
    method,
    code,
    event,
    rid,
    probes,
    booking,
    payment,
    run,
    views,
    offset,
    order,
    since,
    until,
):
    first, last = parse_window(since, until)
    inside = inside_window(first, last)

    events, note = read_events()
    identify(events)
    completed = {row["key"]: row for row in events if row["event"] == "request_end"}

    details, ambiguous = requested_details(events, rid, run)
    narrowed = bool(rid or run or booking or payment or q)
    visible = visible_keys(completed, section, narrowed, method, code, probes, views)

    if section == "logs":
        data = log_lines(events, completed, visible, inside, rid, run, level, event, q)
    else:
        data = activity_rows(
            events, completed, visible, inside, rid, run, q, booking, payment, order
        )

    start = (offset - 1) * PAGE_SIZE
    times = sorted(row["duration_ms"] for row in data if "duration_ms" in row)
    return {
        "records": data[start : start + PAGE_SIZE],
        "more": len(data) > start + PAGE_SIZE,
        "count": len(data),
        "types": sorted({row["event"] for row in events}),
        "note": note,
        "details": details,
        "ambiguous": ambiguous,
        "failures": sum(row.get("http_status", 0) >= 400 for row in data),
        "p95": p95(times),
        "avg": round(sum(times) / len(times), 1) if times else None,
        "endpoints": endpoints(data) if section == "activity" else [],
    }
