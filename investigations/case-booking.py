import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def post(path, payload):
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def get(path):
    with urllib.request.urlopen(BASE + path) as response:
        return json.load(response)


guest = post(
    "/api/guests",
    {
        "first_name": "Anita",
        "last_name": "Kulkarni",
        "email": "anita.kulkarni@example.com",
        "phone": "7000000005",
    },
)
rooms = get("/api/rooms/availability?check_in=2027-02-10&check_out=2027-02-13")["rooms"]
room = rooms[0]
booking = post(
    "/api/reservations",
    {
        "guest_id": guest["id"],
        "room_id": room["id"],
        "check_in": "2027-02-10",
        "check_out": "2027-02-13",
    },
)
print("guest_id", guest["id"])
print("room", room["id"], room["room_number"], room["room_type"], room["nightly_rate"])
print("booking_ref", booking["booking_ref"])
print("reservation_id", booking["id"])
print("total_amount", booking["total_amount"])
print("status", booking["status"])
