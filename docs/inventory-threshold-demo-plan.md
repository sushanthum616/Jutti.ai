# Synthetic initial inventory threshold proposal

**Status: explicitly approved and executed locally; creation and matching replay verified.**
See the [verification record](inventory-threshold-demo-verification.md).
The procedure below preserves the approved scope and pre-execution facts.
Both authorized service invocations are consumed; do not rerun it or choose a
new key without separate approval.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar.
Application checkpoint: `11e43f6`. Local facts inspected October 7, 2026.

## 1. Approved purpose and smallest slice

The approved scope was exactly one initial threshold configuration for the existing
synthetic local restaurant, followed by one matching retry and read-only assessment.
The original proposal was documentation-only; the subsequent approved execution
is recorded separately, without application or schema changes.
No public route, bulk configuration, active-policy update/delete, authentication,
stock initialization, order transition or frontend/agent change is proposed.

The proposed quantity is an explicit **synthetic demonstration parameter** for
showing the approved inclusive comparison at equality. It is not an inferred
reorder policy, safety-stock recommendation or quantity derived from demand,
recipes, ML, historical coverage or an LLM. The user explicitly approved this synthetic value before it was stored.
It is not permission to configure other ingredients or repeat this procedure.

## 2. Observed pre-execution local facts (historical snapshot)

The existing PostgreSQL 16 development service was restarted without recreating
its container or volume. Inspection used a read-only transaction; no data was
seeded, migrated or configured by this proposal task.

| Fact | Observed value |
| --- | --- |
| Database revision | `9eaf31c8d742` |
| Restaurant | ID `1`, `RestroPilot Demo (Synthetic)` |
| Restaurant timezone / currency | `America/Los_Angeles` / `USD` |
| Proposed internal actor | User ID `1`, restaurant ID `1`, active, role `manager` |
| Threshold / command / successful-event rows | `0 / 0 / 0` |
| Inventory operation / movement rows | `0 / 0` |

| Ingredient ID | Name | Active | Exact canonical unit | Saved quantity | Current threshold |
| --- | --- | --- | --- | --- | --- |
| 1 | Rice | yes | `grams` | `5000.0000` | absent |
| 2 | Chickpeas | yes | `grams` | `3000.0000` | absent |
| 3 | Tomato | yes | `grams` | `2000.0000` | absent |

All three saved stock timestamps are `2026-01-15T18:00:00+00:00`.
These are pre-execution saved demo facts, not a freshness guarantee or a claim
that a ledger has been activated/reconciled. The latest retained threshold/audit
state is in the linked verification record. No threshold is inferred merely from those balances.
The IDs were read from this database; they are not portable to another environment
and are not the takeaway ML source keys.

The existing low-stock rules imply `unconfigured` for these active ingredients
with saved balances and no policies. That is an expected source-based result,
not a live API response captured by the original proposal. The subsequent approved
execution captured the actual before/after read-route responses in the verification
record.

## 3. Exact approved command (historical; do not execute again)

Trusted invocation context, supplied separately from request data:

- `restaurant_id = 1`
- `recorded_by_user_id = 1`

Historical request, with the recorded approved command key:

```json
{
  "ingredient_id": 1,
  "idempotency_key": "6f511084-241a-4ecb-b376-7a699f20cbee",
  "threshold_quantity": "5000.0000",
  "unit": "grams"
}
```

Approval covered Rice only; Chickpeas and Tomato remained unconfigured.
The approved request uses the canonical
unit `grams` exactly; do not substitute `g`, convert to kilograms or trim/rewrite
unit text. Quantity is exact Decimal/four-place text, never float.

The key is a command identifier, not a credential. Keep the same actor, restaurant,
key and request for the matching retry, including a lost-response retry. Do not
choose a new key merely because a response was lost.

User `1` was the approved trusted **local demo manager context**, not a newly
provisioned Cognito identity or production administrator. The service must
revalidate active status, restaurant membership and owner/manager eligibility in
both phases and before historical replay. Merely knowing these IDs, a role or the
key does not authenticate a caller. No client or agent request may assign this
trusted context.

## 4. Approved preconditions and historical procedure

Execution required the separate explicit approval recorded above for this
quantity, unit, actor, target, single creation and matching retry. A document
merge or service/schema existence did not provide permission to write. The
following preconditions preserve that completed procedure, not a new authorization.

Before executing, recheck the actual local target/server, single expected revision,
actor eligibility, active Rice identity, exact unit, saved balance/timestamp and
absence of policy/command/event rows for this proposed plan. Stop on a mismatch;
do not repair, reset, reseed, replace policy or borrow an identity from another
restaurant. Revalidate all facts rather than assuming this dated snapshot remains
current. Do not run an application writer concurrently with the verification.

Capture baseline table counts/row fingerprints and sequence state privately
through **direct read-only database inspection**, including all balances, stock
timestamps, ingredients, users, orders/lines, operations and movements.
Separately capture the before/after HTTP assessment through the actual read-only
route, with the API verified to use the same intended database:

`GET /api/v1/restaurants/1/inventory/low-stock`

The response supplies assessment facts/statuses; it does not expose whole-database
fingerprints, evidence-table counts or sequence states. Both evidence sources are
needed for the preservation and HTTP checks.

