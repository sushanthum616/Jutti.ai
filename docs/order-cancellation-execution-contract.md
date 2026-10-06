# Internal order-cancellation execution contract and verification handoff

Status: **Implemented internal slice; verified checkpoint recorded below.**
Source: `563bcfb6f9ec8f28880f89357dc3bf3d8e0423e1`; cancellation implementation
commit `f59802b`. Documentation checkpoint: October 5, 2026.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Retain the roadmap's M3
inventory designation alongside the team's M2A working label.

This document records existing behavior. It adds no execution path, permission,
authentication, migration or database change, and does not mark the team milestone
complete. The team's revised MVP direction supersedes earlier proposed production
provisioning prerequisites: authentication does not block trusted internal M2A work.

## 1. Scope and entry point

`record_order_cancellation(session, restaurant_id, cancelled_by_user_id, request)`
in `app.services.order_cancellation` performs **internal open → cancelled only**.
SQL lives in `app.repositories.order_cancellation` and reuses completion's Order
lookup/lock and order-line reader.

There is no public HTTP cancellation/lifecycle endpoint, Cognito implementation,
completed-order cancellation or order-consumption reversal in this slice. No HTTP
status or response-error mapping is defined by these internal service codes.

The request contains strict positive integer `order_id`, an explicit UUID
`idempotency_key`, and a nonblank string `reason` of at most 500 characters. Reason
whitespace and case are preserved. Restaurant and actor IDs come separately from
trusted internal context; request validation does not authenticate or authorize them.
Inputs are revalidated, including models constructed without normal validation.

The returned `OrderCancellationResult` contains cancellation ID, restaurant/order
IDs, cancelling User ID, original reason, UTC-aware cancellation time and literal
status `cancelled`. The successful call returns after the transaction commits.

## 2. Actor eligibility and transaction ownership

Every initial call and retry checks the current PostgreSQL User under `FOR SHARE`:

- User exists and belongs to the supplied restaurant.
- `is_active` is exactly true.
- Role is exactly `owner` or `manager`.

Failure is `actor_not_eligible`, before order lookup or saved retry evidence.
The original cancelling actor cannot be replaced by another eligible actor on a
matching retry. Current eligibility is rechecked even after earlier success.

The Session must be fresh, Engine-bound and PostgreSQL-backed, with no active
transaction or pending new/dirty/deleted ORM state. The service owns one
READ COMMITTED transaction and rejects autocommit or another isolation level.
It does not commit or silently clear an unrelated caller transaction.

This actor check is authorization using existing trusted context, not public
authentication. Cognito integration and public-write rollout remain later work;
they are not dependencies of this internal cancellation service.

## 3. Cancellation and preservation behavior

For a new cancellation, the scoped order must be open with `completed_at` null,
no cancellation evidence and no committed order-linked stock-operation history.
An empty order is allowed. All existing lines are validated for representation,
order/restaurant scope and duplicate line IDs; referenced MenuItem parents are
validated and locked in increasing ID order. Inactive menu items are allowed.

A successful transaction inserts one cancellation-evidence row and conditionally
updates only `Order.status` from open to cancelled. If that update does not affect
exactly one row, the attempt fails and rolls back. Order lines, captured sale prices,
quantities, `created_at`, `completed_at` and original `recorded_by_user_id` remain
unchanged. Cancelling attribution and time live in `order_cancellations`, not new
columns on Order.

Cancellation makes **no inventory changes**, movements, ingredient restoration or
order-consumption reversal. It does not require recipes, active ingredients,
initialized/reconciled stock or available balances. It does not read or lock
inventory balances, ingredients, recipes or movements. It does perform a read-only
probe of `inventory_operations` for any record linked to the order, without hiding
foreign scope or other operation kinds and without stock-operation row locks.
An open order with such committed history is inconsistent and is rejected.
Preservation is not an inventory-health certificate: cancellation can succeed
without correcting a pre-existing balance/ledger discrepancy. The race tests use
initialized stock and verify that their resulting ledger remains reconciled.

## 4. Durable evidence and idempotency

Evidence stores ID, restaurant ID, order ID, cancelling User ID, exact reason,
UUID key, request fingerprint and database-generated timezone-aware
`clock_timestamp()` cancellation time.

Database constraints enforce one cancellation per `(restaurant_id, order_id)` and
one key per `(restaurant_id, idempotency_key)`, same-restaurant Order/User foreign
keys, nonblank reason and lowercase 64-character hexadecimal fingerprint. The
cancellation-key namespace is separate from inventory-operation retry keys.

The version-1 SHA-256 fingerprint binds operation kind, restaurant, actor, order
and exact reason. The UUID key is excluded from the digest but compared explicitly.
Saved evidence is validated against its **own** original input/digest before being
compared with incoming input.

