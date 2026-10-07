# Internal inventory threshold configuration proposal

**Status: proposed for team review; configuration behavior is not implemented or approved by this document.**

Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Retain the roadmap's
M3 inventory designation alongside the team's M2A working label.
Source checkpoint: `4a5773e`, after the agent stock-tool merge.

## 1. Existing guarantees and remaining decision

The approved low-stock policy remains unchanged:

- A known saved quantity is low stock when it is **less than or equal to** an
  explicitly configured threshold, using exact compatible units.
- Unknown stock and absent policy are distinct states. No policy means
  unconfigured; it never implies a zero cutoff.
- Assessment is read-only and does not certify stock freshness or reconciliation.

Implemented foundations include `InventoryThreshold`, migration
`66026180a7bf`, the calculator/scoped reader, and
`GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock`.
There is no implemented threshold configuration service or public writer.

The local development database was separately upgraded and verified at
`66026180a7bf`: 15 application tables, all 21 original records preserved, and six
new tables empty. A real FastAPI/PostgreSQL TestClient smoke returned the three
saved quantities `5000.0000`, `3000.0000`, and `2000.0000`, each with
`unconfigured` status. Schema, rows and sequence states were unchanged by that
smoke. The existing HTTP regression file passed **30 tests**, with two dependency
deprecation warnings. This is backend runtime evidence, not browser acceptance
or proof of configured threshold boundary behavior in development.

This proposal creates documentation only. It does not authorize setting real
threshold values, modifying stock, adding an endpoint, or changing authentication.

## 2. Smallest proposed implementation slice

Create an **initial** explicit threshold for one ingredient through a trusted
internal call. Reuse the existing threshold table and backend schema/service/
repository structure; no new layers or migration are needed for this proposal.

Proposed outcomes:

| Current policy | Requested policy | Outcome |
| --- | --- | --- |
| Absent | Valid explicit quantity and matching unit | Insert one row; return `created` after commit. |
| Present and structurally valid | Same exact numeric quantity and unit | Return `unchanged` after transaction completion; no write. |
| Present and structurally valid | Different quantity | `threshold_already_configured`; no replacement. |
| Present but malformed, foreign-scoped or stale-unit | Any request | Safe consistency failure; no repair or successful match. |

A missing inventory balance does not block configuration. Do not create a balance
or initialize a stock ledger as a side effect. No cutoff is inferred from current
stock, a forecast, a recipe, an LLM or a demo fixture.

**Separate approval item:** allow configuration for an inactive ingredient.
This is compatible with the reader: it continues to return `inactive` and excludes
the ingredient from active alerts. Its saved policy could apply after a later
activation. Do not infer that this write policy is already approved.

Updates, replacement, unconfiguration/deletion, bulk configuration and policy
history are outside this first slice. A different desired quantity requires a
later explicitly approved update contract.

## 3. Trusted caller and actor eligibility

Restaurant and actor IDs are separate trusted invocation context, never request
body authority. The request supplies only the target ingredient, desired threshold
quantity and explicit unit. Validate positive Int32 identifiers before SQL.

Inside the transaction, load and lock the current PostgreSQL User record. Require:

- User exists and `is_active` is true.
- User belongs to the selected restaurant.
- Current database role is exactly `owner` or `manager`, following existing
  internal inventory services.

Perform these checks before returning either `created` or `unchanged`. A
previously eligible actor receives no privilege merely because a policy matches.

These checks validate the internally supplied actor's current eligibility; they
**do not authenticate the caller**. Do not expose this function through an
untrusted script, HTTP route or agent tool that accepts arbitrary actor context.
Do not designate a production administrator or introduce a provisioning process.

Amazon Cognito remains the approved authentication provider. PostgreSQL remains
authoritative for roles, restaurant membership and authorization. Public writes
remain blocked for rollout until authentication and authorization are implemented,
tested and approved. No Cognito/AWS work belongs to this slice.

## 4. Exact quantity, unit and existing-state validation

Revalidate request fields in the transaction service, including objects produced
through validation bypasses. Reuse existing exact quantity conventions:

- Finite Decimal or explicitly validated plain decimal text; no floats, booleans,
  exponent-form text or implicit numeric coercion.
- `0 <= threshold_quantity < 100000000`, exactly representable at four decimal
  places in `Numeric(12, 4)`. Never round a different value to fit. Insignificant
  trailing zeros do not change numeric equality; plain text follows a strict
  at-most-four-fractional-place grammar.
