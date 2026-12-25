# Relay

A hotel support lab for tracking incidents, monitoring service-level deadlines and validating fixes. Built with FastAPI, MySQL 8 and server-rendered Jinja pages.

The hosted demo is read-only and hides diagnostic pages. The full workflow and investigation are available locally.

**[Live read-only demo](https://relay-production-e2fcf68b.up.railway.app)** · [Incident investigation](investigations/RCA-001.md) · [SLA workbook](tracker/sla_tracker.xlsx)

![Local lab operations overview](docs/screenshots/overview-viewport.png)

## A booking request waited 30 seconds

In a controlled reproduction, a request blocked by a MySQL room lock returned HTTP 500 after 30.05 seconds. The application had lost the original database error during rollback.

The fix set an eight-second lock wait limit and preserved the original error. The repeated request returned HTTP 409 `BUSY` after 8.03 seconds. No booking was written in either run.

![Local lab RCA-001 ticket and SLA deadlines](docs/screenshots/case-viewport.png)

[Defect report](release/defect-report-DEF-001.md) · [Regression tests](tests/test_lock_timeout.py) · [Reproduction script](investigations/rca-001-repro.py)

Relay builds on an earlier version of [LogTrail](https://github.com/Gaurav7974/Logtrail), sharing the booking, payment and logging foundation. Relay adds ticket and SLA workflows.

## Support workflow

- **Tickets** track priority, status and an event history. P1–P4 targets have separate first-response and resolution deadlines, with an at-risk flag at 75% of the window.
- **Investigations** connect ticket evidence, request logs, database records and escalation notes.
- **Release checks** document regression results, the release decision and rollback steps.
- **Excel** provides a ticket register, formulas and two pivot tables. The [verification script](scripts/verify_tracker.py) compares workbook status with the application at a shared reference time.

## Run locally

Install Python 3.11+ and Docker Compose. From the repository root, initialise a fresh lab with the following commands.

~~~sh
python scripts/setup.py
docker compose up --build -d --wait
docker compose exec app python -m db.seed
docker compose exec app python -m db.validate
~~~

Open the [local console](http://127.0.0.1:8023). On later starts, run `docker compose up -d --wait` to keep the existing data.

~~~sh
docker compose exec app python -m pytest -q
~~~

The local lab permits writes. The hosted demo is read-only and hides private diagnostic pages. All bookings, guests and tickets are synthetic. The lock defect was reproduced in the lab. AI assistance covered the ticket workflow, SLA tracker, defect fix and investigation documentation. The reproduced timings are local lab measurements.

## Project resources

[Incident report](investigations/RCA-001.md) · [Defect report](release/defect-report-DEF-001.md) · [Release decision](release/release-report.md) · [Postman collection](postman/README.md) · [License](LICENSE)
