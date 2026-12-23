from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from db.init import install


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.setenv("DB_NAME", "harbor_test")
    monkeypatch.setenv("APP_MODE", "lab")
    install()
    with db.transaction() as cur:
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
        cur.execute(
            """INSERT INTO reservations
               (booking_ref,guest_id,room_id,check_in,check_out,nightly_rate,total_amount)
               VALUES(%s,%s,%s,'2030-01-01','2030-01-03',1000,2240)""",
            ("HD-" + uuid4().hex[:8].upper(), guest, room),
        )
        return {"reservation_id": cur.lastrowid}


def new_ticket(**fields):
    payload = {
        "title": "Payment was taken twice",
        "description": "The guest reports two charges for one booking.",
        "reporter": "Lab Guest",
        "category": "Payment",
        "priority": "P2",
    }
    payload.update(fields)
    return payload


def test_creation_records_the_opening_event(lab):
    client = TestClient(app)
    response = client.post(
        "/api/tickets", json=new_ticket(reservation_id=lab["reservation_id"])
    )
    assert response.status_code == 201
    ticket = response.json()
    assert ticket["ticket_ref"].startswith("TK-")
    assert ticket["status"] == "NEW"
    assert ticket["first_response_at"] is None
    assert [event["event_type"] for event in ticket["events"]] == ["created"]
    assert ticket["linked_reservation"]["id"] == lab["reservation_id"]
    assert ticket["sla"]["overall_state"] in ("on_track", "at_risk")


def test_work_note_records_the_first_response_and_keeps_history(lab):
    client = TestClient(app)
    ticket_id = client.post("/api/tickets", json=new_ticket()).json()["id"]
    response = client.post(
        f"/api/tickets/{ticket_id}/events",
        json={"author": "A. Rao", "note": "Called the guest and started the check"},
    )
    assert response.status_code == 200
    ticket = response.json()
    assert ticket["first_response_at"] is not None
    assert [event["event_type"] for event in ticket["events"]] == ["created", "note"]
    second = client.post(
        f"/api/tickets/{ticket_id}/events",
        json={"author": "A. Rao", "note": "Compared the payment rows with the gateway"},
    ).json()
    assert [event["event_type"] for event in second["events"]] == [
        "created",
        "note",
        "note",
    ]
    assert second["events"][0]["note"] == "Ticket raised"


def test_status_change_sets_the_resolution_timestamp(lab):
    client = TestClient(app)
    ticket_id = client.post("/api/tickets", json=new_ticket()).json()["id"]
    ticket = client.patch(
        f"/api/tickets/{ticket_id}", json={"status": "RESOLVED"}
    ).json()
    assert ticket["status"] == "RESOLVED"
    assert ticket["resolved_at"] is not None
    assert ticket["closed_at"] is None
    ticket = client.patch(f"/api/tickets/{ticket_id}", json={"status": "CLOSED"}).json()
    assert ticket["closed_at"] is not None
    types = [event["event_type"] for event in ticket["events"]]
    assert types.count("status_changed") == 2


def test_escalation_records_the_developer_note(lab):
    client = TestClient(app)
    ticket_id = client.post("/api/tickets", json=new_ticket()).json()["id"]
    ticket = client.post(
        f"/api/tickets/{ticket_id}/events",
        json={
            "author": "A. Rao",
            "note": "Escalated to engineering",
            "event_type": "escalation_note",
        },
    ).json()
    client.patch(f"/api/tickets/{ticket_id}", json={"status": "ESCALATED"})
    ticket = client.get(f"/api/tickets/{ticket_id}").json()
    assert ticket["status"] == "ESCALATED"
    assert "escalation_note" in [event["event_type"] for event in ticket["events"]]


def test_reopening_clears_the_finish_timestamps(lab):
    client = TestClient(app)
    ticket_id = client.post("/api/tickets", json=new_ticket()).json()["id"]
    client.patch(f"/api/tickets/{ticket_id}", json={"status": "RESOLVED"})
    ticket = client.patch(
        f"/api/tickets/{ticket_id}", json={"status": "IN_PROGRESS"}
    ).json()
    assert ticket["resolved_at"] is None
    assert "reopened" in [event["event_type"] for event in ticket["events"]]


def test_list_filters_by_priority_category_and_status(lab):
    client = TestClient(app)
    category = "Lab" + uuid4().hex[:6]
    client.post("/api/tickets", json=new_ticket(category=category, priority="P1"))
    client.post("/api/tickets", json=new_ticket(category=category, priority="P4"))
    client.post(
        "/api/tickets",
        json=new_ticket(category="Other" + uuid4().hex[:6], priority="P1"),
    )
    listed = client.get(
        "/api/tickets", params={"priority": "P1", "category": category}
    ).json()
    assert listed["total"] == 1
    assert listed["items"][0]["priority"] == "P1"
    assert listed["items"][0]["category"] == category
    assert all("sla" in item for item in listed["items"])


def test_validation_and_missing_records(lab):
    client = TestClient(app)
    assert client.post("/api/tickets", json=new_ticket(title="")).status_code == 400
    assert (
        client.post("/api/tickets", json=new_ticket(priority="P9")).status_code == 400
    )
    assert client.post("/api/tickets", json=new_ticket(category="")).status_code == 400
    assert (
        client.post(
            "/api/tickets", json=new_ticket(reservation_id=999999999)
        ).status_code
        == 400
    )
    assert client.get("/api/tickets/999999999").status_code == 404
    assert client.get("/api/tickets", params={"priority": "P9"}).status_code == 400
    assert client.get("/api/tickets", params={"status": "NOPE"}).status_code == 400


def test_operator_ticket_pages(lab):
    client = TestClient(app)
    ticket_id = client.post("/api/tickets", json=new_ticket()).json()["id"]
    for route in ("/tickets", "/tickets/new", f"/tickets/{ticket_id}"):
        response = client.get(route)
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] in response.text
    page = client.get(f"/tickets/{ticket_id}").text
    assert "SLA deadlines" in page
    assert "Activity timeline" in page
    missing = client.get("/tickets/999999999", headers={"Accept": "text/html"})
    assert missing.status_code == 404


def test_demo_mode_refuses_writes(monkeypatch, lab):
    monkeypatch.setenv("APP_MODE", "demo")
    client = TestClient(app)
    response = client.post("/api/tickets", json=new_ticket())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "READ_ONLY"
