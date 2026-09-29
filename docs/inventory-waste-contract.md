# Internal inventory waste contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

The request contract and internal atomic waste service are implemented.
No public endpoint, migration or development stock change is included.

It follows the waste rules in the [stock design](inventory-stock-design.md) and
the exact input conventions used by [receipts](inventory-receipt-contract.md).

## Request

One request describes the intended removal of a positive quantity of one ingredient.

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
balance or estimated order consumption. The service stores its negative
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

## Transaction requirements

The internal waste service implements these requirements:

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

## Request-schema verification checkpoint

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

## Internal waste transaction

`record_inventory_waste(session, restaurant_id, recorded_by_user_id, request)`
owns one transaction on a fresh, engine-bound PostgreSQL Session. It requires
READ COMMITTED and rejects autocommit, caller-owned transactions and pending ORM
work. Inputs and context IDs are revalidated before querying.

The transaction checks active same-restaurant owner/manager eligibility, claims
the scoped UUID key, then locks the ingredient and all its saved balances.
It reuses the existing opening lock/claim primitives and receipt balance-update
primitive, preserving the same key-before-ingredient-before-balance order.

New waste requires a known, initialized and reconciled balance, exact canonical
unit match and sufficient stock. Subtraction uses an independent 40-digit Decimal
context. The negative movement uses exact sign inversion without ambient Decimal
rounding. A resulting zero balance is valid; a negative result rejects the entire
operation.

The service records one waste operation and one negative non-opening movement,
updates only the selected balance and its database-clock timestamp after lock
acquisition, then verifies reconciliation before one commit. It does not change
orders, expenses, ingredient costs, unrelated balances or prior history.

Every failure rolls back the new operation, movement and balance/timestamp
change together. PostgreSQL sequences may advance on rolled-back inserts.
Deadlocks, timeouts and connectivity errors propagate after rollback; no
automatic retry loop is included.

### Retries and return value

The versioned SHA-256 fingerprint binds operation kind, restaurant, trusted actor,
ingredient, exact quantity, unit and reason. The UUID locates the saved operation
and is excluded from its content hash. Equivalent Decimal representations have
the same fingerprint; receipt and waste fingerprints are distinct.

Retries recheck actor eligibility, original operation/movement consistency and
current ledger reconciliation while retaining the ingredient/balance locks.
A valid retry returns the original evidence even after later valid receipts or
waste, including when the balance is now zero. It does not deduct the quantity
again or require sufficient stock for a second deduction.

Changed content, another operation kind, corrupt original history or a current
ledger discrepancy is rejected without repairing records. Unknown inventory is
never interpreted as zero or automatically initialized.

The immutable `InventoryWasteResult` contains restaurant/ingredient IDs,
operation/movement IDs, positive `quantity_wasted`, unit and original operation
`created_at`. It does not expose a current balance or imply the stock remains
at its immediate post-waste value.

Safe rejection codes include `actor_not_eligible`, `ingredient_not_found`,
`unknown_stock`, `stock_not_initialized`, `stock_ownership_inconsistent`,
`unit_mismatch`, `idempotency_conflict`, `waste_history_inconsistent`,
`insufficient_stock` and `reconciliation_failed`. Invalid session configuration
and a missing post-conflict operation also fail safely. These codes are internal;
there is no HTTP status contract yet.

All stock writers must follow the same locking protocol. Arbitrary administrator
SQL is outside that guarantee. Ingredient activation is not a substitute for
ownership or ledger readiness; actor eligibility is not authentication.

No public route, CLI, model/migration change, dependency installation or
development stock activation is included.

## Atomic transaction verification — 2026-09-28

Verified on `feature/inventory-waste`, after schema commit `d5add84`:

- Database-free waste/receipt/opening/reconciliation/health selection:
  **423 passed**, including 26 waste identity and guard cases.
- Isolated waste PostgreSQL tests: **49 passed**.
- Full backend suite: **2,160 passed**, no failures or skips.
- Two existing Starlette/httpx and AnyIO dependency deprecation warnings remain.
- Verified one commit, exact deductions and timestamp updates, unchanged
  unrelated records, original-result retries and conflicting/cross-kind keys.
- Verified known zero versus unknown stock, missing initialization, ownership,
  actor eligibility, canonical units and inconsistent history.
- Verified exact maximum-sized depletion to zero under a low-precision ambient
  Decimal context, minimum-unit deduction and insufficient-stock rollback.
- Verified rollback after movement insertion, balance update, before commit and
  on post-write reconciliation failure.
- Verified concurrent equivalent, conflicting and independent waste calls,
  competing deductions with insufficient combined stock, and concurrent receipt
  plus waste without lost updates.

Temporary database:
`restropilot_seed_test_waste_03798114a609`.

The existing migration chain was applied only there, reaching `0278b1d6bd85`.
All 11 application tables were verified: restaurants, users, menu_items,
ingredients, recipe_items, inventory, orders, order_items, expenses,
inventory_operations and inventory_movements. `alembic_version` was checked
separately.

The temporary database was empty after fixture cleanup and successfully deleted.
Development remained at `21719c1643d3` with 21 application records; schema,
records, revision and sequence-state snapshots matched before and after.

Before/after SHA-256:
`3c0eb450a4acc0fdb2dedafd4b912e880bd85e6f214ce0e4e46c99b57d240942`.

Commands from `backend/`, with both database URLs privately set to scratch:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_waste_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local verification artifacts:
`/tmp/restropilot-waste-verification-afj51ogi`.

No development migration, stock activation, model/migration changes, dependency
installation or public endpoint was included. Protected local progress and
presentation files were not edited.
