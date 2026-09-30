# Order completion and stock consumption — approved internal design

Status: **Approved by the project owner for incremental internal implementation on September 29, 2026.**
Reviewed: September 29, 2026, application checkpoint `a08f019`.  
Owner: Sushant Humagain — Backend / Database.  
Working milestone: #2A — Inventory Intelligence; project stage: Week 5.

## Purpose and scope

Define the smallest internal transaction that changes an existing open order to
completed and deducts its full ingredient requirements exactly once. This is a
approved internal design, not an implemented service, an HTTP contract, authorization
to change development data, or a milestone-completion claim.

The [stock design](inventory-stock-design.md) establishes ledger-backed writes.
Opening, receipt, waste, adjustment and non-order reversal services now exist.
Order completion is the next approved internal transaction. The
[consumption report](ingredient-consumption-api-contract.md) and
[shortage preview](inventory-shortage-api-contract.md) remain read-only estimates;
their calculations must never themselves trigger deductions.

The separately merged frontend shortage adapter remains compatible. Its UI is
teammate-owned work and is not part of this proposal.

## Existing implementation and prerequisites

- Order supports open/completed/cancelled status, nullable completed_at and
  recorded_by_user_id. The current order API lists orders; it does not complete them.
- OrderItem stores positive integer quantity and recorded Numeric(10,2) sale_price.
  RecipeItem stores positive Numeric(12,4) canonical ingredient requirements.
- Inventory holds current Numeric(12,4) balances. Ordinary writes require a
  reviewed opening and successful reconciliation, not merely an existing balance.
- InventoryOperation already allows kind order_consumption, requires order_id for
  that kind and has the partial unique index
  uq_inventory_operations_order_consumption on restaurant_id/order_id.
  Scoped retry-key uniqueness and same-restaurant actor/order foreign keys exist.
- InventoryMovement supports negative deltas and one movement per operation and
  ingredient. The service must enforce kind/sign consistency and complete scope.
- Code migration head is 0278b1d6bd85. The most recent development audit still
  reported 21719c1643d3. Neither upgrading nor activating development stock is
  authorized by this document.
- Existing internal writers own one fresh PostgreSQL READ COMMITTED transaction,
  validate trusted actor context, claim scoped keys before ingredient locks, and
  reconcile before/after balance changes. Reuse those conventions.
- Parent locks alone do not protect against arbitrary SQL or future writers that
  ignore the same protocol. Deployment permissions and compatible edit services
  are prerequisites for stronger operational guarantees.

No model or migration change is assumed necessary for this first contract. If
implementation discovers a real schema mismatch, stop and report it rather than
silently expanding scope.

## Approved decisions

The project owner approved all five recommendations on September 29, 2026.
Implementation starts with request/result schemas and validation tests. This
approval does not authorize public endpoints or changes to development data.

| Decision | Approved rule for the first internal slice | Status |
| --- | --- | --- |
| Actor eligibility | Active same-restaurant owner or manager only; no staff permission yet. | Approved |
| Order content semantics | Complete the current contents read under the order lock, not a client-supplied plan or an earlier preview. No claim of optimistic stale-review detection. | Approved |
| Inactive menu/ingredient | Reject a new completion if any referenced menu or ingredient is inactive. Do not reject an otherwise valid replay solely for later inactivation. | Approved |
| Completion time | Server/database-assigned aware timestamp at the successful completion update; no caller backdating. | Approved |
| Replay after later changes | Return original movement evidence after current eligibility, order/history and ledger checks. Do not recalculate old consumption from current recipes. | Approved |

If the team requires completion of an explicitly reviewed item/recipe snapshot,
agree a version or digest contract before implementation. A client retry key alone
does not prove that the order contents have not changed since review.

Trusted restaurant/actor IDs are internal execution context, not authentication.
Public write routes remain blocked until identity and restaurant authorization
are separately implemented and approved. Agents remain read-only.

## Internal request and result

Request fields:

| Field | Requirement |
| --- | --- |
| order_id | Strict positive Int32 identifier; must resolve within the trusted restaurant. |
| idempotency_key | UUID using existing stock-request parsing and normalization. |
| reason | Strict nonblank string, maximum 500 characters; preserve exact text. |

Forbid extra fields. Do not accept quantities, recipes, stock overrides, prices,
status, completion timestamp, actor or restaurant in the request body.
Revalidate internally constructed request objects as existing stock services do.

Fingerprint version 1 covers kind order_consumption, trusted restaurant and actor,
order ID and exact reason. Exclude the retry key. Use the existing deterministic
sorted JSON/SHA-256 convention. Do not include mutable current balances, recipes
or generated timestamps; that would break legitimate replay after later changes.

