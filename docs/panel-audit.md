# Harbor Desk engineering review

22 December 2026 · Local synthetic support lab

## Panel assessment

The strongest demonstration is a single booking followed across the user interface, settlement records and the exact HTTP attempt. A screenshot of a dashboard alone cannot establish that the operator can investigate a complaint. The reviewer should ask the operator to separate observed evidence from a hypothesis. No incident conclusions are included here.

| Area | Finding | Change and check |
|---|---|---|
| Overview | Latest records did not show what needed attention today. | Today's arrivals, departures, pending stays and recent activity now open corresponding reservation filters. Verified queue switching and daily drill-downs. |
| Search | An operator could lose booking context while reviewing payments. | Booking-specific histories retain their reservation when filters are cleared. All bookings is a separate action. |
| Booking | Guest details committed before room selection succeeded. Edited dates could differ from the dates actually submitted. | A single transaction creates both rows. The form requires availability to be rechecked after date edits. Verified a room conflict leaves no extra guest. |
| Booking actions | A single click committed a payment, cancellation or status transition. The redirected page had its own request ID. | Review the booking, dates and financial impact before submitting. The resulting page links to the action trace. Checked both cancellation choices, payment, arrival and departure on isolated records. |
| Payments | The booking view showed attempts without showing the financial position. | Added booking context, booked amount, successful collections, successful refunds and net. Filtered attempts do not change whole-booking totals. Search also accepts a recorded refund gateway reference. |
| Revenue | Separate reads could show inconsistent totals and settlement lines. | The screen totals its own timestamp-bounded rows. Report and individual entries can be bookmarked. Tested IST date rollover and reconciliation. |
| API activity | Aggregate latency hid differences between endpoints. | Filter completed calls by UTC minute and method or response class. Inspect calls and errors per route, sort by latency and open the slowest trace. |
| Logs | Browsing the console generated noise and selecting one request could match other ID prefixes. | Default views exclude successful page reads and probes. Scoped log links use the request occurrence. Source line numbers remain visible. |
| Traces | A reused client ID could produce one misleading timeline. | New log events carry a separate occurrence identifier. Repeated IDs offer an attempt picker. Legacy events are grouped by start-line boundaries. |
| Investigations | Bookmarks lacked navigation and unsaved browser changes could be lost. | Recognized evidence links back to source records. Storage conflicts and write failures are surfaced. Markdown export stays local. Verified with a disposable browser profile. |

## Verification

- 22 original tests passed before changes. The expanded suite passed 30 tests under Docker, including checks of synthetic booking workflows, alternative mock responses, request isolation, demo access and date filters.
- On the isolated harbor_test database, 50 traffic requests returned 36 HTTP 200 and 14 HTTP 201 responses. The three Newman folders executed 27 calls and 81 successful assertions. This run used a temporary runner override pointing to the test database. The distributed runner still targets the local practice database.
- Edge via Playwright exercised booking creation, changed dates, financial confirmations, cancellation back-out, check-in and check-out, payment comparison, trace navigation, evidence capture, local persistence, Markdown download, keyboard search and mobile navigation. Write checks used a separate app process, test database and browser profile.
- The code passed Ruff E4, E7, E9 and F checks and JavaScript syntax validation. Starlette emitted a TestClient deprecation warning. The frontend scanner retains one advisory about hard-coded colors.

## Boundaries

The app remains a single-user local simulation. Its readiness probe checks basic app and database access. It cannot guarantee every workflow is healthy. The log viewer reads the current file and displays up to 10,000 lines. Truncated or overlapping historical events without occurrence IDs cannot always be reconstructed. Legacy timestamps remain unchanged. Browser storage is per origin. Export drafts before changing machines. The cancellation estimate is provisional until the server processes the action. No fault injection, RCA content, production deployment or change to another project was part of this audit.
