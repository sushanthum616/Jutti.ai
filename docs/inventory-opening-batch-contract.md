# Internal inventory opening batch contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

Implemented on `feature/inventory-opening-batch`: reviewed batch validation and
an internal atomic batch-opening service. No HTTP endpoint, activation CLI,
migration or development-data activation is included.

The existing [single-opening contract](inventory-opening-contract.md) remains
compatible. Its opening transaction and reconciliation tests were completed
before this batch feature began.

## Reviewed batch input

`InventoryOpeningBatchRequest` contains only `items`: between 1 and 100
`InventoryOpeningRequest` values. The bound keeps the initial activation scope
manageable; larger batches are separate work.

Each item retains its required ingredient ID, UUID idempotency key, reviewed
quantity, canonical unit, timezone-aware update timestamp and audit reason.

Rules:

- Ingredient IDs must be unique within the batch.
- Idempotency keys must be unique after UUID normalization.
- Every nested item passes the existing strict single-opening validation.
- Existing nested model instances are revalidated, including instances produced
  by Pydantic validation-bypass methods.
- Restaurant and actor identities remain separate trusted execution context;
  no identity, force or authorization fields are accepted in the payload.
- Caller order is preserved. The service must choose deterministic lock order
  separately rather than treat request order as safe lock order.
- Items are stored as a tuple of frozen request models, detached from the caller's
  mutable list/dicts. JSON uses an array and exact decimal strings.
- Each item's existing retry fingerprint is unchanged by its membership or
  position in a batch. There is no new batch ID or persisted batch entity.

This schema validates representations; it does not prove stock existence,
ownership, authorization, snapshot freshness or ledger readiness. Consumers must
revalidate the complete batch at the transaction boundary because Pydantic
`model_construct` and `model_copy` can bypass ordinary model validation.

## Atomic batch service

`record_inventory_opening_batch(session, restaurant_id, recorded_by_user_id, request)`
reuses the single-opening eligibility, retry and snapshot checks inside **one**
transaction. It never loops over the independently committing single-item service.
It returns an immutable tuple of original `InventoryOpeningResult` records in
request order.

Implemented behavior:

- Revalidate the complete batch and check active same-restaurant owner/manager eligibility.
- Claim all keys in UUID integer order, then lock all ingredients by ID, then
  their balances by ingredient ID. No ingredient locks are taken until all keys
  have been claimed. Caller order does not determine lock order.
- Preserve saved quantities, timestamps, ingredients and order records.
- Return original results for valid per-item retries; reject conflicting keys.
- Roll back every new operation/movement if any selected item fails, including
  a failure after some movements have been inserted or during commit.
- Preserve compatibility with concurrent single-opening calls.
- Reconcile every selected balance while retaining its ingredient/balance locks
  before committing. This includes replayed items. A discrepancy or structural
  history error raises `reconciliation_failed` and rolls back all new writes.
- Verify rollback and concurrency only in an isolated PostgreSQL test database.

A retry key identifies an ingredient opening, not batch membership. Previously
committed valid openings are not undone if another item in a later batch fails.
The all-or-nothing guarantee applies to new writes in the current transaction.
The batch requires the same fresh, engine-bound PostgreSQL Session and explicit
READ COMMITTED transaction as the single-opening service. It rejects caller-owned
transactions, pending ORM work and autocommit. Actor IDs must come from a trusted
internal caller; an eligibility check is not authentication.

Original per-item snapshots are checked for new openings. Valid retries retain
the original result even after later legitimate stock operations, but the batch
also requires the current ledger to reconcile. This is intentionally stricter
than replaying a single opening, which returns its original result without a
current ledger audit. Previously committed rows are never repaired or removed.

Reconciliation reuses the existing complete-input loader and pure calculator in
the write transaction. It does not invoke the standalone reader, which owns and
rolls back a different read transaction. The normal stock-writer lock protocol
must be followed by future writers; arbitrary administrator SQL is outside that
guarantee. Deadlocks, timeouts and connectivity errors roll back and propagate;
no automatic retry loop is added.

Single-opening fingerprints, results and error behavior remain compatible.
No batch entity, operation kind, schema revision, public API or permission model
has been introduced. Development activation remains separately authorized work.

## Validation checkpoint

- New batch-schema tests: **43 passed**.
- Batch, single-opening, pure reconciliation and health regression selection:
  **198 passed**, with two existing dependency deprecation warnings.
- No PostgreSQL connection, migration execution or stock mutation occurred.

Command from `backend/`:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_opening_batch_schemas.py tests/test_inventory_opening_schemas.py tests/test_inventory_reconciliation.py tests/test_health.py -q
```

## Atomic execution verification — 2026-09-28

- Branch: `feature/inventory-opening-batch`, after input-contract commit `e6804a0`.
- Isolated batch PostgreSQL tests: **25 passed**.
- Full backend suite: **1,843 passed**, no failures or skips; two existing
  Starlette/httpx and AnyIO dependency deprecation warnings.
- Verified one commit, unchanged existing records, result order, exact retries,
  reordered retries and mixed previously committed/new openings.
- Verified whole-batch rollback for stale/missing stock, conflicting keys,
  existing history, reconciliation failures, second-movement insertion failure
  and failure before commit.
- Verified sorted key/ingredient/balance acquisition and concurrent reversed,
  overlapping and crossed-key batches, plus concurrent single-opening calls.
- Scratch database: `restropilot_seed_test_batch_b313e1d6bdba`; revision
  `0278b1d6bd85`; all 11 application tables verified.
- Scratch database was empty after test cleanup and successfully deleted.
- Development remained at `21719c1643d3` with 21 application records. Schema,
  records, revision and sequence state were unchanged.

Development before/after snapshot SHA-256:

`9cc1838f89aaa21dfbc4613ffae95980de7238be379c6986eb9e3bbb249cf5cf`

Commands from `backend/`, with both database URLs privately set to scratch:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_opening_batch_postgres.py -q --tb=short
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short
```

Local artifacts: `/tmp/restropilot-batch-verification-ox54gpwx`.
No development migration or activation was performed. Protected local progress
and presentation files were not edited.
