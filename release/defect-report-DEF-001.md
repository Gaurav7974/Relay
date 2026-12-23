# Defect report

**Defect ID:** DEF-001
**Ticket reference:** RCA-001
**Linked booking:** none at the time of the report
**Raised by:** S. Menon, support lead
**Date:** 23 December 2026 (UTC)
**Severity:** P1
**Status:** verified

## Summary

A booking request that had to wait for a room that another request was
holding hung for 30 seconds and then failed with an unexplained HTTP 500, and
the application log recorded no database error for it.

## Environment

- Branch or version: Project 3, the Support Ticket & SLA Management application
  inherited from API & Log Diagnostics. The defect is in the inherited code.
- Database and dataset: MySQL 8.0 in Docker, project `harbor-p3`. The
  reproduction used the disposable database `harbor_test` in the container
  `harbor-rca002`.
- Configuration that matters: `GATEWAY_MODE=success`, `LOG_TARGET=file`,
  `LOG_FILE=logs/rca-002.log`, `DB_NAME=harbor_test`. The gateway is not
  involved.

## Steps to reproduce

1. Start the stack and an evidence container on the disposable database:

   ```
   docker compose up --build -d --wait
   docker compose run --no-deps --detach --name harbor-rca002 \
     -e GATEWAY_MODE=success -e LOG_TARGET=file \
     -e LOG_FILE=logs/rca-002.log -e DB_NAME=harbor_test app
   ```

2. Copy the probe in and run it:

   ```
   docker cp investigations/rca-001-repro.py harbor-rca002:/srv/rca-001-repro.py
   docker exec harbor-rca002 python /srv/rca-001-repro.py http://127.0.0.1:8000
   ```

3. The probe holds the room row lock from a second session. The booking
   request blocks on `SELECT * FROM rooms WHERE id=%s FOR UPDATE` in
   `app/services/reservations.py:58`.

## Expected

The rule is in SPEC.md section 13. A request that cannot proceed because
another request holds the same record is answered with HTTP 409 and the code
`BUSY`, which is what `app/db.py:lock_key()` already does for the payment
path. It should also fail in seconds rather than in half a minute, and the
log should name the database error that refused it.

## Actual

The request hung for 30.05 seconds and then answered:

```
HTTP 500
{"error":{"code":"INTERNAL_ERROR","message":"Unexpected application error"},"request_id":"rca001-lockwait"}
```

The application log held three lines for that request and no database error
in them, and no `transaction_rollback` line at all:

```
{"event":"request_start","ts":"2026-12-23T10:27:11.413Z","method":"POST",...}
{"event":"unhandled_error","level":"ERROR","error_code":"INTERNAL_ERROR","ts":"2026-12-23T10:27:41.464Z",...}
{"event":"request_end","level":"ERROR","http_status":500,"duration_ms":30054.86,"path":"/api/reservations","error_code":"INTERNAL_ERROR","ts":"2026-12-23T10:27:41.467Z",...}
```

## Evidence

- Request ID: `rca001-lockwait`. Occurrence
  `6fa5182f91754e6db881430875628cdd` for the failing request.
- Log file and line numbers: `investigations/evidence/rca-002.log` lines 682, 693 and
  694. Copies with the surrounding probe output are in
  `support-ticket-sla/investigations/evidence/after-fix-repro.txt`.
- Database rows before: none written by the failed request. The transaction
  blocked on its first statement and never reached the insert.
  `SELECT COUNT(*) FROM reservations WHERE created_at BETWEEN '2026-12-23
  10:26:00' AND '2026-12-23 10:29:00'` returns 0.
- Database rows after: the guest's booking `HD-5CB9D474E6`, created by the
  retry on the fixed build, 3 nights in room 110, total 6048.00.
- Screenshot or output: `support-ticket-sla/investigations/evidence/before-fix.txt` and
  `support-ticket-sla/investigations/evidence/after-fix.txt` hold the test output from
  before and after the fix.

