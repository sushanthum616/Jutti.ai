# Dashboard sales summary API contract

## Status and purpose

**Backend endpoint and isolated PostgreSQL integration verified.** This contract
defines the first small dashboard summary slice on `feature/dashboard-summary-api`,
based on the existing Restaurant, Order, OrderItem, and MenuItem models at commit
`6a36070`. Request/response schemas, calculation, repository/service wiring, and
HTTP routing now exist. The endpoint has been verified against an isolated,
migrated PostgreSQL database. Frontend integration remains pending.

It supports the project's **Milestone #1 — working DB → FastAPI → React dashboard**.
It does not declare that milestone or a project stage complete. The protected
backend progress tracker still contains historical pre-migration status and is
not updated by this document.

The response contract supplies only completed-order count and recorded sales
revenue. Existing saved-record APIs remain unchanged. The implementation so far
adds schemas, a calculation service, repository/service wiring, HTTP routing, and
tests; no models, migrations, dependencies, or frontend code are changed.
Integration fixtures wrote only to the authorized temporary database, which was
deleted afterward. The development database was verified unchanged.

## Request contract

`GET /api/v1/restaurants/{restaurant_id}/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15`

| Input | Rule |
| --- | --- |
| `restaurant_id` | Integer from 1 through 2147483647; existing restaurant scope |
| `start_date` | Required calendar date, exactly `YYYY-MM-DD`; inclusive |
| `end_date` | Required calendar date, exactly `YYYY-MM-DD`; inclusive |

Both dates use the restaurant's saved timezone. There is no implicit current-day
default, UTC-date interpretation, client-supplied timezone, or `period=7d/30d`
alias in this first slice. Explicit dates make historical seed demonstrations
and tests reproducible.

Validation rules:

- Reject missing or malformed dates, timestamps in place of dates, and impossible dates.
- Require `start_date <= end_date`.
- Limit the inclusive range to **366 calendar days**, allowing a full leap year
  while bounding the reporting window. This is the agreed reporting-window limit.
- Reject unknown or repeated query parameters instead of silently accepting an
  unsupported period, status, or timezone override.
- Reject an unrepresentable timezone/date conversion without returning a partial total.

## Response contract

`200 OK` returns one object. All fields are required and non-nullable.

| Field | Meaning / JSON representation |
| --- | --- |
| `restaurant_id` | Requested restaurant ID; integer |
| `currency` | Restaurant's saved three-letter uppercase currency code |
| `timezone` | Restaurant's saved recognized timezone identifier |
| `start_date` | Requested inclusive local start date, `YYYY-MM-DD` |
| `end_date` | Requested inclusive local end date, `YYYY-MM-DD` |
| `completed_order_count` | Nonnegative integer count of qualifying orders, not lines or units |
| `sales_revenue` | Nonnegative decimal string with exactly two fractional digits |

Result for the synthetic seed, verified through the FastAPI endpoint with both
a session double and real PostgreSQL sessions in the isolated test database:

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

An existing restaurant with no qualifying completed orders returns count `0`
and revenue `"0.00"`, with the same context fields. This means no qualifying
sales are recorded; it does not prove the restaurant had no real-world sales or
that ingestion/history is complete. A missing restaurant returns `404`, not zeros.

## Calculation and period rules

1. Consider only orders owned by the requested restaurant whose saved status is
   exactly `completed`. Exclude `open` and `cancelled` orders.
2. Use **`completed_at`**, not `created_at`, to assign the sale to a reporting day.
   Convert each completion instant to the restaurant timezone and compare its
   calendar date with the inclusive requested dates.
3. Count each qualifying order once, regardless of its number of lines.
4. Sum `OrderItem.quantity * OrderItem.sale_price` for every line of each
   qualifying order. Repeated menu-item lines remain separate contributions.
5. Use captured `sale_price`, never the current MenuItem price. Inactive menu
   items remain part of historical sales. Zero-price lines are valid and their
   orders still count.
6. Use Decimal or PostgreSQL exact Numeric arithmetic, with enough precision
   for products and aggregate sums. Do not use floating point or apply the
   individual `Numeric(10, 2)` price ceiling to the aggregate.
