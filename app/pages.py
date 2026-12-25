from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from . import db
from .contracts import Guest, demo
from .logging_setup import request_id_var
from .services import billing, console
from .services import diagnostics as traces
from .services import reservations as stays
from .services import tickets as cases

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

NAV_GROUPS = [
    (
        "Workspace",
        [
            ("overview", "Overview", "/"),
            ("reservations", "Reservations", "/reservations"),
            ("tickets", "Tickets", "/tickets"),
            ("payments", "Payments", "/payments"),
            ("reports", "Revenue", "/reports/daily-revenue"),
        ],
    ),
    (
        "Diagnostics",
        [
            ("activity", "API activity", "/activity"),
            ("logs", "Log explorer", "/logs"),
            ("traces", "Request traces", "/traces"),
        ],
    ),
    ("Casework", [("investigations", "Investigations", "/investigations")]),
]

PAGE_DESCRIPTIONS = {
    "overview": "Stay activity, support SLA and payment performance",
    "reservations": "Find a guest, manage a stay or review its payment history",
    "tickets": "Support tickets with SLA deadlines and a full activity history",
    "payments": "Compare attempts, refunds and gateway settlement records",
    "reports": "Successful settlements by business date · IST",
    "activity": "Completed JSON API requests · UTC",
    "logs": "Structured application events · UTC",
    "traces": "Follow a request from receipt to response",
    "investigations": "Private worksheets saved in this browser",
}

SEARCH_SCOPES = [
    ("/reservations", "Reservations"),
    ("/tickets", "Tickets"),
    ("/payments", "Payments"),
    ("/activity", "API activity"),
    ("/logs", "Log explorer"),
    ("/traces", "Request traces"),
]

DEMO_SCOPES = SEARCH_SCOPES[:2]

CASE_IDS = ("RCA-001", "RCA-002", "RCA-003")

CASE_SECTIONS = [
    (
        "Intake",
        [
            "Reported complaint",
            "Business impact",
            "Environment",
            "Request identifiers",
        ],
    ),
    (
        "Observations",
        [
            "Timeline",
            "Observed evidence",
            "Relevant log references",
            "Relevant database evidence",
        ],
    ),
    (
        "Analysis",
        [
            "Confirmed facts",
            "Hypotheses",
            "Alternative explanations",
            "Reproduction steps",
            "Root cause",
        ],
    ),
    (
        "Follow-up",
        [
            "Workaround",
            "Permanent fix",
            "Escalation notes",
            "Customer communication",
            "Validation",
        ],
    ),
]


def page(request, title, **values):
    path = request.url.path
    active = path.split("/")[1] or "overview"
    is_demo = demo()

    def change(**params):
        kept = {key: value for key, value in params.items() if value}
        dropped = [key for key in params if key not in kept]
        url = request.url.remove_query_params(dropped) if dropped else request.url
        return url.include_query_params(**kept).query

    return templates.TemplateResponse(
        request,
        "desk.html",
        {
            "title": title,
            "active": active,
            "change": change,
            "offset": values.pop("page_number", 1),
            "trace": request_id_var.get(),
            "demo": is_demo,
            "today": stays.today(),
            "nav": NAV_GROUPS,
            "description": PAGE_DESCRIPTIONS.get(active, ""),
            "scopes": DEMO_SCOPES if is_demo else SEARCH_SCOPES,
            "case_ids": CASE_IDS,
            "case_sections": CASE_SECTIONS,
            **values,
        },
    )


@router.get("/")
def overview(request: Request, days: int = 14, queue: str = "recent"):
    queues = {
        "recent": ("", None, "arrival"),
        "arrivals": ("CONFIRMED", stays.today(), "arrival"),
        "departures": ("CHECKED_IN", stays.today(), "departure"),
        "pending": ("PENDING", None, "arrival"),
    }
    if queue not in queues:
        queue = "recent"
    status, day, period = queues[queue]
    result = console.inventory("", status, day, day, period, "", 1)
    filters = f"status={status}&period={period}"
    if day:
        filters += f"&start={day}&end={day}"
    return page(
        request,
        "Operations overview",
        records=result["records"][:6],
        queue=queue,
        filters=filters,
        desk=cases.desk_summary(),
        pulse=None if demo() else console.api_pulse(),
        **console.overview(days if days in (7, 14, 30) else 14),
    )


