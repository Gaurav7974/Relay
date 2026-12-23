# SLA rules and the decisions behind them

The targets are the fictional values from SPEC.md section 13. They are not a
service level of any real business and they are not a promise to any guest.

| Priority | First response | Resolution | Meaning in this lab |
|---|---|---|---|
| P1 | 15 minutes | 4 hours | Operations blocked or money at risk for many guests |
| P2 | 30 minutes | 8 hours | Major function broken for some guests |
| P3 | 4 hours | 72 hours | Limited impact, a workaround exists |
| P4 | 24 hours | 120 hours | Minor or cosmetic |

## The rules that are fixed by the specification

- Calendar time. The clock starts at `created_at` and never pauses.
- A ticket is **at risk** once 75% of the applicable target has been used.
- A ticket is **breached** once the applicable target has passed.
- First response and resolution are tracked separately. Answering a guest does
  not stop the resolution clock.
- Every timestamp is stored in UTC. Deadlines are UTC as well.

The implementation is `app/services/sla.py` and it is the only place where these
rules live. The workbook in `tracker/sla_tracker.xlsx` repeats the same rules
with formulas, and `scripts/verify_tracker.py` proves that both sides answer
the same question in the same way.

## Decisions the specification leaves open

These are my decisions. Each one is pinned by a test in `tests/test_sla.py`, so
the behaviour cannot drift without a test failing.

### 1. A priority change moves the deadlines

The targets belong to the priority, so changing the priority changes both
deadlines. The clock still starts at the original `created_at`, it is not
restarted. A P4 ticket escalated to P1 at the two hour mark has its first
response deadline moved from 24 hours after creation to 15 minutes after
creation, and it is therefore already breached.

The alternative would be to freeze the deadlines at creation. That hides the
cost of a late escalation, so the deadlines follow the current priority. Every
priority change is recorded as a ticket event.

### 2. A missing timestamp is never treated as a met target

A ticket that has been closed without a first response timestamp is reported as
**breached**, not met. There is no evidence that the guest was answered, and
the tracker must not invent one. The same applies to a finished ticket with no
resolution timestamp.

For a ticket that is still running, a missing timestamp simply means the clock
is still ticking, so the state follows the clock: on track, at risk or
breached.

### 3. A closed ticket counts as resolved

If `resolved_at` is missing but `closed_at` is recorded, the closure time is
used as the resolution time. A closed ticket that was never resolved cannot be
an open one, and the tracker needs a single reference point.

### 4. Reopening clears the finish timestamps but not the clock

Reopening a resolved or closed ticket clears `resolved_at` and `closed_at` and
records a `reopened` event. The clock continues from the original
`created_at`, because the specification says the clock starts at creation and
never pauses. A reopened ticket is therefore usually already breached, which is
the honest result: the guest waited a long time.

### 5. The threshold is inclusive

At exactly 75% of the target the ticket is at risk. At exactly the due time the
ticket is not yet breached, because "breached" means the target has passed. The
next second makes it breached.

### 6. The first response is the first staff action

`first_response_at` is set when a staff member first acts on the ticket: the
first work note, or the first change to a field. The creation event is written
by the reporter, so it is not a response. The ticket screen shows the recorded
time and the SLA calculation uses it.

### 7. A closed ticket with no resolution timestamp is not "on track"

A finished ticket is never reported as on track or at risk. It is met when
both targets were met and breached when either one was not.

## What the states mean in the interface

| State | Meaning |
|---|---|
| On track | Below 75% of the target and still running |
| At risk | Above 75% of the target and still running |
| Breached | The target has passed, or a finished ticket has no matching timestamp |
| Met | The answer was recorded on or before the due time |

## Where the numbers come from

`app/services/sla.py` is the single implementation. The Excel tracker repeats
the rules with formulas so the same inputs give the same answers in both
places. `scripts/verify_tracker.py` compares every ticket row and prints the
result.
