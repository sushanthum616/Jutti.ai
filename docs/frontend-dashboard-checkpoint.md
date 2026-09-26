# Live dashboard frontend checkpoint

## Scope

Branch: `feature/dashboard-summary-frontend`, based on `origin/main` at `46c96fa`.
The frontend now consumes the [dashboard summary contract](dashboard-summary-api-contract.md)
at `/dashboard/live`. This is the first dashboard reporting consumer, not completion
of the team's overall Milestone #1.

The newer upstream [inventory verification](live-inventory-verification.md) records
a real inventory/database check on September 24. Backend PostgreSQL CI is also now
defined upstream. Those developments supersede the older roadmap's claims that
these tasks have no implementation/evidence; they do not prove this dashboard UI.
No inventory verification needs to be recreated merely because this Mac has no
configured backend.

## Delivered behavior

- Load restaurants and reuse the shared selection with Live inventory and Backend
  connection. Revalidate a remembered selection against the returned list.
- Require explicit start/end calendar dates. Validate real dates, years 0001–9999,
  start no later than end, and no more than 366 inclusive days. Send exactly those
  two query keys; no UTC shift, implicit period conversion or hard-coded seed ID.
- Validate all seven response fields and reject a different returned restaurant
  or date range. Revenue is a nonnegative string with exactly two decimal places;
  it is never passed through `Number`, `parseFloat`, currency conversion or local
  business arithmetic. Counts outside JavaScript's safe integer range fail
  validation instead of displaying a rounded count.
- Display **Completed orders** and **Recorded sales revenue**, with the returned
  currency, timezone and inclusive dates. The existing overview remains a demo.
- Distinguish a valid zero-sales response from failed/unavailable data. Positive
  order count with zero revenue remains valid (for example, zero-price orders).
- Retain date inputs on server/network/validation errors. Report the explicit
  restaurant-not-found error, 422 input guidance, invalid JSON/shape/context and
  server failures. Retry never substitutes fixtures or zero totals.
- Hide old results and cancel requests after date edits or restaurant changes.
  Dates reset on restaurant changes; a full browser reload clears shared selection.

No backend, agent, ML, database, dependency manifest or lockfile changes are part
of this slice. No local dependencies were installed and no database was accessed.
The existing dependencies were reused temporarily for checks.

## Verification

Frontend formatting, ESLint, TypeScript, 70 component/contract tests across six
files, and the production build passed. Tests include exact large revenue, missing
fields, invalid money/count/context, date boundaries (including leap year and DST
calendar dates), zero versus free sales, wrong restaurant/period, 404/422/500,
network errors, malformed JSON, retry, shared restaurant selection and late results.

The initial 18 browser tests passed against a production preview in installed
Chrome, covering desktop (1440 × 1000)
and mobile (390 × 844) viewports. Dashboard checks cover the exact scoped request,
large decimal strings, date/restaurant changes, failed versus zero-sales responses,
retry, horizontal overflow and automated axe WCAG 2 A/AA checks. The existing
inventory and demo browser tests also passed. Desktop and mobile dashboard
screenshots were visually inspected; controls and metrics fit both layouts.

Browser tests intercept API requests with controlled JSON. They are evidence of
consumer behavior and layout, not a real PostgreSQL → FastAPI → React dashboard
run. This was not a clean dependency installation, a Safari run or a full manual
accessibility audit.

### CI follow-up: development Strict Mode

GitHub's first frontend run failed the exact-request-count assertion on both
viewports: the development server's React Strict Mode effect replay produced two
identical summary requests. The same failure was reproduced locally against the
development server. The hook already aborts requests on effect cleanup; no
application change is needed for this test mismatch.

The assertion now permits one request or the single development replay and
requires every captured URL to match the exact restaurant/date contract. The
pre-submit no-request check and all rendered-value/error checks remain intact.
Follow-up validation uses the development server, matching CI's serving mode;
the local browser is installed Chrome rather than CI's downloaded Chromium.

Follow-up result: **18 passed (37.6 seconds), one worker, retries disabled**, with
`CI=1` and Strict Mode enabled. Formatting, ESLint and TypeScript also passed.
Only the browser assertion and this verification record changed; the earlier
70-test component/contract run and build still describe the unchanged application.
GitHub's rerun must confirm the result in its Linux/Chromium environment.

## Remaining real-data demonstration

Use a teammate's reachable API or a separately approved local setup. The current
Mac checkout has no configured Python environment or `.env`; starting from the
recorded teammate environment avoids unnecessary duplicate setup. Do not alter or
reseed development data to manufacture an expected result.

1. Confirm the API URL, dataset/date and exact frontend CORS origin. Keep
   `VITE_DATA_MODE=demo`; `/dashboard/live` uses real HTTP independently. Never put
   database credentials or agent keys in browser variables.
2. Select a returned restaurant. Enter the reporting dates explicitly. For the
   unchanged synthetic January 15, 2026 dataset, the expected result is one
   completed order and `"27.00"` recorded sales, with USD/Los Angeles context.
   Confirm the actual dataset instead of assuming restaurant ID 1 or today's date.
3. Compare browser request, API response and rendered metrics; obtain the backend
   owner's database/source-record confirmation. Do not intercept the success path.
4. Verify a period with no completed sales, refresh/retry and changed date/context
   behavior where the existing dataset permits. Keep artificial failure/invalid
   record scenarios in mocked tests or an explicitly authorized scratch database.
5. Record frontend/backend commit IDs, origin, dataset/date, expected and observed
   results, browser/viewports and limitations. Obtain teammate review and inspect
   clean CI before requesting milestone sign-off.

The real dashboard/database demonstration is still pending. Earlier backend-only
results and the separate inventory verification must not be substituted for it.
