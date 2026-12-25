# Relay release report

**Lab release:** 23 December 2026

**Scope:** Ticket workflow, SLA tracking and booking lock timeout

**Review:** AI-assisted lab investigation and release recommendation

## Release scope

| Area | Evidence |
|---|---|
| Tickets and event history | [Ticket service](../app/services/tickets.py), [ticket pages](../app/templates/tickets.html) |
| SLA targets | [SLA calculations](../app/services/sla.py), separate response and resolution deadlines, 75% at-risk threshold |
| Incident and fix | [RCA-001](../investigations/RCA-001.md), [defect report](defect-report-DEF-001.md) |
| Tracker | [SLA workbook](../tracker/sla_tracker.xlsx), [verification script](../scripts/verify_tracker.py) |
| Regression coverage | [Lock timeout tests](../tests/test_lock_timeout.py), [logging tests](../tests/test_logging.py) |

## Booking timeout

A request blocked on a room lock returned HTTP 500 after 30.05 seconds in the
lab probe. The driver read timeout occurred before the MySQL lock timeout.
An unguarded rollback then replaced the original database error.

The fix sets the session lock wait timeout to eight seconds by default,
maps MySQL error 1205 to HTTP 409 `BUSY`, and preserves the original error
if rollback fails. The repeated probe returned 409 after 8.03 seconds. Neither
run wrote a booking. No data correction was needed.

The [investigation evidence](../investigations/evidence/) includes the probe
and regression output. Duplicate payment, revenue mismatch and console
display issues were checked as alternative explanations.

## Verification record

The following results were recorded during the lab release. They are
historical results and should be rerun after code or environment changes.

| Check | Recorded result |
|---|---|
| Initial pytest run | 59 passed, 1 warning |
| Lock and rollback regression checks | 5 passed after the fix |
| Database validation | 50,000 stays, 49,093 payment attempts, 2,464 refunds |
| Postman | 27 requests, 81 assertions, 0 failed |
| Tracker comparison | 13 tickets, no mismatch, 84 formulas, 2 pivot tables |
| Ruff and mypy | Passed |
| 25 December pytest rerun | 63 passed |

## Risks and limits

- A lock wait now returns 409 after the configured timeout. Clients should
  handle the retryable response.
- MySQL deadlock error 1213 was not reproduced or mapped in this investigation.
- The tracker uses a fixed reference time for comparison. The application
  uses the current clock, so results can diverge as time passes.
- Ticket search has no secondary index. Its performance was not measured
  under production traffic.
- The lab has no authentication. The hosted demo is read-only and hides
  diagnostic pages. Keep the writable lab on a trusted local network.

## Rollback

Restore the prior code revision if the fix causes a regression. Reseed
disposable lab data only if needed. Back up any data that must be retained
before reseeding.

## Lab decision

**Recommendation:** Release the fix in the lab. The reproduced failure is
covered by regression tests and the recorded checks passed. The simulated
ticket remains resolved until the guest confirms the booking dates.
