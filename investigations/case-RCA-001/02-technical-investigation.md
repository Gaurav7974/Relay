# Technical investigation

**Ticket reference:** RCA-001
**Investigator:** S. Menon, support lead
**Started:** 23 December 2026, 10:19 UTC
**Linked booking:** none at the time of the report

## Questions I would ask the reporter

1. Which room and which dates was the guest trying to book?
2. Was another request for the same room being handled at the same time?
3. What exactly did the screen show, and did the front desk press the button
   again?
4. Did the guest pay anything, or was the failure before the payment step?
5. Do you have the request id from the response header, or the time on the
   screen?

Answers: the guest was booking from 2027-02-10 to 2027-02-13. Another request
for the same room was being handled at the same moment, which is why the
booking blocked. The screen showed "Unexpected application error" after about
half a minute. The button was pressed once more and it failed the same way.
The failure was on the booking step, before any payment step, so nothing was
charged. The response header carried the request id `rca001-lockwait`, and the
time was 10:27 UTC.

## Hypotheses

1. Hypothesis: the booking path loses the connection to the database.
   - It would be true if: the log holds a driver error rather than a clean
     problem response, and the request duration matches the driver timeout.
   - Evidence to look for: the `duration_ms` of the failed request, and
     whether the driver error appears in the log.
2. Hypothesis: the database itself is slow or overloaded.
   - It would be true if: the time is spread across many statements rather
     than concentrated in one, and unrelated requests are slow as well.
   - Evidence to look for: the duration of other requests in the same log
     window.
3. Hypothesis: the payment path is at fault.
   - It would be true if: the failing route is a payment route, or the payment
     tables are involved.
   - Evidence to look for: the `path` field of the failed request.
4. Hypothesis: a second request charged the guest twice while this one was
   hanging.
   - It would be true if: two payment rows exist for one booking, or two
     gateway records share an idempotency key.
   - Evidence to look for: duplicate rows in `payments` and
     `gateway_transactions`.

## Queries run, with results

The booking route and the timing were read from the application log, because
the request id was the only handle the reporter could give.

```
grep "rca001-lockwait" investigations/evidence/rca-002.log
```

```
{"event":"request_start","ts":"2026-12-23T10:27:11.413Z","method":"POST",...}
{"event":"unhandled_error","level":"ERROR","error_code":"INTERNAL_ERROR","ts":"2026-12-23T10:27:41.464Z",...}
{"event":"request_end","level":"ERROR","http_status":500,"duration_ms":30054.86,"path":"/api/reservations","error_code":"INTERNAL_ERROR","ts":"2026-12-23T10:27:41.467Z",...}
```

This ruled hypothesis 3 in: the route is `/api/reservations`, the booking path,
not a payment route. It also ruled out hypothesis 2, because the whole 30
seconds sit in a single request while the other requests in the same log ran in
milliseconds. And it showed there was no `transaction_rollback` line for a
transaction that certainly failed, which no other failure in the log had.

The session settings the application connects with were read from the server.

```
SHOW VARIABLES LIKE 'innodb_lock_wait_timeout'
SHOW VARIABLES LIKE 'transaction_isolation'
```

```
  innodb_lock_wait_timeout: 50
  transaction_isolation: READ-COMMITTED
```

The application's own connection sets `read_timeout=30`. The server would wait
50 seconds for the lock, the driver would give up after 30. This explained the
duration exactly.

The driver error was then reproduced directly, with the application's own
connection settings, by `investigations/rca-001-db-error.py`.

```
=== 1. the driver error with the application's own connection settings
  after 30.0 seconds
  pymysql.err.OperationalError args=(2013, 'Lost connection to MySQL server during query (The read operation timed out)')
  raised during:
    builtins.TimeoutError args=('The read operation timed out',)

=== 2. the same query through app.db.transaction()
  after 30.1 seconds
  pymysql.err.InterfaceError args=(0, '')
  raised during:
    pymysql.err.OperationalError args=(2013, 'Lost connection to MySQL server during query (The read operation timed out)')
```

This ruled hypothesis 1 in and produced the second half of the cause: the
error that leaves the transaction wrapper is not the error that caused it.

Hypothesis 4 was tested first, because a duplicate charge is the most
expensive mistake to make. `investigations/rca-002-repro.py` ran the same
idempotency key twice, the same key in a different case, six concurrent
requests with one key, four concurrent requests with different keys, and a
second key after a success. The results were one payment and one gateway
record every time: the replay returned 200 twice with the same payment id,
and the extra requests were refused with 409 `PAYMENT_BLOCKED`. The saved
output is in `investigations/evidence/ruled-out-rca-002-repro.txt`. The
consistency audit confirms there is no duplicate row anywhere: no idempotency
key is used by more than one payment, no booking holds more than one live
payment, and the ledger holds no duplicate (type, idempotency_key) pair.
Hypothesis 4 is ruled out.

