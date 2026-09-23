# Recipe-item read API contract

`GET /api/v1/restaurants/{restaurant_id}/menu-items/{menu_item_id}/recipe-items`
reads the saved ingredient quantities required for one unit of a menu item.
The response schema, route, service and repository are implemented; PostgreSQL
integration verification must be reported separately from implementation.

## Response

`200 OK` returns an array of `RecipeItemRead` objects ordered by recipe-item `id`.
A menu item belonging to the requested restaurant with no recipe rows returns `[]`.
Inactive menu items and inactive ingredients remain readable. No recipe rows,
stock balances, or financial calculations are created by this request.

| Field | Representation |
| --- | --- |
| `id` | Recipe-item ID. |
| `restaurant_id` | Restaurant ID matching the path. |
| `menu_item_id` | Menu-item ID matching the path. |
| `ingredient_id` | Referenced ingredient ID belonging to the same restaurant. |
| `quantity_required` | Positive decimal string with exactly four places; `0.0001` through `99999999.9999`. |

All IDs are positive PostgreSQL integers. Quantity is per one menu-item unit,
expressed in the ingredient's canonical unit. Decimal values remain Decimal in
Python and are serialized without rounding or conversion through floats.

Illustrative response:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "menu_item_id": 1,
    "ingredient_id": 1,
    "quantity_required": "150.0000"
  }
]
```

Names, units, costs, food-cost totals, stock consumption, and historical order
prices are outside this response. Ingredient details are available through the
[ingredient read API](ingredient-api-contract.md).

## Ownership and errors

- Both path IDs must be integers from `1` through `2147483647`; invalid values
  return `422` before database queries, using FastAPI's validation error list.
- Missing restaurant: `404`, `{"detail": "Restaurant not found."}`.
- Menu item missing from that restaurant: `404`, `{"detail": "Menu item not found."}`.
  An item belonging to another restaurant is treated as missing.
- Database failure or inconsistent stored ownership: `500`,
  `{"detail": "Unable to list recipe items."}`. Logs include only the exception
  class, not IDs, stored values, query parameters, credentials or exception text.

After verifying the restaurant and scoped menu item, the repository reads every
recipe row for that menu item and left-joins the ingredient's restaurant ID. The
service verifies both the recipe row and ingredient belong to the requested
restaurant. A wrong recipe restaurant, wrong ingredient restaurant, or missing
ingredient rejects the entire response. These rows are not silently filtered out
and no partial recipe is returned. The left join preserves a missing ingredient
for validation, although enabled foreign keys ordinarily prevent that condition.

These are read-time checks. Ordinary foreign keys still do not enforce matching
restaurant IDs across records. This endpoint adds no composite foreign keys,
migration, repair operation, authentication or general write-time validation.
Checks observe records when queried; the sequence of reads does not promise a
transaction-wide snapshot against concurrent changes.

The endpoint performs SELECTs only and never commits or modifies records. The
request session closes afterward. Existing CORS applies. Pagination and write
operations are outside this initial local-development slice.

## Verification

Schema tests and OpenAPI inspection can run without PostgreSQL:

```sh
# From backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_recipe_item_schemas.py tests/test_recipe_items.py -k "schema or without_database" -v
```

Integration tests require an empty, migrated, disposable local PostgreSQL database
named `restropilot_seed_test_*`, privately configured as
`RESTROPILOT_TEST_DATABASE_URL`. Never use development data. Tests skip when that
variable is absent and reject other database targets or nonempty application
tables. Fixture cleanup affects only its records in the guarded scratch database.
Creating, migrating and dropping a temporary database requires authorization.

```sh
# With the isolated database already configured and migrated:
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_recipe_items.py -v
```

Tests cover menu/restaurant scoping, inactive records, order, Decimal precision,
empty recipes, parent errors, invalid IDs, inconsistent ownership without partial
results, sanitized query failures and recovery, and unchanged records/sequences.
Models, constraints and migrations are unchanged.
