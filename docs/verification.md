# Verification results

Everything below was run on this machine on **23 December 2026** against the
Project 3 stack (`harbor-p3`, MySQL on 3323, application on 8023). The results
are copied from the command output, not estimated.

The inherited baseline results were re-run as part of the suite below. What
changed in the code and why is in [codebase-review.md](codebase-review.md).

## The test suite

```
docker compose exec app python -m pytest -q
59 passed, 1 warning in 19.24s
```

| File | Tests | What it covers |
|---|---|---|
| `tests/test_workflows.py` | 7 | booking race and boundary, payment race and cancel, idempotent replay, gateway timeout and verification, the 48 hour refund boundary, the IST revenue boundary, the operator pages |
| `tests/test_sla.py` | 15 | the SLA clock: targets, new ticket, the 75% threshold, breach, met and breached answers, missing timestamps, a closure time used as the resolution time, a cross midnight deadline, every priority, a priority change, naive timestamps read as UTC |
| `tests/test_tickets.py` | 9 | creation and the opening event, the work note and the preserved history, the resolution and closure timestamps, reopening, escalation, the list filters, the validation errors, the ticket pages, and demo mode refusing writes |
| `tests/test_logging.py` | 6 | the structured log, and a failed rollback keeping the original error |
| `tests/test_lock_timeout.py` | 4 | the booking lock wait: the retryable conflict, the database error in the log, the problem the service raises, and the session lock wait setting |
| `tests/test_panel_workflows.py` | 8 | the operator panels |
| `tests/test_traffic.py` | 8 | the traffic generator |
| `tests/test_console.py` | 2 | the console queries |

The one warning is Starlette telling us that `httpx` is deprecated as a test
client dependency. It does not affect the result.

## The seeded data

```
docker compose exec app python -m db.validate
Validated 50000 seed stays, 49093 attempts, 2464 refunds
```

The validation checks the business rules directly against the rows: the total
matches nights x rate x 1.12, an overlapping room is never booked twice, a
payment covers the total, a refund never exceeds what was paid, and the
revenue for an IST date is the payments minus the refunds for that date.

## The API collection

```
python scripts/run_postman.py
```

| Folder | Requests | Assertions | Failed |
|---|---|---|---|
| success | 14 | 42 | 0 |
| decline | 6 | 18 | 0 |
| timeout_after_charge | 7 | 21 | 0 |
| **Total** | **27** | **81** | **0** |

Each folder runs against its own application container with the matching
`GATEWAY_MODE`, so the decline and timeout behaviour is genuinely produced by
the mock gateway rather than by a mock response in the test.

## The tracker against the application

```
python scripts/verify_tracker.py
Pivot table parts: 4 pivot cache parts: 3
Live formulas in the register: 84
Reference timestamp used for both sides: 2026-12-23T10:45:44+00:00
Tickets compared: 13
Every workbook status matches the application for the same input
```

- **4 pivot table parts and 3 pivot cache parts** in the file are the proof
  that the Pivot Analysis sheet holds genuine Excel pivot tables.
- **84 live formulas** in the register: the two deadline columns and the two
  status columns on each of the 21 rows.
- Every ticket row was compared against `app/services/sla.py` at the same
  reference timestamp, and no row disagreed.

## The code quality checks

```
py -m ruff check .
All checks passed!

py -m ruff format --check .
87 files already formatted

py -m mypy app db scripts
Success: no issues found in 26 source files
```

| Check | Tool | Result |
|---|---|---|
| Lint | ruff 0.16.6 | no findings |
| Format | ruff 0.16.6 | All files already formatted |
| Types | mypy 2.3.1 | no issues in 26 source files |

The configuration is in `ruff.toml` and `mypy.ini`, and the pinned versions are
in `requirements-dev.txt`. The rules that were deliberately not applied are
listed in [codebase-review.md](codebase-review.md).

## The browser

