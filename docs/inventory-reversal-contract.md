# Internal inventory reversal contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

This checkpoint implements only `InventoryReversalRequest`, its schema export
and validation tests. No reversal transaction, public endpoint, migration or
development stock change is included.

The first transaction slice will support complete reversals of the existing
single-ingredient receipt, waste and adjustment operations only. Order-related
reversals are excluded. See the [stock design](inventory-stock-design.md).

## Request

| Field | Required representation |
| --- | --- |
| original_operation_id | Strict positive integer, at most 2147483647, identifying the complete saved operation to reverse. |
| idempotency_key | UUID object or hyphenated UUID string; uppercase text normalizes. |
| reason | Nonblank strict string, at most 500 characters, explaining the reviewed reversal. |

Example:

```json
{
  "original_operation_id": 12,
  "idempotency_key": "da399d94-bbe6-4534-b935-07b5c383dc07",
  "reason": "Reviewed physical stock and confirmed correction"
}
```

The request is frozen and rejects extra fields. The original ID uses the existing
strict positive 32-bit identifier validation. Floats, booleans, numeric strings
and out-of-range IDs are rejected. Reasons are preserved without trimming.

Restaurant and actor identities come separately from trusted execution context.
Supplying an original-operation ID or reason is not proof of authorization,
physical stock, ownership or eligibility.

The caller cannot supply ingredient IDs, quantities, deltas, units, replacement
balances, order changes or a partial movement selection. The future service must
derive the exact inverse from the original saved movement. It must not recalculate
quantities from current recipes or rewrite the original records.

## Transaction work still required

The future internal service must:

- Revalidate request fields and strict context IDs at its transaction boundary,
  including objects constructed through Pydantic validation-bypass methods.
- Check active same-restaurant owner/manager eligibility, including retries.
  The trusted caller must review and confirm the physical-stock correction;
  this request schema cannot establish that review occurred.
- Validate and lock the original operation within the existing stock-writer
  protocol. Require a same-restaurant receipt, waste or adjustment with no order
  reference, no reversal reference and exactly one valid non-opening movement.
- Reject openings, reversals, order-consumption operations, order-linked records,
  missing/inconsistent original history and partial reversal attempts.
- Claim the restaurant-scoped retry key and use the existing database uniqueness
  constraint on `(restaurant_id, reverses_operation_id)` to prevent multiple
  reversals of one original operation, including concurrent requests.
- Recheck eligibility and original/reversal evidence on retries. The same key and
  equivalent input returns the original reversal result; changed content or a
  cross-kind key conflicts. A different key cannot reverse the same original
  operation again.
- Lock the ingredient and balance, require initialized and reconciled stock,
  validate saved/current canonical units and use exact Decimal arithmetic.
- Negate the original saved delta in full. Reject insufficient resulting stock
  or Numeric(12,4) overflow; an exact zero balance is valid.
- Append one reversal operation with `reverses_operation_id` set from
  `original_operation_id`, append its compensating movement, update the balance
  and timestamp, then reconcile and commit once. Preserve the original operation
  and movement unchanged; any failure rolls back all new business changes.

A receipt reversal removes stock; a waste reversal restores stock; an adjustment
reversal applies the opposite signed delta. Current balances may make a requested
reversal invalid even when the original operation was valid. Reversals do not
automatically restore a balance to its historical value.

Lock acquisition, retry handling and conflicting reversal constraints must be
verified together in PostgreSQL when the transaction service is implemented.
This schema checkpoint does not claim concurrency or database verification.

No partial reversals, reversal-of-reversal, legacy order handling, order state
changes, public authentication, HTTP route, CLI, backdating, expenses or purchases
are included. A normal request ID remains syntactically valid even if it refers
to an ineligible operation; that decision requires database inspection later.

## Verification

Tests cover strict operation identifiers, required fields, forbidden stock and
identity overrides, UUID normalization, bounded/preserved reasons, frozen fields
and JSON round trips.

Database-free command from `backend/`:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_reversal_schemas.py tests/test_inventory_adjustment_schemas.py tests/test_inventory_adjustment_service.py tests/test_inventory_waste_schemas.py tests/test_inventory_waste_service.py tests/test_inventory_receipt_schemas.py tests/test_inventory_receipt_service.py tests/test_inventory_opening_schemas.py tests/test_inventory_opening_batch_schemas.py tests/test_inventory_reconciliation.py tests/test_health.py -q
```

Verified on 2026-09-29: **632 passed**, including **67 reversal request cases**
and 565 existing regressions. Two existing Starlette/httpx and AnyIO dependency
deprecation warnings remain. No database connection or mutation occurred; no
PostgreSQL verification is claimed for this schema-only checkpoint.
