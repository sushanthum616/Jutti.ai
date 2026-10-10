# Internal inventory threshold update — execution contract

Milestone **#2A — Inventory Intelligence**, project stage **Week 5**.
Branch: `feature/inventory-threshold-update-execution`; application base: `edc5af0`.
The approved [design](inventory-threshold-update-design.md) is planning history;
its proposed-status and pre-foundation descriptions predate explicit approval and
merged persistence. This contract describes the bounded internal execution slice.
Milestone completion and deferred consumer acceptance remain separate.

## Scope and prerequisites

Update an existing threshold for an active ingredient. Preserve policy identity
and exact canonical unit. No upsert, deletion, unconfiguration or unit conversion.
There is no public writer, HTTP status mapping, Cognito/AWS change, frontend/agent
write tool, stock initialization or order lifecycle change.

Runtime requires PostgreSQL with revision `54e79c2ab610`, or compatible later
schema, including positive policy revisions, update intent and v2 audit evidence.
This task adds no model, table or migration. The source has 17 application tables;
`alembic_version` is separate metadata. The development database is not upgraded
by this task. Source availability and isolated tests do not establish development
runtime readiness.

## Internal interfaces and trusted review

```python
review_inventory_threshold(session, restaurant_id, recorded_by_user_id, ingredient_id)
update_inventory_threshold(session, restaurant_id, recorded_by_user_id, request)
```

Restaurant and actor IDs are trusted internal invocation context. Neither a key
nor a review token is authentication. Current PostgreSQL actor records must be
active, same-restaurant, exact-role `owner` or `manager`. Staff, inactive, foreign
and missing actors are rejected. Authorization is rechecked in registration,
execution and successful replay; an actor cannot use retained history after
losing eligibility.

The review function owns a short transaction: actor SHARE lock followed by a
single scoped ingredient/policy join. It checks active ingredient, stored exact
quantity/unit and positive revision, then returns `InventoryThresholdUpdateReview`
with restaurant, ingredient, policy ID, revision, quantity and unit. It makes no
command registration or policy write. This coherent read is not a reservation;
a later writer can change the policy immediately afterward.

Close the review Session, then supply a fresh engine-bound PostgreSQL Session to
the writer. Both interfaces reject existing transactions or pending work,
non-Engine bindings, non-PostgreSQL engines, non-READ-COMMITTED transactions and
DBAPI autocommit. Caller-owned transactions are not supported. The caller owns
Session closure; the service owns its transactions.

The request contains ingredient ID, expected policy ID, expected revision,
stable UUID idempotency key, desired quantity and exact unit. IDs are strict
positive Int32. Quantity uses the existing exact Decimal/decimal-text parser:
finite, nonnegative, less than `100000000`, representable at scale four without
rounding; zero stays configured. Floats, booleans, invalid representations and
validation-bypass extras are rejected before SQL. Unit text is preserved without
case/whitespace normalization or conversion.

## Durable admission and atomic execution

**T1 registration** authorizes the actor, acquires the shared restaurant/key
advisory lock, and admits immutable `threshold_update` intent. Fingerprinting
binds scope, actor, ingredient, expected ID/revision, exact desired quantity and
unit. Initial-configuration keys share the same namespace; their original hash
and request/result shape are unchanged. T1 commits before T2 begins.

**T2 execution** reauthorizes the actor, reacquires the same key lock, validates
bound intent, and looks for committed success first. A matching successful event
returns its original result before current ingredient/policy checks.

For a fresh execution, lock the ingredient FOR UPDATE, then policy FOR UPDATE.
Require active scoped ingredient, valid stored state and exact unit; no balance
or initialized stock ledger is required. Compare expected policy ID/revision
under the locks, including for same-value requests.

| Fresh reviewed request | Successful behavior |
| --- | --- |
| Desired quantity differs | Guarded SQL update of the same scoped policy at the expected revision; quantity changes and revision increments exactly once. Append one `updated` event in the same transaction. |
| Desired quantity equals current | No policy UPDATE or revision increment. Append one `unchanged` event. |
| Expected ID or revision changed | `threshold_review_changed`; no policy change or successful event. |
| Changed update at maximum Int32 revision | `threshold_revision_exhausted`; no wrap/reset. Same-value success and historical replay remain supported. |

