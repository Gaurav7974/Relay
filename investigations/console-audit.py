# Compares the console screens against what the database holds.
# Run inside the application container:
#     python investigations/console-audit.py http://127.0.0.1:8000

import os
import sys
from datetime import UTC, date, datetime, time, timedelta, timezone

import httpx
import pymysql

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
IST = timezone(timedelta(hours=5, minutes=30))
IST_MINUTES = 330
ACTIVE = "b.status IN ('CONFIRMED','CHECKED_IN','CHECKED_OUT')"


def connect():
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user="desk",
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "harbor"),
        cursorclass=pymysql.cursors.DictCursor,
        init_command="SET SESSION time_zone='+00:00'",
    )


def query(sql, args=()):
    with connect() as connection, connection.cursor() as cur:
        cur.execute(sql, args)
        return list(cur.fetchall())


def day_start_utc(day):
    return datetime.combine(day, time(), IST).astimezone(UTC).replace(tzinfo=None)


def occupied_sql(day):
    return query(
        f"""SELECT COUNT(*) AS n FROM reservations b
            WHERE {ACTIVE} AND b.check_in<=%s AND b.check_out>%s""",
        (day, day),
    )[0]["n"]


def audit_occupancy(client, days):
    print("\n=== overview: occupied rooms per night ===")
    page = client.get("/", params={"days": days}).text
    problems = 0
    series = page.split('id="series"')[1].split("</script>")[0]
    import json

    payload = series.split(">", 1)[1]
    points = json.loads(payload)
    for point in points:
        day = date.fromisoformat(point["day"])
        expected = occupied_sql(day)
        if point["occupied"] != expected:
            problems += 1
            print(
                f"  {day} screen {point['occupied']} vs database {expected}"
                "   <-- MISMATCH"
            )
    print(f"  checked {len(points)} nights, {problems} mismatches")
    return problems


def audit_front_desk(client):
    print("\n=== overview: front desk queues ===")
    problems = 0
    today = datetime.now(IST).date()
    expected = {
        "arrivals": query(
            f"""SELECT COUNT(*) AS n FROM reservations b
                WHERE {ACTIVE} AND b.check_in=%s""",
            (today,),
        )[0]["n"],
        "departures": query(
            """SELECT COUNT(*) AS n FROM reservations b
                WHERE b.status='CHECKED_IN' AND b.check_out=%s""",
            (today,),
        )[0]["n"],
        "pending": query(
            "SELECT COUNT(*) AS n FROM reservations WHERE status='PENDING'"
        )[0]["n"],
    }
    for queue, count in expected.items():
        page = client.get("/", params={"queue": queue}).text
        rows = page.count('class="ref" href="/reservations/')
        flag = "" if rows == min(count, 6) else "   <-- MISMATCH"
        if rows != min(count, 6):
            problems += 1
        print(f"  {queue}: screen {rows} rows (of {count} total){flag}")
    return problems


ALL_STATUSES = (
    "b.status IN ('PENDING','CONFIRMED','CHECKED_IN','CHECKED_OUT','CANCELLED')"
)


def audit_reservation_filters(client):
    print("\n=== reservations screen: filters against the database ===")
    problems = 0
    cases = [
        ("", {"status": ""}, ALL_STATUSES),
        ("active", {"status": "active"}, ACTIVE),
        ("PENDING", {"status": "PENDING"}, "b.status='PENDING'"),
    ]
    for label, params, where in cases:
        expected = query(f"SELECT COUNT(*) AS n FROM reservations b WHERE {where}")[0][
            "n"
        ]
        page = client.get("/reservations", params=params).text
        rows = page.count('class="ref" href="/reservations/')
        flag = "" if rows <= expected else "   <-- MORE THAN EXISTS"
        if rows > expected:
            problems += 1
        print(
            f"  status={label or 'any'}: screen {rows} rows, database {expected}"
            f" total{flag}"
        )
    return problems


def audit_period_filters(client):
    print("\n=== reservations screen: date filters ===")
    problems = 0
    end = datetime.now(IST).date()
    start = end - timedelta(days=13)
    for period, where in (
        ("arrival", "b.check_in>=%s AND b.check_in<=%s"),
        ("departure", "b.check_out>=%s AND b.check_out<=%s"),
        ("occupied", "b.check_out>%s AND b.check_in<=%s"),
    ):
        expected = query(
            f"SELECT COUNT(*) AS n FROM reservations b WHERE {ACTIVE} AND {where}",
            (start, end),
        )[0]["n"]
        page = client.get(
            "/reservations",
            params={
                "status": "active",
                "period": period,
                "start": str(start),
                "end": str(end),
            },
        ).text
        rows = page.count('class="ref" href="/reservations/')
        flag = "" if rows == min(expected, 15) else "   <-- MISMATCH"
        if rows != min(expected, 15):
            problems += 1
        print(f"  {period}: screen {rows} rows, database {expected} total{flag}")
    return problems


def audit_payment_success_rate(client, days):
    print("\n=== overview: payment success rate ===")
    problems = 0
    end = datetime.now(IST).date()
    start = end - timedelta(days=days - 1)
    begin = day_start_utc(start)
    limit = begin + timedelta(days=days)
    expected = query(
        """SELECT COUNT(*) AS n, SUM(status='SUCCESS') AS ok FROM payments
           WHERE created_at>=%s AND created_at<%s""",
        (begin, limit),
    )[0]
    rate = (
        round(100 * int(expected["ok"]) / expected["n"], 1) if expected["n"] else None
    )
    page = client.get("/", params={"days": days}).text
    shown = rate
    if f"{rate}%" not in page:
        shown = None
        problems += 1
    print(
        f"  screen {shown}% vs database {rate}% "
        f"({expected['ok']}/{expected['n']} attempts)"
        + ("" if shown == rate else "   <-- MISMATCH")
    )
    return problems


def main():
    with httpx.Client(base_url=BASE, timeout=60) as client:
        problems = 0
        problems += audit_occupancy(client, 14)
        problems += audit_front_desk(client)
        problems += audit_reservation_filters(client)
        problems += audit_period_filters(client)
        problems += audit_payment_success_rate(client, 14)
    print(f"\nTOTAL MISMATCHES: {problems}")


if __name__ == "__main__":
    main()
