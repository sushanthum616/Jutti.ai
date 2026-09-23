# Order read API contract

## Current implementation

The backend implements `GET /api/v1/restaurants/{restaurant_id}/orders`.
`200 OK` returns an array of `OrderRead` objects ordered by ascending order ID,
not creation time. All saved statuses are included. An existing restaurant with
no orders returns `[]`; a missing restaurant returns `404`.

This read-only slice introduces no order creation, updates, deletion, totals,
item details, model changes, or migrations.

| Field | JSON representation |
| --- | --- |
| `id` | Integer from `1` through `2147483647`. |
| `restaurant_id` | Integer from `1` through `2147483647`; owning restaurant. |
| `status` | Exactly `open`, `completed`, or `cancelled`. |
| `created_at` | Required timezone-aware timestamp, normalized to UTC (`Z`). |
| `completed_at` | Timezone-aware timestamp normalized to UTC (`Z`), or `null`. |
| `recorded_by_user_id` | Integer from `1` through `2147483647`, or `null`. |

All six fields must be present, including nullable fields. The schema reads ORM
attributes without changing the model. It rejects invalid statuses, naive timestamps,
out-of-range/coerced identifiers, and extra dictionary fields. Timestamp normalization
preserves the instant and fractional seconds.

Illustrative `200 OK` response, not current database data:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "status": "open",
    "created_at": "2026-01-15T18:30:00Z",
    "completed_at": null,
    "recorded_by_user_id": null
  }
]
```

This is a saved-record read contract, not an order creation or update request.
It does not invent completion times or enforce new status/timestamp lifecycle rules.
The current model has no constraint tying completion time to status or ordering
completion after creation. Recorder restaurant consistency, lifecycle validation,
and creating an order together with its initial items remain separate service work.

## Frontend coordination

The existing frontend orders demo proposes `/api/v1/orders` and a different shape:
string IDs, `placed_at`, capitalized statuses including `Preparing`, `channel`, item
names/quantities, and a calculated `total`. Its handoff explicitly labels those
fields as a proposal, not an approved backend contract.

This schema preserves the approved database model: integer IDs, `created_at`, and
lowercase statuses. It does not add a sales channel, embed OrderItems, or calculate
subtotals. Do not connect the existing demo validator directly to this schema.
A future live orders adapter must use the scoped route and this response contract;
a richer summary needs a separately agreed contract and server-side calculations.
No frontend or agent code is changed by this backend slice. The synthetic agent sales
tool is not integrated with this response and cannot obtain totals from these fields.

## Errors and read behavior

- Path `restaurant_id` must be an integer from `1` through `2147483647`.
- `404`: `{"detail": "Restaurant not found."}` when the restaurant is absent.
- `422`: invalid path ID, rejected before ORM queries; standard FastAPI validation
  error list in `detail`.
- `500`: SQLAlchemy failure in either restaurant lookup or order query;
  `{"detail": "Unable to list orders."}`. Logs contain only the exception class.
  Query failures are not converted into empty arrays or missing restaurants.

The repository filters `Order.restaurant_id` and orders by `Order.id`. The service
checks restaurant existence and validates response rows; the router handles HTTP.
No item or user join is performed: one order appears once even if it has multiple
items. Recorder IDs are returned as stored, including inactive users. This endpoint
does not verify the recorder's restaurant or validate associated OrderItems.

The GET does not commit or modify orders, captured item sale prices/quantities,
inventory, other records, or sequences. Existing session cleanup and CORS apply.
There is no authentication, pagination, date/status filtering, lifecycle action,
or financial calculation. Restaurant scoping is not authorization. The separate
existence and list queries do not promise an atomic snapshot under concurrent writes.

## Verification

From `backend/`, with the existing environment and no database required:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_schemas.py tests/test_orders.py -k "schema or without_database" -v
```

Tests cover ORM reads without mutation, identifier limits, valid/invalid statuses,
UTC normalization across calendar days, fractional seconds, nullable fields,
required fields, rejection of demo-only fields, JSON round trips, and schema types.
Database-free HTTP/service checks additionally cover registration, response types,
empty/missing results, invalid paths, sanitized failures and ORM response conversion.
They do not establish PostgreSQL integration success.

PostgreSQL tests require an explicitly authorized, empty, migrated local temporary
database named `restropilot_seed_test_*`, configured privately through
`RESTROPILOT_TEST_DATABASE_URL`. Never use the development database. Without this
variable, integration cases are skipped. The fixture checks all application tables
are empty, binds the real request-session lifecycle to the scratch database, and
cleans only its fixture records afterward.

```sh
# With the authorized temporary database configured and migrated, from backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_orders.py -v
```

Integration coverage includes restaurant isolation, ID ordering, all statuses,
nullable/inactive recorders, UTC instants and microseconds, model defaults,
multiple order items without duplicated responses, empty versus missing restaurants,
invalid IDs before queries, safe query failures and recovery, SELECT-only reads,
no commits, and unchanged rows/sequences. Test fixtures create orders with initial
items in the same transaction. Report the actual PostgreSQL run separately.