7. Two-place prices multiplied by integer quantities produce exact cents.
   Serialize two decimal places without silently rounding malformed data;
   normalize zero to `"0.00"`.
8. Derive count and revenue from the same selected order/item dataset. Do not
   count joined lines as orders or let inconsistent rows disappear through joins.

For ordinary day boundaries, this is equivalent to a half-open interval from
local midnight on `start_date` through local midnight after `end_date`.
Use timezone-aware calendar semantics, not fixed 24-hour UTC increments.
For example, March 8, 2026 in America/Los_Angeles spans 23 hours; November 1
spans 25 hours. Completion exactly at the next local day's boundary is excluded.

The output is a **recorded completed-sale subtotal**, not profit, recognized
accounting revenue, or payment reconciliation. Taxes, tips, refunds, discounts,
costs, expenses, and currency conversion are not modeled here. All amounts use
the restaurant's currency convention; the model has no per-sale currency history.

## Integrity and error policy

Do not turn uncertain or inconsistent data into a successful zero or partial sum:

- A completed order belonging to the restaurant with `completed_at = null`
  makes its reporting period unknowable. Fail the summary even if other completed
  orders fall outside the requested range; do not substitute creation time.
- Every qualifying order must have at least one item. The current schema permits
  legacy empty orders, but an empty completed order fails this summary.
- Each included item must belong to its parent order's restaurant, and its menu
  item must exist and belong to that restaurant. Inspect all items of each
  qualifying order so a tenant filter cannot silently hide an inconsistent line.
- Reject invalid stored quantities/prices or invalid restaurant reporting context.
  Do not repair records or change existing raw-read behavior.
- Recorder identity is not used in this calculation; recorder ownership and order
  lifecycle enforcement remain separate work.

| Status | Required behavior |
| --- | --- |
| `404` | `{"detail": "Restaurant not found."}` |
| `422` | Invalid path/query values; FastAPI-style validation error list in `detail` |
| `500` | Database failure, invalid stored reporting context, or inconsistent qualifying data: `{"detail": "Unable to load dashboard summary."}` |

Validate request shape and range before application data queries. Never expose
SQL, database connection details, credentials, or raw exception messages.
Follow the existing exception-class-only logging convention.

This is a read-only service contract. It performs no commits, order transitions,
inventory consumption, or schema changes. Ordinary foreign keys are unchanged;
the reporting checks do not enforce integrity for arbitrary writes.
Restaurant scoping is not authentication or authorization. Separate restaurant
lookup and reporting reads do not promise a transaction-wide snapshot during
concurrent writes.

The calculation enforces the accepted time basis and integrity policy over the
rows supplied by its caller. Repository query shape and orchestration now have
database-free checks, including HTTP behavior, plus the isolated PostgreSQL
verification recorded below.

## Frontend compatibility

The existing frontend `dashboardSchema` and `getDashboard(period)` propose an
unscoped `/dashboard/summary?period=7d|30d` with display-ready metrics, comparisons,
trends, channels, menu analytics, and alerts. This smaller backend contract is
**not a drop-in replacement**.

A later coordinated frontend slice must use the selected restaurant, explicit
dates, and a matching response schema for these two metrics. Do not map missing
profit, cost, trend, comparison, or channel fields to fabricated zeros.
Do not calculate official revenue independently in the browser. This proposal
does not authorize changing frontend, ML, or agent code.

## Schema verification

`DashboardSummaryQuery` and `DashboardSummaryRead` are exported from `app.schemas`.
The query schema accepts canonical date strings or Python date objects, rejects
extra fields and date coercion, and checks the inclusive range. The response
reuses Restaurant currency/timezone validation, requires strict integer IDs/counts
and Decimal revenue, and serializes revenue to exactly two places. Cent precision
is checked without depending on the ambient Decimal context, including large sums.

Unknown fields are rejected by the query schema. The router detects repeated
HTTP parameters before the query multidict is flattened; a Pydantic model cannot
recover duplicate keys lost by HTTP parsing. Timezone conversion, data integrity,
and totals are tested in the calculation function described below. HTTP error
mapping is covered by the endpoint tests described later.

