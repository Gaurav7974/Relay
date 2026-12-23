# Engineering escalation

**Ticket reference:** RCA-001
**From:** S. Menon, support lead
**To:** Engineering, Support Ticket & SLA Management
**Sent:** 23 December 2026, 10:36 UTC
**Severity:** P1

## Environment

- Branch or version: Project 3, the Support Ticket & SLA Management application as inherited from
  Project 2. The investigation and the fix are both in Project 3.
- Database: MySQL 8.0 in Docker, project `harbor-p3`. The reproduction runs
  against the disposable database `harbor_test` in the container
  `harbor-rca002`, so the demonstration data is not touched.
- Configuration that matters: `GATEWAY_MODE=success`, `LOG_TARGET=file`,
  `LOG_FILE=logs/rca-002.log`, `DB_NAME=harbor_test`. The gateway is not
  involved in this defect.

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

3. The probe holds the room row lock from a second database session, so the
   booking request blocks on `SELECT * FROM rooms WHERE id=%s FOR UPDATE` in
   `app/services/reservations.py:58`.

## Expected

A booking that cannot get the room lock because another request holds it
should fail quickly, with a clear and retryable answer, and the log should say
what the database actually refused.

The rule is in SPEC.md section 13 for the answer the application already
gives to contention in `app/db.py:lock_key()`: HTTP 409 with the code `BUSY`
and the message "Request already in progress". The same shape should be used
here.

## Actual

The request hangs for 30 seconds and then answers:

```
HTTP 500
{"error":{"code":"INTERNAL_ERROR","message":"Unexpected application error"},"request_id":"rca001-lockwait"}
```

The application log holds three lines for that request and no database error
anywhere in them:

```
{"event":"request_start","ts":"2026-12-23T10:27:11.413Z","method":"POST",...}
{"event":"unhandled_error","level":"ERROR","error_code":"INTERNAL_ERROR","ts":"2026-12-23T10:27:41.464Z",...}
{"event":"request_end","level":"ERROR","http_status":500,"duration_ms":30054.86,"path":"/api/reservations","error_code":"INTERNAL_ERROR","ts":"2026-12-23T10:27:41.467Z",...}
```

There is no `transaction_rollback` line, even though the transaction failed.
Other failures in the same log do have one.

## Evidence

- Log lines: `investigations/evidence/rca-002.log` lines 682, 693 and 694. The same
  three lines are in `support-ticket-sla/investigations/evidence/after-fix-repro.txt`
  next to the verified run.
- Request IDs: `rca001-lockwait`. Occurrence
  `6fa5182f91754e6db881430875628cdd` for the failing request, and
  `5afaa78c6a274a9781148875fad8cded` for the first verified one.
- Database rows: none. The failing transaction blocked on its first statement
  and never reached the insert, and

  ```
  SELECT COUNT(*) AS n FROM reservations
   WHERE created_at BETWEEN '2026-12-23 10:26:00' AND '2026-12-23 10:29:00';
  ```

  returns `n = 0`.
- Screenshot or output: `support-ticket-sla/investigations/evidence/` holds the probe
  output, the test output before the fix and the test output after it.

## What has been ruled out

These were tested with their own probes, so please do not repeat them.

- **A duplicate payment.** `investigations/rca-002-repro.py`. The same key
  twice returns 200 both times with the same payment id, so there is one
  charge. A key that differs only in case, six concurrent requests with one
  key, four concurrent requests with different keys, and a second key after a
  success are all refused with 409 `PAYMENT_BLOCKED`. The consistency audit
  confirms there is no duplicate row: no key is used by more than one
  payment, no booking holds more than one live payment, and the ledger holds
  no duplicate key pair.
- **The revenue report disagreeing with the database or the gateway ledger.**
  `investigations/consistency-audit.py` compared all three over 45 days. No
  day carried a mismatch flag.
- **The console screens showing the wrong numbers.**
  `investigations/console-audit.py` compared the occupancy series, the
  front-desk queues, the filters and the payment success rate against direct
  SQL. Zero mismatches over 14 nights, and a total of zero for the probe.
- **Orphan successful payments.** These are written by the pytest fixture in
  `tests/test_workflows.py::test_ist_day`, one per test run into the shared
  `harbor_test` database, not by the application. The count grows by one
  every time the suite runs.

One false lead, so it is not repeated: the first consistency audit compared
the application on `harbor_test` against the database on `harbor` and reported
38 mismatches. Both sides have to read the same database.

## Severity and impact

One guest request failed and one guest waited half a minute at the counter.
No record was damaged and no money moved, because the failure happened before
the insert and long before the payment step. The wider risk is that every
booking that contends for a busy room row gets the same treatment, and that
the log gives an engineer nothing to work with when it happens.

## What you need from engineering

Four changes in `app/db.py`:

1. Set `innodb_lock_wait_timeout` on every session, from an environment
   variable, default 8 seconds. It must stay below the driver read timeout of
   30 seconds, and the read timeout should be kept above it.
2. Answer MySQL error 1205 with HTTP 409 and the code `BUSY`, the shape
   `lock_key()` already uses for contention.
3. Guard the rollback inside `transaction()` so a rollback that fails on a
   dead connection cannot replace the original error.
4. Put the MySQL error number in the log, read from `args[0]`, without the
   error text, which can contain data.

With regression tests that fail before the change and pass after it.
