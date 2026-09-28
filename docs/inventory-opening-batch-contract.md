# Internal inventory opening batch contract

## Status

Milestone #2A — Inventory Intelligence, project stage Week 5.

Implemented on `feature/inventory-opening-batch`: batch input validation only.
No batch transaction, HTTP endpoint, activation command, migration or database
change is included in this checkpoint.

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

## Next implementation step

The batch service must reuse the existing opening checks inside **one**
transaction. It must not loop over `record_inventory_opening`, which commits
each call independently.

Acceptance criteria for the next service slice:

- Validate trusted actor eligibility and every reviewed item.
- Use deterministic key-claim and ingredient/balance lock ordering.
- Preserve saved quantities and timestamps.
- Return original results for valid per-item retries; reject conflicting keys.
- Roll back every new operation/movement if any selected item fails.
- Preserve compatibility with concurrent single-opening calls.
- Reconcile affected balances before successful activation is reported.
- Verify rollback and concurrency only in an isolated PostgreSQL test database.

A retry key identifies an ingredient opening, not batch membership. Previously
committed valid openings are not undone if another item in a later batch fails.
The all-or-nothing guarantee applies to new writes in the current transaction.
No development-data activation is authorized by validating a batch request.

## Validation checkpoint

- New batch-schema tests: **43 passed**.
- Batch, single-opening, pure reconciliation and health regression selection:
  **198 passed**, with two existing dependency deprecation warnings.
- No PostgreSQL connection, migration execution or stock mutation occurred.

Command from `backend/`:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_inventory_opening_batch_schemas.py tests/test_inventory_opening_schemas.py tests/test_inventory_reconciliation.py tests/test_health.py -q
```