From `backend/`, the focused database-free schema check is:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_dashboard_summary_schemas.py -v
```

The new tests plus all existing `tests/test_*_schemas.py` tests and
`tests/test_health.py` passed together: **618 passed, 2 dependency deprecation
warnings**. The warnings concern Starlette/httpx and an AnyIO alias; no dependencies
were changed. PostgreSQL was not accessed, and this was not a full backend or
HTTP integration test run.

## Calculation verification

`app.services.dashboard_summary.calculate_dashboard_summary` accepts a loaded
Restaurant, a validated DashboardSummaryQuery, and order/item rows containing
`(Order, OrderItem | None, menu_restaurant_id | None)`. It returns
DashboardSummaryRead without a session, engine, queries, or record mutations.
This row shape follows the existing order-item ownership-check pattern.

The caller must provide the complete relevant dataset, including completed orders
with unknown completion times and all items for qualifying orders. Outer joins
must preserve absent items/menu links; filtering those out could hide corruption.
The calculator cannot prove whether a caller omitted an order or item. The
repository shape checks below guard against omissions from filtering/join changes;
actual PostgreSQL results are covered by the isolated integration tests below.

The function selects by restaurant-local completion date, excludes other
restaurants and non-completed statuses, counts distinct orders, and sums captured
prices. Invalid stored data raises DashboardSummaryConsistencyError without a
record payload. Duplicate item rows fail rather than inflate revenue. This is
mapped to a sanitized HTTP 500 response by the router.

Arithmetic uses a fresh Decimal context with precision 40 and an Inexact trap.
The current signed 32-bit item IDs/quantities and Numeric(10, 2) price bounds keep
the maximum unique-item aggregate below 30 significant digits. The headroom avoids
ambient-context rounding; tests also verify the caller's context stays unchanged.
Revisit this bound if the underlying schema limits change.

From `backend/`, with no database required:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_dashboard_summary_calculations.py tests/test_dashboard_summary_schemas.py -q
```

**Result: 161 passed.** Calculation coverage includes the independently expected
seed subtotal/count, repeated menu lines and multiple orders, zero sales/free
orders, exclusions, exact cents/large aggregates, current-price independence,
local midnight boundaries, spring/fall DST and repeated hours, fractional-offset
timezones, completion rather than creation date, missing/invalid completion,
unrepresentable local dates, empty orders, inconsistent ownership, invalid prices
and quantities, duplicate input lines, and unchanged inputs. No PostgreSQL access,
endpoint verification, or migration test is claimed by this run.

## Repository and service verification

`app.repositories.dashboard_summary.get_dashboard_order_rows` performs one ordered
SELECT of Order, optional OrderItem, and the menu item's restaurant ID. It scopes
by the parent Order's restaurant and completed status, with LEFT OUTER JOINs to
OrderItem and MenuItem. It does not filter by item/menu ownership or active state,
completion timestamp, or reporting dates. Missing items/menu links and unknown
completion times remain visible to the calculator rather than disappearing.

`app.services.dashboard_summary.get_dashboard_summary` reuses the existing
restaurant lookup, returns None only when the restaurant is missing, and otherwise
passes the complete query result to the calculator. An existing restaurant with
no rows produces a zero summary. The service disables autoflush for its read path,
does not commit/repair records, and leaves SQLAlchemy and consistency errors for
the router to map safely. It uses the existing request-session pattern;
there is no new engine, session factory, or cache.

There is one restaurant lookup and one joined summary query, not a separate item
query for every order. Count and revenue use the same materialized result set.
The restaurant lookup remains separate, so this does not promise a transaction-wide
snapshot under concurrent writes.

**Current limit:** All completed order/item rows for the restaurant are loaded,
then the calculator applies the local date window. The 366-day request limit bounds
the reported period, not the number of historical rows read. This deliberately
preserves the fail-on-unknown-completion rule for the small MVP dataset; large
histories will need an optimized read with equivalent integrity checks before
claiming production-scale performance.