## Impact

One guest request failed. One guest waited 30.05 seconds at the counter. No
record was damaged, no booking was created wrongly and no money moved,
because the failure happened on the booking step, before the insert and long
before the payment step. Every booking that contends for a busy room row
would have met the same failure.

## Root cause

The connection layer set a socket read timeout of 30 seconds but no
`innodb_lock_wait_timeout`, so the server waited its default 50 seconds for
the room lock and the driver always dropped the connection first. The error
handler then called `connection.rollback()` unguarded inside its `except`
block, on a connection the driver had already closed; that rollback raised
`InterfaceError(0, '')`, replaced the real `OperationalError(2013, ...)`, and
skipped the `transaction_rollback` log line. The error code the log would
have carried came from `getattr(exc, "code", ...)`, which cannot see a MySQL
error number, because PyMySQL puts it in `args[0]` and defines no `.code`
attribute.

The full analysis, with the competing explanations that were ruled out, is in
`support-ticket-sla/investigations/case-RCA-001/06-root-cause-analysis.md`.

## Fix

`support-ticket-sla/app/db.py`:

1. `connect()` sets `innodb_lock_wait_timeout` on every session, from
   `DB_LOCK_WAIT_SECONDS`, default 8 seconds. The socket read timeout is now
   `max(30, lock_wait + 20)`, so it always stays above the lock wait.
2. `lock_conflict()` maps MySQL error 1205 to `Problem(409, "BUSY", ...)`.
3. `rollback()` is guarded, so a failed rollback is logged as
   `transaction_rollback_failed` and cannot replace the original error.
4. `error_code()` reads the MySQL error number from `args[0]`, so the log
   carries `DB_1205`. The error text is not logged.

`support-ticket-sla/compose.yaml` passes `DB_LOCK_WAIT_SECONDS` through.

## Regression test

| Test | Fails before | Passes after |
|---|---|---|
| `tests/test_lock_timeout.py::test_lock_wait_answers_with_a_retryable_conflict` | Yes, `assert 500 == 409` | Yes |
| `tests/test_lock_timeout.py::test_lock_wait_is_named_in_the_log` | Yes, `DB_1205` is not in the log | Yes |
| `tests/test_lock_timeout.py::test_lock_wait_raises_a_busy_problem` | Yes, `pymysql.err.InterfaceError: (0, '')` | Yes |
| `tests/test_lock_timeout.py::test_session_applies_the_lock_wait_timeout` | Yes, `assert '50' == '1'` | Yes |
| `tests/test_logging.py::test_a_failed_rollback_keeps_the_original_error` | Yes, `OperationalError(2006) is OperationalError(2013)` | Yes |

Before the fix: 5 failed, 5 passed, 95.66 s. After the fix: 5 passed, 7.39 s.

## Data correction

None. The failing transaction never reached the insert, and the check in
`release/data-correction-checklist.md` confirms that no row was written in the
failure window. Nothing in the demonstration data is wrong and nothing needs
to be changed.

## Verification after the fix

| Check | Command | Result |
|---|---|---|
| The live request | `docker exec harbor-rca002 python /srv/rca-001-repro.py http://127.0.0.1:8000` | 409 `BUSY` after 8.0 seconds, log shows `transaction_rollback` with `DB_1205` |
| The new tests | `pytest tests/test_lock_timeout.py tests/test_logging.py::test_a_failed_rollback_keeps_the_original_error` | 5 passed in 7.39 s |
| The whole suite | `docker compose exec app python -m pytest -q` | See `release/release-report.md` |
| Static checks | `ruff check .`, `ruff format --check .`, `mypy app db scripts` | See `release/release-report.md` |
| The tracker | `python scripts/verify_tracker.py` | See `release/release-report.md` |

## Closed by

S. Menon, 23 December 2026, in the Project 3 release "ticket to release",
which carries this fix. The ticket stays open until the guest confirms the
dates on `HD-5CB9D474E6`.
