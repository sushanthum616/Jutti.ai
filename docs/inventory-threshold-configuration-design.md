# Internal inventory threshold configuration design

**Status: revised for team review using the user's specified retry, audit and
active-ingredient decisions. Design only; implementation remains pending.**

Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Retain the roadmap's
M3 inventory designation alongside the team's M2A working label.
Application source checkpoint: `4a5773e`, after the agent stock-tool merge.

## 1. Existing foundation and unchanged boundaries

The approved low-stock comparison remains inclusive:
**current_quantity <= configured_threshold**, with exact compatible units.
Unknown stock and absent policy remain distinct states; no policy never implies
zero. Assessment does not certify stock freshness or ledger reconciliation.

Implemented foundations are `InventoryThreshold`, migration `66026180a7bf`,
the calculator/scoped reader, and
`GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock`.
The existing threshold table has only ID, restaurant ID, ingredient ID, quantity
and unit. There is no threshold writer, durable command/audit model or replay
implementation yet.

Prior local verification: development reached `66026180a7bf` with 15 application
tables and all 21 original records preserved. The six new tables remained empty.
A real FastAPI/PostgreSQL TestClient smoke returned saved quantities `5000.0000`,
`3000.0000` and `2000.0000`, all `unconfigured`, without changing schema, rows or
sequences. The existing HTTP regression file passed **30 tests**, with two
existing dependency warnings. These are historical backend checks, not configured
threshold or browser acceptance evidence for the writer proposed here.

This document does not authorize changing schema, setting policy values, modifying
stock, creating AWS resources or implementing public authentication/endpoints.

## 2. First implementation scope

Retain the smallest first slice: **initial configuration for one ingredient**
through a trusted internal caller. Active-policy updates, replacement, deletion,
unconfiguration and bulk commands remain separate implementation work. The user's
inactive-update rule also governs those later updates: reject them while inactive.

Every configuration command must supply a stable idempotency key. Successful
commands require durable evidence and original-result replay, replacing the earlier
unaudited state-convergence proposal.

For a fresh key and an eligible actor/active ingredient:

| Current valid policy | Requested policy | Proposed successful outcome |
| --- | --- | --- |
| Absent | Explicit valid quantity and matching unit | Create policy and audit record atomically; `created`. |
| Present | Same exact quantity and unit | Keep policy unchanged; record this new command once; `unchanged`. |
| Present | Different quantity | `threshold_already_configured`; no replacement or success evidence. |
| Malformed, foreign-scoped or stale-unit policy | Any request | Safe consistency failure; no repair or success evidence. |

A new key identifies a new command. A same-value new-key command is an audited
no-op, not a historical retry. It records its own actor/time and previous/new
values, without claiming to identify the policy's original creator.

A missing balance does not block initial configuration. No balance, ledger,
movement, reservation or purchase is created. No threshold is inferred from stock,
a forecast, recipe, LLM or fixture. No real cutoff values are supplied here.

## 3. Trusted actor and ingredient eligibility

Restaurant and actor IDs come from trusted internal invocation context, separately
from the request. Request fields are ingredient ID, stable UUID command key,
explicit desired quantity and explicit unit. Validate positive Int32 identifiers
and strict representations before SQL; reject extra or bypassed invalid fields.

Under the actor lock, require a current PostgreSQL User that exists, is active,
belongs to the selected restaurant, and has exactly `owner` or `manager` role.
Check eligibility before **both fresh execution and historical replay**.
Actor identity is bound into the command fingerprint; another actor cannot reuse
the same restaurant/key to retrieve or impersonate the original successful result.

Database checks establish eligibility of the trusted actor context; they do not
authenticate a caller. No client-provided role, restaurant membership, actor ID,
email/name match or claimed approval grants authority. No untrusted HTTP or agent
invocation may choose that context freely.

For every **fresh command**, including a new-key same-value no-op, require the
locked ingredient to belong to the restaurant and be active. A missing/foreign
ingredient is `ingredient_not_found`; an inactive ingredient is
`ingredient_inactive`. No threshold creation or update occurs for inactive items.

An existing threshold is preserved when the ingredient becomes inactive. Inactive
ingredients remain visible with `inactive` status/facts in the current reader, but
are excluded from numerical low-stock evaluation and active alerts. Reactivation
makes the preserved policy eligible again, provided the reader's existing exact
unit and integrity checks pass, unless a future team decision changes that rule.
Do not delete, recreate, reset or reinterpret the policy on activity changes.

A matching historical retry after ingredient deactivation is **not a new write**:
recheck the actor and evidence, then return the original result without reapplying
anything. Actor deactivation or lost membership/role still rejects the retry.

