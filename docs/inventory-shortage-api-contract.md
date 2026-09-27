# Planned-demand inventory shortage preview

## Status and purpose

The request/response schemas, calculator, scoped read service and POST route
are implemented. HTTP tests exercise the real service and calculator with a
read-only session double; isolated PostgreSQL verification also passed (see below).

This preview answers: "With the saved stock we have, what ingredients would this
explicit menu-item plan require, and what would be short?" It does not infer
future demand from historical consumption or claim an ML forecast.

Registered route:

```text
POST /api/v1/restaurants/{restaurant_id}/inventory/shortages/preview
```

POST carries the structured plan for a calculation only. It must not create
orders, reservations, purchases, stock movements or saved plans, deduct inventory,
or commit a transaction. No new model or migration is required.

## Request

The path restaurant_id is a positive PostgreSQL integer (1–2147483647).
Body:

```json
{
  "items": [
    {"menu_item_id": 1, "quantity": 40},
    {"menu_item_id": 2, "quantity": 10}
  ]
}
```

- One through 100 distinct menu items; the cap bounds a single manual preview.
- IDs and quantities are strict positive integers, at most 2147483647.
- Quantity means whole menu-item units. Fractional forecast quantities need a
  separately agreed future contract; they are not rounded into this request.
- Duplicate menu-item IDs, empty plans and unknown fields are rejected.
- No query parameters are accepted; supply the plan in the JSON body.
- The restaurant is selected by the path, not by a second body field.
- Clients do not supply recipes, ingredient units, stock balances or costs.
- No dates are inferred. This is an undated what-if plan evaluated against
  current recipes and saved stock, not a dated demand forecast or stock reservation.

## Implemented calculation rules

For each required ingredient:

```text
required_quantity = sum(planned menu quantity * current recipe quantity)
shortage_quantity = max(required_quantity - quantity_on_hand, 0)
```

Use Decimal arithmetic and the ingredient's canonical unit. Combine shared
ingredients by ID without converting units or rounding intermediate values.
Return ingredients in ID order. Current recipes are not versioned.

Every requested menu item and related recipe/ingredient must belong to the
selected restaurant. Missing recipes or inconsistent links fail the whole
preview, rather than produce a partial requirement. A missing part of an otherwise
present recipe cannot be inferred; complete saved recipes are a prerequisite.
Inactive flags do not alter arithmetic; this preview is not authorization to sell
a menu item.

Current inventory balances are independent snapshots. Do not subtract completed
historical orders again. Saved balances may be old; return their update timestamps
instead of claiming stock is live, reserved, or guaranteed for future service.
Separate reads will not imply an atomic snapshot without explicit implementation.

## Response

Required top-level fields:

- restaurant_id: selected restaurant.
- calculation_basis: exactly current_recipes_and_saved_stock.
- items: the validated input plan, preserving its order and quantities.
- ingredients: nonempty list of unique ingredient results. A nonempty valid plan
  with missing recipes is an error, not a successful empty list.

Each result requires ingredient_id, name, unit, required_quantity,
quantity_on_hand, shortage_quantity, stock_updated_at and status.

| Stock condition | status | quantity_on_hand | shortage_quantity | stock_updated_at |
| --- | --- | --- | --- | --- |
| Recorded stock meets/exceeds the requirement | sufficient | Saved quantity | 0.0000 | Saved timestamp |
| Recorded stock is below the requirement | shortage | Saved quantity, including zero | Positive calculated difference | Saved timestamp |
| No inventory record exists | unknown_stock | null | null | null |

Missing stock is **unknown**, not zero. A known zero balance is a recorded
shortage for the full requirement. Unknown-stock rows retain their calculated
requirement, so callers can identify what needs investigation.

Quantities serialize as decimal strings with exactly four fractional places.
required_quantity is positive; known stock and shortage are nonnegative.
Required and shortage aggregates may exceed a single Numeric(12,4) column.
Saved quantity_on_hand must remain within that column's range.
stock_updated_at is a timezone-aware timestamp normalized to UTC, or an explicit
null for missing stock. Null fields are required, not silently omitted.

Schemas enforce completeness, unique IDs, numeric precision and consistent
status/nullability. The pure calculator owns the exact recipe and shortage formulas;
schema validation does not recompute the business result.

## Independent examples

Using the existing synthetic recipe/stock definitions, plan 40 bowls and 10 rice
sides. IDs below illustrate this dataset and must be obtained from actual records.

| Ingredient | Required | Saved stock | Shortage |
| --- | --- | --- | --- |
| Rice | 40 × 150 + 10 × 100 = 7000 g | 5000 g | 2000 g |
| Chickpeas | 40 × 100 = 4000 g | 3000 g | 1000 g |
| Tomato | 40 × 50 = 2000 g | 2000 g | 0 g |

One complete illustrative response with a single required ingredient:

```json
{
  "restaurant_id": 1,
  "calculation_basis": "current_recipes_and_saved_stock",
  "items": [{"menu_item_id": 2, "quantity": 60}],
  "ingredients": [
    {
      "ingredient_id": 1,
      "name": "Rice",
      "unit": "grams",
      "required_quantity": "6000.0000",
      "quantity_on_hand": "5000.0000",
      "shortage_quantity": "1000.0000",
      "stock_updated_at": "2026-01-15T18:00:00Z",
      "status": "shortage"
    }
  ]
}
```

