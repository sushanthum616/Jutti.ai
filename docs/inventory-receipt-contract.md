# Internal inventory receipt contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

The request contract and internal atomic receipt service are implemented.
No public endpoint, migration or development-data activation is included.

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

## Transaction requirements

The internal receipt service implements these requirements:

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
units or accept backdated timestamps. Concurrency, retries, overflow and rollback
are exercised only in a guarded isolated PostgreSQL test database.

## Request-schema verification checkpoint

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

## Internal receipt transaction

`record_inventory_receipt(session, restaurant_id, recorded_by_user_id, request)`
owns one transaction on a fresh, engine-bound PostgreSQL Session. It requires
READ COMMITTED, rejects autocommit, caller-owned transactions and pending ORM
work, and revalidates request fields and context IDs before querying.

The transaction checks active same-restaurant owner/manager eligibility, claims
the restaurant-scoped UUID key, then locks the ingredient and its balances.
It reuses the opening repository's SQL primitives so the key-first lock order
remains compatible with opening and batch-opening services.

Before new writes it requires a known, initialized, reconciled balance and an
exact unit match. A valid request adds its positive delta with independent
40-digit Decimal precision and no rounding of input quantities. A resulting
balance of 100000000 or more is rejected.

One receipt operation and one non-opening movement are inserted. Only the
selected balance is updated, with the current database clock timestamp after
lock acquisition. The ledger is reconciled again before the transaction commits
once. Orders, expenses, costs, unrelated balances and prior history are unchanged.
Failures roll back all new business rows and the balance/timestamp update;
PostgreSQL sequence gaps are possible after rolled-back inserts.

### Retries and results

The versioned SHA-256 fingerprint includes kind, restaurant, actor, ingredient,
exact quantity, unit and reason. The UUID locates the operation and is excluded
from its content fingerprint. Equivalent Decimal representations have the same
fingerprint. Same key with changed content or another operation kind conflicts.

A valid retry checks actor eligibility, the original operation and its complete
movement set, then locks the ingredient/balance and checks current reconciliation.
It returns the original receipt even after subsequent valid stock changes.
A current discrepancy rejects the retry without repairing history or adding
stock. This follows batch-opening reconciliation behavior rather than the
single-opening service's lighter retry path.

The immutable `InventoryReceiptResult` contains restaurant/ingredient IDs,
operation/movement IDs, `quantity_received`, unit and original operation
`created_at`, plus `replayed`: true when this call returned an earlier receipt
for the same key and added nothing (excluded from result equality, since it
describes the call rather than the receipt). It does not report a current balance or claim that stock still
equals the value immediately after that receipt.

Safe rejection codes include `actor_not_eligible`, `ingredient_not_found`,
`unknown_stock`, `stock_not_initialized`, `stock_ownership_inconsistent`,
`unit_mismatch`, `idempotency_conflict`, `receipt_history_inconsistent`,
`balance_out_of_range` and `reconciliation_failed`. Session configuration
rejections and a missing post-conflict operation also fail safely. These are
internal errors, not an HTTP status contract. Timeouts, deadlocks and connection
errors roll back and propagate; there is no automatic retry loop.

All stock writers must follow the same locking protocol. Arbitrary administrator
SQL is outside that guarantee. Ingredient activation is not used as an ownership
or stock-readiness substitute: readiness is established from the saved balance
and ledger. Eligibility checks are not authentication.

No public route, CLI, migration, new dependency, development migration or
development stock activation is included.

## Atomic transaction verification — 2026-09-28

Verified on `feature/inventory-receipts`, after request-contract commit
`3504302`:

- Database-free receipt/opening/reconciliation/health selection: **310 passed**,
  including 25 receipt service identity/guard cases.
- Isolated receipt PostgreSQL tests: **43 passed**.
- Full backend suite: **1,998 passed**, no failures or skips.
- Two existing Starlette/httpx and AnyIO dependency deprecation warnings remain.
- Verified exact balance/timestamp changes, one commit, unchanged unrelated
  records, original-result retries, conflicting keys and cross-kind key rejection.
- Verified actor and restaurant boundaries, unknown/uninitialized stock, wrong
  units, inconsistent history, pre/post-write reconciliation and Numeric limits.
- Verified rollback after movement insertion, balance update and before commit,
  and concurrent equivalent, conflicting, independent and overflowing receipts.

The existing stopped PostgreSQL container was started; no container or volume was
recreated. Temporary database:
`restropilot_seed_test_receipt_f566cc8d99c3`.

The existing migration chain was applied only to that database, reaching
`0278b1d6bd85`. All 11 application tables were verified:
restaurants, users, menu_items, ingredients, recipe_items, inventory, orders,
order_items, expenses, inventory_operations and inventory_movements.
`alembic_version` was verified separately.

The temporary database was empty after fixture cleanup and was successfully
deleted. Development remained at `21719c1643d3` with 21 application records.
Its schema, row contents, revision and sequence-state snapshots matched.

Before/after SHA-256:
`3c0eb450a4acc0fdb2dedafd4b912e880bd85e6f214ce0e4e46c99b57d240942`.

Commands from `backend/`, with both database URLs privately set to the temporary
database:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_receipt_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local verification artifacts:
`/tmp/restropilot-receipt-verification-dqq4lviv`.

No development migration, stock activation, public write route, model change,
migration change or dependency installation occurred. Protected local progress
and presentation files remain untouched.
