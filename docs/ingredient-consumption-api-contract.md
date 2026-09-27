# Ingredient-consumption API contract

## Implementation status

The calculator, database read service, request/response schemas, and read-only
HTTP endpoint are implemented. Isolated PostgreSQL integration verification has
passed as recorded below. Database-free tests and SQL compilation remain separate
evidence from real database execution.

Read route:

```text
GET /api/v1/restaurants/{restaurant_id}/inventory/consumption
    ?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
```

## Meaning and scope

This report estimates ingredient usage from completed orders using **current
recipes**. It is not historical consumption, a stock ledger, or an inventory
deduction. Recipes are not versioned; changing a recipe can change an estimate
for an earlier reporting period.

For each ingredient:

```text
estimated_quantity = sum(order_item.quantity * recipe_item.quantity_required)
```

Use the ingredient's canonical unit, Decimal arithmetic, and every distinct
qualifying order line. Sum shared ingredients across menu items; do not combine
different ingredients or convert units. Inactive menu items and ingredients
still contribute. No stock, cost, waste, shortage, forecasting, or purchasing
values are inferred.

## Query

- Restaurant ID is a positive PostgreSQL integer, up to 2147483647.
- Both dates are required canonical YYYY-MM-DD calendar dates.
- Dates are inclusive in the selected restaurant's timezone, using
  Order.completed_at, not order creation date.
- Start must not exceed end; maximum range is 366 inclusive calendar days.
- Reuse the dashboard's date validation, including leap-year and DST semantics.
- Open and cancelled orders do not contribute.
- Unknown query keys are rejected by the schema. The HTTP handler also rejects
  repeated query keys, including identical repeated values, before opening the
  session dependency.

## Response

All fields below are required and non-null.

| Field | Meaning |
| --- | --- |
| restaurant_id | Selected restaurant ID. |
| timezone | Restaurant's recognized reporting timezone. |
| start_date / end_date | Requested inclusive calendar dates. |
| calculation_basis | Always current_recipes, explicitly identifying the estimate. |
| ingredients | Ingredient estimates, ordered by ingredient_id by the calculator. |

Each ingredient includes:

| Field | Meaning |
| --- | --- |
| ingredient_id | Positive PostgreSQL ingredient ID. Each ID appears once. |
| name | Saved ingredient name, maximum 150 characters. |
| unit | Saved nonblank canonical unit, maximum 50 characters. |
| estimated_quantity | Positive decimal string with exactly four fractional places. |

Aggregates may exceed an individual Numeric(12,4) column; do not impose that
column's total-size limit on this calculated result. Python values remain Decimal,
and serialization never passes through floats or silently rounds extra precision.
Stored text is preserved without trimming or unit normalization.

An existing restaurant with no qualifying usage returns ingredients: [].
It must not return fabricated zero rows or treat failed reads as empty results.

Illustrative response for the unchanged synthetic January 15 dataset (IDs here
are examples, not portable seed IDs):

```json
{
  "restaurant_id": 1,
  "timezone": "America/Los_Angeles",
  "start_date": "2026-01-15",
  "end_date": "2026-01-15",
  "calculation_basis": "current_recipes",
  "ingredients": [
    {"ingredient_id": 1, "name": "Rice", "unit": "grams", "estimated_quantity": "400.0000"},
    {"ingredient_id": 2, "name": "Chickpeas", "unit": "grams", "estimated_quantity": "200.0000"},
    {"ingredient_id": 3, "name": "Tomato", "unit": "grams", "estimated_quantity": "100.0000"}
  ]
}
```

Independent expectations: two bowls use 300 g rice, 200 g chickpeas, and 100 g
tomato; one rice side adds 100 g rice. The open bowl order is excluded.
Current saved inventory balances are independent and remain unchanged.

## Completeness and HTTP errors

The service distinguishes a missing restaurant (None) from an existing restaurant
whose report has ingredients: []. It returns the validated report with restaurant
and date context. The router maps database exceptions and
IngredientConsumptionConsistencyError to safe responses.

HTTP behavior:

- 404 for a missing restaurant: {"detail": "Restaurant not found."}.
- 422 for invalid path IDs, dates, range, extra or repeated query parameters.
- 500 for database failures or inconsistent data:
  {"detail": "Unable to load ingredient consumption."}. Logs contain only the
  exception class, not stored values, SQL parameters, credentials, or raw exception
  messages. The dependency releases the session after success or failure.
