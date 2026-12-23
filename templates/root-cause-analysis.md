# Root cause analysis

> Template only. Write this after the investigation is finished and before the
> fix. If you cannot fill the "why did the system allow this" section with
> evidence, the analysis is not finished yet.

**Ticket reference:** TK-____
**Author:** ____
**Written:** ____ (UTC)
**Linked booking:** HD-____
**Status of investigation:** draft / reviewed

## Summary

<!-- Two or three sentences. What broke, for whom, and what it cost. -->

## Impact

<!-- Records affected, guests affected, money at risk. Use the counts you
     measured, and say how you measured them. -->

## Timeline

| Time (UTC) | Event | Source |
|---|---|---|
| | | |

## What happened

<!-- The mechanism, step by step. The rule that was broken, and the code path
     or data path that broke it. -->

## Why the system allowed this

<!-- The design decision, missing check, missing constraint or wrong assumption
     that made the defect possible. This is the part that stops it happening
     again. -->

## Evidence

| Claim | Evidence | Where it is |
|---|---|---|
| | | |

## Alternatives considered

<!-- Other explanations you tested and how you ruled them out. -->

## Data affected

- Rows to correct: ____
- Before values: ____
- After values: ____
- Affected row count expected: ____

<!-- The correction SQL is yours to write. See release/data-correction-checklist.md
     for the review points: correct row selection, transaction safety, before
     and after evidence, rollback handling, affected row count, audit record,
     validation completeness. -->

## Fix

<!-- The code change and the test that fails without it. -->

## Prevention

<!-- Constraint, validation, monitoring or process change that stops a repeat. -->

## Residual risk

<!-- What is still possible after the fix. -->
