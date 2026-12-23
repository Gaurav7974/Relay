from collections import Counter
from datetime import timedelta

from app import db

from . import reservations as stays
from .logs import p95, read_events

ACTIVE = "b.status IN ('CONFIRMED','CHECKED_IN','CHECKED_OUT')"

SEARCH_BOOKING = (
    "(b.booking_ref LIKE %s OR g.last_name LIKE %s OR g.first_name LIKE %s"
    " OR g.phone LIKE %s OR r.room_number=%s OR b.id=%s)"
)

SEARCH_PAYMENT = (
    "(b.booking_ref LIKE %s OR p.id=%s OR p.gateway_txn_id=%s"
    " OR p.id IN (SELECT payment_id FROM refunds WHERE gateway_refund_id=%s))"
)


def _int_or_minus1(q):
    return int(q) if q.isascii() and q.isdigit() and len(q) < 11 else -1


def _page(query, args, offset):
    data = db.rows(query + " LIMIT 16 OFFSET %s", args + [(offset - 1) * 15])
    return {"records": data[:15], "more": len(data) > 15}


def overview(days):
    end = stays.today()
    start = end - timedelta(days=days - 1)
    dates = [start + timedelta(days=i) for i in range(days)]

    bookings = db.rows(
        f"""SELECT check_in,check_out,COUNT(*) AS n FROM reservations b
        WHERE {ACTIVE} AND check_out>=%s AND check_in<=%s
        GROUP BY check_in,check_out""",
        (start, end),
    )
    arrivals = Counter()
    departures = Counter()
    lengths = Counter()
    for booking in bookings:
        check_in = booking["check_in"]
        check_out = booking["check_out"]
        count = booking["n"]
        arrivals[check_in] += count
        departures[check_out] += count
        if check_in >= start:
            lengths[min(4, (check_out - check_in).days)] += count

    occupied = sum(booking["n"] for booking in bookings if booking["check_in"] < start)
    business_start = stays.day_start_utc(start)
    limit = business_start + timedelta(days=days)

    amounts = Counter()
    attempts = Counter()
    successes = Counter()
    for table, column, sign in (
        ("payments", "paid_at", 1),
        ("refunds", "processed_at", -1),
    ):
        daily = db.rows(
            f"""SELECT DATE({column}+INTERVAL {stays.IST_MINUTES} MINUTE) AS d,
                SUM(amount) AS total FROM {table}
                WHERE status='SUCCESS' AND {column}>=%s AND {column}<%s GROUP BY d""",
            (business_start, limit),
        )
        for row in daily:
            amounts[row["d"]] += sign * row["total"]

    daily_attempts = db.rows(
        f"""SELECT DATE(created_at+INTERVAL {stays.IST_MINUTES} MINUTE) AS d,
            COUNT(*) AS n,SUM(status='SUCCESS') AS ok FROM payments
            WHERE created_at>=%s AND created_at<%s GROUP BY d""",
        (business_start, limit),
    )
    for row in daily_attempts:
        attempts[row["d"]] = row["n"]
        successes[row["d"]] = int(row["ok"])

    series = []
    for day in dates:
        occupied += arrivals[day] - departures[day]
        paid = None
        if attempts[day]:
            paid = round(100 * successes[day] / attempts[day], 1)
        series.append(
            {
                "day": str(day),
                "label": day.strftime("%d %b"),
                "occupied": occupied,
                "arrivals": arrivals[day],
                "departures": departures[day],
                "paid": paid,
                "net": float(amounts[day]),
            }
        )

    total_attempts = sum(attempts.values())
    total_successes = sum(successes.values())
    rate = None
    if total_attempts:
        rate = round(100 * total_successes / total_attempts, 1)

    return {
        "series": series,
        "days": days,
        "start": start,
        "end": end,
        "lengths": [lengths[i] for i in range(1, 5)],
        "total": sum(lengths.values()),
        "rate": rate,
        "attempts": total_attempts,
        "departures": sum(row["departures"] for row in series),
        "net": sum(amounts.values()),
    }


def inventory(q, status, start, end, period, nights, offset):
    where = []
    args = []

    if q:
        where.append(SEARCH_BOOKING)
        args.extend([q + "%"] * 4 + [q, _int_or_minus1(q)])
    if status == "active":
        where.append(ACTIVE)
    elif status:
        where.append("b.status=%s")
        args.append(status)
    if nights:
        where.append("LEAST(4,DATEDIFF(b.check_out,b.check_in))=%s")
        args.append(nights)
    if start and end and start > end:
        raise db.Problem(
            400, "INVALID_RANGE", "Choose an end date on or after the start"
        )
    if start:
        if period == "departure":
            where.append("b.check_out >= %s")
        elif period == "occupied":
            where.append("b.check_out > %s")
        else:
            where.append("b.check_in >= %s")
        args.append(start)
    if end:
        if period == "departure":
            where.append("b.check_out <= %s")
        else:
            where.append("b.check_in <= %s")
        args.append(end)

    query = stays.SELECT + (" WHERE " + " AND ".join(where) if where else "")
    return _page(query + " ORDER BY b.id DESC", args, offset)


def payments(q, status, offset, rid, days):
    conditions = []
    args = []

    if days:
        first = stays.today() - timedelta(days=days - 1)
        conditions.append(
            f"DATE(p.created_at+INTERVAL {stays.IST_MINUTES} MINUTE) BETWEEN %s AND %s"
        )
        args.extend((first, stays.today()))
    if rid is not None:
        conditions.append("b.id=%s")
        args.append(rid)
    if status:
        conditions.append("p.status=%s")
        args.append(status)
    if q:
        conditions.append(SEARCH_PAYMENT)
        args.extend([q + "%", _int_or_minus1(q), q, q])

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    query = """SELECT p.id,p.status,p.amount,p.created_at,p.gateway_txn_id,
                  b.booking_ref,b.id AS rid
           FROM payments p JOIN reservations b ON p.reservation_id=b.id"""
    return _page(query + where + " ORDER BY p.id DESC", args, offset)


def settlement(pid):
    found = db.rows(
        """SELECT p.*,b.booking_ref FROM payments p
           JOIN reservations b ON b.id=p.reservation_id WHERE p.id=%s""",
        (pid,),
    )
    if not found:
        raise db.Problem(404, "NOT_FOUND", "No such payment")
    payment = found[0]

    refunds = db.rows("SELECT * FROM refunds WHERE payment_id=%s", (pid,))
    ledger = db.rows(
        """SELECT gateway_ref,type,amount,status,created_at FROM gateway_transactions
           WHERE (type='CHARGE' AND idempotency_key=%s) OR gateway_ref IN
           (SELECT gateway_refund_id FROM refunds WHERE payment_id=%s) ORDER BY id""",
        (payment["idempotency_key"], pid),
    )
    return {
        "payment": payment,
        "refunds": refunds,
        "ledger": ledger,
        "selected": stays.detail(payment["reservation_id"]),
    }


def api_pulse():
    events, _ = read_events()
    calls = [
        row
        for row in events
        if row["event"] == "request_end" and row["path"].startswith("/api/")
    ]
    if not calls:
        return None
    return {
        "count": len(calls),
        "client": sum(400 <= row["http_status"] < 500 for row in calls),
        "server": sum(row["http_status"] >= 500 for row in calls),
        "last": calls[-1],
        "p95": p95(row["duration_ms"] for row in calls),
    }