From `backend/`, without a database:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_dashboard_summary_service.py tests/test_dashboard_summary_calculations.py tests/test_dashboard_summary_schemas.py -q
```

**Result: 180 passed.** The new tests compile the SELECT using SQLAlchemy's
PostgreSQL dialect and exercise the real repository, service, and calculator with
a read-only session double. They cover parent scoping, outer joins, absence of
filters that hide inconsistent children/null completion times, preserved rows,
missing-parent short-circuiting, zero versus missing results, multi-line totals,
date selection, propagated consistency/database errors, recovery, disabled
autoflush, no per-order queries, and unchanged loaded input values.

These tests do not execute SQL or verify PostgreSQL's returned rows, a real
session's behavior, HTTP responses, or database snapshots. No database was accessed
or changed during that step. HTTP and real PostgreSQL verification are recorded
in the later sections below.

## Acceptance scenarios

Schema, calculation, service, and HTTP tests cover these behaviors using
constructed records and session doubles. The isolated PostgreSQL tests also
verify real query results, request-session cleanup, and record/sequence preservation.

| Scenario | Expected result |
| --- | --- |
| Seed completed order: 2 × 11.50 plus 1 × 4.00 | Count 1; revenue `"27.00"` |
| Seed open order: 1 × 12.00 | Excluded; completed result remains `"27.00"` |
| Two completed orders with several/repeated lines | Count 2; sum each captured line once |
| Completed order with one zero-price line | Count 1; revenue `"0.00"` |
| No qualifying completed orders | Count 0; revenue `"0.00"` |
| Current menu price changes or menu item becomes inactive | Captured-price result unchanged |
| Decimal example: 3 × 0.10 plus 1 × 0.20 | Exactly `"0.50"` |
| Large valid quantity and captured price | Exact total beyond a single-price column's range |
| Completion differs from creation day | Completion's restaurant-local date wins |
| Local boundary instants, spring/fall DST, same-day range | Correct inclusive local dates |
| Missing completion time, empty completed order, inconsistent item/menu ownership | Sanitized 500; no partial totals or repairs |
| Another restaurant's orders | Excluded without leaking or counting them |
| Missing restaurant, invalid dates/range/IDs, unsupported queries | Correct 404/422 behavior |
| Query failure and retry | Sanitized failure followed by a valid read; no invented zeros |
| Read preservation | No writes/commits; records and sequences unchanged |

Schema, calculation, repository/service, HTTP, and opt-in PostgreSQL integration
tests are implemented. Future integration runs require authorization for a
uniquely named temporary database; never use development as a writable fixture.
The existing models and initial migration required no changes.

## HTTP verification

`app.api.dashboard_summary` registers the GET endpoint through the existing app
factory. FastAPI binds the query model and validates the restaurant ID; a route
dependency rejects repeated parameters before extraction, including identical
values. Invalid path/query inputs cause no application data queries. Only GET is
exposed, and the existing configured CORS policy is preserved.

The router maps missing restaurants to 404 and SQLAlchemy/consistency failures to
sanitized 500 responses with exception-class-only logging. It returns the typed
response with revenue serialized as a decimal string. It reuses `get_db` and adds
no business calculations or database writes at the HTTP boundary.

From `backend/`, without a database:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_dashboard_summary_api.py tests/test_dashboard_summary_service.py tests/test_dashboard_summary_calculations.py tests/test_dashboard_summary_schemas.py tests/test_health.py tests/test_cors.py -q
```

**Result: 264 passed, 2 dependency deprecation warnings.** Warnings concern
Starlette's httpx TestClient and an AnyIO alias; no dependencies were changed.
HTTP coverage includes exact responses, zero versus missing restaurants,
required/canonical dates and range limits, invalid IDs, unknown/repeated query
parameters, large exact totals, safe stored-data/database failures and recovery,
CORS, unsupported methods, and OpenAPI schema registration.

The HTTP fixture runs the real router/repository/service/calculator with a
read-only session double. It checks cleanup of the overridden dependency and
unchanged input values; it does not verify the real session's lifecycle, execute
SQL, inspect live records/sequences, or establish PostgreSQL integration success.
No database was accessed or changed. This was a focused run, not the full backend
suite.

