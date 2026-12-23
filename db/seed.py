import os
import random
from datetime import UTC, datetime, time, timedelta

from faker import Faker

from app.db import one, transaction
from app.services.reservations import price, today

PRACTICE_DESCRIPTION = (
    "Synthetic practice report used by the seed script for the ticket workflow."
)
PRACTICE_REPORTER = "Practice Guest"

# Synthetic practice data; the ticket minutes are relative to the seed run.
PRACTICE_TICKETS = [
    {
        "reference": "TK-SYN001",
        "subject": "Charged twice for one booking",
        "category": "Payment",
        "priority": "P1",
        "status": "CLOSED",
        "owner": "A. Rao",
        "reservation_id": 1,
        "created": -1440,
        "first_response": -1425,
        "resolved": -1200,
        "closed": -1190,
    },
    {
        "reference": "TK-SYN002",
        "subject": "Money taken but booking still pending",
        "category": "Payment",
        "priority": "P1",
        "status": "ESCALATED",
        "owner": "A. Rao",
        "reservation_id": 2,
        "created": -300,
        "first_response": -285,
        "resolved": None,
        "closed": None,
    },
    {
        "reference": "TK-SYN003",
        "subject": "Two guests hold the same room",
        "category": "Booking",
        "priority": "P1",
        "status": "IN_PROGRESS",
        "owner": "S. Menon",
        "reservation_id": 3,
        "created": -60,
        "first_response": -45,
        "resolved": None,
        "closed": None,
    },
    {
        "reference": "TK-SYN004",
        "subject": "Refund smaller than expected",
        "category": "Refund",
        "priority": "P2",
        "status": "RESOLVED",
        "owner": "S. Menon",
        "reservation_id": 4,
        "created": -600,
        "first_response": -540,
        "resolved": -300,
        "closed": None,
    },
    {
        "reference": "TK-SYN005",
        "subject": "Room unavailable for chosen dates",
        "category": "Availability",
        "priority": "P3",
        "status": "CLOSED",
        "owner": "K. Bose",
        "reservation_id": 5,
        "created": -2880,
        "first_response": -2700,
        "resolved": -2400,
        "closed": -2350,
    },
    {
        "reference": "TK-SYN006",
        "subject": "Revenue report differs from gateway total",
        "category": "Reporting",
        "priority": "P2",
        "status": "RESOLVED",
        "owner": "A. Rao",
        "reservation_id": 6,
        "created": -900,
        "first_response": -870,
        "resolved": -600,
        "closed": None,
    },
    {
        "reference": "TK-SYN007",
        "subject": "Guest name spelling on the booking",
        "category": "Booking",
        "priority": "P4",
        "status": "CLOSED",
        "owner": "K. Bose",
        "reservation_id": 7,
        "created": -5760,
        "first_response": -5700,
        "resolved": -5500,
        "closed": -5400,
    },
    {
        "reference": "TK-SYN008",
        "subject": "Payment screen keeps loading",
        "category": "Payment",
        "priority": "P3",
        "status": "WAITING_ON_CUSTOMER",
        "owner": "S. Menon",
        "reservation_id": 8,
        "created": -180,
        "first_response": -150,
        "resolved": None,
        "closed": None,
    },
    {
        "reference": "TK-SYN009",
        "subject": "Request for a late checkout",
        "category": "Booking",
        "priority": "P4",
        "status": "NEW",
        "owner": "Unassigned",
        "reservation_id": 9,
        "created": -20,
        "first_response": None,
        "resolved": None,
        "closed": None,
    },
    {
        "reference": "TK-SYN010",
        "subject": "Invoice copy never arrived",
        "category": "Other",
        "priority": "P3",
        "status": "NEW",
        "owner": "Unassigned",
        "reservation_id": 10,
        "created": -45,
        "first_response": None,
        "resolved": None,
        "closed": None,
    },
    {
        "reference": "TK-SYN011",
        "subject": "Refund not received after cancellation",
        "category": "Refund",
        "priority": "P2",
        "status": "IN_PROGRESS",
        "owner": "A. Rao",
        "reservation_id": 11,
        "created": -240,
        "first_response": -225,
        "resolved": None,
        "closed": None,
    },
    {
        "reference": "TK-SYN012",
        "subject": "Reception search is slow",
        "category": "Reporting",
        "priority": "P3",
        "status": "RESOLVED",
        "owner": "K. Bose",
        "reservation_id": 12,
        "created": -1200,
        "first_response": -1100,
        "resolved": -800,
        "closed": None,
    },
]


def minute(base, offset):
    return None if offset is None else base + timedelta(minutes=offset)