@router.get("/reservations")
def index(
    request: Request,
    q: str = "",
    ref: str = "",
    last_name: str = "",
    status: str = "",
    start: str = "",
    end: str = "",
    period: str = "arrival",
    nights: str = "",
    offset: int = Query(1, ge=1, le=1000000),
):
    try:
        first = date.fromisoformat(start) if start else None
        last = date.fromisoformat(end) if end else None
    except ValueError:
        raise db.Problem(400, "INVALID_DATE", "Check the date range") from None
    q = (q or ref or last_name).strip()
    return page(
        request,
        "Reservations",
        q=q,
        status=status,
        start=start,
        end=end,
        period=period,
        nights=nights,
        page_number=offset,
        **console.inventory(q, status, first, last, period, nights, offset),
    )


@router.get("/reservations/new")
def new(request: Request, check_in: date | None = None, check_out: date | None = None):
    start = check_in or stays.today() + timedelta(days=7)
    if start.year >= 9999:
        raise db.Problem(400, "INVALID_DATE", "Choose an earlier arrival")
    end = check_out or start + timedelta(days=2)
    return page(
        request, "New booking", start=start, end=end, **stays.availability(start, end)
    )


@router.post("/reservations/new")
def create(
    first_name: str = Form(),
    last_name: str = Form(),
    email: str = Form(),
    phone: str = Form(),
    room_id: int = Form(),
    check_in: date = Form(),
    check_out: date = Form(),
):
    stays.stay_length(check_in, check_out)
    try:
        guest = Guest(
            first_name=first_name, last_name=last_name, email=email, phone=phone
        )
    except ValidationError:
        raise db.Problem(400, "VALIDATION_ERROR", "Check guest details") from None
    booking = stays.book(
        None, room_id, check_in, check_out, new_guest=guest.model_dump()
    )
    return booking_redirect(booking["id"])


def booking_redirect(reservation_id):
    return RedirectResponse(
        f"/reservations/{reservation_id}?action_id={request_id_var.get()}", 303
    )


@router.get("/reservations/{reservation_id}")
def show(request: Request, reservation_id: int, action_id: str = ""):
    booking = stays.detail(reservation_id)
    paid = sum(p["amount"] for p in booking["payments"] if p["status"] == "SUCCESS")
    return page(
        request,
        booking["booking_ref"],
        b=booking,
        action_id=action_id,
        estimate=billing.refundable(
            booking["check_in"],
            datetime.now(UTC),
            paid,
            booking["nightly_rate"],
        ),
        key=uuid4().hex,
        waiting=[
            p for p in booking["payments"] if p["status"] in ("PENDING", "UNKNOWN")
        ],
    )


@router.post("/reservations/{reservation_id}/{action}")
def update(reservation_id: int, action: str, key: str = Form("")):
    if action == "pay":
        billing.charge(reservation_id, key)
    elif action == "verify":
        billing.verify_reservation(reservation_id)
    elif action == "cancel":
        billing.cancel(reservation_id)
    elif action in ("check-in", "check-out"):
        stays.advance(
            reservation_id, "CHECKED_IN" if action == "check-in" else "CHECKED_OUT"
        )
    else:
        raise db.Problem(404, "NOT_FOUND", "Unknown action")
    return booking_redirect(reservation_id)


@router.get("/reports/daily-revenue")
def report(request: Request, date: date | None = None):
    day = date or stays.today()
    totals = stays.revenue(day, with_entries=True)
    return page(request, "Daily revenue", report=totals, entries=totals["entries"])


def ticket_form(request, values, warning=None, code=None):
    return page(
        request,
        "New ticket",
        warning=warning,
        code=code,
        categories=cases.SUGGESTED_CATEGORIES,
        priorities=cases.PRIORITIES,
        values=values,
    )


def ticket_screen(request, ticket, warning=None, code=None):
    return page(
        request,
        ticket["ticket_ref"],
        t=ticket,
        warning=warning,
        code=code,
        priorities=cases.PRIORITIES,
        statuses=cases.STATUSES,
    )


@router.get("/tickets")
def ticket_index(
    request: Request,
    q: str = "",
    priority: str = "",
    category: str = "",
    status: str = "",
    sla: str = "",
    offset: int = Query(1, ge=1, le=1000000),
):
    result = cases.list_tickets(
        priority=priority or None,
        category=category or None,
        status=status or None,
        sla_state=sla or None,
        q=q.strip() or None,
        page=offset,
        page_size=15,
    )
    return page(
        request,
        "Tickets",
        q=q,
        priority=priority,
        category=category,
        status=status,
        sla=sla,
        page_number=offset,
        records=result["items"],
        more=result["total"] > offset * 15,
        total=result["total"],
        categories=result["categories"],
        priorities=cases.PRIORITIES,
        statuses=cases.STATUSES,
        sla_counts=result["sla_counts"],
    )


