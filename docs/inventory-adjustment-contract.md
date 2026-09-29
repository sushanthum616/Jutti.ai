# Internal inventory adjustment contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

The request contract and internal atomic adjustment service are implemented.
No public endpoint, migration or development stock change is included.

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

## Transaction requirements

The internal adjustment service implements these requirements:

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

## Request-schema verification checkpoint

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

## Internal adjustment transaction

`record_inventory_adjustment(session, restaurant_id, recorded_by_user_id, request)`
owns one READ COMMITTED transaction on a fresh, engine-bound PostgreSQL Session.
Autocommit, caller-owned transactions and pending ORM work are rejected.
Request fields and strict context IDs are revalidated before querying.

The transaction checks active same-restaurant owner/manager eligibility, claims
the scoped UUID, then locks the ingredient and its balances. It reuses the opening
lock/claim primitives and receipt balance-update primitive, preserving the shared
key-before-ingredient-before-balance order.

A new adjustment requires a known, initialized, reconciled balance with the exact
canonical unit. An independent 40-digit Decimal context adds the signed delta
without rounding input values. Negative results raise `insufficient_stock`;
results at or above 100000000 raise `balance_out_of_range`. Exact depletion to
zero is valid. The original signed delta is stored unchanged in the movement.

One adjustment operation, one non-opening movement and the selected balance's
quantity/timestamp update commit together, after post-write reconciliation.
The balance timestamp uses the current database clock after lock acquisition.
Orders, expenses, costs, unrelated balances and existing history are unchanged.

Failures roll back all new business changes, including the balance timestamp.
PostgreSQL sequences can advance after rolled-back inserts. Deadlocks, timeouts
and connection errors propagate after rollback; no automatic retry loop is added.

### Retries and result

The versioned SHA-256 fingerprint binds operation kind, restaurant, trusted actor,
ingredient, signed delta, unit and reason. The UUID locates an operation and is
excluded from its content hash. Equivalent Decimal representations normalize,
but changing a delta's sign changes the fingerprint.

A retry rechecks eligibility, the complete original operation/movement evidence
and current ledger reconciliation under the stock locks. Valid retries return
original evidence without applying the delta again, even after later valid stock
changes or exact depletion to zero. Current balance checks do not require capacity
for a second application.

Changed content, cross-kind keys, inconsistent original history and current
ledger discrepancies are rejected without repair. Unknown stock is never
initialized as a side effect. An adjustment is not a reversal or an automatic
method of fixing a ledger discrepancy.

The immutable `InventoryAdjustmentResult` contains restaurant/ingredient IDs,
operation/movement IDs, original signed `quantity_delta`, unit and operation
`created_at`. It makes no claim about the current balance.

Safe rejection codes include `actor_not_eligible`, `ingredient_not_found`,
`unknown_stock`, `stock_not_initialized`, `stock_ownership_inconsistent`,
`unit_mismatch`, `idempotency_conflict`, `adjustment_history_inconsistent`,
`insufficient_stock`, `balance_out_of_range` and `reconciliation_failed`.
Invalid session configuration and missing post-conflict operations also fail
safely. These are internal errors, not an HTTP response contract.

All stock writers must follow the shared lock protocol. Arbitrary administrator
SQL is outside that guarantee. Ingredient activation is not a substitute for
ownership and ledger checks; trusted actor eligibility is not authentication.

No public route, CLI, model/migration change, new dependency, development migration
or stock activation is included.

## Atomic transaction verification — 2026-09-28

Verified on `feature/inventory-adjustments`, after contract commit `96aca35`:

- Database-free adjustment/stock regression selection: **565 passed**, including
  28 adjustment fingerprint and session-guard cases.
- Isolated adjustment PostgreSQL tests: **58 passed**.
- Full backend suite: **2,360 passed**, no failures or skips.
- Two existing Starlette/httpx and AnyIO dependency deprecation warnings remain.
- Verified positive and negative deltas, exact balance/timestamp updates, one
  commit and unchanged unrelated records.
- Verified original-result retries, sign-changing conflicts and key separation
  from opening, receipt and waste operations.
- Verified actor/restaurant boundaries, unknown/uninitialized stock, canonical
  units, inconsistent history and pre/post-write reconciliation.
- Verified negative-balance and overflow rejection, minimum signed increments,
  maximum balance, exact depletion/refill and retries under low Decimal precision.
- Verified rollback after movement insertion, balance update, before commit and
  after an injected reconciliation discrepancy.
- Verified concurrent equivalent, conflicting, independent and opposite-signed
  adjustments, competing overflow/insufficient-stock requests, and interaction
  with concurrent receipts and waste without lost updates.

Temporary database:
`restropilot_seed_test_adjustment_6ba399ab7ef2`.

Existing migrations were applied only there, reaching `0278b1d6bd85`.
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
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_adjustment_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local verification artifacts:
`/tmp/restropilot-adjustment-verification-31ykm_0v`.

No development migration, stock activation, model/migration changes, dependency
installation or public endpoint was included. Protected local progress and
presentation files were not edited.
