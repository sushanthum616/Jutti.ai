# Inventory stock-management design proposal

## Status and scope

**Status: proposed — not approved for implementation.**
Reviewed at main revision 97c313a on 2026-09-27.

Working milestone: #2A — Inventory Intelligence; stage: Week 5.
The [roadmap](milestone-roadmap.md) calls the broader inventory stage M3.
This proposal addresses its stock-authority decision (D3); it does not renumber
milestones or mark the stage complete.

The [approved core model](core-data-model.md) contains nine entities and explicitly
defines Inventory as a current balance, not movement history. The proposal below
would expand that scope with two entities and supporting constraints. Committing
or merging this document records the proposal; it does not authorize models,
migrations, data backfills or public write endpoints.

No application code, database state, dependencies or existing core-model document
changes are included. The protected local backend progress tracker remains unchanged.

## What exists and must remain compatible

- Inventory has one row per restaurant/ingredient, nonnegative Numeric(12,4)
  quantity_on_hand, and a timezone-aware updated_at timestamp.
- RecipeItem stores positive Numeric(12,4) quantities in the ingredient's unit.
- Orders use open/completed/cancelled states; existing completed orders have no
  stock-deduction evidence.
- Consumption reporting estimates completed-order requirements using current
  recipes. The shortage preview compares explicit plans with saved balances.
- Neither report deducts stock. Their response shapes and interpretation must
  remain unchanged; neither should be relabeled a historical ledger.
- Parent IDs and child restaurant_id values are not generally protected by
  composite foreign keys today. Existing read services detect inconsistencies;
  that is not general write-time tenant enforcement.
- There is no implemented stock-write authorization layer.

See the [inventory contract](inventory-api-contract.md),
[consumption contract](ingredient-consumption-api-contract.md),
[shortage contract](inventory-shortage-api-contract.md), and
[consumer handoff](inventory-intelligence-handoff.md).

## Recommended decisions for review

| Decision | Recommendation |
| --- | --- |
| Source of stock history | Append-only movements after an explicit opening checkpoint. |
| Current balance | Keep Inventory as the transactionally updated balance projection for current reads. Never offer an independent direct-balance edit path after activation. |
| Unknown versus zero | A missing Inventory row is unknown. An existing balance remains known even before ledger initialization; stock writes require its opening checkpoint. Opening zero is explicit and auditable. |
| Units | One canonical ingredient unit; Decimal arithmetic and four-place precision. No implicit conversions. |
| Receipts and waste | Explicit positive input quantities; receipts add stock and waste subtracts stock. Neither creates an Expense or supplier purchase. |
| Adjustments | Explicit signed delta with a required reason. No silent overwrite or absolute recount endpoint in the first slice. |
| Order consumption | Deduct once during an authorized open-to-completed transition, in the same transaction. Never infer deductions from report reads. |
| Insufficient stock | Reject the whole operation; no negative balance or partial order completion. |
| Correction/reversal | Append compensating entries for a reviewed operation; never rewrite history. No automatic restocking on cancellation. |
| Public writes | Remain unavailable until trusted identity, role and restaurant authorization are implemented and agreed. |

## Proposed data additions

Names and fields below are design candidates, not existing tables. Use the
project's SQLAlchemy typed mappings and explicit named constraints if approved.

### InventoryOperation — one accepted business operation

Proposed table: inventory_operations.

| Field | Proposed representation / purpose |
| --- | --- |
| id | Integer primary key. |
| restaurant_id | Required restaurant reference. |
| kind | Required bounded string: opening, receipt, adjustment, waste, order_consumption, reversal. |
| idempotency_key | Required UUID supplied for the request; unique with restaurant_id. |
| request_fingerprint | Required fixed-format SHA-256 digest of normalized operation inputs and trusted actor context; never of secrets. |
| recorded_by_user_id | Required same-restaurant User reference, resolved from trusted execution context. |
| order_id | Nullable same-restaurant Order reference; required for order_consumption, also retained for its reversal. |
| reverses_operation_id | Nullable same-restaurant self-reference; required only for reversal. |
| reason | Required nonblank text, maximum 500 characters, describing why the operation happened. |
| created_at | Required timezone-aware database timestamp; time recorded, not claimed historical event time. |

