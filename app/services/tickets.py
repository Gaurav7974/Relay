from secrets import token_hex

from app.db import Problem, one, rows, transaction
from app.logging_setup import log_event

from . import sla

STATUSES = (
    "NEW",
    "IN_PROGRESS",
    "WAITING_ON_CUSTOMER",
    "ESCALATED",
    "RESOLVED",
    "CLOSED",
)
PRIORITIES = ("P1", "P2", "P3", "P4")
SUGGESTED_CATEGORIES = (
    "Booking",
    "Payment",
    "Refund",
    "Availability",
    "Reporting",
    "Other",
)

TICKET_COLUMNS = (
    "id, ticket_ref, title, description, reporter, reservation_id, "
    "category, priority, status, owner, created_at, first_response_at, "
    "resolved_at, closed_at, root_cause, resolution"
)

SLA_STATES = ("open", "on_track", "at_risk", "breached", "met")
SLA_COLUMNS = (
    "id, ticket_ref, title, category, priority, status, owner, "
    "created_at, first_response_at, resolved_at, closed_at"
)
ORDER_BY = " ORDER BY FIELD(priority,'P1','P2','P3','P4'), created_at DESC, id DESC"

EDITABLE_FIELDS = (
    "title",
    "description",
    "category",
    "priority",
    "status",
    "owner",
    "root_cause",
    "resolution",
)


def clean_text(value, field, *, required=True, limit=None):
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise Problem(400, "VALIDATION_ERROR", field + " is required")
        return None
    if not isinstance(value, str):
        raise Problem(400, "VALIDATION_ERROR", field + " must be text")
    value = value.strip()
    if limit and len(value) > limit:
        raise Problem(
            400,
            "VALIDATION_ERROR",
            field + " must be at most " + str(limit) + " characters",
        )
    return value


def check_priority(value):
    if value not in PRIORITIES:
        raise Problem(
            400,
            "VALIDATION_ERROR",
            "priority must be one of " + ", ".join(PRIORITIES),
        )
    return value


def check_status(value):
    if value not in STATUSES:
        raise Problem(
            400,
            "VALIDATION_ERROR",
            "status must be one of " + ", ".join(STATUSES),
        )
    return value


def check_sla_state(value):
    if value not in SLA_STATES:
        raise Problem(
            400,
            "VALIDATION_ERROR",
            "sla must be one of " + ", ".join(SLA_STATES),
        )
    return value


