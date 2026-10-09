# Internal inventory threshold update — design proposal

Status: **Proposed; four decisions below require explicit team approval before
implementation.** Prepared October 9, 2026 against main `d11c13b`.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Retain the roadmap's parallel M3 inventory label and existing feature order.

This is a possible next internal policy slice, not a newly imposed prerequisite
for the already verified backend. Deferred frontend/agent acceptance stays
deferred. Nothing in this document implements or authorizes a write, migration,
development command, Cognito integration or milestone closure.

## 1. Existing behavior and reason for the proposal

The [initial configuration contract](inventory-threshold-configuration-contract.md)
already supports policy creation, new-key same-value `unchanged` evidence and
original-result replay. A different requested quantity is rejected as
`threshold_already_configured`. There is no update service or HTTP writer.

Current [policy](../backend/app/models/inventory_threshold.py) has no activity
flag or revision. [Commands](../backend/app/models/inventory_threshold_command.py)
permit only version 1 / `initial_configuration`;
[audit events](../backend/app/models/inventory_threshold_configuration_event.py)
permit only `created` and `unchanged`. Changed-value evidence cannot be
represented by the current constraints. A second service alone is insufficient.

The [backend checkpoint](inventory-backend-checkpoint.md) lists active-policy
changes as separate scope. This proposal makes that next scope reviewable without
changing stock calculations or taking over teammate consumers.

## 2. Four decisions requested

| Decision | Recommended policy |
| --- | --- |
| Update semantics | Existing policy for an **active ingredient** only; preserve its ID and exact canonical unit. No upsert, deletion, unit conversion or stock change. |
| Concurrency | Explicit expected policy ID and revision; reject stale reviews even for same-value requests. A successful changed value increments revision once; a new-key same-value success records `unchanged` without incrementing. |
| Durable intent and replay | Reuse the restaurant-scoped key namespace and two-phase registry/execution pattern; expected state is fingerprinted. Matching successful retry returns original evidence after current actor authorization, without reapplying the policy or requiring the old revision still be current. |
| Evidence and compatibility | Approve an additive revision/command/audit extension, preserving historical initial commands/events/fingerprints and replay. Changed updates require exact previous/new quantity and revision evidence. |

Last-writer-wins is not recommended: serialization prevents simultaneous writes,
but does not prove an operator reviewed the current policy. Expected quantity
alone is smaller yet cannot detect `A → B → A` changes. Expected revision detects
that case without introducing stock or frontend dependencies.

## 3. Internal request and result

Proposed request:

- `ingredient_id`: strict positive Int32.
- `expected_threshold_id`: strict positive Int32 identifying the reviewed policy.
- `expected_revision`: strict positive Int32 from a trusted scoped policy lookup.
- `threshold_quantity`: desired finite Decimal exactly representable at scale
  four, using the existing quantity parser; nonnegative and below `100000000`.
  Insignificant extra Decimal zeros remain valid; zero stays configured. No rounding.
- `unit`: the exact existing valid canonical unit; no automatic conversion.
- `idempotency_key`: stable UUID reused unchanged after an uncertain result.

Restaurant and actor IDs come separately from trusted internal caller context.
Revalidate requests, including validation-bypass objects, as the current service
does. No client role, identity, quantity default or guessed revision is trusted.

The caller obtains policy ID/revision/current quantity/unit through a short-lived
internal scoped lookup in its authorized runtime, then closes that Session before
calling the writer with a fresh Session. Do not infer revisions from the low-stock
response or the greatest event ID, reuse the lookup Session for writing, or add a
public endpoint merely to supply the token. The internal lookup is not Cognito auth.

Proposed successful result records command/event/policy IDs, scope and actor,
key, original previous/new quantity and revision, exact unit, outcome
`updated | unchanged`, and original aware timestamps. It describes the historical
successful command, not necessarily the current policy after later commands.

## 4. Eligibility and unchanged inventory boundary

Reuse current active, same-restaurant `owner` / `manager` actor checks in both
registration and execution/replay. Staff, inactive, foreign and unknown actors
are rejected. Retry keys are not authorization credentials.

