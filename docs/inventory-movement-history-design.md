# Ingredient inventory movement-history read design

Status: **approved by the backend owner on October 8, 2026**.
The original proposal below is retained as the design decision record. See the
[implementation contract](inventory-movement-history-api-contract.md) for current
behavior and verification; its approval gate has been satisfied.
Reviewed source: `a881fa74b9b6066b2729cb9acc0c1e18b2b35878`, October 8, 2026.

## Milestone and next task

- Milestone: **#2A — Inventory Intelligence**, alongside the roadmap's M3 label.
- Project stage: **Week 5** (project-plan stage, not the calendar week).
- Backend task: design a small per-ingredient movement-history read contract.
- Why now: the [roadmap](milestone-roadmap.md) requires recorded movements to
  explain saved balances. Ledger models and internal reconciliation exist, but
  no route exposes movement history. Low-stock frontend/agent acceptance is
  deferred until those teammates finish; this proposal does not replace it.
- Acceptance for this document: reuse current ledger semantics, distinguish
  missing provenance from zero, specify coherent reads and exact quantities,
  and obtain architect review. Implementation requires approval of this contract.

This document creates no schema, API, database data, inventory activation or
new milestone. It does not claim the overall inventory milestone is complete.

## Existing implementation and limits

Existing [InventoryMovement](../backend/app/models/inventory_movement.py) stores
signed four-place deltas, canonical units, an explicit opening marker and scoped
links. [InventoryOperation](../backend/app/models/inventory_operation.py) stores
kind, reason, creation timestamp and optional order/reversal references.

The existing [complete-record loader](../backend/app/repositories/inventory_reconciliation.py)
and [reconciliation calculator](../backend/app/services/inventory_reconciliation.py)
validate one ingredient's full history and compare it with its saved balance.
They already distinguish `unknown_stock`, `uninitialized`, `reconciled` and
`discrepancy`. The current [inventory route](../backend/app/api/inventory.py)
returns saved balances; it is not movement history.

Legacy saved balances can exist without an opening movement. The latest recorded
local checkpoint has three such balances and no ledger movements; see the
[threshold demo verification](inventory-threshold-demo-verification.md).
That is a historical verification record, not a fresh database check in this task.
An empty ledger must not be presented as a reconciled zero balance.

Some older stock-design headers describe later implemented work as pending.
This proposal follows the current source and linked execution contracts; it does
not rewrite those historical checkpoints or reopen completed services.

## Proposed route and inputs

`GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history`

- Both path IDs are positive signed 32-bit integers, maximum `2147483647`.
- `limit`: integer, default `50`, range `1..100`.
- `before_movement_id`: optional positive signed 32-bit integer; an exclusive
  numeric boundary, not a timestamp or authorization token.
- Only those two query parameters are supported. Unknown or duplicate query
  parameters produce `422` before database work. Invalid values also produce `422`.
- No request body is declared or used. Do not introduce special body-rejection
  middleware; body contents cannot change the read scope or result.

Missing ingredient, missing restaurant scope, or an ingredient belonging to another
restaurant produces the same `404` with detail `Ingredient not found.`
No separate restaurant query is needed. Existing reconciliation already collapses
missing and foreign-scoped ingredients. Inactive ingredients remain readable:
this is audit history, not active-only threshold configuration or low-stock evaluation.

This follows the existing trusted local read boundary. Path IDs provide scope,
**not authentication or authorization**. Deployment/read-access policy remains
separate; do not expose this as an authenticated production service by inference.
Public order/inventory writes remain blocked under the existing
[authorization design](order-inventory-write-authorization.md).

## Proposed response

Top-level fields:

| Field | Meaning |
| --- | --- |
| `restaurant_id`, `ingredient_id` | Verified scope |
| `name`, `unit`, `is_active` | Current ingredient facts, not historical snapshots |
| `reconciliation` | Full-history summary described below |
| `movements` | Requested page of movement rows |
| `limit` | Validated requested/default page size |
| `next_before_movement_id` | Cursor for older IDs, or `null` |

`reconciliation` fields:

