import os
from contextlib import contextmanager
from hashlib import sha256

import pymysql

from .logging_setup import log_event

DEFAULT_LOCK_WAIT_SECONDS = 8
LOCK_WAIT_TIMEOUT = 1205


class Problem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message
        super().__init__(message)


def lock_wait_seconds():
    return int(os.getenv("DB_LOCK_WAIT_SECONDS", str(DEFAULT_LOCK_WAIT_SECONDS)))


def connect():
    lock_wait = lock_wait_seconds()
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user="desk",
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "harbor"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=4,
        read_timeout=max(30, lock_wait + 20),
        init_command=(
            "SET SESSION time_zone='+00:00', transaction_isolation='READ-COMMITTED',"
            f" innodb_lock_wait_timeout={lock_wait}"
        ),
    )


def error_code(exc):
    # The error text can hold private data, so only the number is logged.
    if isinstance(exc, Problem):
        return exc.code
    number = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
    return f"DB_{number}" if number else "STORAGE_ERROR"


def lock_conflict(exc):
    number = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
    if number == LOCK_WAIT_TIMEOUT:
        return Problem(
            409, "BUSY", "Another request is changing this record, please retry"
        )
    return None


def rollback(connection):
    try:
        connection.rollback()
    except Exception as exc:
        log_event("transaction_rollback_failed", "WARNING", error_code=error_code(exc))


@contextmanager
def transaction(**ids):
    connection = connect()
    try:
        with connection.cursor() as cur:
            yield cur
        connection.commit()
    except Exception as exc:
        rollback(connection)
        log_event(
            "transaction_rollback",
            "WARNING",
            error_code=error_code(exc),
            **ids,
        )
        blocked = lock_conflict(exc)
        if blocked is not None:
            raise blocked from exc
        raise
    finally:
        connection.close()


def one(cur, query, args=()):
    cur.execute(query, args)
    return cur.fetchone()


def lock_key(cur, key):
    name = sha256(key.encode()).hexdigest()
    if one(cur, "SELECT GET_LOCK(%s,5) AS acquired", (name,))["acquired"] != 1:
        raise Problem(409, "BUSY", "Request already in progress")


def rows(query, args=()):
    connection = connect()
    try:
        with connection.cursor() as cur:
            cur.execute(query, args)
            return list(cur.fetchall())
    finally:
        connection.close()
