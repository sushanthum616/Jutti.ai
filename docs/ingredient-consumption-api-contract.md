# Ingredient-consumption API contract

## Implementation status

The calculator, database read service, and request/response schemas are implemented.
The HTTP endpoint is **not registered yet**. PostgreSQL integration verification
is pending; database-free tests and SQL compilation do not prove live execution.

Planned read route:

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
- Unknown query keys are rejected by the schema. The future HTTP handler must
  additionally reject repeated query keys; a parsed Python mapping cannot detect
  duplicate HTTP parameters.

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

## Completeness and planned HTTP errors

The service distinguishes a missing restaurant (None) from no usage ([]).
Database exceptions and IngredientConsumptionConsistencyError propagate for the
future router to map to safe responses.

Planned HTTP behavior, not an implemented endpoint yet:

- 404 for a missing restaurant.
- 422 for invalid path IDs, dates, range, extra or repeated query parameters.
- 500 for database failures or inconsistent data, without exposing stored values,
  SQL parameters, credentials, or raw exception messages.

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
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_ingredient_consumption.py tests/test_ingredient_consumption_service.py tests/test_ingredient_consumption_schemas.py -v
```

These cover the calculation, data-read orchestration, query shape, date and unit
rules, exact quantity serialization, response completeness, and safe failures.
HTTP tests and authorized isolated PostgreSQL checks remain later steps.
