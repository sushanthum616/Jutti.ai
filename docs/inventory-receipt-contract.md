# Internal inventory receipt contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

This checkpoint implements only `InventoryReceiptRequest` and its validation
tests. No receipt transaction, public endpoint, migration or development-data
activation is included.

It follows the receipt rules in the [stock design](inventory-stock-design.md)
and preserves the existing [opening batch](inventory-opening-batch-contract.md)
and reconciliation behavior.

## Request

One request describes a positive stock addition for one ingredient.

| Field | Required representation |
| --- | --- |
| ingredient_id | Strict positive integer, at most 2147483647. |
| idempotency_key | UUID object or hyphenated UUID string; uppercase text normalizes. |
| quantity | Python Decimal or plain decimal string, greater than zero and less than 100000000, exactly representable with four decimal places. |
| unit | Nonblank strict string, at most 50 characters; exact canonical ingredient unit. |
| reason | Nonblank strict string, at most 500 characters; preserved audit explanation. |

Example serialized input:

```json
{
  "ingredient_id": 1,
  "idempotency_key": "da399d94-bbe6-4534-b935-07b5c383dc07",
  "quantity": "1250.2500",
  "unit": "grams",
  "reason": "Received and counted stock"
}
```

The request is frozen and rejects extra fields. Restaurant and actor identities
come separately from trusted execution context. Supplying a user ID would not
establish authentication.

Quantities reuse the existing opening decimal parser, Numeric(12,4) range and
four-place serializer. Integer/float inputs and JSON numeric tokens are rejected.
Zero, negative values, nonfinite values, overflow and excess nonzero precision
are rejected without rounding. Decimal values may contain insignificant trailing
zeros; decimal strings allow at most four fractional digits and no exponent,
sign, whitespace or separators.

Unit and reason text are not trimmed or converted. The schema cannot determine
whether the supplied unit actually matches the ingredient in PostgreSQL.

## Transaction work still required

A later internal receipt service must:

- Revalidate the request at the transaction boundary, including objects built
  with Pydantic validation-bypass methods.
- Check active same-restaurant owner/manager eligibility using trusted actor
  context; public write authentication remains separate work.
- Claim the scoped retry key before ingredient/balance locks, using the existing
  stock-writer lock order. Same key and equivalent input must return the original
  receipt; conflicting content must be rejected.
- Require an existing, initialized and reconciled same-restaurant balance with
  the exact canonical unit. Missing inventory stays unknown; a receipt must not
  silently initialize stock.
- Add the exact positive delta with checked Decimal arithmetic; reject a resulting
  balance outside Numeric(12,4), even when the input quantity itself is valid.
- Record one receipt operation and non-opening movement, update the balance and
  timestamp, and verify reconciliation in one atomic transaction.

The quantity is an addition, not a replacement balance or an opening snapshot.
Receipts do not create expenses, suppliers or purchases, change orders, convert
units or accept backdated timestamps. Concurrent calls, retry behavior, overflow
and rollback require isolated PostgreSQL verification when the service is added.

## Verification

Receipt boundary tests cover positive limits, zero/negative rejection, exact
serialization, invalid numeric forms, strict IDs, required and extra fields,
UUID normalization, text bounds, frozen inputs and Decimal-context independence.

Database-free test command from `backend/`:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_receipt_schemas.py tests/test_inventory_opening_schemas.py tests/test_inventory_opening_batch_schemas.py tests/test_inventory_reconciliation.py tests/test_health.py -q
```

Verified on 2026-09-28: **285 passed**, including **87 receipt validation cases**
and 198 existing regressions. Two existing Starlette/httpx and AnyIO dependency
deprecation warnings remain. No database connection or mutation was performed;
no PostgreSQL verification is claimed for this schema-only checkpoint.