A fresh update requires an existing same-restaurant policy and active ingredient.
Missing policy fails; it does not create one. Validate current stored quantity,
revision, identity and exact unit before changing anything. Unit drift or corrupt
evidence fails safely, without repairing or converting records.

No balance or initialized ledger is required. Updating a threshold must not change
inventory, movements, stock timestamps, orders, prices, recipes or ingredient
activity. Inactivation preserves the policy and audit; it prevents fresh updates.
Reactivation makes the preserved policy eligible for reads and future reviewed
updates. A historical matching retry can return original evidence after ingredient
inactivation or a later policy update, subject to current actor eligibility; it
does not perform a fresh write or reactivate anything.

## 5. Durable intent and exact retry outcomes

Retain T1 durable command admission followed by T2 atomic policy/evidence
execution. Include kind/version, scope, actor, ingredient, expected policy ID,
expected revision, desired quantity and exact unit in the canonical fingerprint.
Keep the old initial-configuration fingerprint algorithm unchanged.

| Case | Proposed outcome |
| --- | --- |
| Fresh matching review; different desired quantity | Update the same policy row, increment revision and append one `updated` event atomically. |
| Fresh matching review; same desired quantity | Append one `unchanged` event; preserve every policy field and revision. |
| Same key and identical input after success | Authorize actor and validate original command/event, then return original result; no new event or policy rewrite. |
| Same key with changed expected state, quantity, unit, ingredient or actor | `idempotency_conflict`; do not disclose or rewrite foreign evidence. |
| Same key belongs to initial configuration / another recognized command kind | `idempotency_conflict`, not misclassified corrupt evidence. |
| Different key after a successful change, carrying the old revision | `threshold_review_changed`; no success event or policy change. |
| Different key after a fresh review of current state | Independent command evaluated normally, including auditable same-value success. |
| T1 admitted, T2 rejected or rolled back | Keep immutable admitted intent; no successful audit or policy mutation. Matching retries evaluate that same command. |
| Lost response / uncertain commit | Retry the same actor/input/key; report commit uncertainty by phase as the existing service does. Never infer rollback or submit a changed command under the old key. |

Execution must look for committed success **before** requiring the expected
revision to match the current policy. Otherwise a legitimate retry after another
update would incorrectly fail or undo the later policy.

For a stale unsuccessful command, reread current policy and submit newly reviewed
input under a **new key**. The old key remains reserved. No small service-level
retry-count limit, automatic key replacement, audit pruning or hidden write retry
is introduced.

## 6. Locking and concurrency

Preserve the writer's fresh engine-bound PostgreSQL READ COMMITTED requirement.
Reuse actor SHARE locking and the existing per-restaurant/key advisory-lock
namespace, including serialization across initial and update command kinds.
Do not introduce a separate lock namespace that permits one key two meanings.

In T2, take the ingredient FOR UPDATE lock before the policy FOR UPDATE lock,
following the existing initial-writer ingredient-first ordering. Retain all
relevant locks through commit. Recheck stored state and expected ID/revision
under those locks; initial creation and new update must remain compatible.

Two different-key changed updates reviewed at revision R cannot both succeed:
the winner commits R+1 and one event; the loser observes changed revision and
rejects without a policy change or successful audit. Its admitted T1 command
may remain, as required by durable intent; this is not partial successful execution.

Two same-value commands with distinct keys and a still-current revision may each
record an `unchanged` event. They do not change the policy. Same-key concurrent
requests return one original successful event. Rollback of a failed changed update
preserves revision and quantity so a waiting valid command can proceed normally.

All supported writers must cooperate with this locking/version protocol. Do not
claim it prevents arbitrary privileged SQL edits or gives a physical-stock guarantee.

## 7. Proposed persistence extension — not implemented

A later implementation plan must confirm the minimum additive migration and
model/validator/query changes:

- Add a positive, non-null policy revision with a clearly documented revision-1
  baseline for existing rows. Preserve IDs, quantities and units; do not pretend
  the migration reconstructs unrecorded historical edits.
