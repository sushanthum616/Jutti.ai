# Internal inventory reversal contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

The request contract and internal atomic non-order reversal service are
implemented. No public endpoint, migration or development stock change is included.

The transaction supports complete reversals of the existing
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
balances, order changes or a partial movement selection. The service must
derive the exact inverse from the original saved movement. It must not recalculate
quantities from current recipes or rewrite the original records.

## Transaction requirements

The internal service implements these requirements:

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

Lock acquisition, retry handling and conflicting reversal constraints are
verified together in an isolated PostgreSQL database; see the transaction
verification checkpoint below.

No partial reversals, reversal-of-reversal, legacy order handling, order state
changes, public authentication, HTTP route, CLI, backdating, expenses or purchases
are included. A normal request ID remains syntactically valid even if it refers
to an ineligible operation; that decision is enforced by the transaction service using database records.

## Request-schema verification checkpoint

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

## Internal reversal transaction

`record_inventory_reversal(session, restaurant_id, recorded_by_user_id, request)`
owns one READ COMMITTED transaction on a fresh, engine-bound PostgreSQL Session.
It rejects autocommit, caller-owned transactions and pending ORM work, and
revalidates request fields and strict context IDs before querying.

The trusted caller must review the physical-stock correction. The service checks
active same-restaurant owner/manager eligibility on every call, including retries.
This eligibility check is not authentication or proof of physical stock.

### Original operation and locking

A read-only precheck requires an existing same-restaurant receipt, waste or
adjustment with no order/reversal reference. The service then attempts to insert
the reversal operation, claiming both the scoped retry key and the unique
original-reversal reference. `ON CONFLICT DO NOTHING` handles either uniqueness
conflict without aborting the transaction.

On conflict, an existing matching retry key is validated as a replay. If the
original already has a reversal under another key, the call raises
`already_reversed`. Changed input, actor or operation kind raises
`idempotency_conflict`.

After the claim, the original operation is locked with `FOR NO KEY UPDATE` and
revalidated. This serializes original-operation review while remaining compatible
with the foreign-key `KEY SHARE` locks acquired by reversal inserts. The service
then reads the complete original movement set, locks the ingredient, and locks
all its balance rows. Claims precede stock locks, preserving compatibility with
the existing writers.

Only one valid non-opening original movement is accepted. Receipt deltas must be
positive, waste deltas negative, and adjustment deltas nonzero. Wrong ownership,
extra/missing movements, ineligible kinds and inconsistent original history are
rejected. No ingredient or movement subset is selected by the caller.

### Atomic compensation and retry evidence

The original saved delta is negated exactly, without ambient Decimal rounding.
The service requires initialized, reconciled same-restaurant stock and an exact
saved/current canonical unit match. Independent 40-digit Decimal arithmetic
checks the resulting balance: negative stock and Numeric(12,4) overflow reject
the whole transaction, while an exact zero balance is valid.

One compensating non-opening movement and the balance/timestamp update commit
with the reversal operation, after post-write reconciliation. The timestamp uses
the database clock after stock locks are acquired. The original operation and
movement, orders, expenses, costs and unrelated balances remain unchanged.

The versioned SHA-256 retry fingerprint binds kind, restaurant, actor,
original-operation ID and exact reason. The key locates the operation and is
excluded from its content hash. A valid retry checks complete original/reversal
movement evidence, eligibility and current reconciliation, then returns original
evidence without applying compensation twice or requiring capacity for a second
application.

The immutable `InventoryReversalResult` contains restaurant ID,
original-operation ID, reversal operation/movement IDs, ingredient ID, signed
compensating `quantity_delta`, unit and original reversal `created_at`.
It does not claim a current or historical replacement balance.

Failures roll back all new business rows and the balance/timestamp update.
Sequences may advance after rolled-back inserts. Timeouts, deadlocks and
connectivity errors propagate after rollback; there is no automatic retry loop.
All stock writers must follow the shared lock protocol; administrator SQL is
outside that guarantee.

Safe errors include `original_operation_not_found`,
`original_operation_not_eligible`, `original_history_inconsistent`,
`already_reversed`, `idempotency_conflict`, `reversal_history_inconsistent`,
`actor_not_eligible`, `ingredient_not_found`, `unknown_stock`,
`stock_ownership_inconsistent`, `unit_mismatch`, `insufficient_stock`,
`balance_out_of_range` and `reconciliation_failed`, plus session configuration
and retry-conflict errors. These are internal codes, not HTTP responses.

No order-linked reversal, public endpoint, authentication implementation, CLI,
model/migration change, dependency installation or development activation is
included.

## Atomic transaction verification — 2026-09-29

Verified on `feature/inventory-reversals`, after request-contract commit
`476bafa`:

- Database-free reversal/stock regression selection: **658 passed**, including
  26 reversal identity and session-guard cases.
- Isolated reversal PostgreSQL tests: **54 passed**.
- Full backend suite: **2,507 passed**, no failures or skips.
- Two existing Starlette/httpx and AnyIO dependency deprecation warnings remain.
- Verified complete receipt, waste and positive/negative adjustment reversals,
  one commit, exact compensating deltas and unchanged original/unrelated records.
- Verified original-result retries after later stock changes, changed-content
  conflicts, cross-kind retry keys and duplicate-reversal rejection.
- Verified exclusions for openings, reversal-of-reversal and order consumption,
  foreign/missing originals and incomplete or corrupt movement evidence.
- Verified actor eligibility on new/replayed calls, canonical units, ownership,
  current discrepancies and pre/post-write reconciliation.
- Verified insufficient-stock and overflow rejection, exact maximum inverse
  to zero under low Decimal precision, and whole-transaction rollback.
- Verified concurrent equivalent/different keys for one original, changed
  reasons, competing originals under one key, distinct originals on one balance,
  concurrent original-operation retries and concurrent receipts/waste.

The existing stopped PostgreSQL container was started; no container or volume
was recreated. Temporary database:
`restropilot_seed_test_reversal_d489361702cf`.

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
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_reversal_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local verification artifacts:
`/tmp/restropilot-reversal-verification-enj213xm`.

No development migration, stock activation, model/migration changes, dependency
installation or public endpoint was included. Protected local progress and
presentation files were not edited.
