# Data correction review checklist

The correction is the owner's work. This checklist is what to check when the
owner brings a correction for review, and what to hand them before they start.
Nothing here runs a statement against the database on the owner's behalf.

## Case record: RCA-001, 23 December 2026

**Outcome: no data correction was needed, and none was made.** This section
records why, so the next reviewer does not have to look for a correction that
does not exist.

DEF-001 is a booking request that failed while waiting for a room lock. The
failure happened on the first statement of the booking transaction, the
`SELECT ... FOR UPDATE` on the room row, so the transaction never reached the
`INSERT` and never wrote anything.

The check, run on the disposable database the reproduction used:

```
SELECT COUNT(*) AS n FROM reservations
 WHERE created_at BETWEEN '2026-12-23 10:26:00' AND '2026-12-23 10:29:00';
```

```
n = 0
```

The probe also read the room back after the failure and found no reservation
for it. The newest reservations in the database at that moment had been
written at 10:21:53 by the traffic generator, before the failure.

Two other things were looked at and deliberately not corrected:

- Eight successful payments in the test database have no gateway reference.
  They are written by the pytest fixture in
  `tests/test_workflows.py::test_ist_day`, one per test run, and they are not
  application output. Correcting them would be correcting the test suite's
  own records.
- The guest's booking `HD-5CB9D474E6` is `PENDING`. That is the normal state
  of a booking before its payment is taken. It is not wrong data.

If a correction is ever needed for a case like this, the checklist below
applies unchanged.

## Before the correction

- [ ] The exact rows are known. A `SELECT` was run and the result was kept.
- [ ] The row count is known. The number of affected rows is written down.
- [ ] The rule that says the data is wrong is written down, with its source.
- [ ] The before values were captured in full, not just the changed columns.
- [ ] The rows are addressed by primary key, never by a loose filter.
- [ ] The correction runs inside a transaction: `START TRANSACTION;` before,
      `COMMIT;` or `ROLLBACK;` after.
- [ ] The rollback statement exists before the commit, using the captured
      before values.
- [ ] No payment row is deleted. A real second charge needs a refund, not a
      deletion. A duplicate database record with no second charge is marked
      `VOID_DUPLICATE`.

## During the correction

```sql
START TRANSACTION;

-- 1. capture the rows first
SELECT id, status, amount, paid_at FROM payments WHERE id IN (...);

-- 2. apply the change by primary key
UPDATE payments SET status = 'VOID_DUPLICATE' WHERE id = ...;

-- 3. check the affected row count matches what was expected
SELECT ROW_COUNT() AS changed;

-- 4. read the rows again
SELECT id, status, amount, paid_at FROM payments WHERE id IN (...);

-- 5. record the correction in the same transaction
INSERT INTO data_corrections
    (ticket_id, table_name, record_id, before_json, after_json, reason, performed_by)
VALUES
    (..., 'payments', ..., '...', '...', '...', '...');

-- 6. commit only when step 3 and step 4 both look right
COMMIT;
```

## After the correction

- [ ] The affected row count equals the expected count.
- [ ] The rows read back with the intended values.
- [ ] The `data_corrections` row exists with the ticket reference, the table
      name, the record id, the before and after values, the reason and the
      person who performed it.
- [ ] The business rule that the correction restores is checked with a query
      that would have failed before the correction.
- [ ] The application reads the corrected rows as intended: the reservation,
      the payment and the revenue report.
- [ ] The log was checked for the affected period to make sure the correction
      did not hide a second, different problem.
- [ ] The regression suite still passes.
- [ ] The investigation report was updated with the correction and its
      validation.

## Review points the assistant applies

When the owner submits a correction, the assistant checks:

1. **Correct row selection.** Are exactly the affected rows updated, with the
   reason for that selection?
2. **Transaction safety.** Does the correction run inside a transaction and
   leave a clean state either way?
3. **Before and after evidence.** Are the before values captured, and are the
   rows read back after the update?
4. **Rollback handling.** Is there a way back, and is it written down?
5. **Affected row count.** Was the count checked against the expectation?
6. **Audit recording.** Is the correction recorded in `data_corrections`?
7. **Validation completeness.** Does the validation prove the rule is restored,
   rather than only proving the row changed?

Destructive database operations are not executed without explicit
authorisation, and the correction is written by the owner.
