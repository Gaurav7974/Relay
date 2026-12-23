import re
from datetime import UTC, datetime, time, timedelta

from app import gateway
from app.db import Problem, lock_key, one, transaction
from app.logging_setup import log_event

from .reservations import IST, detail, find, price


def outcome(reservation_id, payment_id):
    booking = detail(reservation_id)
    payment = next(row for row in booking["payments"] if row["id"] == payment_id)
    if payment["status"] == "UNKNOWN":
        raise Problem(504, "GATEWAY_TIMEOUT", "Verify payment before retrying")
    if payment["status"] == "FAILED":
        raise Problem(409, "PAYMENT_DECLINED", "Payment declined")
    if payment["status"] == "PENDING":
        raise Problem(409, "PAYMENT_PENDING", "Payment in progress")
    return {"payment": payment, "reservation": booking}


def charge(reservation_id, key):
    if not key or not re.fullmatch(r"[!-~]{1,128}", key):
        raise Problem(400, "INVALID_KEY", "Provide a printable Idempotency-Key")
    with transaction(reservation_id=reservation_id) as cur:
        lock_key(cur, "intent:" + key)
        booking = find(cur, reservation_id, True)
        prior = one(cur, "SELECT * FROM payments WHERE idempotency_key=%s", (key,))
        if prior:
            if prior["reservation_id"] != reservation_id:
                raise Problem(409, "KEY_CONFLICT", "Key belongs to another booking")
            payment_id = prior["id"]
        else:
            if booking["status"] != "PENDING" or one(
                cur,
                """SELECT id FROM payments WHERE reservation_id=%s
                   AND status IN ('PENDING','UNKNOWN','SUCCESS')""",
                (reservation_id,),
            ):
                raise Problem(
                    409,
                    "PAYMENT_BLOCKED",
                    "Check the existing booking and payment status",
                )
            amount = booking["total_amount"]
            cur.execute(
                """INSERT INTO payments(reservation_id,amount,idempotency_key)
                   VALUES(%s,%s,%s)""",
                (reservation_id, amount, key),
            )
            payment_id = cur.lastrowid
    if prior:
        log_event(
            "payment_replayed",
            reservation_id=reservation_id,
            payment_id=payment_id,
        )
        return outcome(reservation_id, payment_id)
    log_event(
        "payment_initiated",
        reservation_id=reservation_id,
        payment_id=payment_id,
    )
    result = gateway.charge(key, amount)
    return finalize(reservation_id, payment_id, result)


def finalize(reservation_id, payment_id, result):
    ids = {"reservation_id": reservation_id, "payment_id": payment_id}
    if not result:
        state = "UNKNOWN"
    elif result["status"] == "SUCCESS":
        state = "SUCCESS"
    else:
        state = "FAILED"

    log_event(
        "gateway_response", "INFO" if state == "SUCCESS" else "WARNING", state, **ids
    )
    with transaction(**ids) as cur:
        booking = find(cur, reservation_id, True)
        payment = one(
            cur, "SELECT * FROM payments WHERE id=%s FOR UPDATE", (payment_id,)
        )
        changed = payment["status"] in ("PENDING", "UNKNOWN")
        if changed:
            if state == "SUCCESS":
                if (
                    booking["status"] != "PENDING"
                    or result["amount"] != booking["total_amount"]
                ):
                    raise Problem(409, "CONFLICT", "Payment does not match booking")
                cur.execute(
                    "UPDATE reservations SET status='CONFIRMED' WHERE id=%s",
                    (reservation_id,),
                )
            cur.execute(
                """UPDATE payments SET status=%s,gateway_txn_id=%s,paid_at=%s
                   WHERE id=%s""",
                (
                    state,
                    result["gateway_ref"] if result else None,
                    result["created_at"] if state == "SUCCESS" else None,
                    payment_id,
                ),
            )
    if changed:
        log_event("payment_updated", message=state, **ids)
        if state == "SUCCESS":
            log_event("reservation_updated", message="CONFIRMED", **ids)
    return outcome(reservation_id, payment_id)


def verify(payment_id):
    with transaction() as cur:
        payment = one(cur, "SELECT * FROM payments WHERE id=%s", (payment_id,))
    if not payment:
        raise Problem(404, "PAYMENT_NOT_FOUND", "Payment not found")
    reservation_id = payment["reservation_id"]
    if payment["status"] in ("PENDING", "UNKNOWN"):
        result = gateway.lookup(payment["idempotency_key"])
        if result:
            return finalize(reservation_id, payment_id, result)
    return outcome(reservation_id, payment_id)


def verify_reservation(reservation_id):
    open_payments = [
        payment
        for payment in detail(reservation_id)["payments"]
        if payment["status"] in ("PENDING", "UNKNOWN")
    ]
    if not open_payments:
        raise Problem(409, "NO_OPEN_PAYMENT", "No unsettled payment to verify")
    for payment in open_payments:
        verify(payment["id"])


def refundable(arrival, now, paid, rate):
    cutoff = datetime.combine(arrival, time(14), IST) - timedelta(hours=48)
    return paid if now <= cutoff else max(0, paid - price(rate, 1))


def cancel(reservation_id):
    ids = {"reservation_id": reservation_id}
    amount = 0
    with transaction(**ids) as cur:
        booking = find(cur, reservation_id, True)
        if booking["status"] not in ("PENDING", "CONFIRMED"):
            raise Problem(
                409, "RESERVATION_NOT_CANCELLABLE", "Booking cannot be cancelled"
            )
        payment = one(
            cur,
            """SELECT * FROM payments WHERE reservation_id=%s
               AND status IN ('PENDING','UNKNOWN','SUCCESS')""",
            (reservation_id,),
        )
        if payment:
            if payment["status"] != "SUCCESS":
                raise Problem(409, "UNSETTLED", "Verify payment before cancellation")
            now = one(cur, "SELECT UTC_TIMESTAMP() AS moment")["moment"]
            amount = refundable(
                booking["check_in"],
                now.replace(tzinfo=UTC),
                payment["amount"],
                booking["nightly_rate"],
            )
            if amount:
                cur.execute(
                    """INSERT INTO refunds(reservation_id,payment_id,amount,reason)
                       VALUES(%s,%s,%s,'Cancellation')""",
                    (reservation_id, payment["id"], amount),
                )
                ids.update(payment_id=payment["id"], refund_id=cur.lastrowid)
        cur.execute(
            """UPDATE reservations SET status='CANCELLED',cancelled_at=UTC_TIMESTAMP()
               WHERE id=%s""",
            (reservation_id,),
        )
    log_event("reservation_updated", message="CANCELLED", **ids)
    if amount:
        log_event("refund_initiated", **ids)
        result = gateway.refund(f"refund-{ids['refund_id']}", amount)
        status = "SUCCESS" if result["status"] == "SUCCESS" else "FAILED"
        log_event("gateway_response", message=result["status"], **ids)
        with transaction(**ids) as cur:
            cur.execute(
                """UPDATE refunds SET status=%s,gateway_refund_id=%s,
                   processed_at=UTC_TIMESTAMP() WHERE id=%s""",
                (status, result["gateway_ref"], ids["refund_id"]),
            )
        log_event(
            "refund_result", "INFO" if status == "SUCCESS" else "ERROR", status, **ids
        )
    return {"reservation": detail(reservation_id)}
