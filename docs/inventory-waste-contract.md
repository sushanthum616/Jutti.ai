# Internal inventory waste contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

This checkpoint implements only `InventoryWasteRequest`, its schema export and
validation tests. No waste transaction, public endpoint, migration or development
stock change is included.

It follows the waste rules in the [stock design](inventory-stock-design.md) and
the exact input conventions used by [receipts](inventory-receipt-contract.md).

## Request

One request records the intended removal of a positive quantity of one ingredient.

| Field | Required representation |
| --- | --- |
| ingredient_id | Strict positive integer, at most 2147483647. |
| idempotency_key | UUID object or hyphenated UUID string; uppercase text normalizes. |
| quantity | Python Decimal or plain decimal string, greater than zero and less than 100000000, exactly representable with four decimal places. |
| unit | Nonblank strict string, at most 50 characters; exact canonical ingredient unit. |
| reason | Nonblank strict string, at most 500 characters; explanation of the waste. |

Example serialized input:

```json
{
  "ingredient_id": 1,
  "idempotency_key": "da399d94-bbe6-4534-b935-07b5c383dc07",
  "quantity": "125.2500",
  "unit": "grams",
  "reason": "Discarded spoiled stock"
}
```

The quantity is the positive amount to remove, not a signed movement, replacement
balance or estimated order consumption. The later service will store its negative
delta. Zero and negative request quantities are rejected.

The request is frozen and rejects extra fields. Restaurant and actor identities
come separately from trusted execution context; this schema provides no
authentication or authorization.

Quantities reuse the opening decimal parser and Numeric(12,4) bounds. JSON uses
exact four-place decimal strings. Integer/float inputs and JSON numeric tokens
are rejected, as are nonfinite values, overflow and excess nonzero precision.
Python Decimal values may contain insignificant trailing zeros. Input strings
allow at most four fractional digits, without signs, exponents, whitespace or
separators. No quantity is silently rounded.

Unit and reason text are preserved without trimming or conversion. The schema
does not prove that a unit matches stored ingredient data or that sufficient stock
exists.

## Transaction work still required

A later internal waste service must:

- Revalidate the request and strict context IDs at its transaction boundary,
  including objects created through Pydantic validation-bypass methods.
- Check active same-restaurant owner/manager eligibility from trusted actor
  context, including retries.
- Claim the scoped UUID before ingredient/balance locks, preserving the existing
  stock-writer lock order and rejecting cross-kind or changed-content retries.
- Require a known, initialized, reconciled same-restaurant balance and an exact
  canonical unit match. Missing stock remains unknown.
- Subtract the exact quantity with checked Decimal arithmetic. Reject the whole
  operation if stock is insufficient; removing exactly the available quantity
  may leave a known zero balance.
- Atomically record one waste operation, one negative non-opening movement and
  the balance/timestamp update, then verify reconciliation before one commit.
- Return original operation evidence on a valid retry without deducting twice,
  and roll back all new business changes on any failure.

Public routes, authentication, batch waste, reversals, backdating, historical
waste reporting, order changes, expenses and purchases are outside this checkpoint.
A waste record must not implicitly create any of those operations.

## Verification

The schema tests cover exact positive limits, zero/negative rejection, invalid
numeric representations, strict identifiers, required and extra fields, UUID
normalization, text bounds, frozen inputs and Decimal-context independence.

Database-free command from `backend/`:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_waste_schemas.py tests/test_inventory_receipt_schemas.py tests/test_inventory_receipt_service.py tests/test_inventory_opening_schemas.py tests/test_inventory_opening_batch_schemas.py tests/test_inventory_reconciliation.py tests/test_health.py -q
```

Verified on 2026-09-28: **397 passed**, including **87 waste validation cases**
and 310 existing regressions. Two existing Starlette/httpx and AnyIO dependency
deprecation warnings remain. No database connection or mutation occurred; no
PostgreSQL verification is claimed for this schema-only checkpoint.