@router.get("/tickets/new")
def ticket_new(request: Request):
    return ticket_form(request, {})


@router.post("/tickets/new")
def ticket_create(
    request: Request,
    title: str = Form(),
    description: str = Form(),
    reporter: str = Form(),
    category: str = Form(),
    priority: str = Form("P3"),
    reservation_id: int | None = Form(None),
):
    values = {
        "title": title,
        "description": description,
        "reporter": reporter,
        "category": category,
        "priority": priority,
        "reservation_id": reservation_id,
    }
    try:
        created = cases.create(values)
    except db.Problem as exc:
        if exc.status != 400:
            raise
        return ticket_form(request, values, exc.message, exc.code)
    return RedirectResponse(f"/tickets/{created['id']}", 303)


@router.get("/tickets/{ticket_id}")
def ticket_show(request: Request, ticket_id: int):
    return ticket_screen(request, cases.detail(ticket_id))


@router.post("/tickets/{ticket_id}")
def ticket_action(
    request: Request,
    ticket_id: int,
    action: str = Form(),
    author: str = Form("Support"),
    status: str = Form(""),
    priority: str = Form(""),
    note: str = Form(""),
):
    try:
        if action == "note":
            cases.add_note(ticket_id, {"note": note, "author": author})
        elif action == "status":
            cases.update(ticket_id, {"status": status}, author)
        elif action == "priority":
            cases.update(ticket_id, {"priority": priority}, author)
        elif action == "escalate":
            cases.escalate(ticket_id, note, author)
        else:
            raise db.Problem(404, "NOT_FOUND", "Unknown action")
    except db.Problem as exc:
        if exc.status != 400:
            raise
        return ticket_screen(request, cases.detail(ticket_id), exc.message, exc.code)
    return RedirectResponse(f"/tickets/{ticket_id}", 303)


def lab_only():
    if demo():
        raise db.Problem(
            404, "NOT_FOUND", "This page is only available in the local lab"
        )


private = APIRouter(dependencies=[Depends(lab_only)], include_in_schema=False)


@private.get("/payments")
def payment_list(
    request: Request,
    q: str = "",
    status: str = "",
    rid: int | None = None,
    days: int = Query(0, ge=0, le=30),
    offset: int = Query(1, ge=1, le=1000000),
):
    selected = stays.detail(rid) if rid is not None else None
    return page(
        request,
        "Payment history" if selected else "Payments",
        selected=selected,
        q=q,
        status=status,
        rid=rid,
        days=days,
        page_number=offset,
        **console.payments(q.strip(), status, offset, rid, days),
    )


@private.get("/payments/{payment_id}")
def payment_detail(request: Request, payment_id: int):
    return page(request, f"Payment #{payment_id}", **console.settlement(payment_id))


@private.get("/activity")
@private.get("/logs")
@private.get("/traces")
def diagnostics(
    request: Request,
    q: str = "",
    level: str = "",
    method: str = "",
    code: str = "",
    event: str = "",
    rid: str = "",
    probes: bool = False,
    views: bool = False,
    run: str = "",
    order: str = "",
    since: str = "",
    until: str = "",
    booking: int | None = None,
    payment: int | None = None,
    offset: int = Query(1, ge=1, le=1000000),
):
    section = request.url.path[1:]
    title = {
        "logs": "Log explorer",
        "activity": "API activity",
        "traces": "Request traces",
    }[section]
    filters = {
        "q": q.strip(),
        "level": level,
        "method": method,
        "code": code,
        "event": event,
        "rid": rid,
        "probes": probes,
        "views": views,
        "run": run,
        "order": order,
        "since": since,
        "until": until,
        "booking": booking,
    }
    selection = traces.select(section, **filters, payment=payment, offset=offset)
    return page(
        request, title, **filters, payment_id=payment, page_number=offset, **selection
    )


@private.get("/investigations")
def investigations(request: Request, case: str = "RCA-001"):
    if case not in CASE_IDS:
        raise db.Problem(404, "NOT_FOUND", "No such worksheet")
    return page(request, "Investigations", case=case)


router.include_router(private)
