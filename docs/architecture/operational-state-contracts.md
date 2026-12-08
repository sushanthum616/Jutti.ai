# Operational state contracts - Phase A

Status: executable design foundation, December 8, 2026. No endpoints, tables,
workers, provider calls or ledger writers are enabled by this document.

Source of truth: `backend/app/contracts/operations.py`. Acceptance examples:
`backend/tests/test_phase_a_operations.py`. All functions return immutable values
and perform no I/O. All evidence is trusted server input, not browser authority.
The existing one-restaurant-per-identity limit remains unchanged.

## Command access and revocation

`GrantSnapshot` holds restaurant, local user, identity-link ID/version, current
role, user-active flag and link state. `authorize_write(expected, locked,
restaurant_id)` compares the authenticated request context with fresh facts loaded
and locked by the future command transaction. It requires matching identity,
restaurant and link version, an active link/user, and owner or manager role.

The function does not authenticate arguments, obtain a lock, or prove where facts
came from. The future HTTP layer must verify the Cognito credential; the command
must re-read and hold the identity link and User in a consistent lock order. The
initial account read cannot substitute for this transaction check. Every retry
must repeat authorization. Locks may allow a write already authorized in flight
to complete before a disable commits; there is no instant remote revocation claim.

`resolve_reconciliation` and `change_personal_state` take both the authenticated
snapshot and the locked snapshot. Actor IDs and tenant IDs in review evidence must
match. Do not accept these evidence DTOs directly as permission from a browser.
Scheduled sync uses an explicit connection-scoped service grant in later phases;
it must not impersonate the person who originally connected the POS.

## Sale fact and inventory application are independent

`InventoryApplication.state` is one of:

| State | Meaning | Next states |
| --- | --- | --- |
| PENDING_SETUP | Financial fact exists, inventory is not ready | APPLIED, NEEDS_REVIEW, NOT_APPLICABLE |
| NEEDS_REVIEW | Mapping, quantity or another stock issue needs review | PENDING_SETUP, APPLIED, NOT_APPLICABLE |
| APPLIED | A saved inventory operation is referenced | Terminal in this contract |
| NOT_APPLICABLE | A reviewed reason says stock application is not applicable | Terminal in this contract |

APPLIED requires the existing ledger operation reference. Other states require an
explicit reason code and cannot claim an operation. Version checks reject stale
commands. A correction after APPLIED is a separate supported ledger operation,
not a rewrite of the earlier result. These transitions do not deduct ingredients.

A real manual sale must remain recorded if recipes, mapping or opening stock are
missing. Save its inventory application state and required work with its business
record. Never pass a completed historical POS order through unchanged normal
order completion: that service requires an open order and initialized reconciled
stock. Later refactoring must preserve the trusted calculation and ledger rules.

## Connection lifecycle and stale work

`ConnectionSnapshot` contains restaurant, connection ID, generation, state and
state_version (a strict positive local version, initially 1).
No credential is present. Allowed changes are:

| Current | Allowed next |
| --- | --- |
| DISCONNECTED | CONNECTING |
| CONNECTING | CONNECTED, DISCONNECTED, RECONNECT_REQUIRED |
| CONNECTED | SYNCING, DISCONNECTED, RECONNECT_REQUIRED |
| SYNCING | CONNECTED, SYNC_FAILED, DISCONNECTED, RECONNECT_REQUIRED |
| SYNC_FAILED | SYNCING, RECONNECT_REQUIRED, DISCONNECTED |
| RECONNECT_REQUIRED | CONNECTING, DISCONNECTED |

A new authorization, disconnect or RECONNECT_REQUIRED increments generation.
Normal sync progress preserves generation. Every transition requires both
expected_generation and the explicit keyword expected_state_version, and checks
both before even a same-state no-op. Every changed state increments state_version.
A result from sync run A cannot finish run B after A failed and B retried, even
when both use the same connection generation. A genuine current-version no-op
preserves both counters. Future refresh,
OAuth callback and import transactions must compare current generation before
saving so old work cannot reconnect or import after disconnect. Request-key
receipts, single-use OAuth state and real credential rotation are later work.

## Sale reconciliation

