# Compares what the application reports against what the database holds.
# Run inside the application container:
#     python investigations/consistency-audit.py http://127.0.0.1:8000

import os
import sys
from datetime import date, timedelta

import httpx
import pymysql

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
IST_MINUTES = 330


def connect():
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user="desk",
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "harbor"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        init_command="SET SESSION time_zone='+00:00'",
    )


def query(sql, args=()):
    with connect() as connection, connection.cursor() as cur:
        cur.execute(sql, args)
        return list(cur.fetchall())


def day_window(day):
    # The UTC half-open window that maps onto one IST business day.
    import datetime as dt

    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    begin = dt.datetime.combine(day, dt.time(), ist).astimezone(dt.UTC)
    begin = begin.replace(tzinfo=None)
    return begin, begin + timedelta(days=1)


def audit_revenue(client, days):
    print("\n=== daily revenue: application vs database ===")
    problems = 0
    today = date.today()
    for offset in range(days):
        day = today - timedelta(days=offset)
        reported = client.get(
            "/api/reports/daily-revenue", params={"date": day.isoformat()}
        ).json()
        begin, end = day_window(day)

        ledger = query(
            """SELECT type, COUNT(*) AS n, COALESCE(SUM(amount),0) AS total
                FROM gateway_transactions
                WHERE status='SUCCESS' AND created_at>=%s AND created_at<%s
                GROUP BY type""",
            (begin, end),
        )
        ledger_totals = {row["type"]: row["total"] for row in ledger}
        ledger_count = {row["type"]: row["n"] for row in ledger}

        booked = query(
            """SELECT COUNT(*) AS n, COALESCE(SUM(amount),0) AS total
               FROM payments
               WHERE status='SUCCESS' AND paid_at>=%s AND paid_at<%s""",
            (begin, end),
        )[0]
        returned = query(
            """SELECT COUNT(*) AS n, COALESCE(SUM(amount),0) AS total
               FROM refunds
               WHERE status='SUCCESS' AND processed_at>=%s AND processed_at<%s""",
            (begin, end),
        )[0]

        app_payments = float(reported["payments_total"])
        app_refunds = float(reported["refunds_total"])
        app_net = float(reported["net_total"])

        db_payments = float(booked["total"])
        db_refunds = float(returned["total"])
        gw_charges = float(ledger_totals.get("CHARGE", 0))
        gw_refunds = float(ledger_totals.get("REFUND", 0))

        same = (
            abs(app_payments - db_payments) < 0.01
            and abs(app_refunds - db_refunds) < 0.01
            and abs(app_net - (app_payments - app_refunds)) < 0.01
        )
        gateway_agrees = (
            abs(gw_charges - db_payments) < 0.01 and abs(gw_refunds - db_refunds) < 0.01
        )
        flag = "" if (same and gateway_agrees) else "   <-- MISMATCH"
        if flag:
            problems += 1
        print(
            f"{day} app: pay {app_payments:>12,.2f} ref {app_refunds:>11,.2f} "
            f"net {app_net:>12,.2f} | db: pay {db_payments:>12,.2f} "
            f"ref {db_refunds:>11,.2f} | gateway: charge {gw_charges:>12,.2f} "
            f"refund {gw_refunds:>11,.2f} | counts {ledger_count}{flag}"
        )
    return problems


def audit_orphan_rows():
    print("\n=== rows that do not line up ===")
    problems = 0
    orphan_payments = query(
        """SELECT p.id,p.reservation_id,p.status,p.amount,p.gateway_txn_id
           FROM payments p LEFT JOIN gateway_transactions g
             ON g.gateway_ref=p.gateway_txn_id
           WHERE p.status='SUCCESS' AND g.id IS NULL"""
    )
    print(f"successful payments with no gateway row: {len(orphan_payments)}")
    for row in orphan_payments[:10]:
        print("   ", row)
    problems += len(orphan_payments)

    amount_mismatch = query(
        """SELECT p.id,p.reservation_id,p.amount AS paid,g.amount AS gateway
           FROM payments p JOIN gateway_transactions g
             ON g.gateway_ref=p.gateway_txn_id
           WHERE p.status='SUCCESS' AND p.amount<>g.amount"""
    )
    differing = len(amount_mismatch)
    print(f"successful payments whose amount differs from the gateway: {differing}")
    for row in amount_mismatch[:10]:
        print("   ", row)
    problems += len(amount_mismatch)

    bad_status = query(
        """SELECT p.id,p.status,g.status AS gateway_status
           FROM payments p JOIN gateway_transactions g
             ON g.gateway_ref=p.gateway_txn_id
           WHERE (p.status='SUCCESS')<>(g.status='SUCCESS')"""
    )
    print(f"payment and gateway disagree on success: {len(bad_status)}")
    for row in bad_status[:10]:
        print("   ", row)
    problems += len(bad_status)

    double = query(
        """SELECT idempotency_key, COUNT(*) AS n
           FROM payments GROUP BY idempotency_key HAVING n>1"""
    )
    print(f"idempotency keys used by more than one payment: {len(double)}")
    for row in double[:10]:
        print("   ", row)
    problems += len(double)

    two_live = query(
        """SELECT reservation_id, COUNT(*) AS n
           FROM payments WHERE status IN ('PENDING','UNKNOWN','SUCCESS')
           GROUP BY reservation_id HAVING n>1"""
    )
    print(f"bookings holding more than one live payment: {len(two_live)}")
    for row in two_live[:10]:
        print("   ", row)
    problems += len(two_live)

    refunds = query(
        """SELECT r.id,r.reservation_id,r.payment_id,r.amount,r.gateway_refund_id
           FROM refunds r LEFT JOIN gateway_transactions g
             ON g.gateway_ref=r.gateway_refund_id
           WHERE r.status='SUCCESS' AND g.id IS NULL"""
    )
    print(f"successful refunds with no gateway row: {len(refunds)}")
    for row in refunds[:10]:
        print("   ", row)
    problems += len(refunds)

    return problems


def audit_ledger_keys():
    print("\n=== gateway ledger keys ===")
    rows = query(
        """SELECT type, idempotency_key, COUNT(*) AS n
           FROM gateway_transactions GROUP BY type, idempotency_key HAVING n>1"""
    )
    print(f"duplicate (type, idempotency_key) in the ledger: {len(rows)}")
    for row in rows[:10]:
        print("   ", row)
    return len(rows)


def main():
    with httpx.Client(base_url=BASE, timeout=30) as client:
        problems = audit_revenue(client, 45)
    problems += audit_orphan_rows()
    problems += audit_ledger_keys()
    print(f"\nTOTAL MISMATCHES: {problems}")


if __name__ == "__main__":
    main()