- Explicit zero is a configured threshold, distinct from no policy.
- Unit is a nonblank string of at most 50 characters, compared exactly with the
  locked ingredient's current unit. No trimming, case folding or conversion.

Validate the locked ingredient unit itself as a nonblank bounded string, even
when no policy exists. A malformed stored ingredient unit is a consistency
failure, not an ordinary request `unit_mismatch`; never create a policy against it.

The ingredient must belong to the selected restaurant. Return the same
`ingredient_not_found` outcome for a missing or foreign ingredient; do not expose
another restaurant's records.

Inspect existing policies by ingredient identity, including any malformed
foreign-owned row. Verify at most one policy, correct scope, required exact
quantity, nonblank bounded unit and current-unit agreement before deciding
whether it matches. Existing corruption or stale units must not be hidden by
`unchanged`, inactive status or a normal different-value conflict.

A request unit that differs from a valid current ingredient unit is
`unit_mismatch`. This is different from an inconsistent stored policy.

## 5. Transaction and locking proposal

Follow existing internal writer requirements: a fresh, clean, engine-bound
PostgreSQL Session with no caller-owned transaction, READ COMMITTED isolation and
DBAPI autocommit disabled. The service owns one transaction; reject unsuitable
sessions rather than consuming pending caller work.

Acquire and hold these locks through transaction completion:

1. Actor row with `FOR SHARE`, matching the existing actor helper; recheck current
   role, activity and restaurant membership under the lock.
2. Ingredient row with `FOR UPDATE`; verify scope and exact current unit.
3. Any existing threshold row with `FOR SHARE`, including rows found through the
   ingredient identity check; validate before matching or returning a conflict.

For an absent policy, the ingredient lock serializes cooperating configurators
for that ingredient; the database unique constraint remains the final guard.
Existing-row locking also prevents a direct quantity/unit update from changing
that row during the inspected transaction. Do not rely solely on the parent lock
for existing-row stability.

Two eligible actors requesting the same initial value must result in one created
row and one `unchanged` result. Different values must yield one created row and
one conflict. Recheck after acquiring locks; never insert based on a stale
pre-lock absence check. Unexpected unique-constraint failures are not success:
roll back the attempted transaction and return a safe conflict/failure.

This slice does not claim a stock operation key, lock/update balances, reconcile
stock or create inventory movements. Keep actor-before-ingredient ordering
compatible with existing stock writers; test shared-ingredient contention.

Return success only after transaction completion. Ordinary validation/persistence
failures must roll back the attempted write. A connection failure during commit
can leave the outcome uncertain; do not promise that every failed response means
nothing committed. Do not automatically repair, delete or retry a write.
PostgreSQL sequences can advance on failed inserts; no gap-free ID guarantee is
made.

## 6. Matching calls and lost-response recovery

These semantics are **state convergence, not durable historical replay**.
The existing table stores only ID, restaurant ID, ingredient ID, quantity and unit.
It has no actor, timestamp, version, request fingerprint or idempotency key.

- A matching call by a currently eligible actor returns the current policy with
  `unchanged`; it neither writes again nor claims to be the original execution.
- After a lost successful response, the same desired policy can return
  `unchanged`. It does not reproduce the original `created` outcome.
- Another currently eligible owner/manager may receive the same `unchanged`
  result. This does not prove that this actor configured the policy.
- A different requested quantity conflicts. This contract has no request key and
  makes no same-key/different-input promise.
- A changed ingredient unit or corrupt stored policy fails validation rather
  than being treated as a safe retry.
- Historical deletion/recreation and outside changes cannot be distinguished
  using this schema. Do not promise exactly-once execution across them.

Propose a result with threshold ID, restaurant ID, ingredient ID, exact quantity,
unit, and `created`/`unchanged` outcome. Keep quantity as Decimal internally and
serialize it as an exact four-decimal string in JSON. No fabricated actor/time/
audit fields.

## 7. Proposed internal error outcomes

These names are design proposals, not implemented public HTTP mappings.

