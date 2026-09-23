# Ingredient read API contract

The backend implements `GET /api/v1/restaurants/{restaurant_id}/ingredients`.
It returns saved ingredient details for one restaurant using the existing model.
This slice introduces no ingredient writes, inventory changes, or migrations.

## Response

`200 OK` returns an array of `IngredientRead` objects ordered by ascending ingredient
`id`. An existing restaurant with no ingredients returns `[]`. Both active and
inactive ingredients are included, with or without a saved inventory balance.

| Field | JSON representation |
| --- | --- |
| `id` | Ingredient ID; positive PostgreSQL integer. |
| `restaurant_id` | Owning restaurant ID, matching the requested restaurant. |
| `name` | Stored string, maximum 150 characters. |
| `unit` | Stored canonical ingredient unit, maximum 50 characters. |
| `unit_cost` | Decimal string with exactly four places, from `0.0000` through `99999999.9999`; current cost per canonical unit in the restaurant's currency. |
| `is_active` | Boolean; both `true` and `false` are returned unchanged. |

Illustrative response, not a claim about current development data:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "name": "Rice",
    "unit": "grams",
    "unit_cost": "0.0030",
    "is_active": true
  }
]
```

Names and units are preserved exactly, including case and whitespace. This read
schema follows the database's maximum lengths and does not introduce a nonblank
rule or a unit vocabulary. Unit conversion is not performed.

Costs stay Decimal in Python and serialize as strings without floating-point
conversion. Invalid negative, nonfinite, over-precision, or out-of-range values
are rejected by the response schema rather than rounded. `unit_cost` is the current
MVP cost, not historical purchase pricing. Inventory quantities, stock valuation,
supplier data, and calculated profitability are outside this response.

## Errors and behavior

- `restaurant_id` must be an integer from `1` through `2147483647`.
- `404`: restaurant does not exist; `{"detail": "Restaurant not found."}`.
- `422`: invalid path ID, rejected before database queries; standard FastAPI
  validation error list in `detail`.
- `500`: SQLAlchemy failure during restaurant lookup or ingredient query;
  `{"detail": "Unable to list ingredients."}`. Logs include only the exception class.
  Failures are not converted into empty arrays or missing restaurants.

The repository filters `Ingredient.restaurant_id`. The service checks restaurant
existence and builds response objects; the router handles HTTP behavior. Sessions
close after requests, without committing or changing records or sequences. Existing
CORS configuration applies. No ingredient-to-inventory join is needed.

This local development endpoint has no authentication, pagination, search, or
active-status filter. Restaurant scoping is not authorization. As with inventory
reads, concurrent deletion between the existence check and list query may produce
an empty result; a transaction-wide snapshot is not promised.

## Verification

Schema tests require no database:

```sh
# From backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_ingredient_schemas.py -v
```

Endpoint tests require an empty, migrated, disposable local PostgreSQL database
named `restropilot_seed_test_*`, configured privately through
`RESTROPILOT_TEST_DATABASE_URL`. Never use development data. Without the variable,
integration tests are skipped. The fixture verifies empty application tables,
uses the actual request-session lifecycle bound to that scratch database, and
removes its test records afterward.

```sh
# With the isolated database configured and migrated, from backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_ingredients.py -v
```

Coverage includes restaurant isolation, ID ordering, active/inactive ingredients,
records with/without inventory, unchanged text, cost precision, model defaults,
empty lists, missing restaurants, invalid IDs, sanitized query failures and recovery,
read-only SQL, no commits, unchanged data/sequences, and OpenAPI registration.
