# Knowledge base article

**Article title:** A booking request fails with "Unexpected application error" after about half a minute
**Area:** Booking
**Owner:** S. Menon
**Last reviewed:** 23 December 2026
**Related tickets:** RCA-001

## Symptom

A guest asks for a room that another request is already taking. The booking
screen hangs for around thirty seconds and then shows "Unexpected application
error". The front desk cannot tell from the screen whether the booking went
through, and the guest is waiting at the counter.

## How to recognise it

- The request takes about 30 seconds and answers HTTP 500.
- The body carries the code `INTERNAL_ERROR` and the message "Unexpected
  application error".
- The application log holds a `request_start`, an `unhandled_error` with
  `error_code` `INTERNAL_ERROR`, and a `request_end` with `http_status` 500
  and a `duration_ms` near 30000. There is **no** `transaction_rollback`
  line for the request, even though the transaction failed.
- No booking row exists for the request.

## Confirm it is this problem

Ask for the request id from the response header and read the log lines for
it. The gap between `request_start` and `request_end` of about thirty
seconds, and the missing `transaction_rollback` line, identify this problem
and no other.

```
grep "<request id>" logs/app.log
```

If the log holds a `transaction_rollback` line, it is a different problem:
that line is written for every other failed transaction.

## Cause

The application connected to MySQL without setting `innodb_lock_wait_timeout`,
so the server waited its default of 50 seconds for the room lock, while the
driver's socket read timeout was 30 seconds. The driver always gave up
first, so the database never got to report its own error.

The error handler then made it worse. It called `connection.rollback()` inside
its `except` block, on a connection the driver had already closed, and that
rollback raised a second exception which replaced the real one and stopped
the rollback log line from being written. The log could not have named the
database error anyway, because it read the error code from an attribute that
PyMySQL does not set.

## Fix or workaround

Fixed. If you meet this on an older build:

1. Escalate it as P1 if a guest is at the desk, P2 otherwise.
2. Tell the guest that no booking was created and nothing was charged. Check
   this before you promise it: the failure happens before the insert, so
   nothing is written.
3. The booking can be retried once the fix is in.

## Permanent fix

In `app/db.py`:

- `connect()` sets `innodb_lock_wait_timeout` on every session, from
  `DB_LOCK_WAIT_SECONDS`, default 8 seconds, and keeps the socket read
  timeout above it.
- `lock_conflict()` answers MySQL error 1205 with HTTP 409 and the code
  `BUSY`.
- `rollback()` is guarded, so a failed rollback is logged as
  `transaction_rollback_failed` and cannot hide the original error.
- `error_code()` puts the MySQL error number in the log, read from `args[0]`,
  without the error text.

`compose.yaml` passes `DB_LOCK_WAIT_SECONDS` through. Regression tests are in
`tests/test_lock_timeout.py`.

## Escalation notes

Escalate to engineering with:

- The request id and the three log lines.
- The duration of the failed request, which should be near 30000 ms.
- `SHOW VARIABLES LIKE 'innodb_lock_wait_timeout'` from the application's own
  session, and the `read_timeout` value from `app/db.py`.
- Whether a `transaction_rollback` line is present. Its absence is the
  strongest clue.

Attach `investigations/rca-001-repro.py`, which reproduces the whole thing on
a disposable database in about a minute.

## Related articles

- `investigations/RCA-001.md`, the investigation worksheet for this case.
- `investigations/case-RCA-001/06-root-cause-analysis.md`, the full analysis.
- `release/regression-checklist.md`, the checks to run after any change to
  the database layer.
