import json
import os
import sys
import threading
import time

import httpx
import pymysql

sys.path.insert(0, "/srv")

from app.db import connect as app_connect

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
HOLD_SECONDS = int(os.getenv("HOLD_SECONDS", "40"))
REQUEST_ID = "rca001-lockwait"
LOG_FILE = os.path.join("/srv", os.getenv("LOG_FILE", "logs/app.log"))
WINDOWS = [
    ("2040-06-01", "2040-06-03"),
    ("2039-01-05", "2039-01-08"),
    ("2035-03-10", "2035-03-12"),
    ("2030-02-01", "2030-02-03"),
]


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


def database_settings():
    with app_connect() as connection, connection.cursor() as cur:
        for name in ("innodb_lock_wait_timeout", "transaction_isolation"):
            cur.execute("SHOW VARIABLES LIKE %s", (name,))
            row = cur.fetchone()
            print(f"  {name}: {row['Value']}")


def hold_room_lock(room_id, released):
    connection = connect()
    cur = connection.cursor()
    cur.execute("START TRANSACTION")
    cur.execute("SELECT * FROM rooms WHERE id=%s FOR UPDATE", (room_id,))
    print(f"  session A holds the room row lock for up to {HOLD_SECONDS} seconds")
    released.wait(HOLD_SECONDS)
    connection.rollback()
    connection.close()


def show_reservations_for_room(room_id):
    with connect() as connection, connection.cursor() as cur:
        cur.execute(
            """SELECT id,booking_ref,status,check_in,check_out FROM reservations
               WHERE room_id=%s AND check_in>='2040-01-01'""",
            (room_id,),
        )
        rows = cur.fetchall()
    print(f"\n=== reservations written for room {room_id} during the probe")
    print("  ", rows)


def pick_room(client):
    for check_in, check_out in WINDOWS:
        rooms = client.get(
            "/api/rooms/availability",
            params={"check_in": check_in, "check_out": check_out},
        ).json()["rooms"]
        if rooms:
            print(f"  window {check_in}..{check_out} has {len(rooms)} free rooms")
            return rooms[0]["id"], check_in, check_out
    raise SystemExit("no free room found")


def log_lines(request_id):
    if not os.path.exists(LOG_FILE):
        print(f"\n  no log file at {LOG_FILE}")
        return
    print(f"\n=== application log lines for request id {request_id}")
    with open(LOG_FILE, encoding="utf8", errors="replace") as handle:
        for line in handle:
            if request_id in line:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    print("  ", line.strip())
                    continue
                keep = {
                    key: row[key]
                    for key in (
                        "ts",
                        "event",
                        "level",
                        "message",
                        "error_code",
                        "http_status",
                        "duration_ms",
                        "path",
                        "method",
                    )
                    if key in row
                }
                print("  ", json.dumps(keep, separators=(",", ":")))


def main():
    print("=== database session settings the application connects with")
    database_settings()

    with httpx.Client(base_url=BASE, timeout=180) as client:
        guest = client.post(
            "/api/guests",
            json={
                "first_name": "Lockwait",
                "last_name": "Probe",
                "email": "lockwait-probe@example.com",
                "phone": "7000000003",
            },
        ).json()
        room_id, check_in, check_out = pick_room(client)
        print(f"  booking room {room_id}")

        released = threading.Event()
        holder = threading.Thread(
            target=hold_room_lock, args=(room_id, released), daemon=True
        )
        holder.start()
        time.sleep(2)

        payload = {
            "guest_id": guest["id"],
            "room_id": room_id,
            "check_in": check_in,
            "check_out": check_out,
        }
        started = time.monotonic()
        try:
            response = client.post(
                "/api/reservations",
                json=payload,
                headers={"X-Request-ID": REQUEST_ID},
            )
            elapsed = time.monotonic() - started
            print(f"\n=== the booking request finished after {elapsed:.1f} seconds")
            print("  status:", response.status_code)
            print("  body:", response.text[:500])
        except Exception as exc:
            elapsed = time.monotonic() - started
            print(f"\n=== the booking request raised after {elapsed:.1f} seconds")
            print("  exception:", type(exc).__name__, exc)

        released.set()
        holder.join(timeout=HOLD_SECONDS + 5)

    show_reservations_for_room(room_id)
    log_lines(REQUEST_ID)


if __name__ == "__main__":
    main()