| Situation | Implemented outcome |
| --- | --- |
| Same original key, actor, restaurant, order and exact reason; cancelled order with consistent saved evidence | Return the original result, including ID/time/reason, without an insert, status update or inventory change; current eligibility still required. |
| Existing valid key reused with changed actor, order or reason, including whitespace | `idempotency_conflict`; no second cancellation. Keys are restaurant-scoped, so another restaurant's key is not a global collision. |
| Different unused key for an already-cancelled order | `already_cancelled`; no extra evidence or backfill. A key already bound to other valid input can instead produce `idempotency_conflict`. |
| Legacy cancelled order without matching owned cancellation evidence | `already_cancelled`; do not invent evidence for an earlier transition. Detectable corruption is rejected first. |
| Lost response after committed cancellation | An explicit matching retry can return the original result after the same eligibility/integrity checks. |
| Failure before commit followed by deliberate retry | The owned attempt rolls back; the same input/key can be retried if the order remains eligible. No automatic retry occurs. |

An uncertain commit outcome is not proof of rollback. Explicitly retry the
original input/key; a matching retry returns saved evidence if commit occurred.
No separate cancellation reconciliation API exists. Do not invent a new key or
delete committed evidence to recover.
Retries also revalidate current order/line/menu representation and evidence/history
agreement, so earlier success does not bypass later detectable corruption.

The service treats evidence as write-once and never edits it on retry. The mapping
alone does **not** enforce tamper-proof or append-only storage, nor universally
prove status/evidence agreement against arbitrary administrative SQL.

## 5. Locking, concurrency and inventory consistency

Within cancellation, locks are actor `FOR SHARE`, Order `FOR NO KEY UPDATE`, then
referenced MenuItem parents `FOR SHARE` in increasing ID order. Completion uses
the same Order transition lock. Cancellation takes no stock locks.

For competing eligible cancellation/completion attempts, a committed winning
transition excludes the other transition:

| Committed winner | Losing operation and persisted result |
| --- | --- |
| Completion | Cancellation returns `already_completed`; no cancellation evidence persists. Only completion's operation/movements and deductions persist. |
| Cancellation | Completion returns `order_not_open`; its provisional operation claim rolls back. No completion movement/deduction persists, and inventory remains unchanged. |
| First contender rolls back | Its changes do not persist; the waiting contender may succeed if still eligible. Tests cover both directions. |

Tests prove actual PostgreSQL blocking, not only thread timing. Competing matching
cancellations return the same result; different keys or changed input are rejected
without a second cancellation. This guarantees at most one committed transition,
not that one must succeed if both attempts are invalid or fail.

Compatible order-line writers must lock the Order parent before editing children
or lifecycle state. Locks protect cooperating writers; they do not enforce this
protocol against arbitrary SQL or writers that ignore it. Rolled-back business
records do not persist; sequence allocation need not be rolled back.

## 6. Actual internal errors and precedence

After Session/input setup, checks run in this order: **actor eligibility → scoped
order existence → current order/children/evidence/history integrity → valid known-key
conflict → terminal-state handling → new evidence claim/status update**.

| Condition | Implemented outcome |
| --- | --- |
| Invalid/missing/inactive/foreign-restaurant actor or unsupported role | `actor_not_eligible`, before order or retry disclosure. Strictly malformed context IDs instead fail representation validation. |
| Order missing, or order belongs to another restaurant | `order_not_found`, after actor eligibility and before key lookup. |
| Completed order without a preceding integrity or valid-key conflict | `already_completed`. |
| Cancelled order without valid matching evidence/key | `already_cancelled`; no backfill. |
| Same original key/actor/input with consistent cancelled-order evidence | Successful original-result replay. |
| Valid existing key bound to different canonical input | `idempotency_conflict`, including before a valid terminal-state rejection. |
| Detectable invalid saved representation/scope, contradictory status/evidence/history, multiple evidence rows, corrupt saved digest or inconsistent claim/update | `order_state_inconsistent`; no repair. Current corruption precedes retry conflict. |
| Active caller transaction or pending ORM changes | `fresh_session_required`; unrelated caller work is not committed or cleared. |
| Connection-bound or other non-Engine bind | `engine_bound_session_required`. |
| Non-PostgreSQL engine | `postgresql_required`. |
| Autocommit or non-READ-COMMITTED transaction | `read_committed_transaction_required`. |
| DBAPI deadlock, serialization failure or lock timeout (`40P01`, `40001`, `55P03`) | Sanitized `transaction_retry_required`; no automatic retry. |
| Other DBAPI failure | Sanitized `database_error`; raw DBAPI details are not returned by the service. |

Strict identifier/request validation can raise Pydantic `ValidationError`; it is
not automatically translated into a cancellation error or HTTP response. The
service translates DBAPI failures, not every possible exception. Pre-commit
failures inside the owned transaction roll it back; a delivery failure or unknown
commit outcome must not be described as guaranteed rollback.

