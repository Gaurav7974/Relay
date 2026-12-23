import threading
import time
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.services import reservations
from db.init import install


@pytest.fixture
def room(monkeypatch):
    monkeypatch.setenv("DB_NAME", "harbor_test")
    monkeypatch.setenv("APP_MODE", "lab")
    monkeypatch.setenv("DB_LOCK_WAIT_SECONDS", "1")
    install()
    with db.transaction() as cur:
        cur.execute(
            """INSERT INTO rooms(room_number,room_type,nightly_rate)
               VALUES(%s,'Single',1000)""",
            (uuid4().hex[:12],),
        )
        room_id = cur.lastrowid
        cur.execute(
            """INSERT INTO guests(first_name,last_name,email,phone)
               VALUES('Lock','Guest',%s,'7000000004')""",
            (uuid4().hex + "@example.com",),
        )
        guest_id = cur.lastrowid
    return {"room_id": room_id, "guest_id": guest_id}


def hold_room_lock(room_id, release):
    connection = db.connect()
    cur = connection.cursor()
    cur.execute("START TRANSACTION")
    cur.execute("SELECT * FROM rooms WHERE id=%s FOR UPDATE", (room_id,))
    release.wait(120)
    connection.rollback()
    connection.close()


def locked_room(room):
    release = threading.Event()
    holder = threading.Thread(
        target=hold_room_lock, args=(room["room_id"], release), daemon=True
    )
    holder.start()
    time.sleep(1)
    return release, holder


def stay_dates():
    start = reservations.today() + timedelta(days=10)
    return start, start + timedelta(days=3)


def test_lock_wait_answers_with_a_retryable_conflict(room):
    release, holder = locked_room(room)
    check_in, check_out = stay_dates()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/reservations",
                json={
                    "guest_id": room["guest_id"],
                    "room_id": room["room_id"],
                    "check_in": check_in.isoformat(),
                    "check_out": check_out.isoformat(),
                },
            )
    finally:
        release.set()
        holder.join(timeout=60)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "BUSY"


def test_lock_wait_is_named_in_the_log(room, tmp_path):
    release, holder = locked_room(room)
    check_in, check_out = stay_dates()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/reservations",
                json={
                    "guest_id": room["guest_id"],
                    "room_id": room["room_id"],
                    "check_in": check_in.isoformat(),
                    "check_out": check_out.isoformat(),
                },
            )
    finally:
        release.set()
        holder.join(timeout=60)
    assert response.status_code == 409
    text = (tmp_path / "test.log").read_text(encoding="utf8")
    assert "DB_1205" in text
    assert "transaction_rollback" in text


def test_lock_wait_raises_a_busy_problem(room):
    release, holder = locked_room(room)
    check_in, check_out = stay_dates()
    try:
        with pytest.raises(db.Problem) as caught:
            reservations.book(
                guest_id=room["guest_id"],
                room_id=room["room_id"],
                check_in=check_in,
                check_out=check_out,
            )
    finally:
        release.set()
        holder.join(timeout=60)
    assert caught.value.status == 409
    assert caught.value.code == "BUSY"


def test_session_applies_the_lock_wait_timeout(room):
    with db.connect() as connection, connection.cursor() as cur:
        cur.execute("SHOW VARIABLES LIKE 'innodb_lock_wait_timeout'")
        assert cur.fetchone()["Value"] == "1"
