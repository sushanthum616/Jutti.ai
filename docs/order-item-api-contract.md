# Order item read API contract

## Current implementation

The backend implements `GET /api/v1/restaurants/{restaurant_id}/orders/{order_id}/items`.
`200 OK` returns an array of `OrderItemRead` objects ordered by ascending item ID.
Repeated menu items remain separate lines. Open, completed and cancelled orders
can be read; inactive menu items are included.

An existing order with no items returns `[]`. Such legacy records are permitted by
the current database schema; this read does not repair or populate them. Future
order creation must still save an order and its initial items together.

| Field | JSON representation |
| --- | --- |
| `id` | Saved order-item ID; integer from `1` through `2147483647`. |
| `restaurant_id` | Owning restaurant ID; same integer bounds. |
| `order_id` | Parent order ID; same integer bounds. |
| `menu_item_id` | Referenced menu-item ID; same integer bounds. |
| `quantity` | Positive integer units sold, from `1` through `2147483647`. |
| `sale_price` | Captured unit sale price in the restaurant's currency, from `0.00` through `99999999.99`, serialized as a string with exactly two decimal places. |

All six fields are required and non-nullable. The schema reads ORM attributes
without mutating the record. Identifiers and quantity reject Python coercion from
booleans, floats or strings. Prices remain Decimal in Python; negative, nonfinite,
excess-precision and out-of-range values are rejected instead of rounded. Zero-price
items are valid; signed zero serializes as `0.00`.

Illustrative `200 OK` response, not current database data:

```json
[
  {
    "id": 1,
    "restaurant_id": 1,
    "order_id": 1,
    "menu_item_id": 1,
    "quantity": 2,
    "sale_price": "11.50"
  }
]
```

`sale_price` is the historical unit price captured when ordered. It is not the
current MenuItem price and is not multiplied by quantity in this response.
A line total would be `quantity * sale_price`, but no calculated or stored total
is introduced in this slice. There are no menu names, costs or inventory effects.

## Ownership and integration boundaries

The schema validates field values; the service first verifies the restaurant exists
and the order belongs to it. An order belonging to another restaurant is treated
as not found. After that check, the repository reads all items for the order and
left-joins MenuItem solely to obtain its restaurant ID.

The service rejects the entire response if an item's restaurant or its menu item's
restaurant differs from the request, or the menu link is missing. It does not
silently filter inconsistent items, repair links, or return a partial order.
The ordinary foreign keys remain unchanged; these checks apply to this read path,
not to arbitrary database writes. No current menu price replaces the captured price.
The joined menu name, price and other details are not exposed.

The existing Order API remains unchanged and does not embed these items. The
frontend orders demo expects named items and totals; this raw saved-record schema
is not a drop-in replacement for its proposal. Agree a live adapter or a richer
server-calculated summary separately. No frontend or agent code is modified.

## Errors and read behavior

- Both path IDs must be integers from `1` through `2147483647`.
- `404`: missing restaurant, `{"detail": "Restaurant not found."}`.
- `404`: missing order or wrong restaurant ownership, `{"detail": "Order not found."}`.
- `422`: invalid path ID, rejected before ORM queries; standard FastAPI validation
  error list in `detail`.
- `500`: SQLAlchemy failure or inconsistent item/menu restaurant links,
  `{"detail": "Unable to list order items."}`. Logs include only the exception class,
  never raw database errors. Failure is not represented as an empty array.

The GET closes its session without committing. It does not change quantities,
historical prices, order status, inventory, records, or sequences. Existing CORS
configuration applies. There is no authentication, pagination, aggregation, or
status filtering; restaurant scoping is not authorization. Separate parent and item
queries do not promise a transaction-wide snapshot during concurrent writes.

## Verification

From `backend/`, no database required:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_item_schemas.py tests/test_order_items.py -k "schema or without_database" -v
```

Schema and database-free HTTP/service tests cover price precision, quantity limits,
ORM serialization without mutation, required fields, parent short-circuit behavior,
empty lists, link consistency, sanitized errors, and OpenAPI registration.
These checks alone do not establish PostgreSQL integration success.

Integration tests require an explicitly authorized, empty, migrated temporary local
PostgreSQL database named `restropilot_seed_test_*`, configured privately through
`RESTROPILOT_TEST_DATABASE_URL`. Never use the development database. Without the
variable, these tests skip. The fixture checks all application tables are empty,
binds the real request-session lifecycle to the temporary database, and cleans only
its fixture records afterward.

```sh
# With the authorized temporary database configured and migrated, from backend/
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_items.py -v
```

Integration coverage includes restaurant/order isolation, all parent statuses,
inactive/repeated menu items, zero and maximum captured prices, maximum quantity,
empty versus missing parents, invalid IDs, cross-restaurant links rejected without
repairs or partial results, unrelated orders remaining readable, query failures and
recovery, SELECT-only SQL, absence of commits, and unchanged rows/sequences.
Report the actual PostgreSQL run separately. No models, migrations, dependency,
frontend, or agent implementation changes are part of this read endpoint.