# The Project 2 case Project 3 investigated, fixed and released; its dates are fixed.
CASE_TICKET = {
    "reference": "RCA-001",
    "subject": "Database timeout during the booking update",
    "description": (
        "A booking request for a room that another request was already taking "
        "came back with 'Unexpected application error' after about half a "
        "minute. Reception could not tell from the screen whether the booking "
        "had gone through, and the guest was waiting at the desk."
    ),
    "reporter": "Front Desk Agent",
    "category": "Booking",
    "priority": "P1",
    "status": "RESOLVED",
    "owner": "S. Menon",
    "created": datetime(2026, 12, 23, 10, 26, tzinfo=UTC),
    "first_response": datetime(2026, 12, 23, 10, 34, tzinfo=UTC),
    "resolved": datetime(2026, 12, 23, 10, 41, tzinfo=UTC),
    "root_cause": (
        "The MySQL session set no lock wait timeout, so a booking that waited "
        "for a busy room row outlived the driver read timeout. The driver "
        "dropped the connection, the rollback in app.db.transaction() then "
        "failed on the dead connection and hid the original error, and the "
        "request was logged as a generic 500 with no database error code."
    ),
    "resolution": (
        "app/db.py sets innodb_lock_wait_timeout on every connection "
        "(DB_LOCK_WAIT_SECONDS, default 8), answers the MySQL lock wait error "
        "1205 with a 409 BUSY conflict and records the database error code "
        "when a transaction is rolled back. Covered by tests/test_lock_timeout.py."
    ),
    "events": [
        (
            "Front Desk Agent",
            "created",
            "Ticket raised by the front desk after a booking request failed.",
            datetime(2026, 12, 23, 10, 26, tzinfo=UTC),
        ),
        (
            "S. Menon",
            "note",
            "Reproduced with investigations/rca-001-repro.py. The request waits "
            "for the room row lock, the driver read timeout fires after 30 "
            "seconds and the caller gets a 500.",
            datetime(2026, 12, 23, 10, 34, tzinfo=UTC),
        ),
        (
            "S. Menon",
            "escalated",
            "Escalated to engineering",
            datetime(2026, 12, 23, 10, 36, tzinfo=UTC),
        ),
        (
            "S. Menon",
            "escalation_note",
            "The session sets no lock wait timeout, so the wait ends in the "
            "driver and the failed rollback hides the original error. Asked for "
            "a session lock wait timeout, a retryable answer and the database "
            "error code in the log.",
            datetime(2026, 12, 23, 10, 36, tzinfo=UTC),
        ),
        (
            "S. Menon",
            "note",
            "Fix in app/db.py. The same request now answers 409 BUSY in 8 "
            "seconds and the log records transaction_rollback with error_code "
            "DB_1205. Regression tests in tests/test_lock_timeout.py.",
            datetime(2026, 12, 23, 10, 41, tzinfo=UTC),
        ),
        (
            "S. Menon",
            "status_changed",
            "Status changed from ESCALATED to RESOLVED",
            datetime(2026, 12, 23, 10, 41, tzinfo=UTC),
        ),
    ],
}


def seed_case_ticket(cur):
    ticket = CASE_TICKET
    if one(cur, "SELECT id FROM tickets WHERE ticket_ref=%s", (ticket["reference"],)):
        return 0
    cur.execute(
        """INSERT INTO tickets
           (ticket_ref,title,description,reporter,reservation_id,category,priority,
            status,owner,created_at,first_response_at,resolved_at,root_cause,resolution)
           VALUES(%s,%s,%s,%s,NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            ticket["reference"],
            ticket["subject"],
            ticket["description"],
            ticket["reporter"],
            ticket["category"],
            ticket["priority"],
            ticket["status"],
            ticket["owner"],
            ticket["created"],
            ticket["first_response"],
            ticket["resolved"],
            ticket["root_cause"],
            ticket["resolution"],
        ),
    )
    ticket_id = cur.lastrowid
    for author, event_type, note, created_at in ticket["events"]:
        cur.execute(
            """INSERT INTO ticket_events(ticket_id,author,event_type,note,created_at)
               VALUES(%s,%s,%s,%s,%s)""",
            (ticket_id, author, event_type, note, created_at),
        )
    return 1


def seed_practice_tickets(cur, base):
    for ticket in PRACTICE_TICKETS:
        created_at = minute(base, ticket["created"])
        cur.execute(
            """INSERT INTO tickets
               (ticket_ref,title,description,reporter,reservation_id,category,
                priority,status,owner,created_at,first_response_at,resolved_at,closed_at)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                ticket["reference"],
                ticket["subject"],
                PRACTICE_DESCRIPTION,
                PRACTICE_REPORTER,
                ticket["reservation_id"],
                ticket["category"],
                ticket["priority"],
                ticket["status"],
                ticket["owner"],
                created_at,
                minute(base, ticket["first_response"]),
                minute(base, ticket["resolved"]),
                minute(base, ticket["closed"]),
            ),
        )
        ticket_id = cur.lastrowid
        cur.execute(
            """INSERT INTO ticket_events(ticket_id,author,event_type,note,created_at)
               VALUES(%s,%s,'created',%s,%s)""",
            (
                ticket_id,
                PRACTICE_REPORTER,
                "Ticket raised by the seed script",
                created_at,
            ),
        )
        if ticket["first_response"] is not None:
            cur.execute(
                """INSERT INTO ticket_events
                   (ticket_id,author,event_type,note,created_at)
                   VALUES(%s,%s,'note',%s,%s)""",
                (
                    ticket_id,
                    ticket["owner"],
                    "Acknowledged the report and started the check",
                    minute(base, ticket["first_response"]),
                ),
            )
    return len(PRACTICE_TICKETS)


