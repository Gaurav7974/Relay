import contextlib
import os
import sys
import threading
import time

sys.path.insert(0, "/srv")

import pymysql

from app.db import connect, transaction


def connect_plain():
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user="desk",
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "harbor"),
        cursorclass=pymysql.cursors.DictCursor,
        init_command="SET SESSION time_zone='+00:00'",
    )


def hold_room_lock(room_id, released):
    connection = connect_plain()
    cur = connection.cursor()
    cur.execute("START TRANSACTION")
    cur.execute("SELECT * FROM rooms WHERE id=%s FOR UPDATE", (room_id,))
    print("  session A holds the room row lock")
    released.wait(180)
    connection.rollback()
    connection.close()


def describe(exc, indent="  "):
    print(f"{indent}{type(exc).__module__}.{type(exc).__name__} args={exc.args}")
    print(
        f"{indent}getattr(exc, 'code', 'STORAGE_ERROR') -> "
        f"{getattr(exc, 'code', 'STORAGE_ERROR')}"
    )
    if exc.__context__ is not None:
        print(f"{indent}raised during:")
        describe(exc.__context__, indent + "  ")


def main():
    released = threading.Event()
    holder = threading.Thread(target=hold_room_lock, args=(1, released), daemon=True)
    holder.start()
    time.sleep(2)

    print("=== 1. the driver error with the application's own connection settings")
    app_connection = connect()
    started = time.monotonic()
    try:
        with app_connection.cursor() as cur:
            cur.execute("SELECT * FROM rooms WHERE id=1 FOR UPDATE")
    except Exception as exc:
        print(f"  after {time.monotonic() - started:.1f} seconds")
        describe(exc)
    finally:
        with contextlib.suppress(Exception):
            app_connection.close()

    print("\n=== 2. the same query through app.db.transaction()")
    started = time.monotonic()
    try:
        with transaction() as cur:
            cur.execute("SELECT * FROM rooms WHERE id=1 FOR UPDATE")
        print("  no exception raised")
    except Exception as exc:
        print(f"  after {time.monotonic() - started:.1f} seconds")
        describe(exc)
        print("\n  what the application would log for the rollback:")
        print(f"    error_code={getattr(exc, 'code', 'STORAGE_ERROR')}")
        print(f"    message={exc}")

    print("\n=== 3. does a driver exception carry a .code attribute")
    sample = pymysql.err.OperationalError(1205, "Lock wait timeout exceeded")
    print("  has .code:", hasattr(sample, "code"))
    print("  args[0]:", sample.args[0])

    released.set()
    holder.join(timeout=10)


if __name__ == "__main__":
    main()