The mutation must return exactly one row, with the expected identity, scope,
unit, quantity and revision. Fresh event validation compares the audit with both
the locked previous state and actual mutation/no-op result before commit.
Database insert guards alone are not treated as proof that a policy was changed.
The success event stores actor, scope, policy, original previous/new quantity,
exact units, previous/new revision, outcome and original aware timestamps.
Existing append-only evidence and unique command/event constraints remain.

## Retry, stale review and concurrency

| Case | Actual outcome |
| --- | --- |
| Successful same key and identical input | Original result, IDs, values, revisions and timestamps; no policy rewrite or new audit. |
| Same key with changed valid input, expected state or actor | `idempotency_conflict`. |
| Key bound to recognized initial-configuration command | `idempotency_conflict`; malformed intent instead fails integrity validation. The initial writer likewise rejects update keys. |
| Registered command with no success | Evaluate that same bound intent again under current authorization and fresh eligibility. |
| Lost response or uncertain commit | Close failed Session and retry the same actor/input/key through a fresh authorized invocation. |
| Successful retry after later update, ingredient inactivity or unit drift | Original historical result; no restoration or claim that the policy remains current. |
| Stale unsuccessful command | Retain its bound key; reread policy and submit newly reviewed intent under a new key. Never rebind the old key. |

`A → B → A` changes still invalidate an old revision. No-op commands also require
a current review. There is no retry-count cap, hidden retry loop, automatic key
replacement, audit pruning or expiry.

Locks are actor SHARE → advisory key → registry; fresh T2 continues ingredient
UPDATE → policy UPDATE, retained through commit. All supported initial/update
writers cooperate on ingredient-first ordering and the same key namespace.

Different-key changed updates reviewed at R serialize: one commits R+1; the
loser observes stale review and has no successful event or policy mutation. Its
T1 registry row legitimately remains. Same-key matching callers share one event
and replay; changed-input callers conflict. Distinct-key no-op requests may each
append evidence at the same still-current revision. After an established rollback,
a waiting writer may use the unchanged revision normally. Privileged arbitrary
SQL edits and reverse-lock-order external writers are outside this protocol.

## Inventory and error boundaries

No inventory quantity/timestamp, movement, stock operation, order line, price,
recipe or ingredient activity is changed. Inactivity preserves thresholds;
fresh updates reject it. Reactivation makes the preserved policy eligible again.
The low-stock reader continues its inclusive boundary, exact units, and separate
inactive/unknown-stock/unconfigured states. A threshold update is not a stock
reconciliation or freshness certificate.

`InventoryThresholdUpdateError` aliases the existing sanitized configuration
error class; messages contain only `.code`, with optional `.phase`.

| Failure | Code |
| --- | --- |
| Ineligible current actor | `actor_not_eligible` |
| Missing/foreign ingredient | `ingredient_not_found` |
| Inactive fresh ingredient | `ingredient_inactive` |
| Missing policy | `threshold_not_found` |
| Valid current ingredient unit differs from request | `unit_mismatch` |
| Corrupt policy, blank/malformed current unit or unproved mutation | `threshold_state_inconsistent` |
| Changed expected policy ID/revision | `threshold_review_changed` |
| Changed update with exhausted revision | `threshold_revision_exhausted` |
| Conflicting retained key | `idempotency_conflict` |
| Invalid command/event or fresh audit snapshot | `threshold_command_inconsistent` |
| Existing transaction/pending changes | `fresh_session_required` |
| Unsupported Session binding/engine | `engine_bound_session_required` / `postgresql_required` |
| Unsupported isolation/autocommit | `read_committed_transaction_required` |
| SQLSTATE 40001 / 40P01 / 55P03 during work | `transaction_retry_required` |
| Other DBAPI work failure or rollback failure | `database_error` |
| Exception during commit | `commit_outcome_unknown` |