Amazon Cognito remains the approved authentication provider. PostgreSQL remains
authoritative for roles, membership and authorization. Public writes remain
blocked for rollout until authentication and authorization are implemented,
tested and approved. No Cognito, AWS provisioning or production admin assignment
belongs to this task.

## 4. Exact input and stored-state validation

Use finite Decimal or strictly validated plain decimal text, never float,
boolean, exponent-form text or implicit numeric coercion. Require
`0 <= quantity < 100000000`, exactly representable at four decimal places in
`Numeric(12, 4)`; never round a different value to fit. Plain text uses at most
four fractional places. Explicit zero differs from absence of policy.

Require a nonblank unit of at most 50 characters, preserving spelling, case and
whitespace exactly. Validate the locked ingredient's unit even with no policy;
malformed stored units are consistency failures. Fresh commands compare the
request unit exactly with the current valid ingredient unit. No conversion.

Inspect relevant existing policies by ingredient identity, including malformed
foreign-owned rows. Validate ownership, uniqueness, exact quantity, required
fields and current-unit compatibility before a fresh write/no-op. Corrupt or
stale-unit policy cannot become ordinary `unchanged` or a different-value conflict.

Canonical command input includes a version, operation kind, restaurant ID,
actor ID, ingredient ID, desired quantity and exact unit. Normalize mathematically
equivalent quantities, including signed zero, to a canonical four-place string
for fingerprinting. Preserve unit text exactly. The stable UUID key identifies
the command; a versioned SHA-256 fingerprint binds its meaning and actor.

## 5. Durable key binding and success audit requirements

**A schema extension is required before implementation.** The existing five-field
threshold table cannot support durable key binding, original-result replay or the
required audit. Propose two small evidence records with distinct purposes.

### Immutable command registry

`inventory_threshold_commands` durably binds each admitted command's stable key
before domain execution. Required proposed fields are command ID, restaurant ID,
actor ID, stable UUID, version/kind, canonical request fingerprint,
`requested_ingredient_id`, desired quantity/unit and database-generated
timezone-aware **registration timestamp**. Enforce unique
`(restaurant_id, idempotency_key)` and required scoped restaurant/actor references.

`requested_ingredient_id` is a validated input snapshot, not an ingredient FK:
missing/foreign targets must still be key-bound before domain rejection. Do not
claim that registry presence proves ingredient ownership, successful execution or
any policy change. No incomplete input binding or mutable fingerprint is allowed.

### Append-only successful audit

`inventory_threshold_configuration_events` stores at most one complete success
record per command. Proposed fields:

| Evidence | Required representation/meaning |
| --- | --- |
| Event/audit ID and command reference | Integer primary key; unique command reference. |
| Restaurant, ingredient and actor IDs | Verified scoped identities matching the registered command. |
| Command/idempotency key | Durable through the immutable registry link; retain exact binding. |
| Execution timestamp | Database-generated timezone-aware success timestamp, serialized in UTC; not registration time. |
| Threshold ID | Identity of the policy returned by successful execution. |
| Outcome | Original `created` or `unchanged`, preserved for replay. |
| Previous quantity and unit | Nullable pair for previously absent policy; otherwise both required snapshots. |
| New quantity and unit | Required exact snapshots of the successful desired policy. |

Require `created` to have no previous policy and `unchanged` to have equal
previous/new values. Validate paired nullability, ranges, nonblank bounded units,
kind/outcome/version, fingerprints, registry scope and successful parent ownership.
Reconstruct the original result from registry plus audit: command/event IDs, key,
scope, policy ID, quantity/unit, actor, execution timestamp and outcome. Quantities
remain Decimal internally and exact four-place strings in JSON.

Future schema work must define both tables, key/command uniqueness, validation
constraints and scoped foreign keys. A composite success-policy FK using
`(restaurant_id, ingredient_id, threshold_id)` needs the matching supporting unique
constraint on the existing threshold table. Success evidence should reference
actual scoped ingredient/policy parents; registry input snapshots must not prevent
binding valid commands whose targets later fail domain checks.

No table, constraint, migration or model is implemented by this revision. Do not
reuse `inventory_operations`: its constrained kinds describe stock changes.

Keep registered keys and successful evidence durably, without automatic pruning,
expiration, rebinding or reuse. A registry row without success evidence is a valid
retryable command, not a successful change or corrupt half-success. Rejected
attempts may be logged separately with sanitized reasons, never as success audit.

No supported service mutates/deletes registry bindings or committed success events.
Parent FKs alone do not make those rows immutable; persistence review must define
normal-write enforcement. The MVP does not claim tamper-proof history against
privileged database administrators. Replay guarantees depend on retained records.

## 6. Exact retry behavior