All persisted operations are accepted/committed operations. A separate pending
status or background queue is unnecessary for the first synchronous transaction.
Failed validation and rolled-back transactions do not create completed operations.

Required uniqueness beyond idempotency:
- At most one order_consumption operation per restaurant/order, regardless of
  idempotency key.
- At most one reversal of a given original operation.
- Same-restaurant compound references must prevent mixed restaurant/user/order/
  original-operation links; parent composite uniqueness may need supporting additions.

### InventoryMovement — one ingredient delta within an operation

Proposed table: inventory_movements.

| Field | Proposed representation / purpose |
| --- | --- |
| id | Integer primary key. |
| restaurant_id | Required restaurant reference. |
| operation_id | Required same-restaurant InventoryOperation reference. |
| ingredient_id | Required same-restaurant Ingredient reference. |
| quantity_delta | Required signed Numeric(12,4), exactly representable without rounding. |
| unit | Required snapshot of the canonical unit, maximum 50 characters. |
| is_opening | Required boolean distinguishing the opening checkpoint, including explicit zero. |

One movement per operation/ingredient: aggregate shared recipe ingredients before
writing. Add a unique restaurant/operation/ingredient constraint and a partial
unique restaurant/ingredient opening constraint. A movement must reference an
existing same-restaurant Inventory row, so it cannot silently initialize stock.

Opening deltas are nonnegative; other deltas are nonzero. is_opening must agree
with the parent kind; receipt deltas are positive, waste/order-consumption deltas
negative, and reversal deltas are exact opposites of the original movements.

Ordinary row CHECK constraints cannot enforce cross-table kind/sign consistency
or "sum of movements equals Inventory". The transaction service must enforce
those rules and reconciliation must detect violations. Do not claim foreign keys
or CHECK constraints alone make the complete ledger trustworthy.

No movement-level actor/timestamp duplicate is needed: inherit those from the
operation. Preserve exact ingredient deltas and unit snapshots at completion;
reversal uses these saved deltas, never a newly edited recipe. This supports stock
audit, not historical menu-cost reporting or full recipe-version reconstruction.

### Existing-table changes and constraints to review

- Retain Inventory.quantity_on_hand and its nonnegative check/range.
- Add supporting composite unique keys and foreign keys only where needed for
  same-restaurant links in the new workflow. Audit existing data first; report
  bad links rather than repairing/deleting them automatically.
- Validate existing order/item/menu/recipe/ingredient ownership before writes.
  General strengthening of every existing foreign key is a separate scoped task.
- A canonical ingredient unit cannot change after movements exist in this first
  design. Any future edit service must enforce this; conversion/versioning needs
  a separate policy. Inactivation preserves historical records.
- Use restrictive references; do not cascade-delete operation/movement history
  when an order, user, ingredient, restaurant or balance is removed.
- Application routes must not expose operation/movement update or delete actions.
  Append-only service behavior is not protection against an unrestricted SQL
  administrator; database privilege hardening belongs to deployment work.

## Opening balances and safe transition

Existing balances must not be reconstructed from existing completed orders:
the seed and current development data never recorded those stock changes.

Proposed activation procedure, separately authorized and tested before use:

1. Temporarily pause stock/order mutations for the selected restaurant. Read-only
   reporting may continue. Verify expected schema revision and consistent ownership.
2. Capture and review the existing balances, units and missing-balance list.
3. Create an opening operation and movement for each known balance, preserving
   its quantity exactly. This is a checkpoint at activation, not an invented
   receipt or historical purchase. Zero balances get explicit opening entries.
4. Do not create balances/openings for missing inventory. They remain unknown.
   A later explicit initialization command can record a reviewed starting quantity.
5. Reconcile every initialized ingredient before enabling writes. Existing reads
   must return the same balances. Retain their existing updated_at when the
   opening merely records unchanged stock; operation.created_at records activation.
6. Treat pre-existing completed/cancelled orders as legacy: never automatically
   consume or reverse them. A completed order without a saved consumption operation
   is not evidence that stock was deducted.