The other two candidates were also tested and ruled out with their own
probes, `investigations/consistency-audit.py` for the revenue report against
the database and the gateway ledger, and `investigations/console-audit.py` for
the console screens. Both came back with zero mismatches. Details are in
`investigations/RCA-001.md`.

## Timeline

| Time (UTC) | Source | Event |
|---|---|---|
| 10:19:35 | log line 90 | The duplicate-payment probe, `PAYMENT_BLOCKED`, rules out hypothesis 4. |
| 10:26 | Ticket RCA-001 | The ticket was raised. |
| 10:27:11.413 | log line 682 | `request_start`, `rca001-lockwait`. |
| 10:27:41.464 | log line 693 | `unhandled_error`, `INTERNAL_ERROR`. |
| 10:27:41.467 | log line 694 | `request_end`, 500, `duration_ms` 30054.86. |
| 10:34 | ticket event 24 | The cause was confirmed with the database probe. |
| 10:36 | ticket events 25, 26 | Escalated to engineering. |

## Confirmed facts

- The failing request was a booking, `POST /api/reservations`, and it took
  30.05 seconds. Log lines 682, 693 and 694.
- The wait was inside one statement, the `SELECT ... FOR UPDATE` on the room
  row. Confirmed by the probe, which held the same row lock from a second
  session and reproduced the same 30 second wait.
- The server would have waited 50 seconds and the driver gave up after 30.
  The two settings were read from the server and from `app/db.py`.
- The exception that left `app.db.transaction()` was `InterfaceError(0, '')`,
  not the `OperationalError(2013, ...)` that actually happened. The database
  probe output.
- The `transaction_rollback` log line was never written for this request,
  while other failures in the same log do have one. Log lines 90 and 132 for
  the comparison, and the absence for `rca001-lockwait`.
- No reservation row was written by the failed request.

## Still unverified

- How often the lock wait happens in the demonstration dataset. The evidence
  log holds 28 booking requests and only the three from this case are slower
  than a second, but the log is short and the traffic generator does not
  create lock contention on purpose.
- Whether a deadlock, MySQL error 1213, reaches the same path. It was not
  reproduced. The fix maps error 1205 only, so a deadlock would still surface
  as a 500 with the error code in the log.

## How many other records are affected

```
SELECT COUNT(*) AS n FROM reservations
 WHERE created_at BETWEEN '2026-12-23 10:26:00' AND '2026-12-23 10:29:00';
```

```
n = 0
```

One guest request failed. No record was damaged. The defect is in the code
path, not in the data, so the count of affected records is zero and the count
of affected requests is one.

## Root cause

The application connected to MySQL without setting `innodb_lock_wait_timeout`,
so the server default of 50 seconds applied while the driver's socket read
timeout was 30 seconds, and the driver always dropped the connection before
MySQL could report its own error 1205.

`app.db.transaction()` then called `connection.rollback()` inside its `except`
block, on a connection the driver had already closed. That call raised
`InterfaceError(0, '')`, which replaced the real error and stopped the
`transaction_rollback` log line from being written. The error code the log
would have carried came from `getattr(exc, "code", "STORAGE_ERROR")`, which
cannot see a MySQL error number because PyMySQL puts it in `args[0]` and
defines no `.code` attribute.

The guest saw an unexplained 500 after half a minute, and the engineer saw a
log with no database error in it.

## Permanent fix recommended

`app/db.py`:

1. Set `innodb_lock_wait_timeout` on every connection from
   `DB_LOCK_WAIT_SECONDS`, default 8 seconds, so MySQL reports error 1205
   before the driver read timeout. Keep the read timeout above it.
2. Map MySQL error 1205 to `Problem(409, "BUSY", ...)`, the answer the
   application already gives for contention in `lock_key()`.
3. Guard the rollback so a failed rollback cannot replace the original error.
   Log it as `transaction_rollback_failed` instead.
4. Read the MySQL error number from `args[0]` so the log carries `DB_1205`.
   Do not log the error text; it can contain data.

Regression tests belong in `tests/test_lock_timeout.py`, and the rollback
guard needs a test beside `test_rollback_preserves_original_exception` in
`tests/test_logging.py`.
