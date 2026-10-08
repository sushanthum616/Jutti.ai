# Synthetic inventory threshold configuration and replay verification

Status: **approved local execution and matching replay verified**.
Verified: **October 7, 2026, America/Los_Angeles**.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar.
Proposal commit: `48e3e0d`; application base: `11e43f6`.

## 1. Scope and approval

The user explicitly approved the [one-ingredient plan](inventory-threshold-demo-plan.md),
including trusted local context, exact quantity/unit, one creation, one matching
retry and retention of the policy and audit evidence. Exactly those two internal
service invocations ran. No additional command, new key, conflicting write or
cleanup mutation was executed.

This is a synthetic demonstration of the inclusive low-stock boundary. It is not
an operational reorder recommendation, current demand estimate, stock-freshness
claim or an LLM/ML-derived cutoff. No application code, migration, dependency,
authentication configuration or AWS resource changed during execution.

## 2. Verified target and command

| Input | Verified value |
| --- | --- |
| Restaurant | `1` — `RestroPilot Demo (Synthetic)` |
| Restaurant timezone / currency | `America/Los_Angeles` / `USD` |
| Trusted internal actor | User `1`, active `manager`, restaurant `1` |
| Ingredient | `1` — Rice, active |
| Exact canonical unit | `grams` |
| Desired threshold | `5000.0000` |
| Stable idempotency key | `6f511084-241a-4ecb-b376-7a699f20cbee` |
| Alembic revision before and after | `9eaf31c8d742` |

The application TCP target was verified as the intended loopback PostgreSQL 16
server and matched the existing container's server identity. Environment URL
overrides/routing options were rejected. Preflight confirmed the approved actor,
restaurant, ingredient, exact unit and empty configuration/evidence baseline.
No other development clients were observed during direct snapshots.

Actor identity came from the approved trusted internal context; it was not taken
from a client request or inferred from names/emails. Service eligibility checks
remained active in registration, execution and replay. No new administrator,
Cognito linkage, role or membership was created.

## 3. Creation and original-result replay

The first fresh engine-bound READ COMMITTED Session invoked the existing
`configure_inventory_threshold` service. The service owned its durable key
registration and atomic policy/event transactions. No external commit or direct
SQL insertion bypassed that behavior.

The original result was:

| Result field | Recorded value |
| --- | --- |
| outcome | `created` |
| threshold_id | `1` |
| command_id | `1` |
| event_id | `1` |
| registered_at | `2026-10-08T06:12:39.698151Z` |
| configured_at | `2026-10-08T06:12:39.741019Z` |

These database timestamps are shown in UTC and fall on October 7 in the restaurant's
America/Los_Angeles timezone. They represent the original transaction-start times,
not exact mutation or commit times. IDs belong to this local demo and are not
portable identities or promises about allocation in another environment.

The successful command/creation event matched the actor, restaurant, ingredient,
key, canonical input fingerprint, version/kind, exact quantity and unit. Previous
quantity/unit were both null, as required for creation.

A separate fresh Session performed **one matching retry** with identical context,
UUID and request. It returned exactly the original complete result, including
`created`, IDs and timestamps. The first success was established and verified
before retry, so this demonstrates original-success replay rather than recovery
of an unfinished execution. No lost response or commit failure was injected.

Invocation intent was recorded privately before each call, and returned results
were persisted immediately. The UUID-scoped evidence directory prevented a normal
helper rerun from resetting the two-call budget. Both allowed calls are consumed;
this record does not authorize another invocation or a new key.

## 4. Real low-stock read route

Actual route:

`GET /api/v1/restaurants/1/inventory/low-stock`

Three GETs returned HTTP 200: baseline, after creation and after matching retry.
They executed the real FastAPI route and calculation against real PostgreSQL.
There were no mocked response bodies or invented database rows.

Transport was **in-process FastAPI TestClient**. The sole database dependency
override supplied read-only Sessions targeting the same verified PostgreSQL server.
No external network API server or browser was started. This is API/PostgreSQL
verification, not browser, deployment, network/CORS or login acceptance.

| Ingredient | Saved quantity | Before | Retained threshold | After creation and retry |
| --- | --- | --- | --- | --- |
| Rice (`1`) | `5000.0000 grams` | `unconfigured` | `5000.0000 grams` | `low_stock` |
| Chickpeas (`2`) | `3000.0000 grams` | `unconfigured` | absent | `unconfigured` |
| Tomato (`3`) | `2000.0000 grams` | `unconfigured` | absent | `unconfigured` |

Rice is low because the approved comparison includes equality:
`quantity_on_hand <= threshold_quantity`.
The calculation basis remains `saved_stock_and_configured_thresholds`.
All saved timestamps remain `2026-01-15T18:00:00Z`; the reads do not establish
freshness or ledger reconciliation. No unknown quantity was replaced with zero.
The two unconfigured ingredients were not silently assigned policies.

