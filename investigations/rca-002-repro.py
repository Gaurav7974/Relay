# Reproduces the duplicate payment complaint against disposable data.
# Run inside the application container:
#     python investigations/rca-002-repro.py http://127.0.0.1:8000
# Every scenario creates its own guest and booking, so the run is repeatable.

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
TAG = (
    sys.argv[2]
    if len(sys.argv) > 2
    else "rca002-" + datetime.now(UTC).strftime("%H%M%S")
)


def make_booking(client, tag):
    guest = client.post(
        "/api/guests",
        json={
            "first_name": "Probe",
            "last_name": tag,
            "email": f"{tag}@example.com",
            "phone": "7000000001",
        },
    ).json()
    rooms = client.get(
        "/api/rooms/availability",
        params={"check_in": "2031-03-01", "check_out": "2031-03-04"},
    ).json()["rooms"]
    booking = client.post(
        "/api/reservations",
        json={
            "guest_id": guest["id"],
            "room_id": rooms[0]["id"],
            "check_in": "2031-03-01",
            "check_out": "2031-03-04",
        },
    ).json()
    return booking


def charge(client, reservation_id, key, tag):
    return client.post(
        f"/api/reservations/{reservation_id}/payments",
        headers={"Idempotency-Key": key, "X-Request-ID": f"{tag}-{key[:8]}"},
    )


def report(name, result):
    print(f"\n--- {name}")
    print(json.dumps(result, indent=2, default=str)[:1200])


def scenario_replay(client):
    booking = make_booking(client, "replay")
    rid = booking["id"]
    first = charge(client, rid, f"{TAG}-replay-key", "replay")
    second = charge(client, rid, f"{TAG}-replay-key", "replay")
    report(
        "same key twice",
        {
            "booking": rid,
            "first": [first.status_code, first.json().get("payment", {}).get("id")],
            "second": [second.status_code, second.json().get("payment", {}).get("id")],
        },
    )
    return rid


def scenario_case_variant(client):
    booking = make_booking(client, "case")
    rid = booking["id"]
    lower = charge(client, rid, f"{TAG}-case-key", "case")
    upper = charge(client, rid, f"{TAG}-CASE-KEY", "case")
    report(
        "same key, different case",
        {
            "booking": rid,
            "lower": [lower.status_code, lower.json().get("payment", {}).get("id")],
            "upper": [upper.status_code, upper.json().get("payment", {}).get("id")],
            "upper_error": upper.json().get("error"),
        },
    )
    return rid


def scenario_concurrent_same_key(client):
    booking = make_booking(client, "race")
    rid = booking["id"]
    key = f"{TAG}-race-key"

    def send(number):
        with httpx.Client(base_url=BASE, timeout=30) as worker:
            return charge(worker, rid, key, "race").status_code, number

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(send, range(6)))
    report("six concurrent requests, one key", {"booking": rid, "results": results})
    return rid


def scenario_concurrent_different_keys(client):
    booking = make_booking(client, "multi")
    rid = booking["id"]

    def send(number):
        with httpx.Client(base_url=BASE, timeout=30) as worker:
            response = charge(worker, rid, f"{TAG}-multi-{number}", "multi")
            return response.status_code, number

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(send, range(4)))
    report("four concurrent requests, four keys", {"booking": rid, "results": results})
    return rid


def scenario_repeat_after_failure(client):
    booking = make_booking(client, "retry")
    rid = booking["id"]
    first = charge(client, rid, f"{TAG}-retry-1", "retry")
    second = charge(client, rid, f"{TAG}-retry-2", "retry")
    report(
        "second key after the first attempt",
        {
            "booking": rid,
            "first": [first.status_code, first.json().get("payment", {}).get("id")],
            "second": [second.status_code, second.json().get("payment", {}).get("id")],
            "second_error": second.json().get("error"),
        },
    )
    return rid


def main():
    with httpx.Client(base_url=BASE, timeout=30) as client:
        scenario_replay(client)
        scenario_case_variant(client)
        scenario_concurrent_same_key(client)
        scenario_concurrent_different_keys(client)
        scenario_repeat_after_failure(client)


if __name__ == "__main__":
    main()
