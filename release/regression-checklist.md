# Regression checklist

Run this before and after any change to the booking, payment or ticket code.
Each item is a check with a pass condition, not a description of a mood.

## Booking

- [ ] A booking on a free room is accepted with a booking reference.
- [ ] The total equals nights x nightly rate x 1.12, rounded to two decimals.
- [ ] The nightly rate is copied onto the reservation at booking time.
- [ ] A second booking for an overlapping room is refused with 409
      `ROOM_UNAVAILABLE`.
- [ ] A back-to-back booking is accepted: one guest checks out and the next
      checks in on the same day.

## Availability

- [ ] A room with an overlapping `PENDING`, `CONFIRMED` or `CHECKED_IN`
      reservation is not offered.
- [ ] A cancelled or checked out reservation does not block the room.
- [ ] A stay with an invalid range is refused with 400.

## Payment

- [ ] A full payment confirms the booking.
- [ ] A payment that does not cover the total is refused.
- [ ] A payment without an `Idempotency-Key` header is refused with 400.
- [ ] The same idempotency key twice produces one payment and one gateway
      record.
- [ ] Two simultaneous payment requests for one booking produce one charge.
- [ ] A declined payment leaves the booking `PENDING`.

## Payment retry and gateway timeout

- [ ] `GATEWAY_MODE=timeout_after_charge` returns 504 and leaves the payment
      `UNKNOWN`.
- [ ] A retry after a timeout is refused until the payment is verified.
- [ ] Verifying an `UNKNOWN` payment settles it against the gateway record.
- [ ] The gateway ledger holds exactly one charge for the booking.

## Cancellation

- [ ] A `PENDING` or `CONFIRMED` booking can be cancelled.
- [ ] A `CHECKED_IN`, `CHECKED_OUT` or `CANCELLED` booking cannot.
- [ ] Cancelling sets the status to `CANCELLED` and records `cancelled_at`.

## Refund

- [ ] Cancelling 48 hours or more before the 14:00 IST check-in refunds the
      full amount paid.
- [ ] Cancelling inside 48 hours refunds the amount paid minus one night
      including tax, and never below zero.
- [ ] Total refunds never exceed the successful payments.
- [ ] A second cancellation does not create a second refund.

## Revenue reporting

- [ ] Revenue for a date is successful payments minus successful refunds for
      that IST calendar date.
- [ ] A payment at 18:29:59 IST belongs to the earlier day.
- [ ] A refund is subtracted on the date it was processed.

## Reservation search

- [ ] Search by booking reference returns that booking.
- [ ] Search by last name returns the matching stays.
- [ ] Search by phone returns the matching stays.
- [ ] Search filters combine, and pagination returns the next page.

## Ticket workflow

- [ ] A ticket is created with a reference, a priority and a category.
- [ ] A ticket can be linked to a booking.
- [ ] A work note is appended to the history and never replaces it.
- [ ] A status change is allowed only for a valid status value.
- [ ] `first_response_at` is set on the first staff action.
- [ ] `resolved_at` is set on `RESOLVED`, `closed_at` on `CLOSED`.
- [ ] Reopening clears the finish timestamps and records the event.
- [ ] The ticket list filters by priority, category and status.
- [ ] Escalating records the developer note in the history.

## SLA calculation

- [ ] The targets are 15 minutes and 4 hours for P1, 30 minutes and 8 hours
      for P2, 4 hours and 72 hours for P3, 24 hours and 120 hours for P4.
- [ ] A new ticket is on track.
- [ ] A ticket is at risk at exactly 75% of the target.
- [ ] A ticket is breached once the target has passed.
- [ ] A finished ticket with no response timestamp is breached, not met.
- [ ] A deadline that crosses midnight is calculated on the calendar day it
      falls on.
- [ ] The application and the Excel tracker give the same answer for the same
      ticket and the same reference timestamp.

## Database layer

These cover DEF-001. Run them after any change to `app/db.py` or to the
MySQL session settings.

- [ ] Every connection sets `innodb_lock_wait_timeout`, and the value is
      below the socket read timeout.
- [ ] A booking that waits for a busy room row is refused with 409 `BUSY`,
      not 500.
- [ ] The refusal arrives in seconds, not in half a minute.
- [ ] The log records `transaction_rollback` with the database error number,
      for example `DB_1205`.
- [ ] The log does not carry the database error text, only the number.
- [ ] A rollback that fails on a dead connection does not replace the
      original error, and it is logged as `transaction_rollback_failed`.
- [ ] A storage failure that is not a lock conflict is still reported as an
      internal error, with its number in the log.

## Data correction

- [ ] The rows to correct were selected with a `SELECT` before any update.
- [ ] The correction runs inside a transaction.
- [ ] The before values were saved.
- [ ] The update addressed the rows by primary key.
- [ ] The affected row count was checked.
- [ ] The rows were read again before the commit.
- [ ] The result was recorded in `data_corrections`.
- [ ] A rollback path existed before the change was committed.