| Situation | Required result |
| --- | --- |
| Same registered restaurant/key and canonical input, currently eligible original actor, committed success exists | Return the **original complete successful result**, including outcome and execution timestamp; no duplicate audit or policy write. |
| Same registered restaurant/key with changed valid input, including actor or requested ingredient | `idempotency_conflict`, even after an earlier execution failed; no rebinding. |
| Lost response after successful commit | Retry same actor/input/key; return stored original success. |
| Registered command without successful audit | Reauthorize and attempt the same bound command; absence of success is not corruption. |
| Domain rejection or execution rollback after registration | Keep binding; same input may be retried later, changed input conflicts. No success audit is fabricated. |
| Registration or execution commit outcome uncertain | Resolve through a fresh same-key invocation; never assume failure or replace the key. |
| Different key and identical current policy | Separate successful `unchanged` command with one new audit record; no policy rewrite. |
| Historical matching retry after ingredient inactivity, unit change or later policy change | Return original evidence; no new configuration or restoration. |
| Present but incomplete/inconsistent binding or success evidence | Fail safely; no guessed result, repair or policy write. |

Strictly malformed input and unauthorized requests are rejected **before command
admission** and create no binding. Once a syntactically valid command from an
eligible actor is admitted, bind its key before checking ingredient existence,
activity, unit agreement or existing policy. This boundary must not be used to
classify a domain rejection as unregistered. Registration itself is not success.

Replay checks current actor eligibility, immutable input binding and complete
success evidence. It does not require historical values to equal current
ingredient activity/unit/policy: those are fresh execution/assessment concerns.
A completely absent registry key is treated as a new admitted command; privileged
deletion cannot be detected by the proposed normal service. Retention is essential.

No small service-level retry-count limit, key TTL or automatic history pruning is
introduced for the MVP. Unlimited later retries do not mean an infinite internal
retry loop: return transient failures safely. Public/API rate limiting is a later
exposed-write concern.

## 7. Transaction and concurrency proposal

Use a fresh, clean engine-bound PostgreSQL Session, READ COMMITTED isolation and
disabled DBAPI autocommit. Reject caller-owned transactions and pending work.
The service owns **two short transactions**: durable intent registration, then
atomic policy/success persistence. This is proposed service behavior, not an
implementation change to existing writers.

### T1: register immutable intent

1. Lock actor `FOR SHARE` and validate current role/activity/restaurant membership.
2. Acquire a transaction-scoped advisory key lock derived from a fixed threshold
   namespace, restaurant ID and canonical UUID only. Exclude actor, ingredient and
   fingerprint so changed-input calls serialize on the same identity.
3. Read the registry in a **separate statement after waiting**. READ COMMITTED
   gives that lookup a fresh snapshot of any winner's committed binding.
4. If present, validate binding and conflict on changed input. Otherwise persist
   the complete immutable canonical command and commit registration.

Do not perform ingredient/activity/unit/policy domain checks before binding.
If registration commit is uncertain, return a safe uncertain/transient failure;
resolve using the same key through a fresh invocation. Do not assume no binding
exists or proceed as if registration certainly succeeded.

### T2: execute or replay the bound command

1. Reacquire actor `FOR SHARE` and reauthorize; T1 eligibility is not sufficient.
2. Acquire the same transaction-scoped key lock, then separately read/validate the
   retained binding and any successful event under a fresh statement snapshot.
3. If complete matching success exists, reconstruct the original result and
   finish without current-state mutation. Changed input conflicts.
4. With no success, lock ingredient `FOR UPDATE` and verify restaurant, activity
   and exact unit; inspect/lock existing policy `FOR SHARE` and validate its facts.
5. Create or retain the policy and write one **complete** success event in this
   same transaction. Commit before returning success.

Keep actor-before-key-before-ingredient ordering consistent with stock writers.
No balance, ledger, order or movement lock/write is required. Hold acquired locks
until the relevant transaction ends. Actor changes between T1 and T2 are checked
again. During T2, actor deactivation waits for SHARE-lock release; activity/unit
changes serialize on the ingredient, and an inspected policy cannot be directly
updated while its SHARE lock is held.

Advisory locks are cooperative, automatically released at transaction end and
subject to hash collisions that only cause extra serialization. They are not
identity verification or durable uniqueness. Registry key uniqueness and one
success-event-per-command constraints are the final database guards.

Concurrent identical commands under one key produce **at most one policy
creation, exactly one successful audit event, and identical original results**
when execution succeeds. Same key/different actors or requested ingredients
conflict before locking different ingredients for execution. Different keys/same
ingredient serialize: identical desired values yield one `created` and one audited
`unchanged`; different values yield one creation and one create-only conflict.

Domain rejection or failed execution rolls back policy and success evidence
together, while retaining T1's input binding. A process failure after T1 leaves a
valid retryable command. No separately committed successful audit or incomplete
success record is allowed. Unexpected uniqueness violations are not success.
Neither phase may assume an uncertain commit rolled back or switch retry keys.
PostgreSQL sequences may advance on failed inserts; no gap-free ID guarantee.