Transaction errors preserve phase `registration`, `execution`, or `review`.
Validation errors occur before SQL and are not mapped to HTTP responses. Domain
errors do not promise a phase. Current activity/unit checks precede policy/review
checks; successful replay precedes all of those live-target checks.

T2 failure with established rollback restores quantity/revision and removes
attempted success evidence while retaining committed T1 intent. A commit exception
cannot establish whether either phase committed. T2 never starts after uncertain
T1 commit. Sequences can advance on failed transactions; gap-free IDs are not
promised. Do not log underlying exceptions, SQL, credentials or raw stored rows.

## Verification and handoff

Verified October 9, 2026 through the existing backend virtual environment:

| Run | Verified result |
| --- | --- |
| Database-free update service/schema/initial compatibility | **170 passed**; 1.57 s |
| Combined targeted execution/initial compatibility/storage/low-stock selection | **449 passed**; 68.49 s |
| Full backend suite | **4,718 passed**; 265.01 s |

Final targeted/full reports contain zero failures, errors or skips. The full
suite reports two existing Starlette/httpx and AnyIO deprecation warnings. No
dependency changes were made. An initial unit run found that blank stored units
were misclassified as request unit mismatches. The service now rejects those as
corrupt state; database regression tests cover both review and execution.

Real PostgreSQL execution coverage includes exact changed/no-op audit, scoped
review, matching replay after later writes/inactivity/unit drift, all changed-key
fields, cross-kind conflicts, actor revocation, inactive retention/reactivation,
missing balances, inclusive low-stock integration, ABA/stale-key recovery,
revision exhaustion, both-phase before/after-commit uncertainty, rollback,
corrupt returned mutation/audit evidence, parent lock contention, competing
keys, and initial/update writer races in both orders. Inventory/domain snapshots
include timestamps. Unit tests independently exercise invalid retained rows,
request bypass, Session/isolation boundaries and sanitized database errors.

Astra reviewed the substantial plan and final source/documentation. No source
blockers remained; fresh audit validation against the locked state and actual
CAS was included. The primary agent executed tests and database checks; Astra
performed source review, not independent runtime verification.

Only owned temporary database `restropilot_seed_test_8594cfafa5a24ed5` was created
and migrated to `54e79c2ab610`. It contained 17 application tables plus migration
metadata. Synthetic fixture records were written only there. The database was
successfully deleted after the full run. The private runner verified the intended
local Docker PostgreSQL server and recorded development state read-only before
and after. Development remains at **`9eaf31c8d742`**, with **24 application records**.
All per-table counts, exact row hashes, schema fingerprint, revision and public
sequence states match. No development migration, threshold command, seed, stock
change, reset or downgrade was performed.

Private logs/JUnit/state fingerprints remain outside Git; no credentials or raw
development rows are included. The persistence foundation's earlier 449 targeted
/ 4,560 full results are historical; the identically numbered current targeted
selection is a different run. Counts are not added together.

What consumers may rely on after validation: trusted internal revision-reviewed
updates, durable original-result replay, stale-input rejection, atomic success
evidence and inventory preservation. Public writers remain blocked by the
existing authentication/authorization rollout gates. Completed-order reversal,
Cognito implementation, frontend controls, agent writers and production admin
hardening remain separate scope. Milestone #2A stays open.

Single next task after this slice: review this feature PR and PostgreSQL CI.
Any development schema upgrade requires a separately authorized safety plan;
this contract does not authorize a real policy change or development migration.

## Sources

- [Update service](../backend/app/services/inventory_threshold_update.py).
- [Update repository](../backend/app/repositories/inventory_threshold_update.py).
- [Update representations](../backend/app/schemas/inventory_threshold_update.py).
- [Unit/boundary tests](../backend/tests/test_inventory_threshold_update_service.py).
- [Owned PostgreSQL execution tests](../backend/tests/test_inventory_threshold_update_execution_postgres.py).
- [Persistence foundation](inventory-threshold-update-foundation.md).
- [Initial execution contract](inventory-threshold-configuration-contract.md).