Immutable result: restaurant_id, order_id, operation_id, completed_at,
operation created_at and movements ordered by ingredient ID. Each movement carries
movement_id, ingredient_id, exact negative four-place quantity_delta and saved unit.
It describes the original completion evidence, never an original/current balance
that was not saved. Operation created_at and completed_at may differ: transaction
start time is not the same as completion time.

Preserve Order.recorded_by_user_id: it is existing order attribution, not a field
to overwrite with the completing actor. The consumption operation records that actor.
Preserve order lines and recorded sale prices.

## New-completion validation and arithmetic

Require an open order with completed_at unset and at least one item. Read every
child by order ID, without tenant filters that could hide corrupt links. Validate
each child and referenced menu belongs to the trusted restaurant; reject missing
parents, invalid quantities/prices and inconsistent records rather than skipping.

Each sold menu must have at least one valid current recipe row. Validate recipe
ownership, unique menu/ingredient pairs, positive exact quantities, ingredient
ownership and canonical nonblank units. Multiple order lines for the same menu are
valid; aggregate their quantities. Reject the whole transaction if any required
recipe or ingredient is missing.

A nonempty saved recipe cannot prove business completeness: an omitted ingredient
cannot be inferred from these models. Reviewed recipe data is a prerequisite.

Compute each ingredient requirement as:

```text
sum(order-line quantity × current recipe quantity_required)
movement delta = -requirement
new balance = locked current balance - requirement
```

Use isolated exact Decimal arithmetic consistent with existing services (precision
40 with inexact operations rejected), never floats or silent rounding. Aggregate
shared ingredients before writing, then check every movement and balance against
Numeric(12,4) bounds. A requirement too large for a movement must fail; do not
split it into extra movements to bypass the unique operation/ingredient constraint.

Every required balance must be known, same-restaurant, initialized and reconciled.
Missing stock is unknown, not zero. Reject insufficient stock for any ingredient;
do not complete partially or allow negative stock. Units must match saved ledger
units; no conversion or implicit opening/receipt is allowed.

## Transaction and lock protocol

One invocation operates on one order. No outer transaction, pending ORM work,
connection-bound session, autocommit or unsupported isolation level is accepted.

1. Validate the request/context, begin the transaction, and lock the actor FOR
   SHARE. Check active same-restaurant eligibility.
2. Read-only precheck that the order exists in scope before inserting an operation
   reference. Do not decide completion eligibility from this unlocked read.
3. Claim the consumption operation using INSERT ON CONFLICT DO NOTHING covering
   both scoped retry uniqueness and the partial per-order consumption uniqueness.
   Inspect the committed conflicting rows without catching and continuing from
   an aborted integrity-error transaction. Claim keys before ingredient locks.
4. Lock the Order row FOR NO KEY UPDATE and revalidate scope/state. This mode
   serializes completion while remaining compatible with the KEY SHARE lock
   acquired by the newly inserted operation's foreign key. Avoid upgrading two
   different transactions' foreign-key locks to FOR UPDATE.
5. For a new operation, read complete order children under that parent lock.
   Lock all referenced MenuItem parents in increasing ID order, then read their
   complete recipe sets. Validate those rows before obtaining ingredient locks.
6. Lock all affected Ingredient rows in increasing ID order, then all their
   Inventory rows in deterministic ingredient/row order. Inspect all balances by
   global ingredient ID to detect existing cross-restaurant inconsistencies.
7. Reconcile every affected ingredient before writes. Calculate and validate the
   complete requirement/balance set before inserting movements.
8. Insert one negative non-opening movement per ingredient and update each balance
   and its database timestamp. Set the order to completed with an aware database
   completion timestamp in the same transaction.
9. Reconcile every affected ingredient after writes, construct the result and
   commit once. Any exception rolls back operation, movements, balances and order
   changes together. PostgreSQL sequence gaps after rollback are acceptable.

Future order-line edit/delete/cancel services must lock the Order parent before
changing children or status; completed order lines must not be editable. Future
recipe editors must lock the MenuItem parent before changing recipe rows.
Ingredient/unit/activation edits must follow compatible locks. These are required
writer contracts, not guarantees provided by the existing simple foreign keys.

For any later order-related reversal, use the same early operation claim protocol,
then Order before original operation, then sorted ingredients/balances. Design and
test that new path separately. The existing non-order reversal service must
continue rejecting order_consumption.

Lock ordering and uniqueness waits require real PostgreSQL concurrency tests.
Deadlock/serialization failures must roll back and return a safe retryable failure;
do not introduce hidden automatic retry in this first slice.

## Retry and conflict behavior