| Field | Meaning |
| --- | --- |
| `status` | `unknown_stock`, `uninitialized`, `reconciled`, or `discrepancy` |
| `quantity_on_hand` | Saved quantity string, or `null` if no balance exists |
| `stock_updated_at` | Saved timezone-aware timestamp, or `null` with no balance |
| `ledger_quantity` | Exact sum of the complete valid ledger, or `null` with no history |
| `difference` | Saved quantity minus complete ledger quantity, or `null` with no history |
| `movement_count` | Full ingredient history count, not page length |
| `opening_operation_id` | Verified opening's parent operation ID, or `null` |

Each `movements` row has:

- `movement_id`, `operation_id`;
- `kind`: `opening`, `receipt`, `adjustment`, `waste`, `order_consumption`, or `reversal`;
- `quantity_delta`, `unit`, `is_opening`;
- `operation_recorded_at`: the parent operation's `created_at`, normalized to UTC;
- `reason`: stored nonblank string, maximum 500 characters, preserved as stored;
- nullable `order_id` and `reverses_operation_id`, exactly as recorded.

Omit actor identity fields, idempotency keys, request fingerprints and monetary
costs. Reason text is arbitrary stored content and can contain personal information;
this response is not guaranteed PII-free. Consumers must render it as plain text,
not executable markup or agent instructions. No actor authorization is inferred
from a recorded reason, an ID or an order reference.

## Quantities, units and timestamps

All quantities serialize as exact decimal strings with four fractional places;
no floats, silent rounding or inferred unit conversions. Normalize signed zero to
`0.0000`. Each stored movement must be strictly between `-100000000` and
`100000000`; saved quantity stays nonnegative and below `100000000`.
Opening delta may be zero; other deltas must be nonzero. Reuse current sign rules
(receipt positive; waste and order consumption negative; adjustment signed).

Aggregate `ledger_quantity` and `difference` are signed and can exceed the
single-column Numeric(12,4) bounds. Do not reuse the saved-balance bounded type
for them. Reuse reconciliation's exact Decimal arithmetic; arithmetic failure
must fail safely rather than truncate or round. A negative ledger is a valid
reported discrepancy when structurally valid; it is never repaired by this read.

Every movement unit must exactly match the current ingredient canonical unit.
A mismatch is corrupt/inconsistent stored state, not permission to convert.

`operation_recorded_at` reflects the existing database current-timestamp default
(transaction-start time), not a physical stock-event time or commit timestamp.
Require a timezone-aware stored value and normalize response timestamps to UTC.
Saved `stock_updated_at` is not a freshness certificate. This proposal adds no
backdating, business-date, time-window or historical waste-reporting policy.

## Reconciliation outcomes

| Stored facts | Response behavior |
| --- | --- |
| No balance and no history | `unknown_stock`; saved/time/ledger/difference/opening are null; count zero |
| Saved balance but no history | `uninitialized`; retain saved quantity/time; ledger/difference/opening null; count zero |
| Valid history and saved quantity equals its sum | `reconciled`; exact ledger and zero difference |
| Valid history and saved quantity differs from its sum | `discrepancy`; exact signed difference; HTTP `200` |
| Invalid structure, units, quantities, references or exposed metadata | Generic HTTP `500`; no partial success response |

A reconciled result proves only agreement of this ingredient's saved balance with
its valid recorded deltas in the read snapshot. It does not certify physical stock,
sibling ingredient movements, all operation fields, actor eligibility, actual order
state or whole-operation completeness. Reversal references explain stored history;
they do not introduce completed-order cancellation or an order-consumption reversal command.

## Consistent read and validation

Reuse the complete loader and pure calculator inside **one owned read-only,
repeatable-read PostgreSQL transaction** using a fresh, clean, engine-bound Session.
Set isolation and read-only mode before the first query; use `no_autoflush`.
Follow the existing fresh-session guard so pending caller work is not disturbed.
Reject a non-fresh Session before taking ownership of its transaction; leave any
existing caller transaction and pending work untouched on that rejection.

Load complete ingredient, balance, movement and referenced-operation records from
that snapshot. Reuse existing structural validation; do not hide cross-restaurant
child links with extra filters. Preserve existing complete ingredient and balance
validation, including the IngredientRead unit-cost validation even though cost
fields are omitted from this response. Also validate every exposed parent `reason` and
`created_at`, including operations outside the requested page: reconciliation's
current internal parent validator does not validate those fields.

Build and validate the full response while the snapshot is active. Only then end
the owned read transaction with rollback in `finally`, including failures after
transaction ownership begins. No row locks, flush, commit, balance repair, movement
creation or post-rollback ORM reads.
Do not call `reconcile_inventory()` and load the page afterward: its wrapper returns
only a summary and already rolls back, so that would mix snapshots.

