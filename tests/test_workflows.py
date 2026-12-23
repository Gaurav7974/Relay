from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.services import billing, reservations
from db.init import install


@pytest.fixture
def stay(monkeypatch):
    monkeypatch.setenv("DB_NAME", "harbor_test")
    monkeypatch.setenv("APP_MODE", "lab")
    monkeypatch.setenv("GATEWAY_MODE", "success")
    monkeypatch.setenv("GATEWAY_DELAY_MS", "0")
    install()
    with db.transaction() as cur:
        assert db.one(cur, "SELECT DATABASE() AS name")["name"] == "harbor_test"
        cur.execute(
            """INSERT INTO rooms(room_number,room_type,nightly_rate)
               VALUES(%s,'Single',1000)""",
            (uuid4().hex[:12],),
        )
        room = cur.lastrowid
        cur.execute(
            """INSERT INTO guests(first_name,last_name,email,phone)
               VALUES('Lab','Guest','lab@example.com','7000000001')"""
        )
        guest = cur.lastrowid
    start = reservations.today() + timedelta(days=10)
    return {
        "guest_id": guest,
        "room_id": room,
        "check_in": start.isoformat(),
        "check_out": (start + timedelta(days=3)).isoformat(),
    }


def race(path, **kwargs):
    ready = Barrier(2)

    def send(number):
        with TestClient(app) as client:
            ready.wait(timeout=5)
            return client.post(
                path,
                headers={
                    "X-Request-ID": f"race-{number}",
                    "Idempotency-Key": str(uuid4()),
                },
                **kwargs,
            )

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(send, [1, 2]))
    assert [r.headers["X-Request-ID"] for r in result] == ["race-1", "race-2"]
    return sorted(r.status_code for r in result)


def test_booking_race_and_boundary(stay):
    assert race("/api/reservations", json=stay) == [201, 409]
    stay.update(
        check_in=stay["check_out"],
        check_out=(reservations.today() + timedelta(days=15)).isoformat(),
    )
    assert TestClient(app).post("/api/reservations", json=stay).status_code == 201


def test_payment_race_and_cancel(stay, monkeypatch):
    client = TestClient(app)
    reservation_id = client.post("/api/reservations", json=stay).json()["id"]
    path = f"/api/reservations/{reservation_id}"
    assert client.post(path + "/check-in").status_code == 409
    monkeypatch.setenv("GATEWAY_DELAY_MS", "100")
    assert race(path + "/payments") == [200, 409]
    assert race(path + "/cancel") == [200, 409]
    booking = client.get(path).json()
    assert len(booking["payments"]) == len(booking["refunds"]) == 1
    assert booking["refunds"][0]["amount"] == 3360
    charges = db.rows(
        """SELECT g.id FROM gateway_transactions g
           JOIN payments p ON p.idempotency_key=g.idempotency_key
           WHERE p.reservation_id=%s AND g.type='CHARGE'""",
        (reservation_id,),
    )
    assert len(charges) == 1


def test_replay_and_transitions(stay):
    client = TestClient(app)
    reservation_id = client.post("/api/reservations", json=stay).json()["id"]
    path = f"/api/reservations/{reservation_id}"
    key = uuid4().hex
    headers = {"Idempotency-Key": key}
    original = client.post(path + "/payments", headers=headers)
    assert original.status_code == 200
    assert client.post(path + "/payments", headers=headers).json() == original.json()
    charges = db.rows(
        "SELECT id FROM gateway_transactions WHERE idempotency_key=%s", (key,)
    )
    assert len(charges) == 1
    assert client.post(path + "/check-in").status_code == 200
    assert client.post(path + "/check-out").status_code == 200
    assert client.post(path + "/cancel").status_code == 409


def test_timeout_verify(stay, monkeypatch):
    monkeypatch.setenv("GATEWAY_MODE", "timeout_after_charge")
    client = TestClient(app)
    reservation_id = client.post("/api/reservations", json=stay).json()["id"]
    path = f"/api/reservations/{reservation_id}"
    assert (
        client.post(
            path + "/payments", headers={"Idempotency-Key": uuid4().hex}
        ).status_code
        == 504
    )
    payment = client.get(path).json()["payments"][0]
    assert payment["status"] == "UNKNOWN"
    assert (
        client.post(
            path + "/payments", headers={"Idempotency-Key": uuid4().hex}
        ).status_code
        == 409
    )
    assert (
        client.post(f"/api/payments/{payment['id']}/verify").json()["payment"]["status"]
        == "SUCCESS"
    )


def test_money_and_cutoff():
    assert reservations.price("1099.99", 3) == Decimal("3695.97")
    for seconds, due in [(-1, 3360), (0, 3360), (1, 2240)]:
        now = datetime(2027, 1, 1, 8, 30, tzinfo=UTC) + timedelta(seconds=seconds)
        assert billing.refundable(date(2027, 1, 3), now, 3360, 1000) == due


def test_ist_day(stay):
    reservation_id = TestClient(app).post("/api/reservations", json=stay).json()["id"]
    with db.transaction() as cur:
        cur.execute(
            """INSERT INTO payments
               (reservation_id,amount,status,idempotency_key,paid_at)
               VALUES(%s,3360,'SUCCESS',%s,'2035-06-01 18:30:00')""",
            (reservation_id, uuid4().hex),
        )
    before = reservations.revenue(date(2035, 6, 2))["net_total"]
    with db.transaction() as cur:
        cur.execute(
            "UPDATE payments SET paid_at='2035-06-01 18:29:59' WHERE reservation_id=%s",
            (reservation_id,),
        )
    assert before - reservations.revenue(date(2035, 6, 2))["net_total"] == 3360


def test_operator_pages(stay):
    client = TestClient(app)
    for route in ("/", "/reservations", "/reservations/new", "/reports/daily-revenue"):
        response = client.get(route)
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] in response.text
    result = client.get("/reservations/999999999", headers={"Accept": "text/html"})
    assert result.status_code == 404
    assert result.headers["X-Request-ID"] in result.text
