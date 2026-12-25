# Customer resolution response

**Ticket reference:** RCA-001
**To:** Anita Kulkarni, by email to the address on the booking
**Sent:** 23 December 2026, 10:46 UTC
**Sent by:** S. Menon, support lead

## Message

Dear Ms Kulkarni,

As promised, here is where your booking ended up.

Your original request failed because of a fault in our booking system. When
another request for the same room was being processed at the same time, our
booking service waited for the room to free up, gave up after half a minute,
and then returned a general error instead of a clear one. Your request never
reached the point where the booking is saved, so nothing was booked and nothing
was charged. There is no charge to reverse.

We have fixed the fault. The booking service now stops waiting at eight
seconds and tells us plainly that the room is being booked by someone else,
and we can see the database error in our records when it happens, so the same
problem will not be invisible next time.

Your booking is now in place:

- Booking reference: HD-5CB9D474E6
- Room: 110, Courtyard
- Arrival: 10 February 2027
- Departure: 13 February 2027
- Three nights, total 6,048.00 including tax

Please check that these are the dates you wanted. If anything is different,
reply to this message and we will change it.

Nothing further is needed from you.

Kind regards,
S. Menon
Support lead

## What was done

- The cause was reproduced on the laboratory system with a script, so the
  behaviour could be seen rather than guessed at.
- The booking service was changed so that a room that is busy for too long
  produces a clear, retryable answer in eight seconds instead of a general
  error after thirty seconds.
- The application log now records which database error refused the request,
  so a future occurrence can be traced without repeating this investigation.
- Regression tests were added. They fail on the old code and pass on the new
  code, and they are part of the release checklist.
- The guest's booking was retried on the fixed system and completed as
  `HD-5CB9D474E6`.

## Money or stay affected

No money moved. The failure was on the booking step, before any payment step,
so no payment was attempted and no charge needs reversing. The total of
6,048.00 for three nights at 1,800.00 per night including tax was calculated
by the application on the retry, not quoted from the failed attempt.

## Follow up

Nothing further is needed from the guest. The owner of the case is S. Menon,
and the ticket stays open until the guest confirms the dates, or is closed by
support after 23 December 2026.

## Internal notes

- Internal references, ticket RCA-001, the request id `rca001-lockwait` and
  the investigation detail are deliberately left out of the message.
- The booking `HD-5CB9D474E6` was created by
  `investigations/case-booking.py` on the fixed build, so the reference and
  the total in this letter are the values the application actually produced.
- The guest's booking status is `PENDING`. It becomes `CONFIRMED` when the
  payment is taken, which is the normal flow and not part of this defect.
- The defect was a failure in the booking path, so no data correction was
  needed. The investigation confirmed that no data correction was needed.
