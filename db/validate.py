from app.db import rows
from app.services.reservations import price


def validate():
    stays = rows("SELECT * FROM reservations WHERE id<=50000 ORDER BY room_id,check_in")
    assert len(stays) == 50000
    charges = {
        r["reservation_id"]: r
        for r in rows("SELECT * FROM payments WHERE reservation_id<=50000")
    }
    refunds = {
        r["reservation_id"]: r
        for r in rows("SELECT * FROM refunds WHERE reservation_id<=50000")
    }
    ledger = {r["gateway_ref"]: r for r in rows("SELECT * FROM gateway_transactions")}
    last = {}
    for booking in stays:
        nights = (booking["check_out"] - booking["check_in"]).days
        assert nights > 0 and booking["total_amount"] == price(
            booking["nightly_rate"], nights
        )
        room = booking["room_id"]
        assert room not in last or last[room] <= booking["check_in"]
        last[room] = booking["check_out"]
        payment = charges.get(booking["id"])
        if payment:
            settlement = ledger[payment["gateway_txn_id"]]
            assert settlement["type"] == "CHARGE"
            assert settlement["amount"] == payment["amount"] == booking["total_amount"]
            assert settlement["status"] == (
                "SUCCESS" if payment["status"] == "SUCCESS" else "DECLINED"
            )
        if booking["status"] == "PENDING":
            assert not payment or payment["status"] == "FAILED"
        else:
            assert payment["status"] == "SUCCESS"
        refund = refunds.get(booking["id"])
        if booking["status"] == "CANCELLED":
            assert refund["payment_id"] == payment["id"]
            record = ledger[refund["gateway_refund_id"]]
            assert (
                record["status"] == refund["status"] == "SUCCESS"
                and record["type"] == "REFUND"
            )
            assert record["amount"] == refund["amount"] == payment["amount"]
        else:
            assert not refund
    print(
        f"Validated {len(stays)} seed stays, {len(charges)} attempts, "
        f"{len(refunds)} refunds"
    )


if __name__ == "__main__":
    validate()