| Page | Result |
|---|---|
| `/tickets` | Renders the queue, the filters and the SLA states. RCA-001 is at the top. Screenshot in `docs/screenshots/tickets-list.png`. |
| `/tickets/3` | Renders the reference, the complaint, the linked booking, the timestamps, the SLA deadlines and the timeline. Screenshot in `docs/screenshots/ticket-detail.png`. |
| `/tickets/13` | The RCA-001 case ticket. Renders the complaint, the SLA deadlines with every target met, and the six event history. Screenshot in `docs/screenshots/ticket-rca-001.png`. |
| `/investigations` | The RCA-001 worksheet, loaded from the same file as `investigations/RCA-001.md`. Screenshot in `docs/screenshots/investigations-rca-001.png`. |
| `/tickets/new` | Renders the ticket form. Screenshot in `docs/screenshots/new-ticket.png`. |
| `/` | Renders the metric cards, the stay activity chart, the length of stay chart and the front desk table. |
| `/reservations/50003` | Renders the booking, the action buttons and the booking event timeline. |
| Console | No console messages on those pages. |

### The templates were proved unchanged

The templates were reformatted during the refactor, so every screen was
captured as HTML before and after the change and the two versions were
compared with the whitespace normalised the way a browser normalises it.

| Screen | Result |
|---|---|
| 14 screens: overview, reservations, reservation detail, new booking, tickets, ticket detail, new ticket, payments, payment detail, daily revenue, activity, logs, traces, investigations | identical |

The only values that differed were the ones that change on every request: the
request ID, the number of log rows in the window and the minutes left on a
running SLA clock.

## The public demonstration restrictions

Run against the application with `APP_MODE=demo`, on the 23 December 2026
build:

| Request | Result |
|---|---|
| `GET /logs` | 404 |
| `GET /traces` | 404 |
| `GET /activity` | 404 |
| `GET /payments` | 404 |
| `GET /investigations` | 404 |
| `GET /openapi.json` | 404 |
| `GET /tickets` | 200, read only |
| `GET /tickets/1` | 200, read only |
| `POST /api/tickets` | 403 `READ_ONLY` |

The private pages are hidden by the lab-only router in `app/pages.py`, the
writes are refused by the middleware in `app/main.py`, and the API schema is
switched off in `app/contracts.py`. The automated check for the write refusal
is `tests/test_tickets.py::test_demo_mode_refuses_writes`. The table above was
produced by `investigations/demo-mode-check.py`, run against a container
started with `APP_MODE=demo`.

## Four defects found and fixed during this work

1. **DEF-001, the booking lock wait.** A booking that had to wait for a room
   row held by another request hung for 30 seconds and then answered HTTP 500
   `INTERNAL_ERROR`, and the log held no database error for it. The cause was
   the missing `innodb_lock_wait_timeout` on the session, the unguarded
   rollback inside `app/db.py:transaction()` that hid the real error, and the
   error code being read from an attribute PyMySQL does not set. Fixed in
   `app/db.py`, covered by five regression tests, and released with the whole
   document chain. The full report is
   [../release/defect-report-DEF-001.md](../release/defect-report-DEF-001.md)
   and the investigation is
   [../investigations/RCA-001.md](../investigations/RCA-001.md).
2. **The ticket filter form returned 500.** The filter selects used a Python
   list comprehension inside a Jinja template, which Jinja does not support.
   Fixed by writing the options with a Jinja loop.
   `tests/test_tickets.py::test_operator_ticket_pages` now covers it.
3. **The workbook disagreed with the application on four tickets.** The formula
   for the first response status ignored a recorded first response on a ticket
   that was still open, so the workbook said breached where the application said
   met. The formula now follows the same rule as `app/services/sla.py`, and
   `scripts/verify_tracker.py` proves it for every row.
4. **The ticket form crashed on a validation error.** `app/pages.py` used a
   variable called `request` in the error path of `ticket_create` and
   `ticket_action` without defining it, so any refused save would have raised
   a `NameError` instead of showing the message. Ruff reported it as
   `F821 Undefined name 'request'`. Both routes now declare `request: Request`.

One SLA test also failed on the first run. The test contradicted rule 3 in
`docs/sla-rules.md`, so the test was corrected and a second case was added for
the genuinely missing timestamp.

## The defect regression, before and after

The five new tests were run against the pre-fix build and then against the
fixed build. The output of both runs is kept in
`investigations/evidence/before-fix.txt` and `after-fix.txt`.

| | Pre-fix build | Fixed build |
|---|---|---|
| Result | 5 failed, 5 passed, 95.66 s | 5 passed, 7.39 s |