## 8. Proposed safe errors and preservation

These are proposed internal codes, not implemented HTTP mappings:

- `actor_not_eligible`: missing/inactive/foreign actor or ineligible current role,
  including before replay.
- `ingredient_not_found`: missing/foreign ingredient on fresh execution.
- `ingredient_inactive`: inactive ingredient on any fresh configuration/update.
- `unit_mismatch`: request unit differs from a valid current ingredient unit.
- `threshold_already_configured`: different valid existing quantity in the
  create-only slice.
- `idempotency_conflict`: registered key bound to different canonical input/actor,
  including after a failed domain execution.
- `threshold_state_inconsistent` / `threshold_command_inconsistent`: malformed,
  foreign-scoped, duplicate, stale fresh state or invalid historical evidence.
- Existing-style validation/transaction precondition and sanitized persistence
  failures; uncertain commit is not reported as proven rollback.

Preserve balances, stock timestamps, movements, operations, orders, lines/prices
and attribution. No inventory restoration/deduction, reconciliation, activation,
threshold deletion or completed-order reversal occurs. Never expose foreign data,
SQL, credentials or tracebacks through errors or rejected-attempt logs.

## 9. Future verification plan

Writer tests are planned, **not implemented or run by this revision**:

- Quantity/unit/key validation, explicit zero, canonical numeric equivalents and
  request revalidation before SQL.
- Atomic creation with correct actor/time/ingredient/previous/new/key evidence.
- Exact original-result replay, lost response, long-delayed/many repeated retries,
  no retry-count cutoff and exactly one audit row for a successful stable key.
- Changed input, actor or ingredient with the same key; missing/corrupt history.
- New-key same-value no-op audit versus different-value initial-create conflict.
- Same-key and different-key races across actors/ingredients, rollback and uncertain
  commit recovery; no partial successful evidence.
- Registration-only crash, registration/execute commit uncertainty, rejected domain
  execution followed by changed-input conflict and later successful same-input
  retry; no rejected target may bypass registration.
- Actor revocation before T2/replay, and activity/membership/role changes around locks.
- Fresh inactive creation rejection; future update-slice tests must also reject
  inactive updates. Inactive policy retention; reactivation
  eligibility; historical replay after activity/unit/policy changes without writes.
- Malformed ingredient unit even without policy, missing stock, foreign/duplicate
  policy, stale unit and existing-row/direct-write lock contention.
- Exact audit retention and no automatic pruning/key reuse; restricted parent
  deletion and normal-write immutability enforcement.
- Unchanged stock/order data and timestamps, plus compatibility with stock writers.
- Reader integration for inclusive equality and distinct unconfigured/unknown/
  inactive states.

Use owned isolated PostgreSQL databases for writer/concurrency tests. Do not
configure the preserved development database to obtain demo screenshots. Validate
schema/representations first, then transactions and broader backend behavior.

## 10. Review and next dependency

The user's requested retry/audit/active-only policies supersede the earlier
state-convergence and unresolved-inactive options. The first implementation remains
initial configuration only; active updates and public writes are not introduced.
Review the proposed registry/success-evidence structure, two transaction phases
and pre-admission boundary before implementing them. No real threshold values are approved by this design.

**Single next backend dependency:** review and approve the additive threshold
command/audit persistence contract. It is required before a writer can satisfy
original-result replay and durable actor/previous/new-value history. This request
authorizes the design revision only, not implementation of that dependency.

## References

- [Approved low-stock semantics](inventory-low-stock-design.md) — its proposal
  header is historical; explicit team approval and merged code supersede it.
- [Implemented read API](inventory-low-stock-api-contract.md).
- [Existing threshold model](../backend/app/models/inventory_threshold.py).
- [Existing threshold migration](../backend/alembic/versions/66026180a7bf_add_inventory_thresholds.py).
- [Threshold metadata tests](../backend/tests/test_inventory_threshold_models.py).
- [Existing actor/ingredient locks](../backend/app/repositories/inventory_opening.py).
- [Internal stock writer conventions](../backend/app/services/inventory_adjustment.py).
- [Low-stock reader](../backend/app/services/inventory_low_stock.py).
- [MVP authentication boundary](identity-admin-invocation-design.md).
- [Milestone roadmap](milestone-roadmap.md).
- [PostgreSQL 16 advisory locks](https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS).
- [PostgreSQL 16 READ COMMITTED](https://www.postgresql.org/docs/16/transaction-iso.html#XACT-READ-COMMITTED).
- [PostgreSQL 16 uniqueness](https://www.postgresql.org/docs/16/ddl-constraints.html#DDL-CONSTRAINTS-UNIQUE-CONSTRAINTS).