Use a fresh clean engine-bound PostgreSQL Session for each internal invocation,
READ COMMITTED with DBAPI autocommit disabled. Do not use a caller-owned active
transaction. Invoke the existing
`configure_inventory_threshold(session, restaurant_id, recorded_by_user_id, request)`
service; do not bypass it with SQL inserts or create a public writer endpoint.
The internal service owns durable registration followed by execution/replay;
the caller must not add another commit around it.

## 5. Approved expected verification (now recorded)

If the preconditions still match and the first command succeeds:

- Result outcome is `created`; retain the returned command, event and threshold
  IDs and original aware timestamps privately. IDs are allocated normally; this
  proposal does not promise their numeric values or gap-free sequences.
- One threshold, one bound command and one successful audit event are stored.
  Their actor, scope, ingredient, desired value/unit, UUID and original result
  evidence agree with the request. The `created` event has null previous facts.
- The Rice assessment reports saved quantity `5000.0000`, threshold
  `5000.0000`, exact unit `grams`, and status `low_stock` because equality is
  included. Its basis remains `saved_stock_and_configured_thresholds`.
- Chickpeas and Tomato still report `unconfigured`, retaining their original
  saved quantities, units and timestamps. Unknown stock must not become zero.

The approved retry used a new fresh Session for **one matching retry** with the
same complete context/request. It was required to return the original successful
result, including outcome, IDs and timestamps. All three configuration/evidence counts remain `1 / 1 / 1`;
no policy rewrite or duplicate successful audit is permitted.

Compare the original business-row fingerprints after creation and retry:
all original 21 rows, including stock timestamps, prices and attribution, remain
unchanged; operation/movement tables stay empty. Only the three intended
configuration/evidence rows are added (24 application records if the observed
21-record baseline is unchanged). The first creation may advance only its policy,
command and event sequences; unrelated sequences stay unchanged, and a successful
matching retry allocates no new rows/IDs. Verify, rather than assume, those deltas.

This is a low-stock assessment/read-path check, not browser acceptance,
reconciliation, forecast inference, purchasing or authorization rollout.
Do not test negative/conflicting writes, deactivation, changed units or missing
stock by mutating development; those cases belong in owned isolated test suites.

## 6. Failure and retention boundaries

If a precondition fails, do not execute. If an invocation fails, stop and inspect
sanitized state; do not delete command evidence, unconfigure policy, restore over
development or replace the UUID. A phase-one registration can be durable without
successful configuration, so a failed response does not prove zero writes.

A lost response or commit exception can leave an uncertain outcome. After
read-only inspection and revalidation, the single proposed matching retry may
resolve that uncertainty using the same context/input/key. If it completes a
previously unfinished execution, record successful recovery rather than claiming
it independently proves replay of an already successful result. Original-success
replay requires comparison with previously committed complete evidence.

This proposed procedure permits at most two service invocations: one original
and one matching retry. Further invocations require separate approval; this is an
operational scope limit, not a new service-level retry-count cutoff. If state
cannot be established or the permitted retry fails, stop and report it. Never
blindly issue a changed/new command. No automatic retry loop, cleanup write or
recovery mutation is approved by this proposal.

Success leaves the synthetic threshold and immutable command/audit evidence
retained in development. There is no undo/reset step. Initial configuration does
not support replacement/deletion, and normal audit UPDATE/DELETE is rejected.
The approval included this intentional retention. Any later policy change or
recovery requires its own authorized task.

## 7. Approval record and next handoff

The user's explicit approval covered exactly the following scope, which has now
been executed and verified. It grants no additional invocations:

1. This synthetic local restaurant and proposed eligible manager context.
2. Initial Rice threshold `5000.0000 grams` using the recorded stable UUID.
3. One original invocation plus one matching retry through the existing service.
4. Read-only API/persistence/inventory preservation verification and retained
   synthetic policy/command/audit evidence afterward.

It does not approve Cognito/AWS provisioning, public writes, production policy,
other ingredients, bulk commands, stock changes, auth rollout or a new endpoint.
PostgreSQL remains authoritative for membership/roles, and public writes remain
blocked until authentication/authorization are implemented, tested and approved.

The [verification record](inventory-threshold-demo-verification.md) records the
actual outcomes and limits. One policy/command/event is retained, the retry
returned the original result, and stock remained unchanged.

**Single next backend task:** prepare the configured low-stock read handoff for
frontend and agent owners. No new configuration execution is authorized by this
historical plan. Overall Milestone #2A and teammate consumer acceptance remain open.

## References

- [Internal execution contract](inventory-threshold-configuration-contract.md).
- [Verified migration checkpoint](inventory-threshold-migration-verification.md).
- [Low-stock API contract](inventory-low-stock-api-contract.md).
- [Configuration schema](../backend/app/schemas/inventory_threshold_configuration.py).
- [Configuration service](../backend/app/services/inventory_threshold_configuration.py).
- [Low-stock calculator and scoped reader](../backend/app/services/inventory_low_stock.py).
- [Owned PostgreSQL writer tests](../backend/tests/test_inventory_threshold_configuration_postgres.py).
- [Synthetic seed scope](../backend/SEEDING.md).