def check_reservation_id(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise Problem(
            400, "VALIDATION_ERROR", "reservation_id must be a positive integer"
        )
    return value


def new_reference(cur):
    for _ in range(6):
        reference = "TK-" + token_hex(3).upper()
        if not one(cur, "SELECT id FROM tickets WHERE ticket_ref=%s", (reference,)):
            return reference
    raise Problem(500, "REFERENCE_FAILED", "Could not generate a ticket reference")


def write_event(cur, ticket_id, author, event_type, note):
    cur.execute(
        """INSERT INTO ticket_events(ticket_id,author,event_type,note)
           VALUES(%s,%s,%s,%s)""",
        (ticket_id, author, event_type, note),
    )


def create(data):
    title = clean_text(data.get("title"), "title", limit=200)
    description = clean_text(data.get("description"), "description")
    reporter = clean_text(data.get("reporter"), "reporter", limit=120)
    category = clean_text(data.get("category"), "category", limit=60)
    priority = check_priority(data.get("priority") or "P3")
    owner = clean_text(data.get("owner"), "owner", required=False, limit=80)
    owner = owner or "Unassigned"
    reservation_id = check_reservation_id(data.get("reservation_id"))

    with transaction() as cur:
        if reservation_id is not None and not one(
            cur, "SELECT id FROM reservations WHERE id=%s", (reservation_id,)
        ):
            raise Problem(
                400, "RESERVATION_NOT_FOUND", "The linked booking was not found"
            )
        cur.execute(
            """INSERT INTO tickets
               (ticket_ref,title,description,reporter,reservation_id,category,priority,status,owner)
               VALUES(%s,%s,%s,%s,%s,%s,%s,'NEW',%s)""",
            (
                new_reference(cur),
                title,
                description,
                reporter,
                reservation_id,
                category,
                priority,
                owner,
            ),
        )
        ticket_id = cur.lastrowid
        write_event(cur, ticket_id, reporter, "created", "Ticket raised")
    log_event("ticket_created", ticket_id=ticket_id)
    return detail(ticket_id)


def linked_reservation(cur, reservation_id):
    if not reservation_id:
        return None
    return one(
        cur,
        """SELECT b.id,b.booking_ref,b.status,b.check_in,b.check_out,b.total_amount,
           g.first_name,g.last_name FROM reservations b JOIN guests g ON g.id=b.guest_id
           WHERE b.id=%s""",
        (reservation_id,),
    )


def detail(ticket_id):
    with transaction() as cur:
        ticket = one(
            cur, "SELECT " + TICKET_COLUMNS + " FROM tickets WHERE id=%s", (ticket_id,)
        )
        if not ticket:
            raise Problem(404, "TICKET_NOT_FOUND", "The ticket was not found")
        cur.execute(
            """SELECT id,author,event_type,note,created_at FROM ticket_events
               WHERE ticket_id=%s ORDER BY created_at,id""",
            (ticket_id,),
        )
        ticket["events"] = list(cur.fetchall())
        ticket["linked_reservation"] = linked_reservation(cur, ticket["reservation_id"])
    ticket["sla"] = sla.compute(ticket)
    return ticket


def _with_sla(found, moment):
    for ticket in found:
        ticket["sla"] = sla.compute(ticket, moment)
    return found


def _sla_view(moment):
    found = _with_sla(rows("SELECT " + SLA_COLUMNS + " FROM tickets"), moment)
    counts = dict.fromkeys(("total", "open", *SLA_STATES[1:]), 0)
    counts["total"] = len(found)
    for ticket in found:
        if ticket["sla"]["is_open"]:
            counts["open"] += 1
        counts[ticket["sla"]["overall_state"]] += 1
    return found, counts


def _sla_matches(ticket, wanted):
    if wanted == "open":
        return ticket["sla"]["is_open"]
    return ticket["sla"]["overall_state"] == wanted


def desk_summary(moment=None, limit=5):
    moment = moment or sla.now()
    found, counts = _sla_view(moment)
    risk = {"breached": 0, "at_risk": 1, "on_track": 2}
    queue = sorted(
        (ticket for ticket in found if ticket["sla"]["is_open"]),
        key=lambda ticket: (
            risk[ticket["sla"]["overall_state"]],
            PRIORITIES.index(ticket["priority"]),
            ticket["sla"]["resolution_due"],
            ticket["id"],
        ),
    )
    return {"counts": counts, "queue": queue[:limit]}


def list_tickets(
    *,
    priority=None,
    category=None,
    status=None,
    sla_state=None,
    q=None,
    page=1,
    page_size=20,
):
    if priority:
        check_priority(priority)
    if status:
        check_status(status)
    if sla_state:
        check_sla_state(sla_state)

    where = []
    args = []
    if priority:
        where.append("priority=%s")
        args.append(priority)
    if status:
        where.append("status=%s")
        args.append(status)
    if category:
        where.append("category=%s")
        args.append(category)
    if q:
        where.append("(ticket_ref LIKE %s OR title LIKE %s OR reporter LIKE %s)")
        args.extend([q + "%"] * 3)

    clause = (" WHERE " + " AND ".join(where)) if where else ""
    moment = sla.now()
    offset = max(page - 1, 0) * page_size
    base = "SELECT " + TICKET_COLUMNS + " FROM tickets" + clause + ORDER_BY
    if sla_state:
        # SLA state is derived from timestamps in Python, so filter before paging.
        matched = [
            ticket
            for ticket in _with_sla(rows(base, args), moment)
            if _sla_matches(ticket, sla_state)
        ]
        total = len(matched)
        found = matched[offset : offset + page_size]
    else:
        total = rows("SELECT COUNT(*) AS n FROM tickets" + clause, args)[0]["n"]
        found = _with_sla(
            rows(base + " LIMIT %s OFFSET %s", args + [page_size, offset]), moment
        )
    _, sla_counts = _sla_view(moment)
    categories = [
        row["category"]
        for row in rows("SELECT DISTINCT category FROM tickets ORDER BY category")
    ]
    return {
        "items": found,
        "total": total,
        "page": page,
        "page_size": page_size,
        "categories": categories,
        "sla_counts": sla_counts,
        "moment": moment,
    }


def clean_changes(fields):
    unknown = set(fields) - set(EDITABLE_FIELDS)
    if unknown:
        raise Problem(
            400,
            "VALIDATION_ERROR",
            "Unsupported field(s): " + ", ".join(sorted(unknown)),
        )

    cleaned = {}
    if "title" in fields:
        cleaned["title"] = clean_text(fields["title"], "title", limit=200)
    if "description" in fields:
        cleaned["description"] = clean_text(fields["description"], "description")
    if "category" in fields:
        cleaned["category"] = clean_text(fields["category"], "category", limit=60)
    if "owner" in fields:
        owner = clean_text(fields["owner"], "owner", required=False, limit=80)
        cleaned["owner"] = owner or "Unassigned"
    if "priority" in fields:
        cleaned["priority"] = check_priority(fields["priority"])
    if "status" in fields:
        cleaned["status"] = check_status(fields["status"])
    for field in ("root_cause", "resolution"):
        if field in fields:
            cleaned[field] = clean_text(fields[field], field, required=False)
    if not cleaned:
        raise Problem(400, "VALIDATION_ERROR", "No supported field was provided")
    return cleaned


def timestamp_changes(current, changes):
    sets = []
    if current["first_response_at"] is None:
        sets.append("first_response_at=UTC_TIMESTAMP()")

    status = changes.get("status")
    if status == "RESOLVED" and current["resolved_at"] is None:
        sets.append("resolved_at=UTC_TIMESTAMP()")
    if status == "CLOSED":
        if current["closed_at"] is None:
            sets.append("closed_at=UTC_TIMESTAMP()")
        if current["resolved_at"] is None:
            sets.append("resolved_at=UTC_TIMESTAMP()")
    if current["status"] in sla.DONE_STATUSES and status in sla.OPEN_STATUSES:
        sets.append("resolved_at=NULL")
        sets.append("closed_at=NULL")
    return sets


def record_changes(cur, ticket_id, author, current, changes):
    for field, value in changes.items():
        if current[field] == value:
            continue
        if field == "status":
            note = f"Status changed from {current['status']} to {value}"
            write_event(cur, ticket_id, author, "status_changed", note)
        elif field == "priority":
            note = f"Priority changed from {current['priority']} to {value}"
            write_event(cur, ticket_id, author, "priority_changed", note)
        else:
            label = field.replace("_", " ").capitalize()
            write_event(cur, ticket_id, author, "updated", label + " updated")
    reopened = changes.get("status") in sla.OPEN_STATUSES
    if current["status"] in sla.DONE_STATUSES and reopened:
        write_event(cur, ticket_id, author, "reopened", "Ticket reopened")


def update(ticket_id, fields, author="Support"):
    author = clean_text(author, "author", required=False, limit=120) or "Support"
    changes = clean_changes(fields)

    with transaction(ticket_id=ticket_id) as cur:
        current = one(
            cur,
            "SELECT " + TICKET_COLUMNS + " FROM tickets WHERE id=%s FOR UPDATE",
            (ticket_id,),
        )
        if not current:
            raise Problem(404, "TICKET_NOT_FOUND", "The ticket was not found")

        sets = []
        values = []
        for field, value in changes.items():
            if current[field] != value:
                sets.append(field + "=%s")
                values.append(value)
        if not sets:
            return detail(ticket_id)

        sets += timestamp_changes(current, changes)
        cur.execute(
            "UPDATE tickets SET " + ", ".join(sets) + " WHERE id=%s",
            values + [ticket_id],
        )
        record_changes(cur, ticket_id, author, current, changes)
    log_event("ticket_updated", ticket_id=ticket_id)
    return detail(ticket_id)


def add_note(ticket_id, data, author=None):
    note = clean_text(data.get("note"), "note")
    author = clean_text(author or data.get("author"), "author", limit=120) or "Support"
    event_type = (
        clean_text(data.get("event_type"), "event_type", required=False, limit=40)
        or "note"
    )

    with transaction(ticket_id=ticket_id) as cur:
        ticket = one(
            cur,
            "SELECT id,first_response_at FROM tickets WHERE id=%s FOR UPDATE",
            (ticket_id,),
        )
        if not ticket:
            raise Problem(404, "TICKET_NOT_FOUND", "The ticket was not found")
        if ticket["first_response_at"] is None:
            cur.execute(
                "UPDATE tickets SET first_response_at=UTC_TIMESTAMP() WHERE id=%s",
                (ticket_id,),
            )
        write_event(cur, ticket_id, author, event_type, note)
    log_event("ticket_note_added", ticket_id=ticket_id)
    return detail(ticket_id)


def escalate(ticket_id, note, author="Support"):
    note = clean_text(note, "note")
    author = clean_text(author, "author", required=False, limit=120) or "Support"

    with transaction(ticket_id=ticket_id) as cur:
        ticket = one(
            cur, "SELECT id,status FROM tickets WHERE id=%s FOR UPDATE", (ticket_id,)
        )
        if not ticket:
            raise Problem(404, "TICKET_NOT_FOUND", "The ticket was not found")
        if ticket["status"] not in (
            "NEW",
            "IN_PROGRESS",
            "WAITING_ON_CUSTOMER",
            "ESCALATED",
        ):
            raise Problem(409, "TICKET_STATE", "A finished ticket cannot be escalated")
        if ticket["status"] != "ESCALATED":
            cur.execute(
                "UPDATE tickets SET status='ESCALATED' WHERE id=%s", (ticket_id,)
            )
            write_event(cur, ticket_id, author, "escalated", "Escalated to engineering")
        write_event(cur, ticket_id, author, "escalation_note", note)
    log_event("ticket_escalated", ticket_id=ticket_id)
    return detail(ticket_id)
