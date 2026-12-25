import re
from datetime import date
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

from . import db
from .contracts import Guest, TicketIn, TicketNoteIn, TicketPatch, demo
from .logging_setup import log_event, occurrence_var, request_id_var
from .pages import page, router
from .services import billing, guests, tickets
from .services import reservations as stays

app = FastAPI(
    title="Relay",
    debug=False,
    openapi_url=None if demo() else "/openapi.json",
)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"))

HTTP_METHODS = {"GET", "POST", "HEAD", "OPTIONS", "PATCH", "DELETE", "PUT"}
PATH_ACTIONS = ("pay", "verify", "cancel", "check-in", "check-out")


class Booking(BaseModel):
    guest_id: int = Field(gt=0)
    room_id: int = Field(gt=0)
    check_in: date
    check_out: date


def error(request, status, code, message):
    request.state.code = code
    if "text/html" in request.headers.get(
        "accept", ""
    ) and not request.url.path.startswith(("/api/", "/health")):
        response = page(request, "Request unsuccessful", problem=message, code=code)
        response.status_code = status
        return response
    return JSONResponse(
        {
            "error": {"code": code, "message": message},
            "request_id": request_id_var.get(),
        },
        status,
    )


@app.exception_handler(db.Problem)
async def rejected(request, exc):
    return error(request, exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return error(
        request, 400, "VALIDATION_ERROR", "Check required fields, dates and identifiers"
    )


@app.exception_handler(HTTPException)
async def missing(request, exc):
    return error(request, exc.status_code, "HTTP_ERROR", "Route or method unavailable")


def incoming_request_id(request):
    values = request.headers.getlist("x-request-id")
    candidate = values[0] if len(values) == 1 else ""
    safe = re.fullmatch(r"[A-Za-z0-9._-]{1,64}", candidate) and not re.fullmatch(
        r"[.0-9-]{7,}", candidate
    )
    return candidate if safe else uuid4().hex


def logged_method(request):
    return request.method if request.method in HTTP_METHODS else "OTHER"


def logged_route(request):
    route = getattr(request.scope.get("route"), "path", "<unmatched>")
    action = request.path_params.get("action")
    if action in PATH_ACTIONS:
        route = route.replace("{action}", action)
    if route == "<unmatched>" and request.url.path.startswith("/api/"):
        route = "/api/<unmatched>"
    return route


def logged_ids(request):
    return {
        key: int(value)
        for key, value in request.path_params.items()
        if key in ("reservation_id", "payment_id")
        and re.fullmatch("[0-9]{1,9}", str(value))
    }


@app.middleware("http")
async def trace(request: Request, call_next):
    rid = incoming_request_id(request)
    token = request_id_var.set(rid)
    occurrence = occurrence_var.set(uuid4().hex)
    method = logged_method(request)
    started = perf_counter()
    try:
        log_event("request_start", method=method)
        try:
            if demo() and method not in ("GET", "HEAD", "OPTIONS"):
                response = error(request, 403, "READ_ONLY", "Demo is read only")
            else:
                response = await call_next(request)
        except Exception:
            log_event("unhandled_error", "ERROR", error_code="INTERNAL_ERROR")
            response = error(
                request, 500, "INTERNAL_ERROR", "Unexpected application error"
            )
        response.headers["X-Request-ID"] = rid
        status = response.status_code
        log_event(
            "request_end",
            "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO",
            method=method,
            path=logged_route(request),
            duration_ms=round((perf_counter() - started) * 1000, 2),
            http_status=status,
            error_code=getattr(request.state, "code", None),
            **logged_ids(request),
        )
        return response
    finally:
        occurrence_var.reset(occurrence)
        request_id_var.reset(token)


@app.get("/health")
def health(request: Request):
    try:
        db.rows("SELECT id FROM rooms LIMIT 1")
    except Exception:
        return error(request, 503, "DATABASE_UNAVAILABLE", "Database unavailable")
    return {"status": "ok", "database": "ok", "mode": "demo" if demo() else "lab"}


@app.get("/api/rooms/availability")
def available(check_in: date, check_out: date):
    return stays.availability(check_in, check_out)


@app.post("/api/guests", status_code=201)
def create_guest(guest: Guest):
    return guests.create_guest(guest.model_dump())


@app.post("/api/reservations", status_code=201)
def reserve(booking: Booking):
    return stays.book(**booking.model_dump())


@app.get("/api/reservations")
def search(
    ref: str | None = None,
    phone: str | None = None,
    last_name: str | None = None,
    start: date | None = Query(None, alias="from"),
    to: date | None = None,
    page: int = Query(1, ge=1, le=1000000),
    page_size: int = Query(20, ge=1, le=100),
):
    return stays.search_reservations(
        ref=ref,
        phone=phone,
        last_name=last_name,
        start=start,
        end=to,
        page=page,
        page_size=page_size,
    )


@app.get("/api/reservations/{reservation_id}")
def detail(reservation_id: int):
    return stays.detail(reservation_id)


@app.post("/api/reservations/{reservation_id}/payments")
def pay(reservation_id: int, idempotency_key: str | None = Header(None)):
    return billing.charge(reservation_id, idempotency_key)


@app.post("/api/payments/{payment_id}/verify")
def verify(payment_id: int):
    return billing.verify(payment_id)


@app.post("/api/reservations/{reservation_id}/cancel")
def cancel(reservation_id: int):
    return billing.cancel(reservation_id)


@app.post("/api/reservations/{reservation_id}/check-in")
def arrive(reservation_id: int):
    return stays.advance(reservation_id, "CHECKED_IN")


@app.post("/api/reservations/{reservation_id}/check-out")
def depart(reservation_id: int):
    return stays.advance(reservation_id, "CHECKED_OUT")


@app.get("/api/reports/daily-revenue")
def revenue(date: date):
    return stays.revenue(date)


@app.get("/api/tickets")
def ticket_list(
    priority: str | None = None,
    category: str | None = None,
    status: str | None = None,
    sla: str | None = None,
    page: int = Query(1, ge=1, le=1000000),
    page_size: int = Query(20, ge=1, le=100),
):
    return tickets.list_tickets(
        priority=priority,
        category=category,
        status=status,
        sla_state=sla,
        page=page,
        page_size=page_size,
    )


@app.post("/api/tickets", status_code=201)
def ticket_create(payload: TicketIn):
    return tickets.create(payload.model_dump())


@app.get("/api/tickets/{ticket_id}")
def ticket_detail(ticket_id: int):
    return tickets.detail(ticket_id)


@app.patch("/api/tickets/{ticket_id}")
def ticket_patch(
    ticket_id: int, payload: TicketPatch, author: str | None = Header(None)
):
    return tickets.update(
        ticket_id, payload.model_dump(exclude_unset=True), author or "Support"
    )


@app.post("/api/tickets/{ticket_id}/events")
def ticket_event(ticket_id: int, payload: TicketNoteIn):
    return tickets.add_note(ticket_id, payload.model_dump())


app.include_router(router)
