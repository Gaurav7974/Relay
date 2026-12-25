# Test case register

Every case below carries an actual result only if it was genuinely executed.
Cases that were not executed stay **NOT RUN**. The owner of this project makes
the release decision, so a case that has not been run is never quietly counted
as a pass.

**Environment.** MySQL 8 in Docker (`harbor-p3` project), application under
test at `http://127.0.0.1:8023`, `APP_MODE=lab` unless a case says otherwise.
**Evidence** refers to a command output, a test name, a request id or a
screenshot that exists.

**Suite result, 25 December 2026 (after the dashboard redesign).**
`docker compose exec -T app python -m pytest -q` returned **63 passed** in
14.20 s: `test_console.py` 2, `test_logging.py` 6, `test_lock_timeout.py` 4,
`test_panel_workflows.py` 8, `test_sla.py` 16, `test_tickets.py` 12,
`test_traffic.py` 8, `test_workflows.py` 7. The earlier 23 December run
returned 59 passed in 19.24 s, with `test_sla.py` at 15 and `test_tickets.py`
at 9. See [docs/verification.md](../docs/verification.md) for the full
re-verification record.

**Postman result, 23 December 2026 (not re-run after the 25 December redesign).**
`python scripts/run_postman.py` ran the
collection against all three gateway modes: success 14 requests and 42
assertions, decline 6 requests and 18 assertions, timeout_after_charge 7
requests and 21 assertions. **0 failed** in every folder.

