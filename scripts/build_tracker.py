import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import pymysql
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "tracker" / "sla_tracker.xlsx"

FIRST_ROW = 3
LAST_ROW = 23
TARGET_FIRST = 6
TARGET_LAST = 9

HEADERS = [
    "Ticket ID",
    "Category",
    "Priority",
    "Created (UTC)",
    "First response (UTC)",
    "Resolution (UTC)",
    "Response due (UTC)",
    "Resolution due (UTC)",
    "Response SLA status",
    "Resolution SLA status",
    "Owner",
    "Ticket status",
    "Data source",
]
WIDTHS = [14, 16, 10, 19, 19, 19, 19, 21, 20, 21, 14, 20, 34]

# SQL Incident Investigation and API & Log Diagnostics cases are listed but
# have no outcome yet. RCA-001 is read from the tickets table like every other
# ticket.
CASE_ROWS = [
    {
        "reference": "INC-001",
        "category": "Payment",
        "priority": "P1",
        "subject": "Guest was charged twice for one booking",
        "source": "SQL Incident Investigation case · not raised",
    },
    {
        "reference": "INC-002",
        "category": "Payment",
        "priority": "P1",
        "subject": "Money was deducted but the booking is pending",
        "source": "SQL Incident Investigation case · not raised",
    },
    {
        "reference": "INC-003",
        "category": "Booking",
        "priority": "P1",
        "subject": "Two guests were given the same room",
        "source": "SQL Incident Investigation case · not raised",
    },
    {
        "reference": "INC-004",
        "category": "Refund",
        "priority": "P2",
        "subject": "Refund was smaller than expected",
        "source": "SQL Incident Investigation case · not raised",
    },
    {
        "reference": "INC-005",
        "category": "Reporting",
        "priority": "P2",
        "subject": "Revenue report does not match the gateway total",
        "source": "SQL Incident Investigation case · not raised",
    },
    {
        "reference": "PERF-001",
        "category": "Reporting",
        "priority": "P3",
        "subject": "Reservation search is slow at reception",
        "source": "SQL Incident Investigation case · not raised",
    },
    {
        "reference": "RCA-002",
        "category": "Payment",
        "priority": "P2",
        "subject": "Duplicate payment request",
        "source": "API & Log Diagnostics case · not raised",
    },
    {
        "reference": "RCA-003",
        "category": "Payment",
        "priority": "P1",
        "subject": "Gateway charged but the response was lost",
        "source": "API & Log Diagnostics case · not raised",
    },
]

# Real cases rather than practice data; the source column tells them apart.
CASE_SOURCE = {
    "RCA-001": (
        "API & Log Diagnostics case · investigated in "
        "Support Ticket & SLA Management · "
        "Database timeout during the booking update"
    ),
}

PRIORITY_MEANING = {
    "P1": "Operations blocked or money at risk for many guests",
    "P2": "Major function broken for some guests",
    "P3": "Limited impact, a workaround exists",
    "P4": "Minor or cosmetic",
}

INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
INPUT_FONT = Font(color="0000FF")
FORMULA_FONT = Font(color="000000")
HEADER_FILL = PatternFill("solid", fgColor="1F3B63")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(bold=True, size=14)
THIN = Side(style="thin", color="D6DCE5")
BORDER = Border(bottom=THIN)

