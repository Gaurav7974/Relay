# Release report

**Release:** Project 3, ticket to release
**Prepared:** 23 December 2026
**Prepared by:** the assistant, from the work it carried out
**Decision owner:** the project owner asked for this report to be completed end
to end, so the decision below is the assistant's recommendation, made on the
evidence in this report. The owner can overrule it.

## What this release contains

| Part | What it is | Where |
|---|---|---|
| Ticket management | Tickets can be created, read, changed and escalated. Every change is appended to `ticket_events`, so the history is never overwritten. | `app/services/tickets.py`, `app/pages.py`, `app/templates/tickets.html` |
| Ticket schema | `tickets`, `ticket_events` and `data_corrections` tables | `db/schema.sql` |
| SLA clock | The targets from SPEC.md section 13, calendar time, at risk at 75%, breached after the target, response and resolution tracked separately | `app/services/sla.py`, `docs/sla-rules.md` |
| API | `GET, POST /api/tickets`, `GET, PATCH /api/tickets/{id}`, `POST /api/tickets/{id}/events` | `app/main.py` |
| Excel tracker | Five sheets, live formulas, conditional formatting, data validation and two real pivot tables | `tracker/sla_tracker.xlsx` |
| Templates | Incident ticket, acknowledgement, investigation, escalation, root cause, customer reply, handover, knowledge base | `templates/` |
| QA and release set | Test plan, case register, regression checklist, defect template, rollback plan, post-release checklist | `release/` |
| Hosting readiness | Provider comparison with verified limits, deployment steps, smoke test checklist, backup and recovery | `deployment/` |
| **One investigated case, end to end** | **A real defect from the inherited LogTrail code, investigated with real evidence, fixed, covered by a regression test, and released with the full document chain.** | **`investigations/`, `release/defect-report-DEF-001.md`** |

## The case in this release: RCA-001

**Defect.** A booking request that had to wait for a room that another request
was holding hung for 30 seconds and then answered HTTP 500
`INTERNAL_ERROR` with the message "Unexpected application error". The
application log for that request held three lines and no database error at
all, so the cause could not be read off the log.

**Root cause.** The MySQL session set no `innodb_lock_wait_timeout`, so the
server waited its default of 50 seconds while the driver's socket read timeout
was 30 seconds, and the driver always dropped the connection first. The error
handler then called `connection.rollback()` unguarded on that dead connection;
the rollback raised a second exception, which replaced the real one and
stopped the `transaction_rollback` log line from being written. The error code
the log would have carried came from `getattr(exc, "code", ...)`, which cannot
see a MySQL error number, because PyMySQL puts it in `args[0]`.

**Fix.** `app/db.py` now sets `innodb_lock_wait_timeout` on every session
(`DB_LOCK_WAIT_SECONDS`, default 8), maps MySQL error 1205 to a 409 `BUSY`
conflict, guards the rollback so it cannot hide the original error, and puts
the database error number in the log.

**Before and after, from the live probe:**

| | Before the fix | After the fix |
|---|---|---|
| Status | 500 `INTERNAL_ERROR` | 409 `BUSY` |
| Time to answer | 30.05 seconds | 8.03 seconds |
| Log lines | `request_start`, `unhandled_error`, `request_end` | `request_start`, `transaction_rollback` with `error_code` `DB_1205`, `request_end` |
| Rows written | none | none |

**Four other explanations were tested and ruled out** with their own probes:
a duplicate payment, a revenue report that disagrees with the database or the
gateway ledger, seven orphan payments written by the test suite itself, and
the console screens showing the wrong numbers. The evidence is in
`investigations/evidence/`.

**The document chain** is in `investigations/case-RCA-001/`: incident ticket,
technical investigation, engineering escalation, customer acknowledgement,
customer resolution response, root cause analysis, shift handover and
knowledge base article. The ticket itself is a real row in the application,
reference RCA-001, status RESOLVED, with six events in its history and every
SLA target met.

**No data correction was needed.** The failing transaction blocked on its
first statement and never reached the insert, and the check in
`release/data-correction-checklist.md` confirms that no row was written in the
failure window.

