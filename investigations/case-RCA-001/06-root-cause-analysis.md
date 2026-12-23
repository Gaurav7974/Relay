# Root cause analysis

**Ticket reference:** RCA-001
**Author:** S. Menon, support lead
**Written:** 23 December 2026, 10:41 UTC
**Linked booking:** none at the time of the report
**Status of investigation:** reviewed

## Summary

A booking request that had to wait for a room row that another request was
holding used to hang for thirty seconds and then fail with an unexplained
HTTP 500. The guest waiting at the desk was told nothing useful, and the
application log for the failed request contained no database error at all, so
the cause could not be read off the log. The cause was a missing MySQL session
setting combined with an error handler that could hide the error it was meant
to report.

## Impact

| Measure | Value | How it was measured |
|---|---|---|
| Guest requests failed | 1 | The evidence log holds one failing request, `rca001-lockwait` |
| Time the guest waited | 30.05 seconds | `duration_ms` 30054.86 on the `request_end` line |
| Records damaged | 0 | `SELECT COUNT(*)` over the reservations written in the failure window returns 0 |
| Money at risk | 0 | The failure was on the booking step, before the payment step |
| Bookings created wrongly | 0 | The transaction blocked on its first statement and never reached the insert |
| Other booking requests in the same log | 25 of 28 under one second | Counted from `request_end` lines for `/api/reservations` |

The defect is in a code path rather than in the data, so the number of
affected records is zero and the number of affected requests is one. Any
booking that contends for a busy room row would have met the same failure.

## Timeline

| Time (UTC) | Event | Source |
|---|---|---|
| 10:19:35 | The duplicate-payment probe rules out a second charge | log line 90 |
| 10:26 | The ticket is raised by the front desk | Ticket RCA-001 |
| 10:27:11.413 | The booking request starts | log line 682 |
| 10:27:41.464 | The request is caught by the generic error handler | log line 693 |
| 10:27:41.467 | The request ends with status 500 after 30054.86 ms | log line 694 |
| 10:34 | The cause is confirmed with a direct database probe | ticket event 24 |
| 10:36 | Escalated to engineering | ticket events 25, 26 |
| 10:40:01.627 | The same request is run on the fixed build | log |
| 10:40:09.684 | The log records `transaction_rollback` with `DB_1205` | log |
| 10:40:09.690 | The request ends with status 409 after 8063.73 ms | log |
| 10:41 | The fix is verified and the ticket is resolved | ticket events 27, 28 |

## What happened

1. The guest asked for a room that another request was already taking. The
   booking service opens a transaction and takes a row lock on the room with
   `SELECT * FROM rooms WHERE id=%s FOR UPDATE`, in
   `app/services/reservations.py:58`.
2. The connection was opened by `app/db.py:connect()` without setting
   `innodb_lock_wait_timeout`, so the server applied its default of 50
   seconds. The same connection was opened with `read_timeout=30`, so the
   driver was willing to wait only 30 seconds. The server was always going to
   be the slower of the two, and the driver always gave up first. The request
   would have been answered by MySQL with error 1205, "Lock wait timeout
   exceeded", if it had been allowed to wait its full 50 seconds. It never
   was.
3. At 30 seconds the driver gave up and raised
   `pymysql.err.OperationalError(2013, 'Lost connection to MySQL server during
   query (The read operation timed out)')`.
4. `app/db.py:transaction()` caught it and called `connection.rollback()`
   inside the `except` block. The connection was already closed by the
   driver, so the rollback raised `pymysql.err.InterfaceError(0, '')`. That
   second exception replaced the first one, so the exception that left the
   transaction wrapper said nothing about the database at all.
5. Because the second exception was raised inside the `except` block, the
   `log_event("transaction_rollback", ...)` call below it never ran. The
   request produced no rollback line, only the generic `unhandled_error` line
   from the middleware.
6. The error code the log would have carried came from
   `getattr(exc, "code", "STORAGE_ERROR")`. PyMySQL puts the MySQL error
   number in `args[0]` and defines no `.code` attribute, so this could only
   ever produce `STORAGE_ERROR` for a driver error.
7. The middleware in `app/main.py` caught what was left and answered HTTP 500
   with `INTERNAL_ERROR` and the message "Unexpected application error".

The rule that was broken is in SPEC.md section 13: a request that cannot
proceed because another request holds the same record should be answered with
a clear, retryable conflict, which the application already does in
`app/db.py:lock_key()` with HTTP 409 and the code `BUSY`.

## Why the system allowed this

Three things had to line up.

The connection layer set a timeout for the socket but not for the lock. The
socket timeout of 30 seconds and the server's lock timeout of 50 seconds were
both reasonable on their own. Nothing in the code said that the lock wait
must finish before the socket read times out, because nothing in the code
mentioned the lock wait at all.

The error handler assumed the rollback would always succeed. `transaction()`
was written as if a rollback on a live connection were the normal case, so it
called `connection.rollback()` unguarded inside the `except` block. On a
connection the driver has already dropped, the rollback is exactly the call
that fails, and its failure replaced the error the handler was trying to
report.

The log read the error code from the wrong place. `getattr(exc, "code", ...)`
works for the application's own `Problem` exception, which does have a `code`
attribute. It cannot work for a driver error, so the one field that would
have said "the database refused this" was structurally unable to carry it.

## Evidence