Keep balance availability separate from ledger readiness. Existing Inventory rows
without an opening movement are known saved balances and must continue to appear
in the current read APIs. They are not yet eligible for ordinary ledger-backed
stock mutations. Check readiness from the opening movement, not from a zero
quantity or the presence of an Inventory row alone.

For initialized stock:
current quantity = sum of opening and all subsequent signed movement deltas.

A repeated activation must verify existing openings and report conflicts, not
create another opening or overwrite a changed balance. A database transaction
makes the selected activation batch all-or-nothing; large batch support is later.

## Transaction and concurrency rules

Every stock mutation should follow one shared service protocol:

1. Authenticate/authorize the trusted actor for this restaurant and operation.
   Validate strict quantities, reason, references and idempotency key.
2. Begin one transaction. Claim the operation's scoped idempotency key using its
   unique constraint. On conflict, read the committed original operation:
   equivalent canonical input returns that operation; different input returns a
   conflict. Do not continue in an aborted SQLAlchemy transaction.
3. For an order-related operation, lock its Order row first. For a new order
   completion, lock affected MenuItem rows in ID order while reading complete
   current recipes. All future order-item and recipe-edit paths must use the
   compatible parent-lock protocol; otherwise concurrent edits would invalidate
   the snapshot assumption. For a reversal, validate and lock the original
   operation, then use its immutable movement ingredients, units and deltas;
   do not read current recipes or require them to remain complete. All reversal
   paths must use this same order-before-operation lock order when an order exists.
4. Lock affected Ingredient rows in ID order, then read/lock their Inventory rows.
   The parent ingredient lock also serializes initialization when no Inventory
   row exists. Every stock writer must follow this protocol.
5. Validate same-restaurant links, initialized balances and canonical units.
   For a new completion, require complete recipes and aggregate exact requirements.
   For a reversal, validate the original movement set and negate its recorded
   deltas instead. Reject missing stock, an insufficient ingredient, or any result
   outside the Inventory numeric range.
6. Insert the operation's movement rows, update all affected balances/timestamps,
   and perform the authorized order-state transition in the same transaction.
7. Commit once at the operation boundary. Any failure rolls back the operation,
   movements, balance changes and order-state changes together.

Do not call the existing read-only shortage service and later apply its result
without locks: concurrent stock/recipe changes can make a preview stale. Reuse
approved arithmetic where possible, but obtain a validated locked input set.

A receipt, adjustment or waste request in the initial version affects one
ingredient; an order completion affects its whole aggregated recipe set.
Initialization must be explicit, not a side effect of receiving stock.

Use database uniqueness to enforce repeat safety across processes, not an in-memory
flag. A lost HTTP response after commit is recovered by retrying the same key and
returning the original operation identity/movements, not a new current balance
claimed to be the original response. Recheck authorization on retries.

Different keys for the same completed order still cannot deduct twice. The order
lock plus the unique consumption-per-order rule returns a conflict for a second
operation. Deadlock/serialization handling must roll back before a bounded retry
or conflict response; never partially apply a batch.

A rolled-back insert can advance PostgreSQL sequences. The requirement is unchanged
business records/balances, not gap-free IDs or sequence rollback.

## Order states and reversal policy

- open -> completed: one successful, fully validated stock-consumption transaction.
  Missing recipes, unknown/insufficient stock or inconsistent ownership leaves
  the order open with no movements or balance changes.
- open -> cancelled: no stock deduction or restoration.
- completed -> cancelled: cancellation alone never restores ingredients; food may
  have been prepared or discarded. Keep the original consumption evidence.
- An explicitly authorized full stock-return reversal may append the exact inverse
  of a recorded consumption operation and cancel the order in the same transaction.
  The actor must confirm the ingredients were actually returned; it is not inferred.
- A reversal may also correct a receipt, adjustment or waste operation after
  reviewed confirmation of physical stock. It must pass balance/range checks;
  reversing a receipt that has already been used may be rejected for insufficient stock.
- Never reverse an opening, a reversal, a previously reversed operation, or legacy
  completed orders without a recorded consumption. No partial reversals or reopen/
  recomplete cycle in this first scope. Use a separately reviewed correction for
  cases outside these rules.