INSTRUCTIONS = """
What this is
A practice tracker for the Support Ticket & SLA Management ticket workflow.
It reads the same ticket rows that the Support Ticket & SLA Management
application stores, and every derived cell is a formula, so an edit in the
register moves the deadlines, the statuses and the summary immediately.

Sheets
Ticket Register   One row per ticket. Columns A to F and K to M are inputs.
                  G to J are formulas.
SLA Targets      The priority table, the reference timestamp and the at-risk
                 threshold.
Summary          Counts built with COUNTIFS over the Ticket Register.
Pivot Analysis   Two Excel pivot tables over the Ticket Register.
Instructions     This sheet.

Editable input cells (yellow fill, blue text)
SLA Targets!B2   As of (UTC). The reference timestamp used for open tickets.
                 Change it and the statuses, the summary and the pivot tables
                 recalculate. Set it once before a demonstration so the numbers
                 are reproducible.
SLA Targets!B3   At risk threshold. The application uses a fixed 75%, so leave
                 this at 0.75 if you want the workbook and the application to
                 agree.
SLA Targets!B6:C9   First response and resolution minutes per priority.
Ticket Register  Owner, ticket status and the timestamps in columns D to F are
                 yours to edit.

How the status is calculated
Response due = created + the first response target for the priority.
Resolution due = created + the resolution target for the priority.
Met         the answer was recorded on or before the due time.
Breached    the target has passed, or a finished ticket has no matching
            timestamp.
At risk     the clock has passed 75% of the target and the answer is still
            outstanding.
On track    the clock is below 75% of the target.
The clock is calendar time. It starts when the ticket is created and never
pauses.

Where the rows come from
Rows marked Synthetic practice ticket are generated by db/seed.py. They are
practice data.
Rows marked API & Log Diagnostics case and investigated in
Support Ticket & SLA Management are real cases. RCA-001 was investigated,
fixed and released there, so its row carries the real dates, owner and status
from the tickets table.
Rows marked SQL Incident Investigation case and API & Log Diagnostics case
are worksheets from the earlier projects. No outcome is written for them
because those investigations are not finished.

Verification
python scripts/verify_tracker.py recalculates the workbook, compares every
status with the application for the same ticket and prints the result. Rebuild
with python scripts/build_tracker.py.

Limits
This tracker is a practice artefact for a simulated lab. It is not a production
report and it carries no service level performance of any real business.
"""


def naive_utc(value):
    # Excel cells hold a wall clock time without a zone, so use plain UTC.
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value


def load_environment():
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


def practice_tickets():
    query = """SELECT t.ticket_ref,t.category,t.priority,t.status,t.owner,t.created_at,
        t.first_response_at,t.resolved_at,t.closed_at
        FROM tickets t ORDER BY t.priority, t.created_at"""
    with connect() as connection, connection.cursor() as cur:
        cur.execute(query)
        return list(cur.fetchall())


def register_rows(tickets):
    rows = []
    for ticket in tickets:
        rows.append(
            {
                "id": ticket["ticket_ref"],
                "category": ticket["category"],
                "priority": ticket["priority"],
                "created": ticket["created_at"],
                "response": ticket["first_response_at"],
                "resolution": ticket["resolved_at"] or ticket["closed_at"],
                "owner": ticket["owner"],
                "status": ticket["status"],
                "source": CASE_SOURCE.get(
                    ticket["ticket_ref"], "Synthetic practice ticket"
                ),
            }
        )
    for case in CASE_ROWS:
        rows.append(
            {
                "id": case["reference"],
                "category": case["category"],
                "priority": case["priority"],
                "created": None,
                "response": None,
                "resolution": None,
                "owner": "Unassigned",
                "status": "Not raised",
                "source": case["source"] + " · " + case["subject"],
            }
        )
    return rows


def due_formula(number, targets, minutes_range):
    return (
        f'=IF($D{number}="","",$D{number}'
        f"+_xlfn.XLOOKUP($C{number},{targets},{minutes_range})/1440)"
    )


def response_status_formula(number, targets, response_minutes):
    return (
        f'=IF(OR($D{number}="",$L{number}="Not raised"),"",'
        f'IF($E{number}<>"",IF($E{number}<=$G{number},"Met","Breached"),'
        f'IF(OR($L{number}="RESOLVED",$L{number}="CLOSED"),"Breached",'
        f'IF(AsOf>$G{number},"Breached",'
        f"IF(AsOf>=$D{number}+AtRiskRatio*_xlfn.XLOOKUP($C{number},"
        f'{targets},{response_minutes})/1440,"At risk","On track")))))'
    )


def resolution_status_formula(number, targets, resolution_minutes):
    return (
        f'=IF(OR($D{number}="",$L{number}="Not raised"),"",'
        f'IF($F{number}<>"",IF($F{number}<=$H{number},"Met","Breached"),'
        f'IF(OR($L{number}="RESOLVED",$L{number}="CLOSED"),"Breached",'
        f'IF(AsOf>$H{number},"Breached",'
        f"IF(AsOf>=$D{number}+AtRiskRatio*_xlfn.XLOOKUP($C{number},"
        f'{targets},{resolution_minutes})/1440,"At risk","On track")))))'
    )


