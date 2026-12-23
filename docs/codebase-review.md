# Codebase review and refactor notes

This note explains what was changed in the Project 3 code and why, in plain
language. It is written so that every decision can be explained in an interview
without reading the diff.

The rules the refactor followed:

- **KISS.** The simplest thing that works. No patterns, no layers that only
  exist to look organised.
- **DRY.** One copy of a rule, not several. But never so much abstraction that
  you need a diagram to follow it.
- **YAGNI.** Nothing was added that the project does not already need.
- **SOLID, pragmatically.** Where a change made the code easier to follow it was
  made. Where it would only have added a layer it was left alone.

Nothing about the behaviour changed. The same 81 Postman assertions and the
same 14 screens still pass, the screens were proved to render the same HTML as
before the refactor, and the suite has since grown from 54 tests to 59 with the
five regression tests for DEF-001.

## The shape of the code

```text
app/
  main.py        the HTTP layer: routes, error shape, request tracing
  pages.py       the HTML screens
  contracts.py   the request models and the demo switch
  db.py          the database connection, transactions and named locks
  gateway.py     the mock payment gateway
  logging_setup.py  one JSON object per line
  services/
    reservations.py  booking, availability, revenue
    billing.py       charge, verify, cancel, refund
    tickets.py       the ticket lifecycle and its history
    sla.py           the SLA clock
    console.py       read only operator queries
    diagnostics.py   the log explorer and request traces
    logs.py          reading the log file
    guests.py        guest creation
```

Every screen and every API route calls the same function in `app/services/`.
The screen and the API therefore cannot drift apart, which is the point of the
layer. The services have no knowledge of HTTP and the HTTP layer has no
knowledge of SQL.

## What changed, and why

### 1. A real bug was found and fixed

`app/pages.py` used a variable called `request` inside two error paths
(`ticket_create` and `ticket_action`) without ever defining it. Any validation
error on the ticket form would have crashed the page with a `NameError`
instead of showing the error message.

Ruff found it as `F821 Undefined name`. The fix is to declare `request:
Request` on both routes. The tests never covered the error path, which is
exactly why the bug survived.

**How to explain it:** "I added a linter to the project and it immediately
found a crash on an untested error path. That is the argument for a linter: it
checks the code you did not think about."

### 2. The functions were given names that say what they do

Before, the ticket service had a function called `update()` that did three
different jobs, and variables called `b`, `p` and `rid`. Now the code reads
like the sentences it represents:

| Before | After |
|---|---|
| `update()` | `clean_changes()` → `timestamp_changes()` → `record_changes()` → `update()` |
| `b` | `booking` |
| `p` | `payment` |
| `rid` | `reservation_id` (in the services) |
| `add_event()` | `add_note()` |
| `dates()` | `stay_length()` |
| `dict()` calls | plain `{...}` literals |

The long `update()` was the worst offender. It validated the input, decided
which timestamp columns to write, wrote the SQL, and wrote the history rows,
all in one function. Splitting it into three named steps means each step can be
read, and tested, on its own.

**How to explain it:** "I split the one function that did three jobs into three
functions with names that say what they do. A reader can now see the order of
the work without scrolling."

### 3. The middleware was broken into named steps

`app/main.py` had one 55 line function that did everything a request needs:
choosing a request ID, deciding the HTTP method, refusing writes in demo mode,
catching errors, adding the response header and writing the log line.

It is now four small functions with obvious names: `incoming_request_id()`,
`logged_method()`, `logged_route()` and `logged_ids()`, plus the middleware
that calls them. Each one can be read on its own, and each one can be tested
on its own.

**How to explain it:** "The middleware was doing six things at once. I pulled
the parts out into named functions so the middleware reads like a list of the
steps a request goes through."

### 4. The log file reading moved to its own module

`app/services/diagnostics.py` was importing three helpers from
`app/services/console.py`. That was the wrong way round: the log explorer
depended on the operations console for the ability to read a file.

`app/services/logs.py` now owns reading the log file, and both `console.py`
and `diagnostics.py` use it. Two callers, one owner, no dependency between two
sibling modules.

**How to explain it:** "Two modules needed the same three helpers, so I gave
those helpers a home of their own. Now neither module depends on the other."

### 5. The data moved out of the templates and into Python

The Jinja templates contained long literals: the navigation structure, the page
descriptions, the search scope list and the investigation worksheet fields.
They were hard to read and hard to change.

They are now plain Python lists and dictionaries in `app/pages.py`, where they
can be formatted properly, and the template just loops over them. The
navigation went from one 600 character line to a five line loop.

