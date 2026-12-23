# Deployment smoke test checklist

Run this against the public demonstration URL before the link is put in a
portfolio, and again after any redeploy. Record the result next to each check.
A check that was not run stays blank.

**URL:** ____
**Date:** ____ (UTC)
**Checked by:** ____

## Service

- [ ] `GET /health` returns 200 with `"database":"ok"`. Result: ____
- [ ] The health response carries an `X-Request-ID` header. Result: ____
- [ ] The page loads over HTTPS and the certificate is valid. Result: ____
- [ ] The application log shows the start event and no traceback. Result: ____

## Database

- [ ] The health check confirms the database connection. Result: ____
- [ ] The reservation list shows seeded stays. Result: ____
- [ ] The revenue report for a seeded date shows the expected totals. Result: ____

## Reading

- [ ] The overview page loads. Result: ____
- [ ] `/reservations` loads and the search returns a seeded stay. Result: ____
- [ ] A reservation detail page loads and shows its payments. Result: ____
- [ ] `/reports/daily-revenue` loads. Result: ____
- [ ] `/tickets` loads and shows the practice tickets with their SLA states.
      Result: ____
- [ ] A ticket detail page loads and shows its activity timeline. Result: ____

## Writes are refused

- [ ] `POST /api/tickets` returns 403 with the code `READ_ONLY`. Result: ____
- [ ] `POST /api/reservations` returns 403 `READ_ONLY`. Result: ____
- [ ] `POST /api/reservations/1/payments` returns 403 `READ_ONLY`. Result: ____
- [ ] `PATCH /api/tickets/1` returns 403 `READ_ONLY`. Result: ____
- [ ] The ticket count did not change after the write attempts. Result: ____

## Nothing private is reachable

- [ ] `/logs`, `/traces`, `/activity`, `/payments` and `/investigations` return
      404. Result: ____
- [ ] `/openapi.json` returns 404. Result: ____
- [ ] No response body or header contains a database password, a `DB_` setting
      or an absolute path to a private file. Result: ____
- [ ] No investigation worksheet, answer key or raw log file can be reached
      through any route. Result: ____

## The data is synthetic

- [ ] Guest names, emails and phone numbers are the seeded synthetic values.
      Result: ____
- [ ] The ticket rows are the practice tickets and are labelled as practice
      data. Result: ____
- [ ] No payment is described as a real payment. Result: ____

## Assets and presentation

- [ ] The stylesheet and the icon load, the page is not unstyled. Result: ____
- [ ] The browser console has no errors. Result: ____
- [ ] The layout is readable at 1280 pixels wide and at 390 pixels wide.
      Result: ____

## Sign off

- [ ] Every check above has a recorded result.
- [ ] Any check that failed has an owner and a date.
- [ ] The demonstration is announced only when every write check passed.