def build_register(sheet, rows):
    sheet["A1"] = "Support Ticket & SLA Management · SLA tracker"
    sheet["B1"] = "Practice tracker · every derived cell is a formula"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = "Ticket ID"
    for index, header in enumerate(HEADERS):
        cell = sheet.cell(row=2, column=index + 1, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[2].height = 30

    targets = f"'SLA Targets'!$A${TARGET_FIRST}:$A${TARGET_LAST}"
    response_minutes = f"'SLA Targets'!$B${TARGET_FIRST}:$B${TARGET_LAST}"
    resolution_minutes = f"'SLA Targets'!$C${TARGET_FIRST}:$C${TARGET_LAST}"

    for offset, row in enumerate(rows):
        number = FIRST_ROW + offset
        sheet.cell(row=number, column=1, value=row["id"])
        sheet.cell(row=number, column=2, value=row["category"])
        sheet.cell(row=number, column=3, value=row["priority"])
        sheet.cell(row=number, column=4, value=naive_utc(row["created"]))
        sheet.cell(row=number, column=5, value=naive_utc(row["response"]))
        sheet.cell(row=number, column=6, value=naive_utc(row["resolution"]))
        sheet.cell(
            row=number,
            column=7,
            value=due_formula(number, targets, response_minutes),
        )
        sheet.cell(
            row=number,
            column=8,
            value=due_formula(number, targets, resolution_minutes),
        )
        sheet.cell(
            row=number,
            column=9,
            value=response_status_formula(number, targets, response_minutes),
        )
        sheet.cell(
            row=number,
            column=10,
            value=resolution_status_formula(number, targets, resolution_minutes),
        )
        sheet.cell(row=number, column=11, value=row["owner"]).font = INPUT_FONT
        sheet.cell(row=number, column=12, value=row["status"])
        sheet.cell(row=number, column=13, value=row["source"])
        for column in range(1, 14):
            sheet.cell(row=number, column=column).border = BORDER

    for number in range(FIRST_ROW, LAST_ROW + 1):
        for column in (4, 5, 6, 7, 8):
            sheet.cell(row=number, column=column).number_format = "yyyy-mm-dd hh:mm"
        for column in (7, 8, 9, 10):
            sheet.cell(row=number, column=column).font = FORMULA_FONT
    for index, width in enumerate(WIDTHS):
        sheet.column_dimensions[get_column_letter(index + 1)].width = width
    sheet.freeze_panes = "A3"
    sheet.auto_filter.ref = f"A2:M{LAST_ROW}"

    priority_rule = DataValidation(
        type="list", formula1='"P1,P2,P3,P4"', allow_blank=True, showDropDown=False
    )
    status_rule = DataValidation(
        type="list",
        formula1='"NEW,IN_PROGRESS,WAITING_ON_CUSTOMER,ESCALATED,RESOLVED,CLOSED,Not raised"',  # noqa: E501
        allow_blank=True,
        showDropDown=False,
    )
    sheet.add_data_validation(priority_rule)
    sheet.add_data_validation(status_rule)
    priority_rule.add(f"C{FIRST_ROW}:C{LAST_ROW}")
    status_rule.add(f"L{FIRST_ROW}:L{LAST_ROW}")

    for column in ("I", "J"):
        area = f"{column}{FIRST_ROW}:{column}{LAST_ROW}"
        sheet.conditional_formatting.add(
            area,
            CellIsRule(
                operator="equal",
                formula=['"Breached"'],
                fill=PatternFill("solid", fgColor="FFC7CE"),
                font=Font(color="9C0006"),
            ),
        )
        sheet.conditional_formatting.add(
            area,
            CellIsRule(
                operator="equal",
                formula=['"At risk"'],
                fill=PatternFill("solid", fgColor="FFEB9C"),
                font=Font(color="9C6500"),
            ),
        )
        sheet.conditional_formatting.add(
            area,
            CellIsRule(
                operator="equal",
                formula=['"Met"'],
                fill=PatternFill("solid", fgColor="C6EFCE"),
                font=Font(color="006100"),
            ),
        )
    for value, colour, text in (
        ("P1", "FFC7CE", "9C0006"),
        ("P2", "FFD9B3", "97451B"),
        ("P3", "D9E1F2", "1F3B63"),
    ):
        sheet.conditional_formatting.add(
            f"C{FIRST_ROW}:C{LAST_ROW}",
            CellIsRule(
                operator="equal",
                formula=[f'"{value}"'],
                fill=PatternFill("solid", fgColor=colour),
                font=Font(color=text),
            ),
        )
    return sheet


def build_targets(sheet):
    sheet["A1"] = "SLA targets"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = "As of (UTC)"
    as_of = sheet["B2"]
    as_of.value = naive_utc(datetime.now(UTC).replace(microsecond=0))
    as_of.number_format = "yyyy-mm-dd hh:mm"
    as_of.fill = INPUT_FILL
    as_of.font = INPUT_FONT
    sheet["A3"] = "At risk threshold (share of the target)"
    ratio = sheet["B3"]
    ratio.value = 0.75
    ratio.fill = INPUT_FILL
    ratio.font = INPUT_FONT
    headers = [
        "Priority",
        "First response (min)",
        "Resolution (min)",
        "First response target",
        "Resolution target",
        "Meaning",
    ]
    for index, header in enumerate(headers):
        cell = sheet.cell(row=5, column=index + 1, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for offset, (priority, response, resolution) in enumerate(
        (("P1", 15, 240), ("P2", 30, 480), ("P3", 240, 4320), ("P4", 1440, 7200))
    ):
        number = TARGET_FIRST + offset
        sheet.cell(row=number, column=1, value=priority).font = Font(bold=True)
        for column, value in ((2, response), (3, resolution)):
            cell = sheet.cell(row=number, column=column, value=value)
            cell.fill = INPUT_FILL
            cell.font = INPUT_FONT
        sheet.cell(row=number, column=4, value=f'=B{number}&" minutes"')
        sheet.cell(row=number, column=5, value=f'=C{number}&" minutes"')
        sheet.cell(row=number, column=6, value=PRIORITY_MEANING[priority])
    for column, width in zip("ABCDEF", (26, 22, 20, 22, 22, 52), strict=True):
        sheet.column_dimensions[column].width = width
    sheet["A11"] = (
        "Calendar time. The clock starts when the ticket is created and never pauses."
    )
    sheet["A12"] = (
        "The application uses a fixed 75% at-risk threshold; "
        "the cell above only changes this workbook."
    )
    return sheet


def build_summary(sheet):
    sheet["A1"] = "SLA summary"
    sheet["A1"].font = TITLE_FONT
    sheet["A3"] = "Volume"
    for index, header in enumerate(["Measure", "Value"]):
        cell = sheet.cell(row=4, column=index + 1, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    source = f"'Ticket Register'!$M${FIRST_ROW}:$M${LAST_ROW}"
    status = f"'Ticket Register'!$L${FIRST_ROW}:$L${LAST_ROW}"
    priority = f"'Ticket Register'!$C${FIRST_ROW}:$C${LAST_ROW}"
    response_state = f"'Ticket Register'!$I${FIRST_ROW}:$I${LAST_ROW}"
    resolution_state = f"'Ticket Register'!$J${FIRST_ROW}:$J${LAST_ROW}"
    measured = [
        (
            "Practice tickets in the register",
            f'=COUNTIF({source},"Synthetic practice ticket")',
        ),
        ("Case references not raised", f'=COUNTIF({source},"*not raised*")'),
        (
            "Case references investigated",
            f'=COUNTIF({source},"*investigated*")',
        ),
        (
            "Open practice tickets",
            f'=COUNTIFS({source},"Synthetic practice ticket",{status},"<>RESOLVED",'
            f'{status},"<>CLOSED")',
        ),
        ("First response met", f'=COUNTIF({response_state},"Met")'),
        ("First response breached", f'=COUNTIF({response_state},"Breached")'),
        ("First response at risk", f'=COUNTIF({response_state},"At risk")'),
        ("Resolution met", f'=COUNTIF({resolution_state},"Met")'),
        ("Resolution breached", f'=COUNTIF({resolution_state},"Breached")'),
        ("Resolution at risk", f'=COUNTIF({resolution_state},"At risk")'),
    ]
    for offset, (label, formula) in enumerate(measured):
        number = 5 + offset
        sheet.cell(row=number, column=1, value=label)
        sheet.cell(row=number, column=2, value=formula).font = FORMULA_FONT

    sheet["A16"] = "By priority"
    sheet["A16"].font = Font(bold=True)
    groups = ["", "First response", "", "", "Resolution", "", "", "All"]
    states = [
        "Priority",
        "Breached",
        "At risk",
        "Met",
        "Breached",
        "At risk",
        "Met",
        "Tickets",
    ]
    for index, header in enumerate(groups):
        cell = sheet.cell(row=17, column=index + 1, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for index, header in enumerate(states):
        cell = sheet.cell(row=18, column=index + 1, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for offset, priority_value in enumerate(("P1", "P2", "P3", "P4")):
        number = 19 + offset
        sheet.cell(row=number, column=1, value=priority_value).font = Font(bold=True)
        for column in (2, 3, 4):
            sheet.cell(
                row=number,
                column=column,
                value=(
                    f"=COUNTIFS({priority},$A{number},{response_state},"
                    f"{get_column_letter(column)}$18)"
                ),
            ).font = FORMULA_FONT
        for column in (5, 6, 7):
            sheet.cell(
                row=number,
                column=column,
                value=(
                    f"=COUNTIFS({priority},$A{number},{resolution_state},"
                    f"{get_column_letter(column)}$18)"
                ),
            ).font = FORMULA_FONT
        sheet.cell(
            row=number, column=8, value=f"=COUNTIFS({priority},$A{number})"
        ).font = FORMULA_FONT
    sheet["A24"] = (
        "Counts use COUNTIFS over the Ticket Register, so they follow every edit "
        "made there."
    )
    for column, width in zip("ABCDEFGH", (26, 16, 14, 12, 16, 14, 12, 12), strict=True):
        sheet.column_dimensions[column].width = width
    return sheet


def build_pivot_sheet(sheet):
    sheet["A1"] = "Pivot analysis"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = "Both tables are real Excel pivot tables over the Ticket Register."
    sheet["A3"] = "Tickets by priority and ticket status"
    sheet["A21"] = "Tickets by category and SLA status"
    sheet.column_dimensions["A"].width = 26
    for column in "BCDEFGH":
        sheet.column_dimensions[column].width = 18
    return sheet


def build_instructions(sheet):
    sheet["A1"] = "How to use this tracker"
    sheet["A1"].font = TITLE_FONT
    for offset, line in enumerate(INSTRUCTIONS.splitlines()):
        cell = sheet.cell(row=3 + offset, column=1, value=line)
        if (
            line
            and not line.startswith(" ")
            and line.endswith(
                (
                    "s",
                    "cell",
                    "table",
                    "tracker",
                    "Register",
                    "Targets",
                    "Summary",
                    "Analysis",
                    "Instructions",
                )
            )
        ):
            cell.font = Font(bold=True)
    sheet.column_dimensions["A"].width = 120
    return sheet


def main():
    load_environment()
    tickets = practice_tickets()
    if not tickets:
        print("No tickets in the database. Run python -m db.seed first.")
        return 1
    rows = register_rows(tickets)
    if FIRST_ROW + len(rows) - 1 > LAST_ROW:
        print(
            f"Register capacity is {LAST_ROW} rows, need {len(rows)}. Raise LAST_ROW."
        )
        return 1

    book = Workbook()
    register = book.active
    register.title = "Ticket Register"
    build_register(register, rows)
    build_targets(book.create_sheet("SLA Targets"))
    build_summary(book.create_sheet("Summary"))
    build_pivot_sheet(book.create_sheet("Pivot Analysis"))
    build_instructions(book.create_sheet("Instructions"))

    book.defined_names["AsOf"] = DefinedName("AsOf", attr_text="'SLA Targets'!$B$2")
    book.defined_names["AtRiskRatio"] = DefinedName(
        "AtRiskRatio", attr_text="'SLA Targets'!$B$3"
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    book.save(OUTPUT)
    print("Wrote", OUTPUT, "with", len(rows), "register rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
