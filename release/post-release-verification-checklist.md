# Post release verification checklist

Run this after the release is live and before the ticket is closed. Every check
names the evidence that must be attached to the ticket.

## Service

- [ ] `GET /health` returns `{"status":"ok","database":"ok"}` with the
      `X-Request-ID` header present. Evidence: ____
- [ ] The application starts without an error in the log. Evidence: ____
- [ ] The database connection is the expected one. Evidence: ____

## Core behaviour

- [ ] A booking can be created in the browser. Evidence: ____
- [ ] The booking appears in the reservation list with the right total.
      Evidence: ____
- [ ] A payment can be taken on a pending booking. Evidence: ____
- [ ] A cancellation produces the expected refund. Evidence: ____
- [ ] The revenue report for a date with settlements is correct. Evidence: ____

## Ticket workflow

- [ ] A ticket can be raised. Evidence: ____
- [ ] A work note is appended and the history keeps every earlier event.
      Evidence: ____
- [ ] The status and priority can be changed and the change is recorded.
      Evidence: ____
- [ ] The SLA deadlines and states on the ticket screen match the tracker for
      the same ticket. Evidence: ____

## Public demonstration, when the release includes one

- [ ] The public URL loads over HTTPS. Evidence: ____
- [ ] Every write route refuses with 403 `READ_ONLY`. Evidence: ____
- [ ] No database credential appears in the page, the response headers or the
      log. Evidence: ____
- [ ] No private investigation file, worksheet or log is reachable.
      Evidence: ____
- [ ] The demonstration shows synthetic data only. Evidence: ____

## Closure

- [ ] The release report is updated with the observed results.
- [ ] The rollback plan is attached to the ticket and still applies.
- [ ] The customer reply has been sent and is attached.
- [ ] The ticket is closed with a closing event that names the release.
- [ ] The knowledge base article, if one was needed, is written and reviewed.