## Isolated PostgreSQL verification

Verified on **2026-09-25**, following authorization for this integration step.
The existing stopped Compose `db` container was resumed with `docker compose
start --wait db`; its existing volume was retained and PostgreSQL became healthy.
No development database reset, migration, seed, or table modification was performed.

- Temporary database: `restropilot_seed_test_fe7a2f8568f5`.
- Applied the unchanged migration `21719c1643d3` to that database only.
- Verified all nine application tables plus `alembic_version`, with the expected
  revision. Alembic metadata comparison found no differences with type and server
  default comparison enabled. Primary keys, named checks, and named unique
  constraints were also inspected.
- Ran the complete backend suite against that temporary database:
  **993 passed, 2 warnings, no skips (31.00 seconds)**.
- This includes **17 new dashboard PostgreSQL integration cases** in
  `tests/test_dashboard_summary_postgres.py`.
- `pip check`: **No broken requirements found.** No packages were installed.
- Confirmed fixture records were cleaned up, then deleted only the temporary
  database and verified its absence.

The new tests exercise the actual HTTP router, service, repository, PostgreSQL
query, and `get_db` session lifecycle. Only the session factory is redirected to
the authorized test database; no HTTP dependency or repository result is mocked.
Coverage includes the seed's `27.00` subtotal, restaurant isolation, zero versus
missing restaurants, historical prices/inactive menus, repeated lines, free orders,
status exclusions, normal/local-midnight and 23/25-hour DST boundaries, large
exact Numeric values, and invalid queries without SQL execution.

Tests also cover database-permitted inconsistent records: null completion, empty
completed orders, cross-restaurant item/menu references, and an invalid saved
timezone. These fail safely without partial totals or repairs. A test hook
substitutes a division-by-zero SELECT for the summary query to cause a real
PostgreSQL transaction error; the response/logs stay sanitized, the request
releases its connection, and the next request succeeds.

Each dashboard GET compares all nine tables' records and sequence state before
and after, rejects commits/non-SELECT statements, and checks that connections
return to the pool. Fixture setup/cleanup writes occur only in the scratch DB.
The full suite also runs the existing database-backed tests against that DB.

Development snapshots before and after matched for public table definitions,
keys/constraints/indexes, records, sequence definitions/values, and revision:

- Revision: `21719c1643d3` both times.
- Application records: **21** both times, plus one Alembic revision row.
- Snapshot SHA-256 both times:
  `4d6dd3ec9d6e180d23845b3ab8d90f6a015220e3bc25523a26410702f373bd50`.

The protected `AGENTS.md`, `docs/backend-progress.md`, and presentation file
remained unchanged. No Git mutations were performed. This verifies the backend
slice using in-process HTTP requests and real local PostgreSQL; it does not
establish browser/frontend integration, authentication, concurrency guarantees,
or production-scale performance.

To reproduce after separately authorizing/provisioning an empty migrated local
scratch DB, supply `RESTROPILOT_TEST_DATABASE_URL` securely in the process
environment, and point `DATABASE_URL` at that same scratch DB. Do not print or
commit either value. Tests skip without the opt-in variable and reject nonlocal
or non-`restropilot_seed_test_*` targets. From `backend/`:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_dashboard_summary_postgres.py -v
.venv/bin/python -B -m pytest -p no:cacheprovider tests -q
.venv/bin/python -m pip check
```

The recorded run used the full-suite command once; the focused command is a
reproduction option. Database creation, migration, development-state comparison,
and removal are the operator's separately authorized responsibilities, not
implicit actions of these test fixtures.

## Next task

Complete the user's Git checkpoint and review this backend feature through a PR
into `main`. After merge, coordinate the frontend consumer against this explicit
restaurant/date contract. Milestone #1 remains incomplete until the corresponding
real PostgreSQL → FastAPI → React dashboard flow is verified; no team milestone or
project-stage completion is claimed here.

References: [approved core model](core-data-model.md),
[order API contract](order-api-contract.md),
[order-item API contract](order-item-api-contract.md),
[frontend handoff](frontend-handoff.md).
