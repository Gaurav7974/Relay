import json
import os
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

MAX_LINES = 10000

SEARCH_FIELDS = (
    "request_id",
    "event",
    "path",
    "reservation_id",
    "payment_id",
    "message",
    "error_code",
    "method",
    "http_status",
)


def read_events():
    path = Path(os.getenv("LOG_FILE", "logs/app.log"))
    if os.getenv("LOG_TARGET") == "stdout" or not path.is_file():
        return [], "File logging is unavailable. Select file or both in LOG_TARGET."

    events = []
    skipped = 0
    with path.open(encoding="utf8", errors="replace") as source:
        lines = deque(enumerate(source, 1), maxlen=MAX_LINES)

    for line, text in lines:
        try:
            entry = json.loads(text)
        except (ValueError, TypeError):
            skipped += 1
            continue

        if not isinstance(entry, dict) or not all(
            isinstance(entry.get(key), str)
            for key in ("ts", "event", "level", "request_id")
        ):
            skipped += 1
            continue

        if entry["event"] == "request_end" and not (
            isinstance(entry.get("http_status"), int)
            and isinstance(entry.get("duration_ms"), (float, int))
            and isinstance(entry.get("path"), str)
        ):
            skipped += 1
            continue

        entry["timestamp"] = datetime.fromisoformat(entry["ts"]).astimezone(UTC)
        entry["line"] = line
        events.append(entry)

    note = (
        f"Latest {len(lines):,} file lines · {skipped} unreadable or outside requests"
        " · UTC"
    )
    return events, note


def matches(row, q):
    return any(
        q.casefold() in str(row.get(key, "")).casefold() for key in SEARCH_FIELDS
    )


def p95(values):
    ordered = sorted(values)
    return ordered[(95 * len(ordered) - 1) // 100] if ordered else None
