# Internal inventory adjustment contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

This checkpoint implements only `InventoryAdjustmentRequest`, its export and
validation tests. No adjustment transaction, public endpoint, migration or
development stock change is included.

It follows the explicit signed-delta rule in the
[stock design](inventory-stock-design.md) and preserves existing receipt, waste
and opening request behavior.

## Request

One request describes a nonzero signed change to one ingredient's current stock.

| Field | Required representation |
| --- | --- |
| ingredient_id | Strict positive integer, at most 2147483647. |
| idempotency_key | UUID object or hyphenated UUID string; uppercase text normalizes. |
| quantity_delta | Nonzero Python Decimal or plain signed decimal string, greater than -100000000 and less than 100000000, exactly representable with four decimal places. |
| unit | Nonblank strict string, at most 50 characters; exact canonical ingredient unit. |
| reason | Nonblank strict string, at most 500 characters; explanation of the reviewed adjustment. |

Example serialized input:

```json
{
  "ingredient_id": 1,
  "idempotency_key": "da399d94-bbe6-4534-b935-07b5c383dc07",
  "quantity_delta": "-125.2500",
  "unit": "grams",
  "reason": "Reviewed correction after physical count"
}
```

Positive deltas add stock; negative deltas remove stock. Zero, including signed
zero, is rejected. This is not an absolute recount or replacement-balance request.
No `quantity`, `quantity_on_hand`, force flag or missing-stock initialization
option is accepted.

The request is frozen and rejects extra fields. Restaurant and actor identities
come separately from trusted execution context; schema validation does not
authenticate or authorize a caller.

The signed parser accepts Python Decimal or plain decimal text with an optional
leading minus. Positive text has no leading plus. Strings allow at most eight
integer digits and four fractional digits, without leading zeros (except zero
before a fraction), whitespace, exponents or separators. Integers, floats and
JSON numeric tokens are rejected.

The existing four-place precision check and serializer are reused. Output uses
four-place decimal strings and preserves direction. Nonfinite values, out-of-range
deltas and excess nonzero precision are rejected without rounding. Python
Decimal values may contain insignificant trailing zeros.

Unit and reason text are preserved without trimming or conversion. The schema
does not prove a match with the stored unit, ledger readiness or a valid resulting
balance.

## Transaction work still required

A later internal adjustment service must:

- Revalidate request fields and strict context IDs at the transaction boundary,
  including Pydantic objects created through validation-bypass methods.
- Check active same-restaurant owner/manager eligibility from trusted actor
  context, including retries.
- Claim the scoped UUID before ingredient/balance locks, following the existing
  writer protocol. Fingerprints must include the operation kind and delta sign.
- Require a known, initialized, reconciled same-restaurant balance and exact
  canonical unit. Missing stock remains unknown.
- Add the signed delta using exact arithmetic. Reject negative resulting stock
  or Numeric(12,4) overflow; an exact zero balance is valid.
- Atomically record one adjustment operation and one signed non-opening movement,
  update the balance/timestamp and verify reconciliation before one commit.
- Return original operation evidence on valid retries without applying twice;
  changed content and cross-kind keys must conflict. Failures roll back all new
  business changes.

Adjustments must not overwrite history, repair an inconsistent ledger, silently
initialize stock or serve as an automatic reversal. Public routes, authentication,
batch adjustments, reversals, backdating, order updates, expenses and purchases
are outside this checkpoint.

## Verification

Tests cover both signs, minimum and maximum deltas, signed-zero rejection,
exact serialization, invalid representations, strict IDs, required and extra
fields, UUID normalization, text bounds, frozen inputs and Decimal-context
independence.

Database-free command from `backend/`:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_adjustment_schemas.py tests/test_inventory_waste_schemas.py tests/test_inventory_waste_service.py tests/test_inventory_receipt_schemas.py tests/test_inventory_receipt_service.py tests/test_inventory_opening_schemas.py tests/test_inventory_opening_batch_schemas.py tests/test_inventory_reconciliation.py tests/test_health.py -q
```

Verified on 2026-09-28: **537 passed**, including **114 adjustment validation
cases** and 423 existing regressions. Two existing Starlette/httpx and AnyIO
dependency deprecation warnings remain. No database connection or mutation
occurred; no PostgreSQL verification is claimed for this schema-only checkpoint.
