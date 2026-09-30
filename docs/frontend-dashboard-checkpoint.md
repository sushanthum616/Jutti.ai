# Live dashboard frontend checkpoint

> Subsequent status: the team confirmed Milestone #1 accepted on September 27.
> See the [inventory intelligence handoff](inventory-intelligence-handoff.md) for
> the current next task. Pending-sign-off statements below describe the earlier
> verification checkpoint; this conflict resolution does not rerun that verification.

## Scope

Branch: `feature/dashboard-summary-frontend`, based on `origin/main` at `46c96fa`.
Merged through [PR #31](https://github.com/sushanthum616/RestroPilot/pull/31)
at `e71e4d2`. Follow-up verification uses `test/live-dashboard-verification`.
The real dashboard/database flow subsequently passed on September 26; see
[the verification report and local restart instructions](live-dashboard-verification.md).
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
GitHub's rerun for `fcb78b0` passed:
[frontend Linux/Chromium checks](https://github.com/sushanthum616/RestroPilot/actions/runs/36255748651)
in 2m29s and [backend PostgreSQL checks](https://github.com/sushanthum616/RestroPilot/actions/runs/36255748626)
in 51s. This includes a clean frontend dependency installation in CI, not on this Mac.

## Local verification preflight

Checked on September 26, 2026, from merged `main` at `e71e4d2`, before any
installation, service creation, migration or seed operation:

| Prerequisite | Observed on this Mac |
| --- | --- |
| `http://127.0.0.1:8000/health` | Connection refused, including a check outside the network sandbox |
| Root `.env` and `backend/.venv/bin/python` | Absent |
| Process `DATABASE_URL` | Not set; no credential value was printed |
| Docker / Podman / PostgreSQL executables | Not found on PATH; Docker.app and standard Homebrew PostgreSQL 16 paths also absent |
| Frontend dependency directory in this checkout | Absent; earlier local checks temporarily reused the external frontend dependencies |

The linked backend runbook assumes an existing WSL/Linux environment with its
database and dependencies configured. Its localhost address refers to the machine
running that service; the handoff is not evidence that a teammate's service is
reachable from this Mac. The separate September 24 inventory proof remains valid
for its recorded environment.

**Resolved after authorization:** the user approved the recommended local setup.
PostgreSQL 16.15, a Python 3.12 environment with pinned direct dependencies, and
frontend dependencies from the lockfile were installed. A new private, ignored
cluster on loopback port 55432 received the existing migration and synthetic seed.
The API used a dedicated SELECT-only role with read-only transactions. No existing
development database was changed. Native PostgreSQL on macOS is a local setup
alternative, not verification of the team's Docker runtime.

The initial approval-review rejection occurred before any install executed;
installation proceeded only after the subsequent user authorization. The
[live verification report](live-dashboard-verification.md) records the successful
database/API/browser comparison, preserved records and retained local setup.

## Real-data demonstration procedure

The following procedure has now been completed in the authorized local synthetic
environment. It remains useful when demonstrating against a teammate's dataset.
Do not alter or reseed existing development data to manufacture an expected result.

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

The local real dashboard/database demonstration passed. Team review and overall
Milestone #1 sign-off remain pending; this result does not establish deployed or
authenticated operation, or complete advanced analytics/agent features.

## Separate teammate verification

While the Mac setup was in progress, [PR #32](https://github.com/sushanthum616/RestroPilot/pull/32)
merged a separate Windows/Compose verification. Its original evidence is preserved
below. The Mac setup and restart instructions are in [the local verification report](live-dashboard-verification.md);
its environment, snapshots and checks must not be conflated with the teammate run.

## Real PostgreSQL → FastAPI → React verification — 2026-09-26

**Result: the live sales-summary flow passed locally on desktop and mobile.**
This supplements the earlier mocked frontend checks; it does not replace their
broader contract/error coverage or declare the entire team milestone complete.

### Environment and source confirmation

- Verification branch: `test/live-dashboard-integration`.
- Shared backend/frontend checkout: `e71e4d2` (merge of PR #31).
- Frontend correction included: `fcb78b0`; backend summary merge: `d82f9e6`.
- Frontend: Vite development server at `http://127.0.0.1:5173/dashboard/live`,
  with `VITE_DATA_MODE=demo` and
  `VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1`.
  The live page uses real HTTP independently of the demo overview.
- FastAPI: `http://127.0.0.1:8000`, with the exact frontend origin allowed.
  Verification-process `PGOPTIONS=-c default_transaction_read_only=on` enforced
  PostgreSQL read-only transactions; a connection check confirmed this before
  serving requests. No root environment file was edited.
- PostgreSQL: existing Compose `db` service, PostgreSQL 16. Its stopped container
  was resumed without recreating the database or volume; it became healthy.
- Browser: installed Windows Chrome **153.0.8010.53**, automated headlessly with
  the project's existing Playwright package. Desktop viewport **1440 × 1000**;
  mobile viewport **390 × 844** with touch/mobile emulation, not a physical phone.

Read-only SQL confirmed the actual returned restaurant ID was **1**, with
USD and America/Los_Angeles reporting context. This was discovered from the
synthetic restaurant record, not assumed as a portable seed ID.

The completed order has two lines: `2 × 11.50` and `1 × 4.00`. An independent
SQL aggregate used completed status, captured prices, restaurant scope, and the
restaurant-local completion date. Expected values were established before the
browser run:

| Local date | Completed orders | Recorded sales revenue |
| --- | --- | --- |
| 2026-01-15 | 1 | `"27.00"` |
| 2026-01-16 | 0 | `"0.00"` |

### Request, response, and rendered values

The successful browser path had no API response interception or fixture fallback.
Each captured summary URL used the selected restaurant and exactly the two date
parameters. The January 15 request was:

```text
GET /api/v1/restaurants/1/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15
```

Its real API response was:

```json
{
  "restaurant_id": 1,
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "start_date": "2026-01-15",
  "end_date": "2026-01-15",
  "completed_order_count": 1,
  "sales_revenue": "27.00"
}
```

Both viewports displayed **Completed orders: 1** and **Recorded sales revenue:
USD 27.00**, with the matching inclusive dates and timezone. January 16 returned
and displayed count 0 and USD 0.00 with the explicit no-completed-sales message.
Successful summary responses carried
`Access-Control-Allow-Origin: http://127.0.0.1:5173`.

### Browser checks

**30 check groups passed: 15 on each viewport.** Six successful real summary
responses were captured per viewport across submissions, refresh, retry, and
reselection.

| Check on both viewports | Result |
| --- | --- |
| No summary request before submitting restaurant and dates | Passed |
| Exact subtotal, order count, currency, dates, and timezone | Passed |
| API requests use GET only; correct scope and two query keys | Passed |
| Exact CORS response origin | Passed |
| Refresh retrieves the real summary again | Passed |
| Editing dates clears the previous result before resubmission | Passed |
| Existing zero-sales period shows real zeros and the empty-state message | Passed |
| Browser-local network failure shows an error, not stale totals or zeros | Passed |
| Both date inputs survive that error | Passed |
| Retry after restoring connectivity retrieves the real subtotal | Passed |
| Clearing/reselecting the restaurant clears totals and resets dates | Passed |
| Full reload clears selected restaurant and displayed summary | Passed |
| No document-level horizontal overflow | Passed |
| No browser page errors | Passed |
| Captured response fields match independently confirmed database expectations | Passed |

The outage check used only the disposable browser context's offline setting.
It did not stop PostgreSQL, change machine-wide networking, intercept successful
responses, or simulate a real server/database failure. Connectivity was restored
before retrying against the actual API.

Desktop and mobile full-page screenshots were captured and visually inspected.
Both showed readable controls, date inputs, context, and exact metrics; the mobile
layout stacked the metrics without page overflow. Session artifacts are
`desktop.png`, `mobile.png`, and `report.json` under the temporary
`restropilot-live-dashboard-wMu3Zw` evidence directory. They are not committed
assets or permanent documentation dependencies.

### Database preservation and cleanup

Before/after read-only snapshots matched for all public tables, schema metadata
(columns, primary/foreign keys, uniqueness, checks and indexes), row counts/content,
sequence definitions/state, and Alembic revision.

- Revision: `21719c1643d3` before and after.
- Nine application tables with **21 total application records**, plus the single
  `alembic_version` row.
- Matching snapshot SHA-256:
  `4d6dd3ec9d6e180d23845b3ab8d90f6a015220e3bc25523a26410702f373bd50`.
- No application writes, seed/reset, migration, downgrade, or table creation.
- Temporary API/frontend processes were stopped after verification.
  The existing PostgreSQL service was left healthy and running.

### Limits and follow-up

The in-app browser automation tool failed to initialize twice. Playwright's
default Linux browser revision was unavailable, and the older installed Linux
Chromium did not launch. The successful run used existing Windows Chrome;
no browser or dependency packages were installed and no application fixes were
needed. Vite used installed dependencies and its normal ignored cache.

This was an ad hoc live verification, not a new committed automated browser test.
No full backend suite, frontend component suite, build, lint, or axe scan was rerun
during this checkpoint. Earlier test evidence remains separately attributed;
green PR CI for `fcb78b0` was reported in the supplied PR update, not independently
queried during this local run.

Only one restaurant existed in development. Switching between different real
restaurants, malformed records/responses, server-side failures, large totals,
and race conditions remain covered by the earlier isolated/mocked tests where
documented; none were manufactured in development for this demonstration.
This is not Safari, physical-device, full accessibility, authentication,
concurrency, deployment, or production-scale verification.

The core **PostgreSQL → FastAPI → React sales-summary flow is now verified
locally**. The next task is teammate review of this evidence and the remaining
shared acceptance criteria before team Milestone #1 sign-off. The protected
backend progress tracker and presentation directory remain untouched.
