# Incident ticket

**Ticket reference:** RCA-001
**Raised:** 23 December 2026, 10:26 UTC
**Raised by:** S. Menon (support lead, on behalf of the front desk)
**Reported by:** Front Desk Agent
**Category:** Booking
**Priority:** P1
**Status:** RESOLVED

The ticket is a real row in the Support Ticket & SLA Management application. It can be read at
`GET /api/tickets/RCA-001` or on the screen at `/tickets`, and the Excel
tracker reads the same row.

## Priority justification

P1, not P2, because the booking function was blocked for a guest standing at
the counter: the request held the screen for 30 seconds and then failed with
an error the front desk could not explain or recover from in front of the
guest. The rule in SPEC.md section 13 makes a blocked booking P1.

It is not a P0. No money moved, no booking was created, and no other record
was damaged: the transaction blocked on its first statement and never reached
the insert. The query for rows written in the failure window returned zero.
The defect was in the booking path, not in the payment path, so no payment
was at risk.

## Complaint as reported

"A booking request for a room that another request was already taking came
back with 'Unexpected application error' after about half a minute. Reception
could not tell from the screen whether the booking had gone through, and the
guest was waiting at the desk."

## Immediate actions already taken

- The front desk repeated the booking once. It failed the same way.
- Support asked for the request id from the failed response header, which was
  `rca001-lockwait`.
- Support searched the application log for that request id and found a
  `request_start`, an `unhandled_error` and a `request_end` with the status
  500, and nothing in between. There was no database error anywhere in it.
- Support told the guest that no booking had been created and that nothing had
  been charged, and asked the guest to wait while the cause was found.

## Links

- Linked booking: none at the time of the report. The guest's booking was
  created after the fix, as `HD-5CB9D474E6`, and is described in the
  resolution response.
- Related log request IDs: `rca001-lockwait`, occurrences
  `6fa5182f91754e6db881430875628cdd` (failing),
  `5afaa78c6a274a9781148875fad8cded` and `7bd33a1cfb384e0eb7576577151f963c`
  (verified).
- Related tickets: RCA-001 is the only ticket for this defect. The other two
  Project 2 cases, RCA-002 and RCA-003, are still open in the tracker.
- Investigation: `investigations/RCA-001.md`.

## Next step and owner

Owner: S. Menon. Next step: confirm the cause in the database layer and fix
the booking timeout.
