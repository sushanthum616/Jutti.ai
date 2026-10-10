# Internal inventory threshold configuration execution contract

Status: **implemented and verified internal initial-configuration slice**.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Overall milestone
completion and frontend/agent acceptance remain separate.

Implementation: `062882616f2994996da3bd1e862c310a9e6835cc`, merged in
[PR #89](https://github.com/sushanthum616/RestroPilot/pull/89).
Reviewed application checkpoint: `a5e2392`.
The [design](inventory-threshold-configuration-design.md) records the planning
history; its implementation-pending header predates the explicit implementation
approval and merged code. This document describes the actual execution contract.

## 1. Scope and runtime prerequisites

The internal service configures an initial threshold for one ingredient, records
durable intent and successful audit evidence, and replays committed results.
It does not replace/delete policy, change ingredient activity, initialize stock,
restore/deduct inventory, move stock or transition orders.

There is **no public threshold-write HTTP route or HTTP error mapping**. This is
not authentication: trusted internal actor context is required. Cognito/AWS,
public authorization rollout, frontend controls and agent writes remain outside
this slice. Existing public-write rollout gates are unchanged.

The target PostgreSQL database must include migration `9eaf31c8d742`, whose parent
is `66026180a7bf`. It adds two evidence tables, a supporting policy identity key
and row immutability guards. Application metadata now registers 17 tables.
The migration contains no business-row backfill, seeding or automatic policy values.

The **verified local development checkpoint**, as of October 7, 2026, is
`9eaf31c8d742 (head)`. The [migration verification handoff](inventory-threshold-migration-verification.md)
records the approved private backup, isolated restore/rehearsal and gated
upgrade: all 21 original records and 15 existing sequence states were preserved;
the evidence tables were empty at that migration checkpoint. The subsequent
[approved synthetic configuration/replay verification](inventory-threshold-demo-verification.md)
retained one Rice threshold plus one command and one event (24 application rows),
with original records preserved. Earlier implementation verification at
`66026180a7bf` in section 9 is historical. Other databases require their own
runtime checks; a source migration file does not establish readiness. This
documentation update changes no database state and authorizes no further writes.

## 2. Internal interface and representations

Entry point:

```python
configure_inventory_threshold(session, restaurant_id, recorded_by_user_id, request)
```

Restaurant and actor IDs are trusted invocation context, separate from the request.
Identifiers are strict positive Int32 values. The request is an
`InventoryThresholdConfigurationRequest` or a mapping of its fields:

| Request field | Supported representation |
| --- | --- |
| `ingredient_id` | Strict positive Int32. |
| `idempotency_key` | Stable UUID object or canonical hyphenated UUID text, case-insensitive. |
| `threshold_quantity` | Finite Decimal or strict nonnegative ASCII decimal text, exact at scale four. |
| `unit` | Nonblank string, 1–50 characters, retained exactly. |

Quantity range is `0 <= value < 100000000`. Plain text accepts up to eight integer
digits, no leading zeros except zero itself, and at most four fractional digits.
No float/bool coercion, exponent-form text, signs in text, whitespace or rounding.
Decimal inputs with extra insignificant trailing zeros can be accepted, including
`Decimal("10.00000")`; values with nonzero excess fractional precision fail.
Decimal signed zero and numerically equivalent inputs canonicalize to the same
four-place fingerprint value. Explicit zero differs from absence of a policy.
Units receive no trimming, case folding or conversion.

The request is frozen and forbids extras. The service rebuilds/revalidates raw
model or mapping fields, including bypassed copies and attached unexpected fields,
before session access. Invalid representations raise validation errors rather
than a public HTTP response or durable registration.

`InventoryThresholdConfigurationResult` contains:

- Request identity/value: `ingredient_id`, `idempotency_key`,
  `threshold_quantity`, `unit`.
- Evidence/policy identity: `command_id`, `event_id`, `threshold_id`,
  `restaurant_id`, `recorded_by_user_id`.
- Original `outcome`: `created` or `unchanged`.
- `registered_at` and `configured_at`: stored aware datetimes, normalized to UTC.

Quantity remains Decimal internally and serializes to an exact four-place JSON
string. Result timestamps are constructed from native aware database datetimes;
no JSON request/response endpoint or general result-deserialization contract is
promised. Both timestamps use database `now()` for their respective original
transaction starts; neither establishes mutation or commit time. Success is returned only
after the execution transaction commits.

## 3. Actor eligibility and trust boundary

Both registration and execution/replay load the PostgreSQL actor under `FOR SHARE`.
Require the current User to exist, be active, belong to the selected restaurant,
and have role exactly `owner` or `manager`.

Eligibility is rechecked in the second transaction. Actor deactivation, lost
membership or role revocation can reject a retry even when successful evidence
exists. A previously eligible actor or known command key never grants authority.
Another actor using a key bound to the original actor conflicts after passing
current eligibility checks.

These checks establish eligibility of an internally supplied identity; they do
not prove who invoked the code. Do not derive authority from client actor IDs,
roles, restaurant membership, names/emails or an LLM suggestion. Cognito remains
the selected future authentication provider; PostgreSQL remains authoritative for
membership, role and authorization. No provisioning or production admin is assigned.

## 4. Two transactions and admitted-command lifecycle

The caller supplies a fresh, clean, engine-bound PostgreSQL Session with no active
caller transaction or pending ORM changes. Both phases independently require
READ COMMITTED isolation and DBAPI autocommit disabled. The service owns the two
transactions; it does not consume or commit unrelated caller work.

**T1 — registration:** authorize actor, acquire the advisory command-key lock,
then separately load any retained registry row. Independently validate the saved
canonical fields and recompute their fingerprint before comparing incoming input.
If absent, insert the complete command binding. Commit T1 before domain checks.

The binding includes restaurant, actor, requested ingredient ID, UUID key,
version/kind, canonical fingerprint, exact desired quantity/unit and registration
time. `requested_ingredient_id` deliberately has no ingredient FK: valid admitted
commands targeting missing/foreign/inactive ingredients must still bind their key
before execution rejection. Registration is not evidence of a policy change.

**T2 — execution or replay:** reauthorize actor, acquire the same key lock,
separately load/revalidate the binding and any successful event. Matching complete
success returns the original result. Without success, validate/lock current domain
state, create or retain the policy and insert one complete success event atomically.
Commit before returning. Missing binding during T2 is an integrity failure.

Malformed input and requests rejected by T1 eligibility checks create no new
registration; any retained prior history is preserved. Ingredient existence,
activity, unit agreement and policy conflicts are domain checks **after
registration**. T2 eligibility/domain rejection with confirmed rollback preserves
T1's committed binding and creates no new policy or successful audit. Uncertain
commit or rollback outcomes follow section 8. The same input can be
retried later; changing that registered input conflicts. Registration without
success is a valid retryable state, not partial successful history.

## 5. Fresh execution, activity and stock preservation

For a new execution without success evidence, lock the ingredient `FOR UPDATE`.
Require selected restaurant ownership and `is_active is True`. Missing and foreign
ingredients share `ingredient_not_found`; inactive ones yield `ingredient_inactive`.
Validate the current unit, then compare request unit exactly. Inspect all policies
for that ingredient, including foreign-scoped inconsistencies, under `FOR SHARE`.
Reject duplicates, invalid quantities, malformed/stale units or ownership errors.

| Current valid policy | Fresh command behavior |
| --- | --- |
| No row | Create policy and a `created` event; previous quantity/unit are both null. |
| Exact same quantity/unit | Preserve policy and record a new `unchanged` event with equal previous/new snapshots. |
| Different valid quantity | `threshold_already_configured`; no replacement or successful event. |

A different key is a distinct command even when its desired policy is identical.
It creates one audit event for that no-op, not another policy. Fresh inactive
commands are rejected even when they request an existing identical value.

The service does not deactivate/reactivate ingredients or provide an update API.
If activity is changed through a separately authorized mechanism, stored thresholds
remain preserved. When retained facts pass its integrity/unit checks, the existing
reader reports inactive ingredients as `inactive` with retained facts and excludes
them from numerical comparison/active alerts. Corrupt or stale-unit retained data
still fails the assessment; inactivity does not bypass validation. After
reactivation, a valid preserved policy becomes eligible again under existing unit/integrity checks. No automatic reset or unit reinterpretation occurs.

A missing inventory balance does not prevent configuration or initialize stock.
Balances, saved stock timestamps, ledger operations/movements, orders, prices and
attribution are untouched. The existing inclusive low-stock assessment remains
`quantity_on_hand <= threshold_quantity`; unknown stock and unconfigured policy
stay distinct. Configuration does not certify ledger reconciliation or freshness.

## 6. Idempotency and historical replay

Keys are restaurant-scoped and durably bound to version 1 initial-configuration
input, including actor and target ingredient. Fingerprinting preserves exact unit
text and canonicalizes equivalent numeric values; the key itself is not part of
the content fingerprint.

| Case | Actual behavior |
| --- | --- |
| Matching registered command with successful event | Original outcome, IDs, values and timestamps returned; no new policy or audit write. |
| Registered key with changed valid input/actor/ingredient | `idempotency_conflict`, including after a prior domain rejection. |
| Lost response after success | Same actor/input/key resolves to original evidence. |
| Registered key without success | Reauthorize and attempt the same bound execution; no duplicate registration. |
| New key, same current policy | Separate audited `unchanged` success, subject to fresh activity/unit checks. |
| Historical replay after ingredient inactivity, unit change or later policy mutation | Original result; no historical restoration or claim about current policy. |
| Current actor is no longer eligible | Reject before disclosing/replaying evidence. |
| Present but malformed binding/event | `threshold_command_inconsistent`, never guessed replay or repair. |

History is validated against its own canonical command, scoped identities and
outcome snapshots. Replay occurs before ingredient/policy reads and does not need
current activity, current unit or policy value to match the old result. A historical
`created` replay stays `created`; it is not relabeled `unchanged`.

There is no retry-count cutoff, automatic retry loop, TTL, key reuse or automatic
history pruning. Transient failures may be retried through a fresh authorized
session with the **same** actor/input/key. Public rate limiting is later scope.
Normal operation assumes retained history: privileged deletion of an entire key
binding cannot be detected and would look like a fresh key.

## 7. Audit, database guards and concurrency

`inventory_threshold_commands` stores immutable admitted intent.
`inventory_threshold_configuration_events` stores successful actor, ingredient,
policy, previous/new quantity/unit, outcome and original execution transaction
start timestamp, linked to its immutable command/key. Registration time belongs
to the original T1 transaction and configuration time to the successful T2
transaction. Both use database `now()`, potentially before lock waits; neither
proves when the mutation or commit occurred.

Database guards include unique restaurant/key bindings, unique event per command,
scoped actor/command/ingredient/policy FKs, restrictive parent deletion, exact
Numeric types and explicit null-safe outcome checks. `created` requires both
previous fields null; `unchanged` requires both present and equal to the new fields.
Normal UPDATE/DELETE of either evidence table is rejected by row triggers with
SQLSTATE `55000`. Privileged administrator tampering and TRUNCATE are outside
that guarantee. No normal service prunes or edits either history table.

Each phase follows actor SHARE → transaction-scoped advisory key → registry lookup.
Fresh T2 continues ingredient UPDATE → existing policy SHARE. Key hashing uses a
fixed namespace, restaurant and canonical UUID, excluding actor/ingredient/input
so changed-input requests serialize together. Advisory locking is cooperative;
hash collisions only add contention. SQL constraints remain final integrity guards.

The registry SELECT is a separate statement **after lock acquisition**, allowing
a fresh READ COMMITTED snapshot after waiting. Compatible same-key callers produce
at most one policy creation and one successful event with identical original
results. Different keys for one ingredient serialize: same values can produce
`created` plus audited `unchanged`; different values yield one creation and one
create-only conflict. Binding for the rejected command remains.

Held-lock PostgreSQL tests demonstrate that actor deactivation, ingredient
activity/unit updates and direct policy updates wait for the applicable locks.
Locks protect the operation through transaction completion; they do not prohibit
later authorized changes. Reverse-order direct writers can still cause deadlocks;
those are surfaced safely, not handled by changing keys or uncontrolled retries.

## 8. Errors, phases and uncertain outcomes

`InventoryThresholdConfigurationError` has a sanitized `.code`, optional `.phase`
and a message equal to the code. Phase is `registration` or `execution` on
transaction/persistence errors; domain errors do not promise a populated phase.
No HTTP status mapping is implemented.

| Outcome | Actual internal code |
| --- | --- |
| Ineligible current actor | `actor_not_eligible`. |
| Missing/foreign fresh target | `ingredient_not_found`. |
| Inactive fresh target | `ingredient_inactive`. |
| Valid current unit differs from request | `unit_mismatch`. |
| Different valid existing threshold | `threshold_already_configured`. |
| Registered key differs from valid incoming content | `idempotency_conflict`. |
| Corrupt current policy/ingredient unit | `threshold_state_inconsistent`. |
| Invalid retained command or successful event | `threshold_command_inconsistent`. |
| Existing caller transaction/pending work | `fresh_session_required`. |
| Connection-bound or otherwise non-Engine session | `engine_bound_session_required`. |
| Non-PostgreSQL engine | `postgresql_required`. |
| Wrong isolation or DBAPI autocommit | `read_committed_transaction_required`. |
| Serialization/deadlock/lock-timeout SQLSTATE 40001, 40P01 or 55P03 during phase work | `transaction_retry_required`. |
| Other DBAPI phase failure or rollback failure | `database_error`. |
| Exception during either commit | `commit_outcome_unknown`, with the affected phase. |

Request representation errors occur before SQL and retain their validation failure;
they are not automatically wrapped as one of these domain codes.
Fresh activity rejection precedes current-unit validation. The registry
fingerprint is validated against its own input before incoming-key conflict
classification. Event integrity is checked before replay; a changed-input
registry conflict can occur before the event is read.

A commit exception does not establish whether registration or success committed.
T2 never starts after a failed/uncertain T1 commit. Close the failed session and
resolve through a fresh authorized invocation using the same key/input. A T2
failure rolls back its attempted policy/event when rollback is established; T1 may
already be durable. Do not describe every failed response as zero database writes.
PostgreSQL sequences may advance despite rollback; gap-free IDs are not promised.
The contract promises no stored rows, SQL, credentials or traceback in its sanitized
service error messages; do not log original exception details casually.

## 9. Verification evidence and reproducibility boundary

Verified for implementation commit `0628826`:

- **269 targeted tests passed** in an owned migrated PostgreSQL scratch database.
- **4,114 full backend tests passed**, zero failures/errors/skips, two existing
  dependency deprecation warnings.
- **3 focused parent-reference assertions passed** after a final test-precision
  correction; production code and migration were unchanged.
- Astra final implementation review found no blockers. Its constraint and
  deterministic-contention recommendations were incorporated.
- Each owned scratch database was deleted; development schema, original row
  fingerprints and sequence states remained unchanged at `66026180a7bf`.

At the original execution-contract documentation checkpoint, the temporary
local `/tmp` reports from that implementation run were no longer available.
Those local results are historical verification, not database tests rerun by this
update. Persistent merged-PR evidence:

- [Backend PostgreSQL CI](https://github.com/sushanthum616/RestroPilot/actions/runs/37691889648)
  succeeded; its report gate states **all 4,114 reported tests passed; no skips**.
- Agent, ML and frontend CI also passed on PR #89. Those checks do not establish
  public threshold integration or overall team milestone completion.

The original execution-contract documentation checkpoint reran **103 database-free
schema/service/metadata/offline-migration tests**, all passing. Source links,
interface fields and document formatting were checked. No PostgreSQL or full-suite run was performed for this
documentation-only change. These counts do not replace the earlier integration
evidence.

Actual coverage is in the schema/service/model/migration files and
[test_inventory_threshold_configuration_postgres.py](../backend/tests/test_inventory_threshold_configuration_postgres.py).
It includes original replay, changed input, post-rejection binding, inactive/
reactivation, corrupt history, commit uncertainty, SQL constraints/immutability,
owned rollback-only migration cycles and deterministic observed lock waiters.

For future writer verification, follow the existing PostgreSQL test convention:
`RESTROPILOT_TEST_DATABASE_URL` must identify an explicitly owned, initially empty,
migrated loopback database named `restropilot_seed_test_*`, with no URL routing
overrides and verified effective peer. The fixture writes synthetic data and
cleans it, disabling only the two named evidence triggers during guarded cleanup
and restoring them transactionally. Never point it at development/shared data.
The historical migration tests invoke revisions on their owned connection;
`alembic/env.py` does not consume `Config.attributes['connection']`.

Missing PostgreSQL test opt-in causes skips; skips do not verify database behavior.
Do not claim integration from database-free tests alone. Neither this contract nor
its examples authorize creating a database, applying development migrations or
setting real threshold values.

## 10. Safe handoff and remaining work

The local runtime migration prerequisite is now verified as recorded in the
[migration handoff](inventory-threshold-migration-verification.md). The implemented
internal contract remains: initial configuration,
durable key binding, complete successful audit, original-result replay, guarded
actor/activity/unit checks, and inventory-preserving behavior.

Remaining separate work includes active-policy updates, deletion/unconfiguration,
public authentication/authorization and writer endpoints, frontend controls and
agent write tools. Keep the already implemented read API's own consumer acceptance
separate. No prediction-derived cutoff or automatic purchase is introduced.

New takeaway ML source keys are not PostgreSQL restaurant/menu/ingredient IDs;
[its handoff](ml-takeaway-backend-handoff.md) changes no database or threshold policy.
Do not reuse synthetic identity mappings or infer operational threshold quantities
from that research dataset.

**Single recommended next backend task:** prepare the configured low-stock read
handoff for frontend and agent owners using the linked synthetic verification.
The approved initial command and matching retry have completed; no additional
threshold values, keys or writer invocations are authorized by this documentation
update. Consumer/browser acceptance and overall milestone completion remain separate.

## Source references

- [Approved design and history](inventory-threshold-configuration-design.md).
- [Internal service](../backend/app/services/inventory_threshold_configuration.py).
- [Repository and lock ordering](../backend/app/repositories/inventory_threshold_configuration.py).
- [Request/result representations](../backend/app/schemas/inventory_threshold_configuration.py).
- [Command registry model](../backend/app/models/inventory_threshold_command.py).
- [Successful audit model](../backend/app/models/inventory_threshold_configuration_event.py).
- [Additive migration](../backend/alembic/versions/9eaf31c8d742_add_threshold_command_audit.py).
- [Schema tests](../backend/tests/test_inventory_threshold_configuration_schemas.py).
- [Service tests](../backend/tests/test_inventory_threshold_configuration_service.py).
- [Metadata tests](../backend/tests/test_inventory_threshold_configuration_models.py).
- [Migration tests](../backend/tests/test_inventory_threshold_configuration_migration.py).
- [Existing low-stock read contract](inventory-low-stock-api-contract.md).
- [Authentication boundary](identity-admin-invocation-design.md).
