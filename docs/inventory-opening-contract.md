# Internal inventory opening contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

Implemented on `feature/inventory-opening`: request validation, deterministic
retry fingerprints, an internal single-balance opening transaction and read-only
single-ingredient reconciliation.

There is no opening HTTP endpoint or batch activation command. Development-data activation has not been performed. The stock models
and migration were verified separately; see [stock schema verification](inventory-stock-verification.md).

## Reviewed input for one existing balance

`InventoryOpeningRequest` is an internal request for one ingredient. It requires:

| Field | Meaning |
| --- | --- |
| ingredient_id | Strict positive PostgreSQL integer ID. |
| idempotency_key | Explicit UUID; identifies a retry, not authorization. |
| expected_quantity_on_hand | Reviewed saved quantity, not a replacement stock value. |
| expected_unit | Exact reviewed canonical unit, maximum 50 characters. |
| expected_updated_at | Reviewed timezone-aware balance timestamp; normalized to UTC. |
| reason | Required nonblank audit reason, maximum 500 characters. |

Missing fields and additional fields are rejected. In particular, the payload
cannot supply restaurant identity, actor identity, roles, authorization flags,
replacement balances, movement deltas or a force/create-missing option.

Quantities accept Python Decimal values or plain nonnegative decimal strings.
JSON numeric tokens, Python ints/floats/bools, negative/nonfinite values, overflow
and nonzero precision beyond four decimal places are rejected. Text uses up to
eight integer digits and four fractional digits; exponents and surrounding
whitespace are rejected. Decimal inputs may contain harmless trailing zeros.
The stored quantity range is zero through 99999999.9999. Serialization uses
exact four-place decimal strings without rounding.

Units and reasons remain exactly as supplied after length/nonblank validation.
No implicit unit conversion or trimming occurs. Zero is an explicit reviewed
quantity; absence of stock must never be replaced with zero.

## Retry fingerprint

`opening_request_fingerprint(restaurant_id, recorded_by_user_id, request)`
returns a SHA-256 digest of a versioned canonical payload containing:

- Operation kind: opening.
- Strict restaurant and actor IDs provided separately by the internal caller.
- Ingredient, reviewed quantity, unit, timestamp and reason.

Equivalent Decimal representations and timezone offsets produce the same hash.
Changing a review field, restaurant or actor produces a different hash.
The idempotency key is deliberately excluded: it locates an operation, while the
fingerprint compares that operation's inputs. The transaction service rejects
an existing key with different content.

Request fields are revalidated before hashing, including objects created with
Pydantic validation-bypass APIs. Hashing performs no database reads or writes.
A valid ID and fingerprint do not authenticate a person or authorize stock changes.

## Internal transaction service

`record_inventory_opening(session, restaurant_id, recorded_by_user_id, request)`
requires a fresh engine-bound PostgreSQL Session with no active transaction or
pending ORM changes. It rejects AUTOCOMMIT and non-READ-COMMITTED isolation.
It owns one transaction and commits once on success; an exception rolls it back.
It never commits a caller-owned transaction or savepoint.

The caller must be trusted internal code that has established the actor's identity.
The service checks an active same-restaurant User whose role is exactly `owner`
or `manager`, including on retries. This eligibility check is not authentication.
No route or CLI currently invokes the service. Do not expose it directly to
untrusted callers merely because it checks a supplied user ID.

For a new request:

1. Hold a shared lock on the actor while checking eligibility.
2. Claim the restaurant-scoped idempotency key using PostgreSQL uniqueness.
3. Lock the Ingredient, then all Inventory rows referencing that ingredient.
4. Reject missing, duplicated or inconsistent stock ownership. Missing stock is
   unknown; the service does not create an Inventory record.
5. Compare the exact saved quantity, canonical unit and timestamp with the review.
6. Reject any existing movement history rather than repairing or reopening it.
7. Insert one opening movement, including explicit zero, with the saved quantity.
8. Commit the operation and movement together.

The existing quantity_on_hand, updated_at, ingredient and order records remain
unchanged. Inactive ingredients can still have their existing stock audited;
that does not authorize a sale or another stock operation.

A same-key/same-input retry returns the original operation/movement identity and
opening quantity, even if a subsequent legitimate stock operation changed the
balance. It checks that the saved opening has exactly one matching movement.
It does not mislabel a current balance as the original response. A different key
cannot create a second opening for the same ingredient.

The result is an immutable `InventoryOpeningResult` containing restaurant_id,
ingredient_id, operation_id, movement_id, opening_quantity, unit and created_at.
No current-balance field is returned.

### Failures and concurrency

`InventoryOpeningError.code` contains a safe rejection code without stored record
contents. Relevant codes include actor_not_eligible, ingredient_not_found,
unknown_stock, stock_ownership_inconsistent, saved_stock_invalid,
review_snapshot_changed, stock_history_already_exists, idempotency_conflict,
opening_history_inconsistent and retry_conflict. Session/configuration guard
failures also use explicit codes. Input validation raises Pydantic ValidationError.

Database failures propagate to the internal caller after rollback. Do not log raw
database exception messages or expose them through a future API. No automatic
retry policy for deadlocks, lock timeouts or connectivity failures is implemented.
A caller may retry a reviewed request with the same key after resolving the cause.
Sequence values can advance for rolled-back inserts or duplicate-key attempts;
record and balance preservation does not imply gap-free IDs.

Same-key concurrent calls serialize through the unique operation key. Different
keys for the same ingredient serialize through its row lock. Future stock writers
must follow the compatible ingredient-before-inventory lock protocol. Immutable
history and canonical units still require application discipline; this service is
not protection against arbitrary administrator SQL.