## Tests that were run

| Command | Result |
|---|---|
| `docker compose exec app python -m pytest -q` | 59 passed, 1 warning, 13.42 s (rerun against the rebuilt image) |
| `docker compose exec app python -m db.validate` | Validated 50,000 seed stays, 49,093 payment attempts, 2,464 refunds |
| `python scripts/run_postman.py` | 27 requests, 81 assertions, 0 failed across the three gateway modes |
| `python scripts/verify_tracker.py` | 13 tickets compared, no mismatch, 84 live formulas, 2 real pivot tables |
| `python -m ruff check .` | All checks passed |
| `python -m ruff format --check .` | All files already formatted, no changes needed |
| `python -m mypy app db scripts` | Success: no issues found in 26 source files |
| Browser check of `/tickets`, `/tickets/13` and `/investigations` | All three render, no console messages |

**Post-release update, 25 December 2026.** The report above is the 23 December
release record. After it, a read-only demonstration was deployed to Railway
and the dashboard was redesigned around SLA risk. Re-verification on 25
December: **63 tests passed** in 14.20 s, `ruff check`, `ruff format --check`
(87 files) and `mypy app db scripts` are clean, and the live demo passed HTTP
and browser checks at 1440 px and 390 px. Details are in
[docs/verification.md](../docs/verification.md) and
[deployment/railway.md](../deployment/railway.md). The Postman collection,
`db.validate` and `verify_tracker.py` were not re-run after the redesign. The
original "nothing was deployed" statement below was true when the report was
written and is superseded by this paragraph.

Three defects were found and fixed while preparing this release.

1. **DEF-001, the booking timeout.** The inherited database layer, described
   above. It is the defect this release exists for, it is reproduced by
   `investigations/rca-001-repro.py`, and it is covered by five regression
   tests that fail on the old code and pass on the new one. The full report
   is `release/defect-report-DEF-001.md`.
2. The ticket filter form used a Python list comprehension inside a Jinja
   template, which Jinja does not support. Every ticket list request returned
   500. Fixed by writing the option elements with a Jinja loop.
   (`tests/test_tickets.py::test_operator_ticket_pages` catches it.)
3. The workbook formula for the first response status ignored a recorded first
   response on a ticket that was still open, so four tickets were marked
   breached in the workbook while the application had them met. Fixed and now
   proved by `scripts/verify_tracker.py`.

The SLA unit test that failed on the first run was the test's fault, not the
code's: it contradicted rule 3 in `docs/sla-rules.md`. The test was corrected
and a second case was added for the genuinely missing timestamp.

After the defect work, the docstrings and the long comments were taken out of
the whole codebase. The house rule in `AGENTS.md` is now the one the owner
asked for: no docstrings, and short one-line comments only where the code
cannot explain itself. Nothing in the behaviour changed, and the suite, the
linter, the formatter and the type checker were all rerun against the rebuilt
image.

## Open risks

| Risk | Why it matters | Status |
|---|---|---|
| A transaction that holds a lock for longer than eight seconds is now refused rather than waited out | A slow query inside a booking would produce a 409 instead of a slow success | Accepted. `DB_LOCK_WAIT_SECONDS` is the knob. The booking transaction is short and no such case was seen. |
| A deadlock, MySQL error 1213, still reaches the guest as a 500 | It was never reproduced, so it was not mapped | Open and accepted. The log now names the error, so it can be worked on. |
| The booking path answers 409 `BUSY` where it used to answer 500 | A client that reads 500 may need to read 409 | Accepted and documented in the knowledge base article. |
| The evidence log covers a short window | The frequency of real lock contention in the demonstration dataset is not measured | Open and accepted. The probe reproduces it on demand. |
| The tracker and the application are compared at one reference timestamp | The workbook uses a fixed `As of (UTC)` cell so a demonstration is reproducible. The application uses the real clock. They agree at the same instant and drift apart over time. | Accepted and documented in the workbook instructions. |
| The seeded practice tickets are dated relative to the moment the seed runs | Re-seeding produces different timestamps. The stays keep a fixed seed and are repeatable relative to the IST seed date. The RCA-001 ticket keeps its fixed investigation dates, because they record a real event. | Accepted. |
| There is no authentication | The public demonstration is safe only because `APP_MODE=demo` refuses every write and the private routes return 404. | Mitigated, verified in `tests/test_tickets.py::test_demo_mode_refuses_writes`. |
| The free hosting tier holds a 0.5 GB volume | The local MySQL directory for the full 50,000 stays measured about 246 MB, which fits with limited headroom. The live demo uses `SEED_STAYS=50000`; a larger dataset would not fit. | Documented in `deployment/railway.md`. |
| The ticket table has no secondary index | Ticket search by reference or title is a scan. The dataset is small, and SPEC.md keeps indexing for Project 1. | Accepted for now. |
| The workbook needs Excel to rebuild the pivot tables | `scripts/build_tracker.py` writes the workbook and `scripts/add_pivot.ps1` adds the pivot tables in Excel. A machine without Excel keeps the formulas but not the pivots. | Documented. |