`ReconciliationRecord` identifies a restaurant/order and its reconciliation
version, expected amount in integer minor units and explicit currency. It is a
classification, not a new sales ledger. `ReconciliationEvidence` carries the
independent completed-activity reference, occurrence time, grace period, selected
connection/generation, maximum allowed sync age, coverage and bounded payment
allocations.

| State | Meaning |
| --- | --- |
| PENDING | Waiting for sufficient coverage or payment evidence |
| MATCHED | Confirmed allocated transactions match the expected amount/currency |
| MISSING | Independently completed activity has no matching payment after covered grace |
| MANUALLY_RECORDED | Audited resolution references a proper manual business record |
| COMPLIMENTARY | Audited resolution references the approved complimentary record |
| VOIDED | Audited resolution references the approved void record |
| REVIEWED | Audited non-payment resolution references a reviewed business record |

Automatic transitions are PENDING/MISSING to PENDING, MISSING or MATCHED. A
MISSING decision requires all of these:

1. Independent completed activity and its timestamp exist.
2. Healthy, complete coverage belongs to the same restaurant, connection and
   current generation.
3. Coverage begins before the activity and extends through its grace-period end.
4. The clock has passed that end; coverage cannot claim success from the future
   and its last success is no older than the explicit sync-age budget.
5. There are no candidate payment allocations.

The grace period is explicit, 0 to 604800 seconds; provider-specific delayed-upload
policy still requires review. The sync-age budget is explicit, 1 to 86400 seconds,
and is a required policy input rather than a claim that a day-old sync is safe.
Outage, incomplete pages, stale success, absent activity or an
uncovered period stay PENDING. A sale absent from both systems cannot be detected.
No condition establishes staff misconduct.

Confirmed split allocations can sum to the expected amount. Allocations require
exact source linkage or a reviewed link, same currency/restaurant/order and
connection, and unique transaction IDs within this record. Partial, overpaid or
unconfirmed allocations stay PENDING for review; they are not an absent sale.
Amounts/times alone cannot establish a match. Future persistence must enforce
cross-record allocation totals too; this pure single-record contract does not
prove that a payment has not already been allocated elsewhere.

`resolve_reconciliation` permits an authorized reviewer to move PENDING/MISSING
to MANUALLY_RECORDED, COMPLIMENTARY, VOIDED or REVIEWED. Review evidence includes
actor, command UUID, reason, occurrence time and a business-record reference.
A deliberate confirmed link may also move PENDING/MISSING/MANUALLY_RECORDED/
REVIEWED to MATCHED. Polling never silently overwrites a human resolution.
Same-state command recovery must use a future saved idempotency receipt; the pure
transition refuses to fabricate proof of a replay.

A late POS match links existing facts and prevents double revenue. It does not
create another sale, mutate imported source history, or deduct stock again.
Complimentary/void classification does not restore physical ingredients.

## Refund and void facts

`FinancialFact` is a bounded source-transaction projection. Its accepted revision
is the local accepted revision number, not an assumption that every provider has
sortable integer versions. Source ID, connection, restaurant, original amount and
currency are stable for this projection.

| State | Refunded total |
| --- | --- |
| ACTIVE | 0 |
| PARTIALLY_REFUNDED | More than 0 and less than original |
| REFUNDED | Equal to the positive original amount |
| VOIDED | 0; distinct from refund |

`accept_financial_revision` accepts an exact replay, rejects conflicting same
revision and older revisions, and rejects refund-total regression. ACTIVE may
become partially refunded, refunded or voided. PARTIALLY_REFUNDED may increase its
refund total or become REFUNDED; it cannot become VOIDED. Refunded/voided states
cannot reopen here. Provider corrections requiring reversal are separate reviewed
facts. No transition returns stock or changes order completion.

## Notification incidents and personal state

`LowStockObservation` consumes the existing saved-stock classification. The
existing calculator uses quantity <= configured threshold. Do not create another
calculator with different equality semantics. Missing stock, inactive ingredients
and unconfigured thresholds do not open a low-stock incident.

