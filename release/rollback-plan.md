# Rollback plan

The rollback plan for the Project 3 release of the Support Ticket & SLA Management lab. It
covers the code change, the data change and the configuration change, because a
release can carry all three.

## What is being released

This release carries one change, DEF-001, the fix for the booking lock wait.
The rest of the plan is the template for the next release.

- Change: DEF-001, the fix for the booking lock wait, in `app/db.py`
- Branch: the Project 3 workspace itself. There is no branch, because
  `support-ticket-sla` is a self-contained copy of the application and nothing in the
  SQL Incident Investigation or API & Log Diagnostics workspace is touched by
  it.
- Ticket: RCA-001, RESOLVED, both SLA targets met
- Data correction included: no. The failing transaction never reached the
  insert, and the check in `data-correction-checklist.md` confirms that no
  row was written in the failure window.
- Report: `release/defect-report-DEF-001.md`

## Before the release

- [ ] The release branch is tagged or noted with a version string.
- [ ] The previous working version is still available and is tagged.
- [ ] The database backup for the release has been taken and checked.
- [ ] The rollback trigger and the person who can pull it are named.
- [ ] The regression suite passed on the release branch.

For this release the previous working version is the pre-fix `app/db.py`,
which is kept in `investigations/evidence/before-fix.txt` as the test output
that proves the difference.

## Rollback triggers

Roll back when any of these is true.

| Trigger | Why |
|---|---|
| A regression test that passed before the change now fails | The change broke existing behaviour |
| The booking or payment flow cannot complete | Guests cannot check in or pay |
| The ticket workflow loses history | The ticket trail is the point of the release |
| The SLA calculation disagrees with the tracker | The two answers must match |
| A data correction touched more rows than expected | The correction was not scoped correctly |
| The application will not start or the health check fails | The release is not serving |

## Rollback steps

### 1. Code

<!-- The exact commands, in order, for the platform you released on. -->

```
```

### 2. Configuration

<!-- Which environment variables go back to which value. -->

| Variable | Released value | Rollback value |
|---|---|---|
| `DB_LOCK_WAIT_SECONDS` | 8 | unset, which returns the session to the MySQL default of 50 |

`DB_LOCK_WAIT_SECONDS` was added by this release. Unsetting it restores the
old behaviour, where the session had no lock wait timeout of its own. Note
that the pre-fix code did not read this variable at all, so rolling back the
code is what actually restores the old timing; the variable is inert on the
old code.

### 3. Data

<!-- Only if the release carried a data correction. The rollback is the
     recorded before values, applied by primary key, inside a transaction, with
     the affected row count checked and the result recorded in
     data_corrections. -->

This release carried no data correction, so there is nothing to roll back.
The demonstration data is synthetic and a reseed rebuilds it.

```sql
```

- [ ] The before values were captured before the correction ran.
- [ ] The rollback statement addresses rows by primary key.
- [ ] The rollback runs inside a transaction and the row count is checked.
- [ ] The rollback result is recorded in `data_corrections`.

### 4. Verification after a rollback

- [ ] `GET /health` returns `{"status":"ok","database":"ok"}`.
- [ ] A booking can be created, paid and cancelled in the browser.
- [ ] The ticket list loads and a ticket detail shows its history.
- [ ] The regression suite passes on the restored version.
- [ ] The rollback is recorded in the release report with the time it happened.

## Rollback time budget

<!-- How long the rollback is expected to take, and what happens to guests in
     that window. -->
