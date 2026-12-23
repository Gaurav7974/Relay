import os
import time
from uuid import uuid4

from app.db import lock_key, one, transaction


def _settle(kind, key, amount, *, timeout_after_charge=False):
    mode = os.getenv("GATEWAY_MODE", "success")
    if mode not in ("success", "decline", "timeout_after_charge"):
        raise ValueError("Invalid gateway configuration")
    if amount is not None:
        time.sleep(int(os.getenv("GATEWAY_DELAY_MS", "0")) / 1000)
    with transaction() as cur:
        lock_key(cur, "gateway:" + kind + ":" + key)
        existing = one(
            cur,
            "SELECT * FROM gateway_transactions WHERE type=%s AND idempotency_key=%s",
            (kind, key),
        )
        if existing is not None or amount is None:
            return existing
        status = "DECLINED" if mode == "decline" else "SUCCESS"
        cur.execute(
            """INSERT INTO gateway_transactions
               (gateway_ref,type,idempotency_key,status,amount)
               VALUES(%s,%s,%s,%s,%s)""",
            (uuid4().hex, kind, key, status, amount),
        )
        result = one(
            cur, "SELECT * FROM gateway_transactions WHERE id=%s", (cur.lastrowid,)
        )
    if timeout_after_charge and mode == "timeout_after_charge":
        return None
    return result


def charge(key, amount):
    return _settle("CHARGE", key, amount, timeout_after_charge=True)


def refund(key, amount):
    return _settle("REFUND", key, amount)


def lookup(key):
    return _settle("CHARGE", key, None)