def seed():
    rng = random.Random(42)
    fake = Faker("en_US")
    fake.seed_instance(42)
    day = today()
    # SEED_STAYS lets a small hosted demo use a smaller dataset.
    total_stays = max(1000, int(os.environ.get("SEED_STAYS", "50000")))
    blocks = total_stays // 1000
    with transaction() as cur:
        if one(cur, "SELECT id FROM rooms LIMIT 1") or one(
            cur, "SELECT id FROM guests LIMIT 1"
        ):
            raise SystemExit(
                "Existing inventory preserved. Seed requires an empty database."
            )
        cur.executemany(
            """INSERT INTO guests(id,first_name,last_name,email,phone,created_at)
               VALUES(%s,%s,%s,%s,%s,%s)""",
            [
                (
                    i,
                    fake.first_name(),
                    fake.last_name(),
                    f"stay{i}@example.com",
                    f"70000{i:05}",
                    day - timedelta(days=850),
                )
                for i in range(1, 5001)
            ],
        )
        rates = [0] + [1800, 2400, 3600] * 100
        cur.executemany(
            """INSERT INTO rooms(id,room_number,room_type,nightly_rate)
               VALUES(%s,%s,%s,%s)""",
            [
                (
                    i,
                    str(100 + i),
                    ["Courtyard", "Harbour", "Suite"][(i - 1) % 3],
                    rates[i],
                )
                for i in range(1, 301)
            ],
        )
        for block in range(blocks):
            bookings, payments, refunds, ledger = [], [], [], []
            for j in range(block * 1000, block * 1000 + 1000):
                i = j + 1
                room = j % 300 + 1
                arrival = day + timedelta(days=(j // 300) * 4 - 610 + room % 4)
                nights = rng.randint(1, 3)
                departure = arrival + timedelta(days=nights)
                created = datetime.combine(arrival - timedelta(days=65), time(6))
                paid = created + timedelta(minutes=5)
                cancelled = rng.randrange(20) == 0
                pending = not cancelled and arrival > day and rng.randrange(4) == 1
                status = (
                    "CHECKED_OUT"
                    if departure < day
                    else "CHECKED_IN"
                    if arrival < day
                    else "CONFIRMED"
                )
                if pending:
                    status = "PENDING"
                if cancelled:
                    status = "CANCELLED"
                amount = price(rates[room], nights)
                stop = paid + timedelta(hours=2) if cancelled else None
                bookings.append(
                    (
                        i,
                        f"HD-{i:06}",
                        rng.randint(1, 5000),
                        room,
                        arrival,
                        departure,
                        rates[room],
                        amount,
                        status,
                        created,
                        stop or paid,
                        stop,
                    )
                )
                if pending and i % 13:
                    continue
                key = f"seed-{i}"
                ref = f"pay-{i}"
                payments.append(
                    (
                        i,
                        i,
                        amount,
                        "FAILED" if pending else "SUCCESS",
                        key,
                        ref,
                        paid,
                        None if pending else paid,
                    )
                )
                ledger.append(
                    (
                        ref,
                        key,
                        "CHARGE",
                        amount,
                        "DECLINED" if pending else "SUCCESS",
                        paid,
                    )
                )
                if cancelled:
                    refunds.append(
                        (
                            i,
                            i,
                            amount,
                            "SUCCESS",
                            "Cancellation",
                            f"back-{i}",
                            stop,
                            stop,
                        )
                    )
                    ledger.append(
                        (f"back-{i}", f"fixture-{i}", "REFUND", amount, "SUCCESS", stop)
                    )
            cur.executemany(
                "INSERT INTO reservations VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                bookings,
            )
            cur.executemany(
                "INSERT INTO payments VALUES(%s,%s,%s,%s,%s,%s,%s,%s)", payments
            )
            cur.executemany(
                """INSERT INTO refunds
                   (reservation_id,payment_id,amount,status,reason,gateway_refund_id,
                    created_at,processed_at)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                refunds,
            )
            cur.executemany(
                """INSERT INTO gateway_transactions
                   (gateway_ref,idempotency_key,type,amount,status,created_at)
                   VALUES(%s,%s,%s,%s,%s,%s)""",
                ledger,
            )
        practice = seed_practice_tickets(cur, datetime.now(UTC).replace(microsecond=0))
        cases = seed_case_ticket(cur)
    print("Created", total_stays, "stays for", day)
    print("Created", practice, "synthetic practice tickets")
    print("Created", cases, "investigated case tickets")


if __name__ == "__main__":
    seed()