| ID | Feature | Preconditions | Steps | Expected | Actual | Status | Evidence |
|---|---|---|---|---|---|---|---|
| TC-001 | Booking | Lab running, test schema installed | Create a reservation for a free room over three nights | 201, booking reference returned, total = nights x rate x 1.12 | 201 returned, reference and total returned | PASS | `tests/test_workflows.py::test_replay_and_transitions` |
| TC-002 | Availability | A room booked for a date range | Ask for availability over the same range | The booked room is not offered | Overlapping booking refused with 409 `ROOM_UNAVAILABLE` | PASS | `tests/test_workflows.py::test_booking_race_and_boundary` |
| TC-003 | Booking | A room free from the day after an existing stay | Book the same room back to back | 201, the room is allowed | 201 returned for the back-to-back stay | PASS | `tests/test_workflows.py::test_booking_race_and_boundary` |
| TC-004 | Payment | A PENDING booking | Pay with an Idempotency-Key | 200, payment SUCCESS, booking CONFIRMED | 200, one payment row, booking confirmed | PASS | `tests/test_workflows.py::test_replay_and_transitions` |
| TC-005 | Payment retry | A PENDING booking | Send the same Idempotency-Key twice | The same result, one charge in the gateway ledger | Same response body returned twice, one `gateway_transactions` row | PASS | `tests/test_workflows.py::test_replay_and_transitions` |
| TC-006 | Payment | A PENDING booking | Send two payment requests at the same time | One succeeds, the other is refused with 409 | Statuses `[200, 409]`, one payment and one refund row | PASS | `tests/test_workflows.py::test_payment_race_and_cancel` |
| TC-007 | Payment | `GATEWAY_MODE=decline` | Pay a booking | Payment FAILED, booking stays PENDING | Collection folder `decline`: 6 requests, 18 assertions, 0 failed | PASS | `python scripts/run_postman.py`, `postman/lab.postman_collection.json` |
| TC-008 | Gateway timeout | `GATEWAY_MODE=timeout_after_charge` | Pay a booking | 504, payment UNKNOWN, no second charge | 504 returned, payment status `UNKNOWN`, retry refused with 409 | PASS | `tests/test_workflows.py::test_timeout_verify` |
| TC-009 | Gateway timeout | An UNKNOWN payment | Verify the payment with the gateway | Payment SUCCESS and booking CONFIRMED | Verification returned payment status `SUCCESS` | PASS | `tests/test_workflows.py::test_timeout_verify`, Postman folder `timeout_after_charge` |
| TC-010 | Refund | A paid booking more than 48 hours before check-in | Cancel it | Refund equals the amount paid | 3360 refunded at the boundary, refund equal to the payment | PASS | `tests/test_workflows.py::test_money_and_cutoff` |
| TC-011 | Refund | A paid booking less than 48 hours before check-in | Cancel it | Refund is the amount paid minus one night including tax | 2240 refunded one second past the cutoff | PASS | `tests/test_workflows.py::test_money_and_cutoff` |
| TC-012 | Cancellation | A cancelled booking | Cancel it again | 409, no second refund | One payment row and one refund row after the second cancel | PASS | `tests/test_workflows.py::test_payment_race_and_cancel` |
| TC-013 | Revenue reporting | A successful payment just before the IST day boundary | Read the revenue report for that IST date | The payment appears on the IST date it settled, not the UTC date | Moving the payment across the boundary moved the revenue by 3360 to the later day | PASS | `tests/test_workflows.py::test_ist_day` |
| TC-014 | Reservation search | Several stays in the database | Search by reference, last name and phone | Only the matching stays are returned | Collection folder `success`: 14 requests, 42 assertions, 0 failed | PASS | `python scripts/run_postman.py` |
| TC-015 | Ticket workflow | Lab running | Create a ticket, add a work note, change the status, read it back | Status changes are recorded, the history keeps every event in order | History grew `created, note, note` and the first event was unchanged | PASS | `tests/test_tickets.py::test_work_note_records_the_first_response_and_keeps_history` |
| TC-016 | SLA calculation | Controlled timestamps | Run the SLA test module | New, at risk, breached, met, missing timestamp, cross midnight and progress-fraction cases behave as documented | 16 tests passed, covering every documented rule | PASS | `tests/test_sla.py` |
| TC-017 | Ticket workflow | Several tickets | Filter the ticket list by priority, category and status | Only the matching tickets are returned | Filtered list returned exactly the one matching ticket | PASS | `tests/test_tickets.py::test_list_filters_by_priority_category_and_status` |
| TC-018 | Escalation | An open ticket | Escalate with a developer note | The status becomes ESCALATED and the note is kept in the history | Status `ESCALATED`, the escalation note is in the events | PASS | `tests/test_tickets.py::test_escalation_records_the_developer_note` |
| TC-019 | Tracker | The tracker built from the lab database | Run the tracker verification | Every status in the workbook matches the application | 13 tickets compared, no mismatch; 84 live formulas, 2 real pivot tables | PASS | `python scripts/verify_tracker.py` |
| TC-020 | Public demonstration | `APP_MODE=demo` | Post to a write route | 403 READ_ONLY, no change to the data | 403 with the code `READ_ONLY` | PASS | `tests/test_tickets.py::test_demo_mode_refuses_writes` |
| TC-021 | Regression for the fixed defect | The defect from Project 2 and its regression test | Run the regression test on the affected version and on the fixed version | The test fails before the fix and passes after | On the pre-fix build: 5 failed, 5 passed, 95.66 s. On the fixed build: 5 passed, 7.39 s. Evidence in `investigations/evidence/before-fix.txt` and `after-fix.txt` | PASS | `tests/test_lock_timeout.py`, `tests/test_logging.py::test_a_failed_rollback_keeps_the_original_error` |
| TC-022 | Release smoke test | A deployed public demonstration | Follow `deployment/smoke-test-checklist.md` | Every check passes on the public URL | Ran on 24 December 2026 and again on 25 December 2026 after the redesign: `/health` 200 `demo`, public pages 200, private pages 404, writes 403 `READ_ONLY` | PASS | `deployment/railway.md` |
| TC-023 | Booking under lock contention | A room row held by another session | Book the room while the lock is held | 409 with the code `BUSY`, in seconds rather than in half a minute | 409 `BUSY` after 8.0 seconds, against 500 `INTERNAL_ERROR` after 30.1 seconds before the fix | PASS | `tests/test_lock_timeout.py::test_lock_wait_answers_with_a_retryable_conflict`, `investigations/evidence/after-fix-repro.txt` |
| TC-024 | Log evidence | A transaction refused by the database | Read the log lines for the failed request | The log names the database error that refused it | `transaction_rollback` with `error_code` `DB_1205`. Before the fix the request produced no rollback line at all | PASS | `tests/test_lock_timeout.py::test_lock_wait_is_named_in_the_log` |
| TC-025 | Error reporting | A connection the driver has already dropped | Let a transaction fail on that connection | The original error survives and the rollback failure is logged separately | The original `OperationalError` is raised, and `transaction_rollback_failed` is logged. Before the fix the rollback failure replaced it with `InterfaceError(0, '')` | PASS | `tests/test_logging.py::test_a_failed_rollback_keeps_the_original_error` |
| TC-026 | Investigation | The three Project 2 cases | Test each candidate explanation with its own probe | Every explanation other than the one that is accepted is ruled out with evidence | Four candidates ruled out: duplicate payment, revenue report mismatch, orphan payments, console screen mismatch. One false lead recorded | PASS | `investigations/RCA-001.md`, `investigations/evidence/ruled-out-*.txt` |
| TC-027 | Case ticket | The investigation finished | Read ticket RCA-001 from the application | The ticket exists with its history, its SLA states and its root cause | Ticket RCA-001, RESOLVED, P1, six events, first response and resolution both met, root cause and resolution recorded | PASS | `GET /api/tickets/RCA-001`, `docs/screenshots/ticket-rca-001.png` |
| TC-028 | Tracker agreement | The case ticket in the database | Rebuild the workbook and verify it | Every status in the workbook matches the application | 13 tickets compared, no mismatch; 84 live formulas, 2 real pivot tables | PASS | `python scripts/verify_tracker.py` |
