from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from secrets import token_hex

from app.db import Problem, one, rows, transaction
from app.logging_setup import log_event

from .guests import insert_guest

IST = timezone(timedelta(hours=5, minutes=30))
IST_MINUTES = int(IST.utcoffset(None).total_seconds() // 60)

OVERLAP = """SELECT 1 FROM reservations b WHERE b.room_id=r.id
 AND b.status IN ('PENDING','CONFIRMED','CHECKED_IN')
 AND b.check_in<%s AND b.check_out>%s"""

SELECT = """SELECT b.*,r.room_number,r.room_type,g.first_name,g.last_name
 FROM reservations b JOIN rooms r ON r.id=b.room_id JOIN guests g ON g.id=b.guest_id"""


def today():
    return datetime.now(IST).date()


def day_start_utc(day):
    return datetime.combine(day, time(), IST).astimezone(UTC).replace(tzinfo=None)


def price(rate, nights):
    return (Decimal(rate) * nights * Decimal("1.12")).quantize(
        Decimal(".01"), ROUND_HALF_UP
    )


def stay_length(start, end):
    if start >= end or start.year < 1000:
        raise Problem(400, "INVALID_DATES", "Choose a departure after arrival")
    return (end - start).days


def availability(check_in, check_out):
    nights = stay_length(check_in, check_out)
    rooms = rows(
        f"SELECT * FROM rooms r WHERE NOT EXISTS ({OVERLAP}) ORDER BY r.id",
        (check_out, check_in),
    )
    return {
        "rooms": [
            dict(room, total_amount=price(room["nightly_rate"], nights))
            for room in rooms
        ]
    }


def book(guest_id, room_id, check_in, check_out, *, new_guest=None):
    nights = stay_length(check_in, check_out)
    with transaction() as cur:
        room = one(cur, "SELECT * FROM rooms WHERE id=%s FOR UPDATE", (room_id,))
        if not room or (
            new_guest is None
            and not one(cur, "SELECT id FROM guests WHERE id=%s", (guest_id,))
        ):
            raise Problem(404, "MISSING_RECORD", "Room or guest not found")
        if one(
            cur,
            f"SELECT id FROM rooms r WHERE id=%s AND EXISTS ({OVERLAP})",
            (room_id, check_out, check_in),
        ):
            raise Problem(409, "ROOM_UNAVAILABLE", "Room is already booked")
        if new_guest is not None:
            guest_id = insert_guest(cur, new_guest)
        rate = room["nightly_rate"]
        total = price(rate, nights)
        if total > Decimal("99999999.99"):
            raise Problem(400, "STAY_TOO_LONG", "Total exceeds the booking limit")
        cur.execute(
            """INSERT INTO reservations
               (booking_ref,guest_id,room_id,check_in,check_out,nightly_rate,total_amount)
               VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                "HD-" + token_hex(5).upper(),
                guest_id,
                room_id,
                check_in,
                check_out,
                rate,
                total,
            ),
        )
        reservation_id = cur.lastrowid
    log_event("reservation_created", reservation_id=reservation_id)
    return detail(reservation_id)


def search_reservations(
    *, ref=None, phone=None, last_name=None, start=None, end=None, page=1, page_size=20
):
    if start and end and start > end:
        raise Problem(400, "INVALID_DATES", "Check the search range")
    where = []
    args = []
    for field, value in (
        ("b.booking_ref", ref),
        ("g.phone", phone),
        ("g.last_name", last_name),
    ):
        if value:
            where.append(field + " LIKE %s")
            args.append(value + "%")
    if start:
        where.append("b.check_in >= %s")
        args.append(start)
    if end:
        where.append("b.check_in <= %s")
        args.append(end)
    query = SELECT + (" WHERE " + " AND ".join(where) if where else "")
    result = rows(
        query + " ORDER BY b.id DESC LIMIT %s OFFSET %s",
        args + [page_size + 1, (page - 1) * page_size],
    )
    return {"items": result[:page_size], "page": page, "more": len(result) > page_size}


def find(cur, reservation_id, lock=False):
    sql = "SELECT b.* FROM reservations b" if lock else SELECT
    row = one(
        cur, sql + " WHERE b.id=%s" + (" FOR UPDATE" if lock else ""), (reservation_id,)
    )
    if not row:
        raise Problem(404, "RESERVATION_NOT_FOUND", "Booking not found")
    return row


def detail(reservation_id):
    with transaction() as cur:
        booking = find(cur, reservation_id)
        for table in ("payments", "refunds"):
            cur.execute(
                f"""SELECT id,amount,status,created_at FROM {table}
                WHERE reservation_id=%s ORDER BY id""",
                (reservation_id,),
            )
            booking[table] = list(cur.fetchall())
        return booking


def advance(reservation_id, target):
    with transaction(reservation_id=reservation_id) as cur:
        state = find(cur, reservation_id, True)["status"]
        if (state, target) not in {
            ("CONFIRMED", "CHECKED_IN"),
            ("CHECKED_IN", "CHECKED_OUT"),
        }:
            raise Problem(
                409,
                "INVALID_TRANSITION",
                "This change is unavailable in the current state",
            )
        cur.execute(
            "UPDATE reservations SET status=%s WHERE id=%s", (target, reservation_id)
        )
    log_event("reservation_updated", message=target, reservation_id=reservation_id)
    return detail(reservation_id)


def revenue(day, *, with_entries=False):
    if day.year < 1000 or day == date.max:
        raise Problem(400, "INVALID_DATE", "Select a supported business date")
    start = day_start_utc(day)
    end = start + timedelta(days=1)
    result = {"date": day}
    entries = []

    if with_entries:
        entries = rows(
            f"""SELECT b.id AS rid,b.booking_ref,p.id AS pid,
                p.paid_at+INTERVAL {IST_MINUTES} MINUTE AS moment,
                'Payment' AS kind,p.amount
                FROM payments p JOIN reservations b ON b.id=p.reservation_id
                WHERE p.status='SUCCESS' AND p.paid_at>=%s AND p.paid_at<%s
                UNION ALL
                SELECT b.id,b.booking_ref,f.payment_id,
                f.processed_at+INTERVAL {IST_MINUTES} MINUTE,
                'Refund',-f.amount
                FROM refunds f JOIN reservations b ON b.id=f.reservation_id
                WHERE f.status='SUCCESS' AND f.processed_at>=%s AND f.processed_at<%s
                ORDER BY moment DESC""",
            (start, end, start, end),
        )
        result["entries"] = entries

    for table, column in (("payments", "paid_at"), ("refunds", "processed_at")):
        if with_entries:
            kind = "Payment" if table == "payments" else "Refund"
            values = [row["amount"] for row in entries if row["kind"] == kind]
            result[table + "_total"] = abs(sum(values, Decimal("0.00")))
            result[table + "_count"] = len(values)
            continue
        data = rows(
            f"""SELECT COUNT(*) AS n,COALESCE(SUM(amount),0.00) AS total FROM {table}
            WHERE status='SUCCESS' AND {column}>=%s AND {column}<%s""",
            (start, end),
        )[0]
        result[table + "_total"] = data["total"]
        result[table + "_count"] = data["n"]

    result["net_total"] = result["payments_total"] - result["refunds_total"]
    return result