If that ingredient has no inventory record, keep required_quantity and change
status to unknown_stock; quantity_on_hand, shortage_quantity and stock_updated_at
must all be null. A client must not render that row as stock sufficient.

## HTTP behavior

The route returns:

- 200: successful preview, including explicit unknown-stock rows.
- 404: restaurant missing, or a requested menu item absent from that restaurant.
- 422: invalid path, invalid/missing JSON plan, unsupported body fields or any
  query parameters. Invalid requests do not read database records.
- 500: database failure or incomplete/inconsistent recipe/stock data, with a safe
  message and exception-class-only logging.

Authentication, threshold-based low-stock alerts, purchasing, waste, stock
movements, historical recipe versions and ML/agent integration are outside this
first preview. Do not expose a cost estimate or mutate stock as a side effect.

## Verification

From backend:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_shortage_schemas.py tests/test_inventory_shortage_calculations.py tests/test_inventory_shortage_service.py tests/test_inventory_shortage_api.py -v
```

Tests cover plan bounds, strict IDs/quantities, duplicate rejection, exact decimal
serialization, unknown versus zero balances, required null fields, timestamps and
status consistency. Calculator tests cover shared ingredients, exact shortage
arithmetic, sufficient/zero/unknown stock, missing menus/recipes, ownership and
duplicate validation, inactive records, unchanged inputs and Decimal-context
isolation. HTTP tests cover exact responses, missing records, validation, safe
errors, CORS, OpenAPI, repeated previews and dependency cleanup. These tests do
not query PostgreSQL or prove live database integration.

The pure calculator accepts fully loaded menus, recipe/ingredient pairs and stock
rows. Callers must provide complete, restaurant-scoped inputs; unexpected records
are rejected. Missing planned menus raise a distinct internal not-found error.
Other inconsistent inputs fail with an empty consistency error, without exposing
stored values. The repository/service preserves missing ingredient links and does not filter
away corrupt child records. It must receive complete results from its queries.

## Implemented read service

get_inventory_shortages performs one restaurant lookup followed by three bulk
SELECTs for an existing restaurant: selected menus, current recipes with
outer-joined ingredients, and inventory for the required ingredient IDs. Query
count does not grow per menu or ingredient. There is no active-status filter.

Menu ownership and the submitted IDs scope the reads. Child restaurant IDs are
validated by the calculator, not filtered away by SQL. A balance pointing at a
required ingredient with the wrong restaurant is an error, not unknown stock.
IN subqueries avoid multiplying recipe/stock rows for shared ingredients;
duplicates actually returned by the database remain visible to validation.

A missing restaurant returns None before child queries. A missing requested
menu raises the distinct internal not-found error. Database failures propagate
for safe handling by the API; they do not become empty/unknown stock.
The service suppresses autoflush and never adds, updates, flushes, commits,
rolls back or closes the caller's session. Separate reads do not guarantee a
transaction-wide snapshot.

Service tests use a read-only session double, the real repositories/calculator,
and PostgreSQL SQL compilation. These checks confirm orchestration and query
structure, not successful execution against a live PostgreSQL database.

## Error responses

- Missing restaurant: 404 with detail "Restaurant not found.".
- Missing planned menu: 404 with detail "One or more planned menu items were not found in this restaurant.".
- Database or consistency failure: 500 with detail "Unable to calculate inventory shortages.".

Only the exception class is logged for database/consistency failures. No SQL
parameters, connection details or stored values are included. The POST returns
200 for a successful calculation; it does not create a resource. The service
never commits, and the request dependency releases the session after the request.

## Verified PostgreSQL checkpoint — 2026-09-27

- Temporary local database: restropilot_seed_test_shortage_1bf5ee02e5b2.
- Existing Alembic revision applied: 21719c1643d3. No migration was changed.
- Verified all nine application tables plus alembic_version. Alembic metadata
  comparison found zero differences with type and server-default comparison enabled.
- Shortage PostgreSQL integration tests: 20 passed, zero failures/skips.
- Full backend suite: 1,519 passed, zero failures/skips.
- pip check: no broken requirements.
- Two existing dependency deprecation warnings remain (Starlette TestClient/httpx
  and AnyIO BlockingPortal); no dependencies were installed or changed.

Each integration preview used the real FastAPI dependency, SQLAlchemy queries,
service and calculator. Checks confirmed SELECT-only execution, no commit,
released request sessions, and unchanged application rows and sequences before
and after each request. Cases covered exact shared-ingredient totals, repeated
previews, unknown/zero/sufficient stock, restaurant scoping, current recipes,
inactive records, large decimals, inconsistent child links and PostgreSQL error
recovery.

The first run exposed two test-only fault-injection matchers that also intercepted
the safety snapshot queries. The matchers were narrowed to the API queries;
all integration tests and the full suite then passed. No application code, model,
migration or database constraint was changed to make the tests pass.

Development database snapshots before and after testing matched: schema, all
21 application records, sequence state and revision were unchanged. Only the
uniquely named scratch database was populated and removed. Its deletion was
verified after both runs; the retry reused the same scratch name.

These results complete the backend shortage-preview verification checkpoint.
They do not establish frontend/ML/agent integration or completion of the whole
Inventory Intelligence milestone.
