# Inventory read API contract

The backend implements `GET /api/v1/restaurants/{restaurant_id}/inventory`.
It reads saved balances for one restaurant using the existing Inventory model;
no schema migration, stock write operation, or movement history is introduced.

## Response

`200 OK` returns an array of `InventoryRead` objects ordered by ascending inventory
`id`. An existing restaurant with no balances returns `[]`. Zero balances and
balances for inactive ingredients remain visible. Ingredients without inventory
records are not synthesized into zero balances.

| Field | JSON representation |
| --- | --- |
| `id` | Inventory ID; positive PostgreSQL integer. |
| `restaurant_id` | Owning restaurant ID; matches the requested restaurant. |
| `ingredient_id` | Referenced ingredient ID. |
| `quantity_on_hand` | Decimal string with exactly four decimal places, from `0.0000` through `99999999.9999`. Quantity uses the ingredient's canonical unit. |
| `updated_at` | Timezone-aware timestamp normalized to UTC, ISO 8601 with `Z`. |

Illustrative response, not a claim about current development data:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "ingredient_id": 1,
    "quantity_on_hand": "10000.0000",
    "updated_at": "2026-01-15T18:30:00Z"
  }
]
```

Decimal values stay Decimal in Python. The response schema rejects negative,
nonfinite, over-precision, or out-of-range quantities rather than rounding them.
The API does not calculate stock value or expose ingredient names, units, or costs
in this first slice; those belong to the referenced Ingredient record.

## Errors and behavior

- `restaurant_id` must be an integer from `1` through `2147483647`.
- `404`: restaurant does not exist; `{"detail": "Restaurant not found."}`.
- `422`: invalid path ID, rejected before database queries; standard FastAPI
  validation response with an error list in `detail`.
- `500`: SQLAlchemy failure during restaurant lookup or inventory query;
  `{"detail": "Unable to list inventory."}`. Logs contain only the exception class.
  Failures are not converted into empty lists or missing restaurants.

The repository filters on `Inventory.restaurant_id`; the service checks restaurant
existence and validates response records; the router handles HTTP status codes.
The request-scoped session closes after use. Reads do not commit or change balances,
update timestamps, or create records. Existing CORS configuration applies.

This is a local development API without authentication or pagination. Restaurant
filtering is not authorization. Ordinary foreign keys do not enforce matching
restaurant IDs on related records; this read does not claim to add that guarantee.
No joins or ingredient details are returned. Concurrent restaurant deletion between
the existence check and inventory query may produce an empty result; this initial
read contract does not promise a transaction-wide snapshot.

## Verification

Schema tests are database-free:

```sh
# From backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_schemas.py -v
```

Endpoint tests require an empty, migrated, disposable local PostgreSQL database
named `restropilot_seed_test_*`, configured privately with
`RESTROPILOT_TEST_DATABASE_URL`. Never use development data. Without this setting,
integration tests are skipped. The fixture verifies empty application tables,
binds request sessions to the scratch database, and removes only its test data.

```sh
# With the isolated test database configured and migrated, from backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory.py -v
```

Coverage includes restaurant isolation, stable ordering, zero/inactive balances,
empty results, missing restaurants, invalid IDs, Decimal precision, UTC timestamps,
model defaults, read-only SQL, no commits, unchanged records/sequences, sanitized
query failures, recovery, and database-free OpenAPI registration.
