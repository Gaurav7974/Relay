# Harbor Desk handoff, Project 3

This is an independent Project 3 workspace. It is a self-contained copy of the
Project 2 application with the ticket workflow added, so nothing in
`project-1` or `project-2` has to be changed or switched on to work here. Start
with [setup](../SETUP.md) and [the walkthrough](project-3.md).

## What is new in this workspace

- `app/services/tickets.py` owns the ticket lifecycle. Every change is
  appended to `ticket_events`, so the history is never overwritten.
- `app/services/sla.py` is the only implementation of the SLA rules. The rules
  and the seven decisions that SPEC.md left open are in
  [sla-rules.md](sla-rules.md), and each decision has a test in
  `tests/test_sla.py`.
- `db/schema.sql` adds `tickets`, `ticket_events` and `data_corrections`.
- `app/main.py` adds `GET, POST /api/tickets`, `GET, PATCH /api/tickets/{id}`
  and `POST /api/tickets/{id}/events`.
- `app/pages.py` and `app/templates/tickets.html` add the ticket queue, the
  ticket screen and the ticket form. Both the API and the screens call the
  same service functions.
- `tracker/sla_tracker.xlsx` is the SLA tracker, with live formulas and two
  real pivot tables. `scripts/build_tracker.py` builds it,
  `scripts/add_pivot.ps1` adds the pivot tables in Excel and
  `scripts/verify_tracker.py` proves the workbook and the application agree.
- `templates/` holds the eight blank working documents.
- `investigations/RCA-001.md` is a finished investigation, and
  `investigations/case-RCA-001/` holds the same eight documents filled in for
  that case. The probes that produced the evidence are in `investigations/`
  and the saved output is in `investigations/evidence/`.
- `release/` holds the test plan, the case register, the regression checklist,
  the defect template, the rollback plan, the data correction checklist and the
  release report. `release/defect-report-DEF-001.md` is the completed defect
  report for the case.
- `deployment/` holds the hosting comparison, the deployment steps, the smoke
  test checklist and the backup and recovery notes.

## What is inherited from Project 2 and still applies

FastAPI in `app/main.py` provides the HTTP contract and the request tracing.
`app/pages.py` uses the same booking and billing functions as the API.
`app/db.py` owns UTC, READ COMMITTED, connection-scoped locks and rollback
reporting. `app/gateway.py` commits on its own connection. Booking locks the
room inventory, payment reserves the intent before contacting the mock, and
cancellation reserves the refund before settlement. The operator screens are
Jinja templates with one stylesheet and one script. Revenue uses half-open UTC
intervals derived from IST days. The log is one JSON object per line.

The Project 2 documents in this folder (`project-2.md`, `workstation.md`,
`panel-audit.md`, `logging.md`, `api-testing.md`) describe that inherited
application and are still accurate for it. The Project 3 results are in
[verification.md](verification.md).

## Commands

```powershell
python scripts/setup.py
docker compose up --build -d --wait
docker compose exec app python -m db.seed
docker compose exec app python -m db.validate
docker compose exec app python -m pytest -q
python scripts/run_postman.py
python scripts/verify_tracker.py
py -m ruff check .
py -m ruff format --check .
py -m mypy app db scripts
```

The stack is named `harbor-p3`, MySQL is on port 3323 and the application is on
port 8023, so the Project 2 stack on 3322 and 8022 keeps running beside it.

The lint, format and type tools are pinned in `requirements-dev.txt` and
configured in `ruff.toml` and `mypy.ini`. What changed in the code and why is
in [codebase-review.md](codebase-review.md).

## What the owner still has to do

The case from Project 2 has been investigated, fixed and released. The
investigation, the root cause analysis, the customer replies, the escalation
note and the release decision were written by the assistant at the owner's
request, and the owner can overrule any of them.

Two things are still the owner's:

1. **The data correction.** None was needed and none was made. The check is
   in `release/data-correction-checklist.md`. If a correction is ever needed,
   the SQL is the owner's to write.
2. **The release decision.** The decision in `release/release-report.md` is a
   recommendation made on the measured evidence, not an authority.

The templates in `templates/` stay blank. `investigations/case-RCA-001/` shows
the same eight documents filled in for the one case, and the other two
Project 2 cases, RCA-002 and RCA-003, are still open.

## State of the public demonstration

Nothing is deployed. No account exists on any hosting provider and no paid
resource has been started. `deployment/README.md` records what each provider
actually offers and what the demonstration is allowed to do. The public
demonstration must run in `APP_MODE=demo`, which refuses every write and
hides the private pages.

No deliberate faults are included in this workspace. Only a separate trusted
session should prepare any blind exercise, and the preparation and the answers
must stay outside the investigator's history.