`evaluate_low_stock` keeps one OPEN incident per restaurant/ingredient/episode.
Repeated low observations keep the same episode and deduplication key. Versions
are local ordered aggregate versions, scoped to the same ingredient/restaurant;
older observations or contradictory same-version observations are rejected. The
observation version is one unified condition-evaluation sequence per restaurant/
ingredient, assigned under its future projector lock. Inventory and threshold
outbox streams have separate source versions: never compare those counters
directly or use them as interchangeable observation versions. A handler reloads
current facts and assigns the unified evaluation version before this transition.

Above-threshold recovery resolves the episode with reason `recovered`. Inactive
ingredients and removed configuration close it with their own reasons, not a
claim of stock recovery. Unknown stock cannot prove recovery: an existing episode
is retained but its current UI must show unknown/setup required rather than assert
that a fresh low quantity was measured. A new low after resolution requires a new
episode ID. Persistence must enforce at most one open episode per scoped resource.

Personal states UNREAD, READ, ACKNOWLEDGED and SNOOZED belong to one user and one
episode. Snooze requires an aware future expiry of at most seven days. Expiry
returns READ. Acknowledgement/snooze never resolves the incident. New episodes get
new user state; old personal state does not suppress a new crossing.

## Durable outbox and transaction ownership

`OutboxEnvelope` has event UUID, restaurant, aggregate kind/ID/version, correlation
reference, occurrence time and a typed payload. Payload variants contain only:

- inventory_changed: ingredient and existing operation references;
- threshold_changed: ingredient and configuration-event references;
- sale_recorded: order reference and MANUAL/POS source;
- connection_changed: connection reference and generation.

No arbitrary payload dictionary, provider response, access token, customer data or
free-form log text is allowed. Aggregate IDs and payload IDs must agree. Event
UUID uniqueness, tenant checks, delivery status, leases and retry limits need
future database enforcement; constructing this envelope does not persist work.

All supported stock writers, including waste, receipt, adjustment, reversal,
opening and consumption, plus threshold changes, must save required durable work
in the same transaction as their business/audit effects. A post-commit callback or
FastAPI background task is not durable. Current stock services own fresh sessions
and transactions. Keep their public wrappers stable; add a reviewed transaction-
scoped internal core where composition is necessary. Never nest a committing
service under a caller transaction or weaken fresh-session checks.

Later workers claim durable work, recheck access/connection generation, process
idempotently and record completion. Notification repair and provider recovery
polling handle missed/reordered processing without reopening duplicate incidents.
Crash-before-commit leaves neither business change nor event; crash-after-commit
must leave retrievable durable work. This phase tests contracts, not a real worker
or PostgreSQL crash recovery.

## Unified operational inbox

`InboxItem` represents LOW_STOCK, SALE_NEEDS_REVIEW, POS_CONNECTION_ISSUE,
POS_SYNC_FAILURE, WASTE_FOLLOW_UP or INVENTORY_SETUP_REQUIRED. It contains scoped
resource IDs and a finite action code. No arbitrary action URL is accepted.
The frontend resolves action codes through its own route map and the destination
API still rechecks restaurant permission. An inbox item never grants authority.

## Evaluation watermark before the first incident

The future persistent evaluator must retain its per-restaurant/ingredient last
condition and evaluation sequence even if no incident exists. A non-low observation
returning no incident must not erase that watermark. Reject an older event against
that watermark before calling evaluate_low_stock; re-read current locked facts when
needed. Incident absence is not evidence that any incoming version is current.
The pure incident function alone cannot prove this persistent ordering guarantee.

A newer accepted VOIDED revision may advance unchanged financial evidence. It may
not reopen the payment or alter the original amount. This parallels terminal
REFUNDED evidence and is not another void effect or stock return.

## Payment allocation budget across orders

`app.contracts.consistency.validate_payment_allocation_budget` checks a bounded
complete set of live allocations against one authoritative settled TransactionFact.
It verifies the source binding, local connection generation/state version, currency,
positive amounts, unique payment/order allocations and total budget. Unconfirmed
reservations also consume budget. Multiple orders can share one payment; one order
can use several independently checked payments. Released/rejected proposals are not
live allocations and need their own audited lifecycle.

The future transaction must lock the payment and load ALL its allocations before
using this guard. A caller-selected subset can pass the pure check and is not a
safe database snapshot. Cross-order uniqueness/budget enforcement and row locks are
still a persistence acceptance requirement, not implemented by a list validator.
