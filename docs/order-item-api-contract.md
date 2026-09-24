# Order item response contract

## Current implementation

`OrderItemRead` is implemented and exported from `app.schemas`. This step defines
and tests a response schema only; there is no OrderItem HTTP endpoint yet.
The next planned slice is a read-only item list scoped to a restaurant and an order.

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

Illustrative serialized object, not current database data:

```json
{
  "id": 1,
  "restaurant_id": 1,
  "order_id": 1,
  "menu_item_id": 1,
  "quantity": 2,
  "sale_price": "11.50"
}
```

`sale_price` is the historical unit price captured when ordered. It is not the
current MenuItem price and is not multiplied by quantity in this response.
A line total would be `quantity * sale_price`, but no calculated or stored total
is introduced in this slice. There are no menu names, costs or inventory effects.

## Ownership and integration boundaries

This schema validates field values only. Ordinary foreign keys do not guarantee
that the restaurant, order and menu item belong together. Restaurant-scoped parent
lookup and related-record consistency checks belong to the upcoming read service;
they are not implemented by this schema.

The existing Order API remains unchanged and does not embed these items. The
frontend orders demo expects named items and totals; this raw saved-record schema
is not a drop-in replacement for its proposal. Agree a live adapter or a richer
server-calculated summary separately. No frontend or agent code is modified.

## Verification

From `backend/`, no database required:

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_order_item_schemas.py -v
```

Tests cover ORM reads without mutation, captured versus current price, zero and
maximum prices, precision rejection, positive integer quantity and ID boundaries,
required fields, rejection of extra fields, JSON round trips, and serialization
schema types. This step does not claim HTTP or PostgreSQL integration verification.