| Test | Pre-fix failure |
|---|---|
| `test_lock_wait_answers_with_a_retryable_conflict` | `assert 500 == 409` |
| `test_lock_wait_is_named_in_the_log` | `DB_1205` is not in the log |
| `test_lock_wait_raises_a_busy_problem` | `pymysql.err.InterfaceError: (0, '')` |
| `test_session_applies_the_lock_wait_timeout` | `assert '50' == '1'` |
| `test_a_failed_rollback_keeps_the_original_error` | `OperationalError(2006) is OperationalError(2013)` |

## What has not been verified

- The deployment smoke test, because nothing has been deployed.
- Any behaviour of a hosted platform, because no account has been created.
- A deadlock, MySQL error 1213. It was never reproduced, so only error 1205 is
  mapped to a 409.
- How often a real lock wait happens in the demonstration dataset. The
  evidence log is short and the traffic generator does not create contention
  on purpose.

## Re-verification - 24 December 2026

Re-ran the checks on the rebuilt local stack (`harbor-p3`, MySQL on 3323,
application on 8023):

- `docker compose exec -T app python -m pytest -q`: 59 passed, 1 Starlette TestClient deprecation warning, in 14.02 s.
- `docker compose exec -T app python -m db.validate`: `Validated 50000 seed stays, 49093 attempts, 2464 refunds`.
- `python scripts/run_postman.py`: 27 requests, 81 assertions, 0 failed across the `success`, `decline` and `timeout_after_charge` folders.
- `python scripts/verify_tracker.py`: `Pivot table parts: 4 pivot cache parts: 3`, `Live formulas in the register: 84`, `Tickets compared: 13`, `Every workbook status matches the application for the same input`.
- `ruff check .`: `All checks passed!`; `ruff format --check .`: `87 files already formatted`; `mypy app db scripts`: `Success: no issues found in 26 source files`.
- The demo-mode container check was repeated with `investigations/demo-mode-check.py`: `/openapi.json`, `/logs`, `/traces`, `/activity`, `/payments` and `/investigations` returned 404, `/tickets` and `/tickets/13` returned 200, and `POST /api/tickets` returned 403 `READ_ONLY`.
- Fresh browser captures of `/tickets`, `/tickets/3`, `/tickets/13`, `/tickets/new` and `/investigations` (with the RCA-001 worksheet loaded into browser-local storage key `harbor.RCA-001`) rendered the Relay brand with zero console errors.

## Re-verification - 25 December 2026 (dashboard redesign)

Re-ran the checks on the rebuilt local stack and the redeployed live demo:

- `docker compose up -d --build app`: rebuilt container healthy (`{"status":"ok","database":"ok","mode":"lab"}`), new Support desk, SLA chips and progress bars served on port 8023.
- `docker compose exec -T app python -m pytest -q`: **63 passed**, 1 Starlette TestClient deprecation warning, in 14.20 s. The four added tests cover SLA progress fractions (`tests/test_sla.py`) and the SLA filter and counts, Support desk queue ordering, and the rendered board, chips and progress bars (`tests/test_tickets.py`).
- Host `python -m pytest -q` against the local MySQL: 63 passed.
- `ruff check .`: `All checks passed!`; `ruff format --check .`: `87 files already formatted`; `mypy app db scripts`: `Success: no issues found in 26 source files`.
- Browser (Chrome): local lab and live demo checked at 1440 px and 390 px. The overview Support desk shows the open/breached/at risk/on track/met counts and the five-row urgency queue; `/tickets?sla=breached` marks the Breached chip as current and returns the matching rows; `/tickets/3` renders the First response and Resolution SLA progress bars; no horizontal overflow and zero console errors.
- Live demo, 25 December 2026 build (Railway deployment `5e162e0f-1e96-4426-81cd-76ff65016659`, status SUCCESS): `/health` 200 `{"status":"ok","database":"ok","mode":"demo"}`; `/tickets?sla=breached` and `/tickets/3` 200; `/logs`, `/traces`, `/activity`, `/payments`, `/investigations` and `/openapi.json` 404; `POST /api/tickets` and `POST /tickets/new` 403 `READ_ONLY`; demo ticket detail renders no write forms.
- Screenshots in `docs/screenshots/` refreshed from the local lab on 25 December 2026, with `overview.png` added.
- Not re-run after the redesign: the Postman collection, `db.validate` and `verify_tracker.py`. The redesign changed read paths and added optional SLA response fields; no write route or database query was altered.