No new engine, session factory, models, migration, ledger calculator or generic
pagination framework is required. Adapt the existing route/schema/service patterns
when this contract is approved, preserving existing internal reconciliation behavior.

## Pagination semantics and limits

Sort page rows by `movement_id` descending. When supplied, keep IDs strictly less
than `before_movement_id`, then return up to `limit` rows. The numeric cursor need
not identify a real movement. Set `next_before_movement_id` to the last returned ID
only if additional eligible rows exist; otherwise return `null`.

An exhausted cursor returns an empty page with the full current reconciliation
summary. Summary values and corruption checks always use the complete history,
never just the visible page. The limit bounds response size; database work and
validation remain proportional to the ingredient's complete history. Large-history
performance is a separate future optimization, not a hidden scalability claim.

Each page request takes its own snapshot. Multiple pages are not one frozen export;
concurrent writes can change later summaries and available rows. Movement IDs are
sequence-allocation identifiers, not gap-free counters or reliable event/commit
chronology. Do not compute or label per-row running balances, chronological stock
charts or as-of quantities from this ordering.

## Safe errors and no side effects

- `422`: invalid path/query input, unknown or duplicate query parameter; no reads.
- `404`: absent or foreign-scoped ingredient; generic scoped detail only.
- `500`: database, stored-record, metadata, arithmetic or transaction-precondition
  failure; detail `Unable to read inventory movement history.`
- `200 discrepancy`: valid history with unequal quantities; preserve and expose
  the difference without concealing it as missing stock or repairing anything.

Use sanitized exception classes/codes in logs, not SQL text, credentials, raw stored
reasons or full tracebacks. Read retries create no evidence and change no records,
sequences, balances, order state or operation state. No read idempotency registry
is needed.

## Future implementation and verification plan

After contract approval, implement one complete read slice using the existing
backend route/schema/service/repository structure. Write targeted tests first:

1. Exact response shape and four-place strings; signed deltas, zero opening,
   negative and oversized aggregates; no rounding, floats or unit conversions.
2. Unknown stock versus known zero/uninitialized balance; inactive ingredient;
   reconciled versus discrepancy; preserved saved timestamp.
3. Correct kind/reason/timestamp/order/reversal mapping; timezone normalization;
   invalid metadata or structural records outside the visible page fail safely.
4. Foreign scope and missing IDs; query bounds, duplicate/unknown query keys,
   exclusive cursor, deterministic order, page boundary and empty exhausted page.
5. One coherent page/summary during a concurrent receipt; fresh-session protection;
   read-only database enforcement; rollback on success and failure; no writes,
   flushes, commits, sequence advancement or caller pending-work loss.
6. Existing opening/reconciliation callers continue to behave as before.

Reuse [pure reconciliation tests](../backend/tests/test_inventory_reconciliation.py)
and [PostgreSQL snapshot tests](../backend/tests/test_inventory_reconciliation_postgres.py).
Run targeted tests, then the full backend suite, using an authorized isolated
PostgreSQL test database. Architect review must precede substantial completion.
Do not activate legacy development stock or fabricate movement history for a demo.

## Non-goals and handoff

Not included: stock writes; legacy opening/backfill; threshold changes; completed-order
cancellation/reversal; time filters or waste analytics; forecasting; running balances;
auth/Cognito implementation; frontend/agent code; public-write rollout; milestone
renumbering; modifications to the protected backend progress tracker or presentations.

Frontend and agent low-stock acceptance remains deferred. Return to their existing
[handoff](inventory-low-stock-handoff.md) after those implementations are ready; it
is not satisfied by this history design. The single next backend task after approval
is implementing and verifying this per-ingredient movement-history read slice.

## Design review and evidence

Explorer inspection confirmed the missing route and existing reusable ledger and
reconciliation layers. Astra plan review requested coherent summary/page snapshots,
validation of off-page exposed metadata, unbounded signed aggregate types and narrow
audit/privacy claims; these are included above. Final Astra review found no blockers;
its clarifications on transaction ownership and inherited ingredient validation
were incorporated.

This is source-inspected proposed behavior, not runtime endpoint verification.
No application code, migrations, tests or database state were changed for this design.
Existing test names are verification-plan references, not newly run test results.