- POST, PUT, PATCH and DELETE are not supported (405). Existing application CORS
  applies, including safe error responses; credentials are not enabled.

Missing recipes on sold items, empty completed orders, unknown completion times,
duplicate input rows, missing linked ingredients/menus, invalid quantities, and
cross-restaurant links fail the whole report instead of returning partial totals.
The query preserves bad child links for validation. An absent part of an otherwise
present recipe cannot be inferred from existing records; complete saved recipes
remain a data prerequisite.

Reads do not flush or commit. They do not modify records, sequences, migrations,
or inventory. Separate queries do not promise a transaction-wide snapshot during
concurrent changes. Authentication and general write-time tenant enforcement are
not introduced by this report.

## Verification

From backend, the database-free checks are:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_ingredient_consumption.py tests/test_ingredient_consumption_service.py tests/test_ingredient_consumption_schemas.py tests/test_ingredient_consumption_api.py -v
```

These cover the calculation, data-read orchestration, query shape, date and unit
rules, exact quantity serialization, response completeness, and safe failures.
HTTP tests also cover exact JSON, empty/missing results, invalid and repeated
queries, sanitized failures, recovery, session cleanup, GET-only routing, CORS and
OpenAPI. They use session doubles with the real service and calculator, not a
live database. The separately executed PostgreSQL checks are recorded below.


## Isolated PostgreSQL verification

Verified on feature/ingredient-consumption, with application code at 3840e29
and the new integration tests in this checkpoint.

- Temporary database: restropilot_seed_test_consumption_72b1ba4f466a.
- Applied the existing migration to that database only: 21719c1643d3.
- Verified all nine application tables: restaurants, users, menu_items,
  ingredients, recipe_items, inventory, orders, order_items, expenses; plus
  alembic_version containing the expected revision.
- Focused PostgreSQL run: **23 passed**, zero skips/failures.
- Full backend suite against the same isolated target: **1,252 passed**, zero
  skips/failures. JUnit reports independently checked for failures and skips.
- pip check: no broken requirements found. No dependencies installed or changed.
- Both test runs reported the existing Starlette/httpx TestClient deprecation
  and AnyIO BlockingPortal alias deprecation. These were warnings, not failures.

The HTTP integration tests use the real request session lifecycle, repositories,
and calculator. They cover independent seed expectations, restaurant scope,
empty versus missing results, shared/repeated menu lines without recipe join
multiplication, inactive records, price/cost independence, current-recipe changes,
absence of inventory balances, local midnight/DST windows, missing recipes and
inconsistent restaurant links, exact large aggregates, rejected requests, a real
PostgreSQL query failure, and successful recovery on a later request.

Every integration GET compared all application records and sequence values before
and after, checked that executed statements were SELECTs only, rejected commits,
and verified that the connection was released. Fixture inserts, changes and
cleanup occurred only inside the guarded temporary database.

The normal development database remained unchanged: revision 21719c1643d3,
21 application records, and matching before/after fingerprints covering public
table data, column/key/check/index metadata and sequence definitions/state:

```text
0485492054dfae6d319e02fd7d8024a7588b274a5e11f2fff2ab2063873bb1bd
```

The temporary database was successfully deleted and its absence verified.
The existing PostgreSQL container was resumed from stopped state without
recreation and left running. Existing model/migration files and protected local
progress/presentation files were unchanged.

To rerun the focused tests, first authorize and prepare an empty, migrated local
PostgreSQL database named restropilot_seed_test_<unique_suffix>. Privately set
DATABASE_URL and RESTROPILOT_TEST_DATABASE_URL to that same test database; never
point these tests at normal development data. Then, from backend:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_ingredient_consumption_postgres.py -v
```

The fixture skips without the test URL and rejects nonlocal/unapproved names,
unexpected schema/revision, or nonempty application tables. Its record cleanup
is limited to the verified scratch database. Database creation, migration and
deletion are separate authorized operations, not actions performed by the tests.

This verifies the backend endpoint locally. It does not establish frontend or
agent integration, stock deductions, historical recipe accuracy, authentication,
production-scale performance, concurrent snapshot consistency, or completion of
Milestone #2A as a whole.
