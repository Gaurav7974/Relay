import json

from fastapi.testclient import TestClient

from app.main import app
from app.services.console import read_events


def test_demo_excludes_diagnostics_and_casework(monkeypatch):
    monkeypatch.setenv("APP_MODE", "demo")
    with TestClient(app) as client:
        for path in (
            "activity",
            "logs",
            "traces",
            "investigations",
            "payments",
            "payments/1",
        ):
            assert client.get("/" + path).status_code == 404


def test_log_filter_and_trace(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_MODE", "lab")
    with TestClient(app) as client:
        rid = "console-case-control"
        client.post("/api/reservations", json={}, headers={"X-Request-ID": rid})
        assert rid in client.get("/activity?code=4&method=POST").text
        assert rid not in client.get("/activity?code=2").text
        assert rid in client.get("/logs?level=WARNING").text
        trace = client.get("/traces", params={"rid": rid})
        assert trace.status_code == 200
        assert "VALIDATION_ERROR" in trace.text and "request_start" in trace.text
    path = tmp_path / "sample.log"
    path.write_text(
        "invalid\\n".replace("\\n", "\n")
        + json.dumps(
            {
                "ts": "2026-05-01T12:00:00Z",
                "event": "request_start",
                "request_id": "a",
                "level": "INFO",
            }
        )
    )
    monkeypatch.setenv("LOG_FILE", str(path))
    events, _ = read_events()
    assert len(events) == 1 and events[0]["line"] == 2
    monkeypatch.setenv("LOG_TARGET", "stdout")
    assert not read_events()[0]