- Same restaurant/key and canonical input: return the committed original result
  only after eligibility and saved-history checks; never append another movement,
  change completed_at or recalculate using edited recipes.
- Same key with a different actor, order, reason or operation kind: conflict.
- Different key for an order with a committed consumption: conflict, never a second
  deduction. A concurrent loser observes the winning transaction after uniqueness
  waits; if the winner rolls back, the other attempt may proceed.
- Completed order without consumption: legacy order; reject, never backfill.
- Cancelled order, open order with completed_at set, or open order with committed
  consumption evidence: reject inconsistent/ineligible state.
- Completed order with matching operation: require a nonempty valid saved movement
  set, unique ingredient IDs, correct scope/parent, strictly negative non-opening
  deltas and matching canonical units. Validate current ledger consistency under
  sorted ingredient/balance locks. Do not require current recipe availability or
  use current recipes to reconstruct the original movement set.
- If later stock use makes another deduction impossible, a valid replay still
  returns original evidence: no second availability test for an already applied
  requirement. Ledger discrepancy or revoked eligibility still rejects.
- Do not support replay through later cancellation/order reversal yet; define its
  response semantics when those workflows are separately designed.

Stored movements are the original evidence. Current schema does not store an
independent signed manifest or expected movement count; it cannot prove absence
of coordinated administrative tampering that removes evidence and repairs balances.
Do not claim tamper-proof completeness or historical recipe reconstruction.

## State, reporting and exclusions

This slice permits only open → completed. It introduces no order creation,
line editing, cancellation, reopening, refund or order-return workflow.
Existing completed/cancelled records remain untouched.

A newly completed order becomes eligible for sales and usage reports according
to existing completed_at/local-date rules. Do not change those formulas or recorded
prices. Current-recipe reporting can differ from immutable ledger consumption
after later recipe edits; keep that distinction visible in existing documentation.

Existing single-ingredient reversals support receipts, waste and adjustments only.
Do not broaden them to consumption reversals in this task. No inventory deduction
is triggered by GET reports or POST shortage previews.

## Acceptance plan — not yet executed

| Case | Required evidence |
| --- | --- |
| Two bowls and one rice side | From reviewed openings of 5000/3000/2000 grams, one completion deducts 400/200/100, leaving 4600/2800/1900; one operation, three movements, completed order. |
| Shared ingredients / repeated menu lines | Exact aggregate per ingredient; no duplicate movements. |
| One ingredient insufficient | Entire order remains open; all business records/balances unchanged. |
| Missing recipe, unknown stock, uninitialized ledger | Whole-operation rejection; no implicit repair. |
| Foreign-scoped item/menu/recipe/ingredient/balance | Rejection rather than omission or partial completion. |
| Inactive actor/item/ingredient | Enforce approved new-operation and replay eligibility rules. |
| Precision and capacity | Exact boundaries, excessive aggregate rejection, hostile Decimal context and no rounding. |
| Same-key retry, including lost response | Original IDs/timestamps/deltas returned; no duplicate changes. |
| Same key changed content / different keys same order | Deterministic conflict; at most one consumption. |
| Concurrent orders sharing ingredients | Serialized balances, no negative stock or partial order. |
| Completion versus receipt/waste/adjustment/reversal | No lost update; valid ledger; whole rollback on conflict. |
| Concurrent compatible order-line/recipe edit | Coherent old-or-new locked input set, not mixed records. |
| Failure after first movement, balance update, order update or before commit | Complete rollback; subsequent valid retry can succeed. |
| Retry after recipe change or later stock use | Original evidence, no recomputation or second deduction. |
| Corrupt saved movement or inconsistent ledger | Safe failure without repair. |
| Legacy completion, cancellation, malformed open state | No backfill, reopening or automatic restocking. |
| Report compatibility | Completion time selects correct local day; reads never deduct again. |

Use isolated authorized PostgreSQL tests migrated to the existing head. Record
development state before/after, delete only the created scratch database and run
relevant unit/schema/API regressions plus the backend suite at the feature gate.
Do not change migrations to force a test pass.

## Implementation sequence

1. Completed: project owner approved the five decisions above on September 29, 2026.
2. Define the request/result contract and validation tests.
3. Implement the smallest internal repository/service slice, reuse existing
   primitives where semantics match, and verify arithmetic/rollback.
4. Verify idempotency, races and failure behavior against isolated PostgreSQL.
5. Document the implemented contract and stop for the user's Git checkpoint.

No public endpoint, auth implementation, development migration/activation,
frontend/ML/agent change or Git operation is authorized by this design.
The protected local backend-progress.md remains unchanged and describes an obsolete
Week 2 checkpoint; it is not the status source for this Week 5 task.
