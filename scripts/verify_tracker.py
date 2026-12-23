import os
import sys
import zipfile
from datetime import UTC
from pathlib import Path

import pymysql
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / "tracker" / "sla_tracker.xlsx"
FIRST_ROW = 3
LAST_ROW = 23

sys.path.insert(0, str(ROOT))

STATE_NAMES = {
    "on_track": "on track",
    "at_risk": "at risk",
    "breached": "breached",
    "met": "met",
}


def load_environment():
    # Read the local .env so the script finds the same database as the app.
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def connect():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3323")),
        user="desk",
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "harbor"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        init_command="SET SESSION time_zone='+00:00'",
    )


def application_states(moment):
    # The state comes from the application code, not from a second copy of it.
    query = """SELECT t.ticket_ref,t.priority,t.status,t.created_at,t.first_response_at,
        t.resolved_at,t.closed_at FROM tickets t"""
    with connect() as connection, connection.cursor() as cur:
        cur.execute(query)
        rows = list(cur.fetchall())

    from app.services import sla

    result = {}
    for row in rows:
        computed = sla.compute(row, moment)
        result[row["ticket_ref"]] = (
            STATE_NAMES[computed["response_state"]],
            STATE_NAMES[computed["resolution_state"]],
        )
    return result


def reference_timestamp():
    book = load_workbook(WORKBOOK, data_only=True)
    value = book["SLA Targets"]["B2"].value
    if value is None:
        raise SystemExit("The reference timestamp on SLA Targets!B2 is empty")
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def workbook_values():
    book = load_workbook(WORKBOOK, data_only=True)
    sheet = book["Ticket Register"]
    values = {}
    for number in range(FIRST_ROW, LAST_ROW + 1):
        reference = sheet.cell(row=number, column=1).value
        if not reference:
            continue
        values[reference] = (
            sheet.cell(row=number, column=9).value,
            sheet.cell(row=number, column=10).value,
        )
    return values


def main():
    load_environment()
    if not WORKBOOK.exists():
        print("Workbook missing:", WORKBOOK)
        return 1

    names = zipfile.ZipFile(WORKBOOK).namelist()
    pivot_parts = [name for name in names if name.startswith("xl/pivotTables/")]
    cache_parts = [name for name in names if name.startswith("xl/pivotCache/")]
    print(
        "Pivot table parts:", len(pivot_parts), "pivot cache parts:", len(cache_parts)
    )

    formulas = load_workbook(WORKBOOK, data_only=False)
    sheet = formulas["Ticket Register"]
    count = 0
    for row in sheet.iter_rows(
        min_row=FIRST_ROW, max_row=LAST_ROW, min_col=7, max_col=10
    ):
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                count += 1
    print("Live formulas in the register:", count)
    print("Example:", sheet["G3"].value)

    cached = workbook_values()
    moment = reference_timestamp()
    print("Reference timestamp used for both sides:", moment.isoformat())
    application = application_states(moment)
    mismatches = []
    for reference, expected in application.items():
        found = cached.get(reference)
        if found is None:
            mismatches.append((reference, expected, "missing from the workbook"))
            continue
        pair = tuple((value or "").strip().lower() for value in found)
        if pair != expected:
            mismatches.append((reference, expected, pair))
    print("Tickets compared:", len(application))
    for reference, expected, found in mismatches:
        print("  MISMATCH", reference, "application", expected, "workbook", found)
    if mismatches:
        return 1
    print("Every workbook status matches the application for the same input")
    return 0


if __name__ == "__main__":
    sys.exit(main())