| Claim | Evidence | Where it is |
|---|---|---|
| The request failed with 500 after 30 seconds | `duration_ms` 30054.86, `http_status` 500 | `investigations/evidence/rca-002.log` line 694 |
| The wait ended in the driver, not the database | `OperationalError(2013, 'Lost connection to MySQL server during query (The read operation timed out)')` | `investigations/rca-001-db-error.py` output |
| The server would have waited longer | `innodb_lock_wait_timeout: 50` against `read_timeout=30` | `app/db.py:25` and the probe output |
| The rollback hid the original error | `InterfaceError(0, '')` leaving `transaction()`, `OperationalError(2013, ...)` inside it | `investigations/rca-001-db-error.py` output |
| The rollback log line was never written | Only three lines for `rca001-lockwait`, no `transaction_rollback`, while other failures have one | `investigations/evidence/rca-002.log` lines 682, 693, 694 against line 90 |
| The error code could not carry a MySQL number | `hasattr(sample, "code")` is `False`, `args[0]` is `1205` | `investigations/rca-001-db-error.py` output |
| The fix answers 409 in 8 seconds | `http_status` 409, `duration_ms` 8063.73, `error_code` `BUSY` | `investigations/evidence/rca-002.log`, request `rca001-lockwait` at 10:40 |
| The log now names the database error | `transaction_rollback` with `error_code` `DB_1205` | same log line |
| Nothing was written | `n = 0` for reservations created in the failure window | the query in `investigations/RCA-001.md` |
| The new tests fail on the old code | 5 failed, 5 passed, 95.66 s | `investigations/evidence/before-fix.txt` |
| The new tests pass on the new code | 5 passed, 7.39 s | `investigations/evidence/after-fix.txt` |

## Alternatives considered

Four candidates were tested before this one was accepted. Each was ruled out
with a probe rather than an argument, so the evidence is in
`investigations/evidence/` and in the scripts under `investigations/`.

| Explanation | How it was ruled out |
|---|---|
| The guest was charged twice while the request hung | `rca-002-repro.py`. One charge and one gateway record in every case: a replay returns 200 twice with the same payment id, a key differing only in case is refused, six concurrent requests with one key give one 200 and five 409s, four concurrent requests with different keys give one 200 and three 409s, and a second key after a success is refused. The consistency audit adds the check that matters: no idempotency key is used by more than one payment, no booking holds more than one live payment, and the ledger holds no duplicate key pair. |
| The revenue report disagreed with the database or the gateway ledger | `consistency-audit.py` compared all three over 45 days. No day carried a mismatch flag. |
| The console screens showed the wrong numbers | `console-audit.py` compared the occupancy series, the front-desk queues, the reservation filters, the period filters and the payment success rate against direct SQL. Zero mismatches over 14 nights, and a total of zero for the whole probe. |
| The database was simply slow | The wait sat inside a single `SELECT ... FOR UPDATE`, and 25 of the 28 booking requests in the same log ran in under a second. |

Eight orphan successful payments were also examined and set aside: they are
written by the pytest fixture in `tests/test_workflows.py::test_ist_day`, one
per test run into the shared `harbor_test` database, not by the application.
The count grows by one every time the suite runs.

One false lead is recorded so that it is not repeated: the first consistency
audit compared the application on `harbor_test` with the database on `harbor`
and reported 38 mismatches. Both sides have to read the same database.

## Data affected

- Rows to correct: none.
- Before values: not applicable.
- After values: not applicable.
- Affected row count expected: 0.

The failing transaction blocked on the first statement of the booking
transaction and never reached the insert, so it could not have written
anything. The check is in `release/data-correction-checklist.md`.

## Fix

`app/db.py`:

1. `connect()` sets `innodb_lock_wait_timeout` on every session, from
   `DB_LOCK_WAIT_SECONDS`, default 8 seconds. The socket read timeout is now
   `max(30, lock_wait + 20)`, so it always stays above the lock wait.
2. `lock_conflict()` maps MySQL error 1205 to `Problem(409, "BUSY", ...)`, the
   answer `lock_key()` already gives for contention.
3. `rollback()` is guarded, so a rollback that fails on a dead connection is
   logged as `transaction_rollback_failed` and cannot replace the original
   error.
4. `error_code()` reads the MySQL error number from `args[0]`, so the log
   carries `DB_1205`. The error text is not logged, because it can contain
   data.

`compose.yaml` passes `DB_LOCK_WAIT_SECONDS` through.

## Prevention

- The regression tests in `tests/test_lock_timeout.py` and
  `tests/test_logging.py::test_a_failed_rollback_keeps_the_original_error`
  fail on the old code, so the defect cannot come back unnoticed.
- The database error number is now in the log, so the next occurrence of a
  storage failure names itself instead of arriving as a generic 500.
- The booking path answers a conflict with 409 and the code `BUSY`, which is
  the same shape the payment path already used for `GET_LOCK`, so a client
  has one thing to learn rather than two.
- One gap is left open on purpose: a deadlock, MySQL error 1213, would still
  surface as a 500 with the error code in the log. It was never reproduced,
  so it is not mapped.

## Residual risk

- A transaction that holds a lock for longer than eight seconds will now be
  refused rather than waited out. The booking transaction is short, so this
  has not been seen, but a slow query inside it would now produce a 409
  instead of a slow success. `DB_LOCK_WAIT_SECONDS` is the knob if that
  becomes a problem.
- A deadlock still produces a 500. The log now names it, so it can be
  worked on, but the guest still sees a general error.
- The evidence log covers a short window. The frequency of real lock
  contention in the demonstration dataset is not measured.
