# Shift handover

**Date:** 23 December 2026
**Shift:** 10:00 to 14:00 UTC
**Outgoing:** S. Menon
**Incoming:** the next support engineer

## Open tickets

| Ticket | Priority | Status | SLA state | Owner | Next action | Deadline |
|---|---|---|---|---|---|---|
| RCA-001 | P1 | RESOLVED | Response met, resolution met | S. Menon | Close the ticket after the guest confirms the dates | Guest reply, then close |
| RCA-002 | P2 | Not raised | Not started | Unassigned | Raise it and work the duplicate-payment case from Project 2 | Not set |
| RCA-003 | P1 | Not raised | Not started | Unassigned | Raise it and work the gateway-timeout case from Project 2 | Not set |

RCA-002 and RCA-003 are the two Project 2 cases still marked "not raised" in
the tracker. They are worksheets, not tickets: there is no ticket row for
them yet.

## Work in progress

Nothing. RCA-001 was carried from the first report to the verified fix inside
this shift and is waiting on the guest.

The investigation record is complete and must not be lost:

- `investigations/RCA-001.md` is the worksheet with the evidence.
- `investigations/case-RCA-001/` holds the ticket, the investigation, the
  escalation, both customer replies, the root cause analysis, this handover
  and the knowledge base article.
- `investigations/evidence/` holds the probe output and the test output from
  before and after the fix.
- `investigations/rca-001-repro.py` and `investigations/rca-001-db-error.py`
  reproduce the defect on demand. The other probes in that folder rule out
  the duplicate-payment, revenue-report and console-screen explanations, so
  do not run them again unless the code changes.

## With engineering

Nothing is with engineering. The escalation sent at 10:36 UTC was answered
in the same shift by the fix in `app/db.py`, and the same engineer who
escalated it applied the fix and verified it at 10:40 UTC.

One question is still open for whoever takes the next case: a deadlock,
MySQL error 1213, would still reach the guest as a 500. It was never
reproduced, so it was not mapped. Error 1205 is mapped and answered with 409.

## Awaiting the guest

| Ticket | Guest | Waiting for | Last heard |
|---|---|---|---|
| RCA-001 | Anita Kulkarni | Confirmation that the dates on `HD-5CB9D474E6` are right, so the ticket can be closed | Resolution sent 23 December 2026, 10:46 UTC |

The booking is `PENDING`. It becomes `CONFIRMED` when the payment is taken.
That is the normal flow, not part of this defect.

## Things that will bite the next shift

- The booking path now refuses a room that stays locked for more than eight
  seconds, with HTTP 409 and the code `BUSY`. That is a change in behaviour
  from the old 500, so a client that used to read 500 may need to read 409.
- `DB_LOCK_WAIT_SECONDS` is new. It defaults to 8 and is set on the app
  service in `compose.yaml`. If a booking starts failing with 409 under
  normal load, that value is the first thing to look at.
- `db/seed_case.py` adds the RCA-001 ticket to a database that already
  exists. It is safe to run more than once; it does nothing if the ticket is
  already there.
- The tracker register has 21 rows and no room to spare. `LAST_ROW` in
  `scripts/build_tracker.py` and `scripts/verify_tracker.py` is 23, which is
  21 rows from row 3. A new ticket means one of the "not raised" case rows
  has to go, or `LAST_ROW` has to be raised in both scripts.

## Numbers for this shift

| Number | Where it came from |
|---|---|
| 1 ticket raised | The application, `GET /api/tickets` |
| 1 ticket resolved | The application, `GET /api/tickets/RCA-001`, status RESOLVED |
| 0 records damaged | `SELECT COUNT(*)` over the reservations written in the failure window |
| 0 money at risk | The failure was before the payment step |
| 30.05 seconds, then 500 | `duration_ms` 30054.86 in `investigations/evidence/rca-002.log` line 694 |
| 8.03 seconds, then 409 | `duration_ms` 8063.73 in the same log, after the fix |
| 4 candidates ruled out | `investigations/RCA-001.md`, each with its own probe |
| 5 new tests, all failing before the fix | `investigations/evidence/before-fix.txt` |

## Notes and risks

- The whole case is a laboratory exercise with synthetic data. It is not
  affiliated with HotelKey and no real guest or booking is involved.
- The evidence container `harbor-rca002` is still running on the disposable
  database `harbor_test`. Remove it with `docker rm -f harbor-rca002` when the
  case is closed.
- `investigations/evidence/rca-002.log` holds the whole evidence trail, including the traffic generator
  runs from the other probes. The container wrote it to the mounted `logs`
  folder and it was copied into the repository.
- The eight orphan successful payments in `harbor_test` are written by the
  pytest fixture, one per test run. They are not application output and need
  no correction.