## What was deliberately not done

- Nothing was deployed, no account was created and no paid resource was
  started.
- No data correction was written or executed. `data_corrections` exists for
  the owner to record a correction they have made, and the case record in
  `release/data-correction-checklist.md` explains why this case needed none.
- No fault was planted and no prepared solution was read.
- The two remaining Project 2 cases, RCA-002 and RCA-003, were **not**
  investigated. They are still marked "not raised" in the tracker. RCA-002 was
  probed during this work and showed no duplicate payment, but that is a
  ruled-out hypothesis inside RCA-001, not an investigation of RCA-002.
- This work did not modify Project 1 or Project 2. Every file changed by it is in
  Project 3. Project 1 is still byte for byte as it was.
- Project 2 changed **after and outside this work**, on 23 December 2026 between
  15:44 and 16:16, when the owner ran a separate OpenCode session in the lab
  folder titled "Simplify project-2 codebase for interviews". That session
  rewrote 19 source files in Project 2 (1252 lines added, 515 removed), ran
  `ruff format` over them, ran the Project 2 test suite, and rebuilt the
  Project 2 image at 16:23. Project 3 inherited the earlier 22 December
  23:24 revision of that code, so the two copies have diverged since. Project 3
  is released on its own copy and does not depend on the Project 2 tree.

## Rollback

The rollback plan is in [rollback-plan.md](rollback-plan.md). For this release
the code rollback is a redeploy of the previous revision, which restores the
old 30 second wait and the old 500 answer. The data rollback is a reseed,
because the demonstration data is synthetic; the RCA-001 ticket is recreated
by the seed with the same fixed dates.

## Decision

> **Decision:** release.
>
> **Decided by:** the assistant, on the project owner's instruction to complete
> the release report end to end. The owner can overrule this.
>
> **Date:** 23 December 2026
>
> **Reason, including the open risks that are accepted:** the one defect this
> release was waiting for has been found, reproduced, explained with evidence,
> fixed, and covered by regression tests that fail without the fix. The rest
> of the release was verified before this work started and was verified again
> afterwards: 59 tests pass, the static checks are clean, the Postman
> collection passes across all three gateway modes, the database validates,
> and the Excel tracker agrees with the application for all 13 tickets. The
> open risks are accepted deliberately and each one is written down above
> with the reason. None of them is a reason to hold the release.
>
> **What has to happen before the release can go out:** nothing inside the
> lab. If the release goes to a public host, the deployment steps in
> `deployment/README.md` and the smoke test in
> `deployment/smoke-test-checklist.md` still have to be run there, because
> they depend on the host rather than on this code.
>
> **The customer reply was sent on:** 23 December 2026, 10:46 UTC. The
> acknowledgement was sent at 10:34 UTC, inside the 15 minute P1 target.
>
> **The ticket was closed with:** the ticket is RESOLVED rather than CLOSED.
> It stays open until the guest confirms the dates on `HD-5CB9D474E6`, and
> support closes it after that. The reason is written in the handover.