**How to explain it:** "I moved the data out of the templates. A template should
say how to show something, and Python should say what to show."

### 6. The templates were reformatted into readable HTML

The templates were written with several elements per line, some lines 900
characters long. They are now one element per line, which is how HTML is
normally written and how it is normally read.

This was verified rather than assumed. Every screen was captured before and
after the change, and the two versions were compared with the whitespace
normalised the way a browser normalises it. All 14 screens are identical, and
the browser screenshots confirm they still look right.

**How to explain it:** "When I reformatted the templates I checked that the
HTML a browser receives is unchanged, rather than trusting my eyes on the
source."

### 7. The comments were cut back

The codebase had module docstrings on every file and a long comment on almost
every function. Most of them repeated what the function name already said.

They are gone. There are no docstrings left anywhere in `support-ticket-sla`, and the
rule in `AGENTS.md` says so: no docstrings, and short one-line comments only
where the code cannot explain itself. What is left is a handful of one-line
comments: why only the error number is logged, why a finished ticket with no
timestamp counts as breached, why the seeded ticket dates are relative, why
the traffic script refuses credentials in the origin.

**How to explain it:** "I removed the comments that repeated the code, and the
docstrings. A comment earns its place by explaining something the code cannot."

### 8. The lint, format and type checks were added and made clean

| Tool | What it does | Result |
|---|---|---|
| `ruff check` | finds unused imports, undefined names, long lines, old style formatting | no findings |
| `ruff format` | one consistent style for the whole codebase | all files already formatted |
| `mypy` | checks the types | no issues in 26 source files |

The configuration is in `ruff.toml` and `mypy.ini`, and the pinned versions are
in `requirements-dev.txt`.

## The rules that were deliberately not changed

- **The `Query(...)` and `Form(...)` default style was kept.** FastAPI still
  documents it, and converting every signature to `Annotated` would be a large
  change for no gain. Ruff is configured to allow it rather than the code being
  rewritten to satisfy a rule.
- **The gateway stays a module, not an interface.** There is one implementation
  of the payment gateway. Adding an abstract base class for it would be a layer
  with one implementation behind it, which is the kind of thing that makes a
  codebase harder to read.
- **The services were not merged into fewer files.** They are split by subject
  (bookings, billing, tickets, SLA, logs), not by layer, and each one is small
  enough to read in one go.

## How to run the checks

```powershell
docker compose up --build -d --wait          # start the lab
docker compose exec app python -m pytest -q   # the test suite
py -m ruff check .                            # the lint
py -m ruff format --check .                  # the format check
py -m mypy app db scripts                     # the type check
```

Install the developer tools once with:

```powershell
python -m pip install -r requirements-dev.txt
```

## Ten questions you should be ready for

1. **Why did you add a linter instead of just reading the code?**
   Because reading misses things. The linter found an undefined name on a
   code path that no test covered, in about a second.

2. **What was the hardest bug you found?**
   The undefined `request` in the ticket form error path. It was not a
   hard bug, but it was a real one: any invalid ticket form would have shown a
   stack trace instead of a helpful message, and it survived because no test
   exercised that path.

3. **How did you split a long function?**
   By reading what it did and naming each step. `update()` became
   `clean_changes()`, `timestamp_changes()`, `record_changes()` and a short
   `update()` that calls them in order. The names became the explanation.

4. **How do you know the refactor did not break anything?**
   The test suite, the API collection, the database validation and the tracker
   comparison all still pass with the same numbers. For the templates I
   captured every screen before and after and compared the HTML.

5. **Why did you move the log reading into its own module?**
   Two modules needed it, and one was importing it from the other. That is a
   dependency that points the wrong way. Giving the helpers their own module
   removes it.

6. **Why are there so few comments?**
   A comment that repeats the code is noise, and noise costs reading time. I
   kept the comments that explain something the code cannot.

7. **What did you not do, and why?**
   I did not add an abstract gateway, a repository layer, or a dependency
   injection container. There is one implementation of each, so each of those
   would have been a layer with one thing behind it.

8. **How do you decide when a function is too long?**
   When it does more than one thing that could be named separately, or when I
   cannot describe what it does in one sentence.

9. **What would you do differently?**
   I would have added the linter before writing the feature. The undefined
   name would then never have existed.

10. **How do you know the Excel tracker still matches the application?**
    `scripts/verify_tracker.py` reads the same reference timestamp from the
    workbook and from the application and compares every ticket. It currently
    reports no mismatch for all 13 tickets, the twelve practice tickets and the
    investigated case.