Cancellation may affect existing sales reports because they filter completed
orders. This is not a refund/payment-accounting implementation. Confirm the order
transition contract before exposing it; do not change reporting formulas implicitly.

## Authorization and later intelligence scope

Recommend active owner/manager permission for initialization, receipts, waste,
adjustments and reversals. Order-completion roles remain a team decision.
A caller-provided user ID or a seeded role string is not authentication.
No stock-write HTTP route should ship until the trusted identity and same-restaurant
permission checks exist. Internal services can first be tested only in an
authorized disposable database; agents remain read-only.

Thresholds should be a separate proposal: optional nonnegative per-ingredient
quantity in its canonical unit, with an agreed inclusive boundary. Missing
threshold means unconfigured, and missing stock means unknown. No threshold
column, default, risk label or low-stock endpoint is introduced here.

Waste metrics should later sum recorded waste movements over an explicit reporting
window and disclose coverage. Existing order estimates cannot reconstruct waste.
An agreed timestamp/backdating policy is needed before historical waste reporting.

Purchasing, suppliers, reservations, payroll, automatic agent actions, unit
conversion, expiry/batch tracking, recipe-cost history and forecasting remain
outside this first stock-management design.

## Acceptance plan before implementation sign-off

All cases below are proposed verification, not executed tests:

| Case | Required result |
| --- | --- |
| Existing balance activation | Exact quantities retained; one auditable opening per initialized ingredient; missing stock stays unknown. Existing uninitialized balances remain readable but reject ordinary stock mutations. |
| Two bowls + one rice side | From 5000/3000/2000 g, deduct 400/200/100 g, leaving 4600/2800/1900 g. One movement per ingredient. |
| Receipt, waste, adjustment | Record correct signed delta and reason; balance equals ledger sum. Unknown balance rejects ordinary mutation. |
| Retry, same key/input | Same operation returned; no extra movement or deduction, including concurrent attempts and lost-response retry. |
| Same key/different input | Conflict; original operation unchanged. |
| Different keys/same completion | At most one consumption; no double deduction. |
| Insufficient one ingredient | Entire order remains open; no movement or balance change for any ingredient. |
| Injected failure midway | Entire business transaction rolls back; no partial stock/order/operation rows. Sequence gaps are allowed. |
| Concurrent completions | Locked balance never goes below zero; reconciliation remains exact. |
| Concurrent recipe edit | Agreed parent locks yield a coherent recipe snapshot, not mixed old/new rows. |
| Cross-restaurant links | New compound constraints and service validation reject the mutation. |
| Recipe edited or removed before reversal | Invert recorded movement deltas using their ingredient set; do not require a current recipe or substitute its quantities. |
| Cancellation without restock | No automatic positive stock movement. |
| Reversal retry / second reversal | No repeated restoration; legacy/no-consumption reversal rejected. |
| Decimal bounds and units | Exact four-place arithmetic; reject extra precision, overflow and incompatible/changed units. |
| Unauthorized/inactive actor | No mutation; cannot bypass by providing another user or restaurant ID. |

Reconciliation compares ledger sums to current balances and reports differences.
It must never silently rewrite balances. Migration tests must preserve existing
data; a downgrade that removes ledger history requires separate explicit approval
and a retention/backup decision.

## Review and execution sequence

Review these decisions with the project owner before changing schema:

- [ ] Approve or revise the two-entity expansion and balance/ledger authority.
- [ ] Agree the opening-checkpoint and legacy-order policy.
- [ ] Agree operation types, whole-operation reversal limits and insufficient-stock behavior.
- [ ] Agree identity, roles and authorization prerequisites for public writes.
- [ ] Agree locking, idempotency and same-restaurant constraints.
- [ ] Agree that thresholds, waste reporting and any further scope stay separate.

After explicit design acceptance, implement one small task at a time: models and
constraints; reviewed migration; guarded opening/reconciliation service; operation
transactions and concurrency tests; then authorized HTTP contracts. Migration
application and development-data activation require their own authorized steps.

The next task is review of this proposal, not creation of tables or movement code.