- Extend the existing immutable command registry for a distinct update kind and
  expected policy ID/revision snapshots. Initial command semantics stay compatible;
  new update-only expected-state fields remain null for initial commands. Register
  admissible intent without making
  a missing target policy impossible to record and reject.
- Extend append-only events for `updated`, with exact previous/new quantity and
  previous/new revision snapshots. Changed success requires new revision =
  previous revision + 1; unchanged keeps both revisions equal. Newly created
  policies start at revision 1, with no previous revision in their creation event.
  New initial-service same-value events snapshot the current revision on both
  sides without incrementing; preserve the existing initial request/result shape.
- Preserve old event meaning. Historical initial events need explicit legacy
  compatibility for newly added revision evidence, rather than fabricated
  history. New events must carry the required revision snapshots under the
  approved constraints.
- Keep restaurant/ingredient/actor/policy/command FKs, key uniqueness, one event
  per command and existing command/event immutability protections.
- Adapt initial validators/projections deliberately: added columns and valid
  update-kind records must not break old replay or be silently dropped as corrupt.
  New-kind binding violations remain safe conflicts; malformed evidence remains
  an integrity error.
- Reject revision exhaustion for a changed update requiring an increment; never
  wrap or reset the counter. Same-value success and historical replay remain
  possible at the maximum revision.

No separate command registry or replacement audit store is proposed. Exact DDL,
upgrade/downgrade preservation and parity tests need review before implementation.
Do not edit old migrations or apply development migrations from this proposal.

## 8. Proposed errors and future verification

Internal errors should preserve current sanitized actor, scope, input, evidence,
session, retry-required and phase-specific commit-uncertainty behavior.
New outcomes include missing policy, changed reviewed ID/revision and revision
exhaustion. These are proposed domain outcomes, not implemented HTTP status codes.

Future tests must cover successful changed update and unchanged success; exact
old/new audit; zero/bounds/unit validation; absent policy; inactive rejection and
preservation/reactivation; unchanged stock/order/recipe records and timestamps;
cross-kind key conflicts in both directions; matching/lost-response retries after
later changes; current actor revocation; durable rejected/stale command binding;
`A → B → A` stale review; deterministic competing keys; same-key concurrency;
failure/rollback at policy/event/commit boundaries; revision overflow and corrupt
history; initial-service compatibility; migration/metadata parity and legacy
event preservation. Database execution must use an explicitly owned migrated
scratch database, never ordinary development data.

## 9. Review and next task

Explorer confirmed the initial-only source limits and reusable actor/unit/key/audit
patterns. Astra reviewed the proposed scope and decision set before drafting.
Final Astra source/documentation review found no blockers after the compatibility
clarifications above. **103 existing database-free threshold schema, service,
model and offline-migration tests passed**, with zero failures/errors/skips and
no warnings. Database URL variables were unset. These verify the unchanged
initial-configuration foundation, not the proposed update capability. No
PostgreSQL or full backend suite was run for this documentation-only task. Source
links and whitespace checks passed; Astra itself did not execute tests.

The next task is **team review of the four decisions in section 2**. Only after
explicit approval should a bounded implementation plan, additive migration and
targeted tests be prepared. No update command or real threshold change is
authorized now. Public writers/Cognito, deletion/unconfiguration, unit changes,
completed-order reversal, frontend/agent edits and milestone closure remain out
of scope. Protected progress and presentation files remain untouched.

## Source references

- [Initial configuration design](inventory-threshold-configuration-design.md).
- [Initial request/result schemas](../backend/app/schemas/inventory_threshold_configuration.py).
- [Initial service and replay](../backend/app/services/inventory_threshold_configuration.py).
- [Current SQL and lock namespace](../backend/app/repositories/inventory_threshold_configuration.py).
- [Existing PostgreSQL behavior tests](../backend/tests/test_inventory_threshold_configuration_postgres.py).
- [Approved low-stock read semantics](inventory-low-stock-api-contract.md).
- [Public-write and MVP admin boundary](identity-admin-invocation-design.md).
