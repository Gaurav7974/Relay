# Project 3 test plan

**Scope.** The ticket to release workflow for the Support Ticket & SLA Management lab: the
ticket lifecycle, the SLA clock, the Excel tracker, the investigation
templates, the regression suite and the release documentation.

**Out of scope.**

- The Project 1 SQL incident work. Those cases are separate investigations and
  their reports stay where they are.
- The Project 2 root cause analyses. They stay where they are.
- Real payments. Every charge in this lab goes through the mock gateway in
  `app/gateway.py`.
- Performance work. `PERF-001` is a Project 1 deliverable.
- Anything that needs production credentials, production data or a live payment
  provider.

**What is in scope.**

| Area | Covered by |
|---|---|
| Ticket lifecycle | `tests/test_tickets.py`, the ticket screens |
| SLA calculation | `tests/test_sla.py`, `tracker/sla_tracker.xlsx` |
| Tracker agreement with the application | `scripts/verify_tracker.py` |
| Booking, availability, payment, refund, revenue, search | `tests/test_workflows.py` (carried over from Project 2) |
| API contract | `postman/lab.postman_collection.json`, `scripts/run_postman.py` |
| Documentation and hosting readiness | `release/`, `docs/`, `deployment/` |

**Environment.**

- MySQL 8 in Docker, database `harbor`, test database `harbor_test`.
- Python 3.12 in the container, the application under test at `http://127.0.0.1:8023`.
- `APP_MODE=lab` for write tests, `APP_MODE=demo` for the read-only public
  demonstration.

**Pass criteria.**

1. Every test case in `test-case-register.md` that is marked PASS was executed
   and produced the expected result, and every case that was not executed is
   marked NOT RUN. No case is marked PASS on the strength of a reading, a
   screenshot or an assumption.
2. The full suite passes: `docker compose exec app python -m pytest -q`.
3. The tracker agrees with the application for every ticket row:
   `python scripts/verify_tracker.py` reports no mismatch.
4. The public demonstration refuses writes: `APP_MODE=demo` returns 403
   `READ_ONLY` for every write route.
5. The release decision in `release-report.md` is written, with the open risks
   named. For this release it is the assistant's recommendation, made at the
   owner's request, and the owner can overrule it.

**Out of scope for the automated suite.** Anything that needs a live guest, a
real payment provider, a real hotel or production data. Those are written as
manual cases and stay NOT RUN until a person runs them.

**Test data.** Synthetic only. `db/seed.py` produces the stays and the practice
tickets with a fixed seed. The practice tickets are labelled as such in the
tracker, so nothing synthetic can be mistaken for a real guest report.