The entire after-retry response matched the after-creation response. Except for
Rice's threshold fields/status, response facts matched the baseline.

## 5. Durable data and sequence preservation

Direct database preservation evidence was captured separately from HTTP responses
using coherent read-only REPEATABLE READ snapshots. Snapshots covered schema,
counts, complete row fingerprints, sequence definitions/state and ID bindings.
Sequence state is not MVCC, so absence of concurrent writers remained necessary.

| Table group | Before | After creation | After retry |
| --- | ---: | ---: | ---: |
| Original application records | 21 | 21 unchanged | 21 unchanged |
| inventory_thresholds | 0 | 1 | 1 |
| inventory_threshold_commands | 0 | 1 | 1 |
| inventory_threshold_configuration_events | 0 | 1 | 1 |
| **Total application records** | **21** | **24** | **24** |
| inventory_operations | 0 | 0 | 0 |
| inventory_movements | 0 | 0 | 0 |

All original business-row hashes/counts matched, including balances, saved stock
timestamps, users, ingredients, orders/lines, sale prices and attribution.
Schema, constraint/trigger definitions and revision remained unchanged.
Only the policy, command and event sequences advanced for creation; unrelated
sequence states, definitions, ownership and bindings remained unchanged.
Every row/schema/sequence snapshot after retry matched the post-creation snapshot.
The retry allocated no duplicate rows or IDs.

Successful evidence and the synthetic Rice threshold remain retained in development.
Nothing was reset, restored over, deleted or unconfigured. Audit immutability
protects ordinary UPDATE/DELETE, not privileged changes or TRUNCATE. Its rejection
behavior was not newly exercised by mutating the development database here.

## 6. Verification evidence and limits

The execution helper passed target/eligibility preflight, before/after HTTP checks,
exact successful-result comparison, persistence binding checks, original-record
preservation, intended-only sequence changes and allocation-free replay.
An independent final live read rechecked all recorded row hashes/counts, sequence
states and revision. Private evidence permissions were checked: directory `700`,
verification JSON `600`. Astra's final source/saved-evidence review found no blockers.

The original result, approved input, invocation journal, API responses, snapshots
and operational helper are retained privately outside Git. No credentials, raw
business-row dumps or machine-specific evidence paths are committed here.

No pytest suite was rerun during the live execution or this documentation task.
The **141 database-free tests** reported earlier belong to the proposal checkpoint.
The **4,114-test full backend result** remains historical implementation/CI evidence
as described in the [execution contract](inventory-threshold-configuration-contract.md#9-verification-evidence-and-reproducibility-boundary).
Operational assertions and three HTTP requests are not new pytest test counts.
One existing Starlette/httpx TestClient deprecation warning appeared; no dependency
was installed or changed to address it. No functional execution errors occurred.

This single positive demonstration does not add coverage of changed-input conflict,
new-key no-op, revocation, inactive ingredients, concurrency, corrupt evidence or
uncertain commit recovery. Existing owned-database tests cover those separate
cases; they were not invoked on development as part of this approval.

## 7. Current handoff and remaining work

Backend consumers may rely on the verified local synthetic Rice policy and
configured read assessment while their target and saved facts remain unchanged.
Recheck other environments independently; these IDs and dated values are not
universal configuration. A document merge does not authorize another write.

Public writes remain blocked pending implemented, tested and approved
Cognito/authentication and PostgreSQL-authoritative authorization. Active-policy
updates/deletion, public configuration endpoints, frontend configuration controls
and agent writes remain separate scope. No auth or production-admin assignment
is implied by this local manager context.

**Single recommended next backend task:** prepare a configured low-stock read
handoff for frontend and agent owners, with exact units/statuses, unknown versus
unconfigured behavior, saved-timestamp limits and a real local demonstration case.
Do not modify teammates' code or expose writes as part of that handoff.
Browser/consumer acceptance and overall Milestone #2A remain open.

## References

- [Approved original plan](inventory-threshold-demo-plan.md).
- [Internal execution contract](inventory-threshold-configuration-contract.md).
- [Migration verification](inventory-threshold-migration-verification.md).
- [Read API contract](inventory-low-stock-api-contract.md).
- [Read route](../backend/app/api/inventory_low_stock.py).
- [Internal writer](../backend/app/services/inventory_threshold_configuration.py).
- [Scoped reader/calculator](../backend/app/services/inventory_low_stock.py).
- [Owned PostgreSQL writer tests](../backend/tests/test_inventory_threshold_configuration_postgres.py).
- [Owned PostgreSQL API tests](../backend/tests/test_inventory_low_stock_api_postgres.py).
