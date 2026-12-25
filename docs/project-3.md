# Project 3 walkthrough

This is the five minute demonstration of the Project 3 workflow. Everything in
it is local and synthetic. Do it in this order; each step shows one thing the
project is built to show.

## Before you start

```powershell
docker compose up -d --wait
docker compose exec app python -m pytest -q
```

The suite must pass before you show anything. If it does not, fix it first:
a demonstration that starts with a failing test is worse than no demonstration.

## 1. The queue and the service level

Open <http://127.0.0.1:8023/tickets>.

The list shows one row per ticket with the priority, the status, the category
and the **SLA state**. The SLA state is not a label somebody typed in. It is
calculated from the ticket's creation time, its priority and the targets in
`docs/sla-rules.md`:

- **On track** - below 75% of the target and still running.
- **At risk** - above 75% of the target and still running.
- **Breached** - the target has passed.
- **Met** - the answer was recorded before the target.

Filter the list by priority, category or status and show that the count
changes. The SLA chips above the table filter the queue by state
(`?sla=breached`, `at_risk`, `on_track`, `open`, `met`) and their counts match
the same totals. Then explain that the targets are calendar time and the clock
never pauses, even while you are waiting for the guest to answer.

**What to say:** the priority is not a feeling. It decides two deadlines, and
the deadlines are what the team is measured against.

## 2. The real case, at the top of the queue

The first row is **RCA-001**, the one case that was investigated end to end.
Open it.

It shows the complaint in the words the front desk used, the SLA deadlines
with both targets met, and a six event history: raised, acknowledged,
escalated, the escalation note, the fix, and the resolution. Nothing in that
history can be edited, because `ticket_events` is append only.

The root cause and the resolution are on the ticket itself, so the case can be
read without leaving the screen.

**What to say:** this is not practice data. It is a real bug in the inherited
LogTrail code, found by probing the running application, and the ticket is a
row in the same table the tracker reads.

## 3. A ticket, end to end

Raise a ticket from **New ticket**. Give it a priority and a complaint in the
guest's own words, and link it to a booking.

Open it again and read the ticket screen from the top:

- the reference, the complaint, the priority, the category, the owner;
- the linked booking, which jumps to the reservation;
- the timestamps: created, first response, resolved, closed;
- the **SLA deadlines** panel, with the due time, state and progress bar for
  the response and for the resolution;
- the **activity timeline**, which only ever grows.

Add a work note. The timeline gains a row and the earlier rows do not change.
That is the point of `ticket_events`: the history is append only, so a later
handler cannot quietly overwrite what an earlier handler found.

## 4. Escalating

Use the escalation form on the ticket. The status becomes **Escalated** and the
developer note is kept in the timeline as its own event, separately from the
note that records the status change.

The note format is in `templates/engineering-escalation.md`: environment,
steps to reproduce, expected, actual, evidence, and what has been ruled out.
The last part is the one that saves the most time, and
`investigations/case-RCA-001/03-engineering-escalation.md` is a worked
example that lists four hypotheses that were already ruled out with their own
probes.

**What to say:** an escalation is a question for a developer, not a complaint.
It has to be reproducible from the note alone.

## 5. The investigation and the evidence

Open `investigations/RCA-001.md`, then the **Investigations** screen at
<http://127.0.0.1:8023/investigations>, which holds the same worksheet.

The point to make is that every claim in the worksheet is a command output:

- the failing request, with its request ID and its 30 second duration;
- the driver error that the error handler was hiding;
- the database rows that show the failed request wrote nothing;
- the same request after the fix, answering 409 in 8 seconds;
- the four hypotheses that were ruled out, each with the probe that ruled it
  out.

The saved output is in `investigations/evidence/`. The probe
`investigations/rca-001-repro.py` reproduces the whole thing on demand on a
disposable database.

The Investigations screen reads its worksheet from the browser, so it is
empty on a fresh clone. `investigations/worksheet-to-browser.py` converts
`investigations/RCA-001.md` into the format the screen expects and writes
`investigations/evidence/worksheet-rca-001.json`. Paste that file into the
browser under the key `harbor.RCA-001` and the screen shows the same case as
in `docs/screenshots/investigations-rca-001.png`.

**What to say:** an investigation that cannot be re-run is a story, not
evidence.

## 6. The workbook and the application agree

Open `tracker/sla_tracker.xlsx` and show the register: one row per ticket,
the deadlines as formulas, the status columns as formulas.

Change `SLA Targets!B2`, the reference timestamp. The statuses, the summary
and the pivot tables all follow it. That is why a demonstration always produces
the same numbers.

Then run the check that proves the workbook is not a separate set of rules:

```powershell
python scripts/verify_tracker.py
```

It reads the same reference timestamp on both sides and compares every ticket.
The last run reported `Every workbook status matches the application for the
same input`, over 13 tickets.

Show the **Pivot Analysis** sheet. Those are real pivot tables: right click one
and Excel offers the field list. They are not a table that looks like a pivot.

## 7. The trace

Every screen shows its request ID in the footer. Copy it, open the request
traces, and show the events for that request: the request start, the domain
events, the request end with the duration and the status.

This is the link between what a guest saw and what the application did, and it
is what the LogTrail investigations were built on.

## 8. The safety of a public demonstration

```powershell
docker compose exec app python -m pytest -q tests/test_tickets.py::test_demo_mode_refuses_writes
```

Or, on the running demo instance, try a write and watch it come back as 403
`READ_ONLY`. Then show that `/logs`, `/traces` and `/investigations` return 404
in demo mode and that `/openapi.json` is gone.

**What to say:** the public copy has no customer data, no private logs, no
investigation worksheets, and it cannot be written to. The full evidence stays
on the local machine.

## If you are asked about the parts you wrote yourself

The case was investigated, fixed and released with the whole document chain:
the worksheet, the incident ticket, the technical investigation, the
escalation note, both customer replies, the root cause analysis, the shift
handover and the knowledge base article, all in
`investigations/case-RCA-001/`.

Two things stayed with the owner. The **data correction** was not needed and
none was made, and the check that proves it is in
`release/data-correction-checklist.md`. The **release decision** in
`release/release-report.md` is a recommendation made on the measured
evidence, and the owner can overrule it.
