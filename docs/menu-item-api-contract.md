# Menu-item read API contract

The backend implements `GET /api/v1/restaurants/{restaurant_id}/menu-items`.
It returns saved menu items for one restaurant using the existing model.
This slice introduces no menu writes, price updates, or migrations.

## Response

`200 OK` returns an array of `MenuItemRead` objects ordered by ascending menu-item
`id`. An existing restaurant with no menu items returns `[]`. Active and inactive
items are included, whether or not they appear in recipes or historical orders.

| Field | JSON representation |
| --- | --- |
| `id` | Menu-item ID; positive PostgreSQL integer. |
| `restaurant_id` | Owning restaurant ID, matching the requested restaurant. |
| `name` | Stored string, maximum 150 characters. |
| `category` | Stored string, maximum 100 characters. |
| `price` | Decimal string with exactly two places, from `0.00` through `99999999.99`; current unit selling price in the restaurant's currency. |
| `is_active` | Boolean; both `true` and `false` are returned unchanged. |

Illustrative response, not a claim about current development data:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "name": "Vegetable Bowl",
    "category": "main",
    "price": "12.50",
    "is_active": true
  }
]
```

Names and categories are preserved exactly, including case and whitespace. This
read schema follows the database's maximum lengths and does not introduce a
nonblank rule or a category vocabulary. Duplicate names remain separate records.

Prices stay Decimal in Python and serialize as strings without floating-point
conversion. The response schema rejects negative, nonfinite, over-precision, or
out-of-range prices rather than rounding them. This is the current menu price,
not the historical unit sale price captured in OrderItem. Reading menu items does
not change either value. Recipes, food cost, profit, taxes and sales totals are
outside this response.

## Errors and behavior

- `restaurant_id` must be an integer from `1` through `2147483647`.
- `404`: restaurant does not exist; `{"detail": "Restaurant not found."}`.
- `422`: invalid path ID, rejected before database queries; standard FastAPI
  validation error list in `detail`.
- `500`: SQLAlchemy failure during restaurant lookup or menu-item query;
  `{"detail": "Unable to list menu items."}`. Logs include only the exception class.
  Failures are not converted into empty arrays or missing restaurants.

The repository filters `MenuItem.restaurant_id`. The service checks restaurant
existence and validates responses; the router handles HTTP behavior. Sessions
close after requests, without committing or changing records or sequences. Existing
CORS configuration applies. No recipe or order join is needed.

This local development endpoint has no authentication, pagination, search, or
category/active-status filter. Restaurant scoping is not authorization. Concurrent
deletion between the existence check and list query may produce an empty result;
a transaction-wide snapshot is not promised.

## Verification

Schema tests require no database:

```sh
# From backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_menu_item_schemas.py -v
```

Endpoint tests require an empty, migrated, disposable local PostgreSQL database
named `restropilot_seed_test_*`, configured privately through
`RESTROPILOT_TEST_DATABASE_URL`. Never use development data. Without the variable,
integration tests are skipped. The fixture verifies empty application tables,
uses the request-session lifecycle bound to that scratch database, and removes
its test records afterward. Creating/migrating/removing a test database requires
authorization; the command below does not provision one.

```sh
# With the isolated database configured and migrated, from backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_menu_items.py -v
```

Test cases cover restaurant isolation, ID ordering, active/inactive items, duplicate
names, unchanged text, price precision, model defaults, empty lists, missing
restaurants, invalid IDs, sanitized query failures and recovery, read-only SQL,
no commits, preserved records including historical sale prices, unchanged sequences,
and database-free OpenAPI registration. Test definitions alone do not establish
that PostgreSQL integration verification has been run.