## Remaining scope

This service commits one ingredient opening per call. Do not loop over calls and
claim a multi-ingredient batch is atomic. Use the [atomic batch service](inventory-opening-batch-contract.md) for a selected
batch; it provides a separate transaction boundary, deterministic lock order
and all-or-nothing tests.

Read-only single-ingredient reconciliation is implemented below. A successful
opening or replay alone is not a full ledger audit. The internal atomic batch service is documented separately; development
activation still requires separate authorization.

Public stock-write APIs remain unavailable until trusted identity and
restaurant-scoped authorization are implemented. Development migration/activation
and a production authentication policy require separate work.

## Verification checkpoint — 2026-09-28

- Branch: `feature/inventory-opening`, after input-contract commit `a7bf4c1`.
- Temporary database: `restropilot_seed_test_opening_a4bf6b982210`.
- Scratch migration revision: `0278b1d6bd85`; all 11 application tables verified.
- Opening PostgreSQL tests: **37 passed**.
- Full backend suite: **1,719 passed**, no failures or skips.
- Two existing dependency deprecation warnings (Starlette/httpx and AnyIO).
- Verified successful/zero openings, exact balance and timestamp preservation,
  same-key replay, changed-payload conflicts, actor eligibility on retry, stale
  reviews, unknown stock, inconsistent ownership/history, and restrictive session
  configuration.
- Injected failures after movement insertion and before commit rolled back both
  new records. Concurrent same-key, different-key and conflicting-payload requests
  never produced duplicate openings.
- The temporary database was empty after test cleanup and successfully deleted.
- Development remained at `21719c1643d3` with 21 application records; schema, records,
  revision and sequence state were unchanged. No development upgrade or activation.

Development before/after snapshot SHA-256:

`9cc1838f89aaa21dfbc4613ffae95980de7238be379c6986eb9e3bbb249cf5cf`

Executed from `backend/`, with both database environment variables privately
pointing to the scratch database:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_opening_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local execution artifacts: `/tmp/restropilot-opening-verification-g28c6me8`.
Temporary execution files are not durable backups.

At the single-opening checkpoint above, reconciliation had not yet been
implemented. Its separate verification is recorded below. Atomic multi-ingredient
activation, other stock operations and public authorization remain pending.

## Read-only single-ingredient reconciliation

`reconcile_inventory(session, restaurant_id, ingredient_id)` reads a complete
single-ingredient snapshot from PostgreSQL. It requires a fresh engine-bound
session without pending work. It sets REPEATABLE READ before the first query and
uses PostgreSQL READ ONLY enforcement. It performs no row locking, flush, commit,
repair or stock operation; its read transaction is always rolled back. The caller
must supply trusted restaurant context. No public endpoint is provided.

The immutable result contains restaurant_id, ingredient_id, unit, status,
quantity_on_hand, ledger_quantity, difference, stock_updated_at, movement_count
and opening_operation_id. `difference` means **saved balance minus ledger sum**.
Amounts are exact Decimal values; the internal result is not an HTTP schema.

| Status | Meaning |
| --- | --- |
| unknown_stock | No saved balance and no movements. Quantity, ledger, difference and timestamp are null. |
| uninitialized | A saved balance exists but there are no movements. Ledger, difference and opening operation are null; zero is still a known saved balance. |
| reconciled | Structurally checked history contains one opening and its sum equals the saved balance. |
| discrepancy | Structurally checked history contains one opening but its sum differs from the saved balance. No repair occurs. |

Duplicate or cross-restaurant links, missing parents, history without stock,
missing/multiple openings, invalid quantities, inconsistent opening markers,
unit changes, wrong receipt/waste/consumption signs, duplicate order consumption
and invalid reversal references are structural errors. They raise
`InventoryReconciliationError` with a safe code rather than report a misleading
reconciled status. Reversals must exactly negate the original movement for this
ingredient, retain its order reference and never reverse an opening, another
reversal or an already reversed operation.

All ingredient child rows are inspected without a restaurant filter that could
hide inconsistent ownership. The pure calculator requires complete input from
one snapshot; it cannot infer omitted movement records. The database reader
loads those records directly rather than reuse potentially stale ORM entities.

The scope is this ingredient's balance and referenced history. It is not a full
cross-ingredient operation audit, an authorization audit, an order-state audit,
or detection of orphan operations with no movements. It does not reconstruct
historical physical stock or prove that every intermediate balance was valid.
Future write services must enforce their own transactional business rules.

### Reconciliation verification — 2026-09-28

- Pure reconciliation tests: **44 passed** as part of the verified suite.
- PostgreSQL reconciliation tests: **12 passed**.
- Full backend suite: **1,775 passed**, no failures or skips; two existing
  Starlette/httpx and AnyIO dependency deprecation warnings.
- Verified PostgreSQL READ ONLY / REPEATABLE READ settings, no flush/commit,
  consistent results while another connection commits a receipt between reads,
  and database rejection of an injected write attempt.
- Temporary database: `restropilot_seed_test_reconcile_d7bbe58cf7e9`, migrated
  to `0278b1d6bd85`; all 11 application tables verified.
- Temporary database cleanup and deletion succeeded.
- Development remained at `21719c1643d3` with 21 application records. Its schema,
  records, revision and sequence fingerprints were identical before and after:
  `9cc1838f89aaa21dfbc4613ffae95980de7238be379c6986eb9e3bbb249cf5cf`.

Executed from `backend/` with database URLs privately pointing to scratch:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_reconciliation_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local run artifacts: `/tmp/restropilot-reconciliation-verification-292vcr92`.
No development migration, activation, schema repair or balance repair occurred.