| Condition | Proposed outcome |
| --- | --- |
| Invalid representation, bounds or extra request fields | Strict validation failure before writing. |
| Missing, inactive, foreign-restaurant or ineligible-role actor | `actor_not_eligible`. |
| Missing or foreign ingredient | `ingredient_not_found`. |
| Supplied unit differs from current ingredient unit | `unit_mismatch`. |
| Existing policy has a different valid quantity | `threshold_already_configured`. |
| Malformed stored ingredient unit, or duplicate, foreign-scoped, invalid-quantity or stale-unit policy | `threshold_state_inconsistent`. |
| Unsuitable session, isolation or autocommit | Existing-style safe transaction precondition rejection. |
| Persistence/commit failure | Safe failure; uncertain commit is explicitly distinguished operationally, never assumed rolled back. |

Do not return stored foreign records, SQL, connection details, credentials or
tracebacks. Safe diagnostics may record error class/code and explicitly selected
internal identifiers; operational logs do not become durable business audit proof.

## 8. Persistence and audit decision

**No schema change is required for the proposed create-only, state-convergent
slice.** Approval must explicitly accept its limited attribution/retry guarantees.
It cannot prove who configured a threshold, when, or which historical request won.

If the team requires durable actor/time/retry-key evidence before any threshold
write, stop implementation and approve a separate minimal persistence design
first. Do not silently add history tables or claim ephemeral logs meet that
requirement. Do not reuse `inventory_operations`: its constrained kinds describe
stock operations, while threshold configuration changes no stock.

This decision is independent of the already-approved auditable identity
provisioning architecture. No production SSH host, two-person approval system,
AWS resources or production recovery infrastructure is introduced here.

## 9. Future verification plan

These tests have **not** been implemented or run for a configuration writer:

- Exact quantity bounds, explicit zero, fractional precision, forbidden coercions,
  unit mismatch and revalidation of bypassed request objects.
- Initial creation, same-value no-write convergence, different-value conflict,
  matching call by another eligible actor and lost/uncertain-response recovery.
- Actor inactivity, role/membership changes before lock acquisition and foreign
  ingredient rejection; all checks also apply to matching calls.
- Missing balance, inactive ingredient under the separately approved policy,
  malformed stored ingredient unit even without policy, corrupt/duplicate/foreign
  policy and stale unit.
- Same-value and different-value concurrent requests from different actors,
  ingredient-unit changes, and contention with an existing stock writer.
- Actor deactivation after the actor SHARE lock must wait for transaction
  completion; a direct update of an inspected threshold must wait while its
  SHARE lock is held.
- Forced insert failure/rollback and commit uncertainty without automatic repair.
- Unchanged balances, stock timestamps, movements, operations, order data and
  attribution; no implicit initialization or reservation.
- Real reader integration: configured values yield approved inclusive low-stock
  results, while unconfigured/unknown/inactive states remain distinct.

Use owned isolated PostgreSQL databases for write/concurrency tests. Do not set
demonstration thresholds in the preserved development database merely to make a
screenshot or test pass. Database-free validation comes first, followed by the
existing PostgreSQL integration pattern and broader backend verification.

## 10. Team approval and implementation handoff

Review and explicitly accept or revise:

1. First slice creates initial policies only; it never replaces/removes a policy.
2. Active PostgreSQL owner/manager eligibility uses trusted internal actor context.
3. Matching existing values mean state convergence, without durable actor/time/key
   evidence; decide whether that limitation is acceptable before implementation.
4. Decide whether inactive ingredients may receive an initial policy.

**Single next backend task after approval:** add the bounded internal request/
result representations and their database-free validation tests. Transaction
implementation follows as a separate task. No real policy values are approved by
this document; public exposure, frontend controls and agent writes stay separate.

## References

- [Approved low-stock semantics](inventory-low-stock-design.md) — its proposal
  header is historical; explicit team approval and merged code supersede it.
- [Implemented low-stock HTTP contract](inventory-low-stock-api-contract.md).
- [Threshold model](../backend/app/models/inventory_threshold.py).
- [Threshold migration](../backend/alembic/versions/66026180a7bf_add_inventory_thresholds.py).
- [Threshold model tests](../backend/tests/test_inventory_threshold_models.py).
- [Existing actor/ingredient locks](../backend/app/repositories/inventory_opening.py).
- [Internal stock transaction conventions](../backend/app/services/inventory_adjustment.py).
- [Low-stock reader](../backend/app/services/inventory_low_stock.py).
- [MVP authentication boundary](identity-admin-invocation-design.md).
- [Milestone roadmap](milestone-roadmap.md).