## 7. Verification evidence and historical counts

**Latest reviewed checkpoint — October 5, 2026:**

- **273 local tests passed**, zero failures/errors/skips and zero database connection
  attempts. PostgreSQL connections were explicitly blocked in the temporary runner.
  This focused run covered cancellation execution, schemas, models and migration,
  plus completion service/calculation tests; it was not the full backend suite.
- **Full PostgreSQL 16 backend CI passed** on source `563bcfb`:
  [main backend run 37377485380](https://github.com/sushanthum616/RestroPilot/actions/runs/37377485380).
  Successful steps include disposable-target verification, existing migrations,
  head/table checks, the full backend suite and the complete-report gate rejecting
  failures, errors and skipped tests. No exact full-suite count is asserted here.
- **Astra review found no blockers** in the existing internal cancellation behavior
  and the restored MVP boundary. Explorer cross-checked the code and test assertions;
  Astra reviewed this execution-contract document before its documentation commit.

Earlier **167 targeted / 3,001 full backend** results were schema/persistence
foundation checkpoints, not this execution checkpoint. The separate **2,627**
database-free regression count belongs to the identity-evidence helper task.
Do not add these overlapping counts together or substitute them for the current
273-test selection or the linked full PostgreSQL run.

This documentation task inspects the recorded evidence; it does not rerun tests,
create a test database or alter the normal development database. CI proves its
isolated environment, not migration or data readiness in every developer's database.

## 8. Non-goals and verification handoff

Remaining separate work includes a public cancellation endpoint, Cognito/HTTP auth
integration, completed-order stock reversal, frontend cancellation controls and any
future production provisioning hardening. None is silently enabled or required as
part of this internal slice. Public-write rollout remains blocked until its
separate authentication/authorization implementation is verified and approved.

**Safe to rely on now:** trusted internal callers can use the existing service with
a fresh Engine-bound PostgreSQL READ COMMITTED Session against the compatible
migrated schema, and current active owner/manager context. They can rely on the
recorded atomic transition/evidence, eligibility rechecks, matching retry behavior
and inventory preservation under the documented writer protocol.

**Still blocked:** exposing this operation to public clients or interpreting a
client-supplied actor ID as authenticated identity. No automatic stock restoration,
completed-order reversal, production administrator enrollment or new public
permission is approved by this document.

**Next backend dependency:** no new authentication or provisioning dependency
blocks the completed internal cancellation slice. An intended runtime must already
contain the cancellation schema (`aa0c724df803` or a compatible descendant) and
PostgreSQL transaction support; CI does not authorize upgrading a developer database.
Future public writes require the separate auth gate, not a redesign of cancellation.
The next handoff is review of this contract within the existing M2A acceptance
process, without claiming completion of the entire team milestone.

For a repeat of the focused database-free selection, use the existing backend
Python environment from `backend/`:

```bash
python -B -m pytest -p no:cacheprovider -q \
  tests/test_order_cancellation_execution.py \
  tests/test_order_cancellation_schemas.py \
  tests/test_order_cancellation_models.py \
  tests/test_order_cancellation_migration.py \
  tests/test_order_completion_service.py \
  tests/test_order_completion_calculations.py
```

Real database/race verification is in `test_order_cancellation_execution_postgres.py`.
Its opt-in fixture requires `RESTROPILOT_TEST_DATABASE_URL` pointing to an empty
loopback scratch database named `restropilot_seed_test_<unique_suffix>`, already
migrated to the current Alembic head (`b73e96a4812f` at this checkpoint). It checks
all 14 application tables plus migration metadata. An older cancellation-compatible
schema may support the service but does not satisfy this full fixture.
Only run it under an explicitly authorized isolated-database procedure; no URL or
credentials belong in this document. An unset variable and skipped database tests
are not integration verification. Do not target the ordinary development database.

## Repository evidence

- [Internal execution service](../backend/app/services/order_cancellation.py)
- [Cancellation SQL](../backend/app/repositories/order_cancellation.py)
- [Shared Order lock and completion SQL](../backend/app/repositories/order_completion.py)
- [Request/result representations](../backend/app/schemas/order_cancellation.py)
- [Cancellation evidence mapping](../backend/app/models/order_cancellation.py)
- [Persistence migration](../backend/alembic/versions/aa0c724df803_add_order_cancellations.py)
- [Database-free execution assertions](../backend/tests/test_order_cancellation_execution.py)
- [PostgreSQL replay, rollback and race assertions](../backend/tests/test_order_cancellation_execution_postgres.py)
- [Existing completion contract](order-completion-contract.md)
- [Public-write authorization boundary](order-inventory-write-authorization.md)
