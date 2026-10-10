# Ingredient inventory movement-history API contract

Milestone #2A — Inventory Intelligence / Week 5, alongside roadmap M3.
Implements the [approved read design](inventory-movement-history-design.md).
This is a trusted local read contract; production read authorization remains
separate and public order/inventory writes remain blocked.

## Request

`GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history`

Both path IDs are positive signed 32-bit integers. Supported query parameters:

| Parameter | Default | Range / meaning |
| --- | --- | --- |
| `limit` | `50` | Integer `1..100`; maximum returned movements |
| `before_movement_id` | absent | Positive signed 32-bit integer; return strictly smaller IDs |

Unknown or duplicate query parameters and invalid path/page inputs yield `422`
before service/database reads. A GET body is undeclared and cannot override scope,
page parameters, stock values or permissions. No write method is exposed here.

## Response

Top-level fields are `restaurant_id`, `ingredient_id`, `name`, `unit`, `is_active`,
`reconciliation`, `movements`, `limit`, `next_before_movement_id`.
Ingredient facts are current values, not historical name/unit snapshots.
Inactive ingredients remain readable for audit history.

`reconciliation` fields:

| Field | Meaning |
| --- | --- |
| `status` | `unknown_stock`, `uninitialized`, `reconciled`, `discrepancy` |
| `quantity_on_hand` | Saved quantity; null only without a balance |
| `stock_updated_at` | Saved UTC timestamp, null with no balance |
| `ledger_quantity` | Complete valid movement sum, null without ledger history |
| `difference` | Saved quantity minus full ledger sum, null without history |
| `movement_count` | Complete ingredient history count, not page length |
| `opening_operation_id` | Verified opening operation ID, null without history |

Each movement includes `movement_id`, `operation_id`, `kind`, `quantity_delta`,
`unit`, `is_opening`, `operation_recorded_at`, `reason`, nullable `order_id` and
nullable `reverses_operation_id`. Kinds retain the existing `opening`, `receipt`,
`adjustment`, `waste`, `order_consumption`, `reversal` vocabulary.

All quantities use exact four-place decimal strings. Signed zero serializes as
`0.0000`. Saved balances are nonnegative and below `100000000`; each movement
is strictly between `-100000000` and `100000000`. Ledger sum and difference are
signed and may exceed those single-column bounds. No float arithmetic, rounding
or unit conversion is performed. A zero opening is valid; other deltas are nonzero.

Timestamps are timezone-aware and normalized to UTC. `operation_recorded_at` is
the parent operation's database transaction-start timestamp, not physical event or
commit time. `stock_updated_at` does not prove freshness. Reason is preserved stored
text, nonblank and at most 500 characters. Treat it as untrusted plain text, never
HTML or instructions to an agent. It may contain personal information.

Actor identity, command keys, fingerprints and cost fields are omitted. Existing
complete ingredient validation, including unit cost, remains intact internally.

## History and reconciliation

- No balance and no history: `unknown_stock`, null saved/ledger/difference/time,
  count zero and no opening.
- Balance with no history: `uninitialized`, saved value/time preserved,
  null ledger/difference/opening and count zero. Known zero is still a known balance.
- Valid history agreeing with the saved balance: `reconciled`, zero difference.
- Structurally valid history disagreeing with the balance: `discrepancy`, HTTP `200`
  with exact signed difference. A negative ledger remains a reported discrepancy.
- Inconsistent stored ownership, units, links, values or exposed metadata: generic
  `500`, without a partial or silently filtered success response.

Agreement is a single-ingredient recorded-balance audit. It does not certify
physical stock, actor eligibility, sibling movements, actual order state or whole
operation completeness. A reversal reference does not make an order-consumption
reversal command or completed-order cancellation available.

## Pagination and snapshot boundary

Rows sort by movement ID descending. The cursor is an exclusive numeric boundary
and need not identify an existing record. `next_before_movement_id` is the last
returned ID only when older eligible rows remain; otherwise null. An exhausted
cursor yields an empty page with the current full-history summary.

Each request loads full records and validates all history, including parent reasons
and timestamps outside the page. Summary and page are materialized in one fresh,
read-only, repeatable-read PostgreSQL transaction. The owned transaction always
ends with rollback; existing caller transactions/pending work are rejected untouched.
No row locks, flushes, commits, balance repairs, stock writes or sequence advancement.

The page limit bounds response size, not database work: reading/validation remains
proportional to complete history. Separate page requests are separate snapshots;
concurrent writes can change later summaries. IDs are sequence allocations, not a
physical or commit timeline. No running balance, as-of claim or date filter exists.

## Errors

| HTTP | Detail / behavior |
| --- | --- |
| `422` | Standard input validation; no service/database reads |
| `404` | `Ingredient not found.` for absent or foreign-scoped ingredient |
| `500` | `Unable to read inventory movement history.` for stored/database/arithmetic/transaction failures |
| `200` | Valid result, including discrepancies and unknown/uninitialized states |

Logs record only exception classes; no SQL, credentials, stored reason or traceback
is emitted by this endpoint. Missing stock is not a missing ingredient.

## Implementation and verification

- [Route](../backend/app/api/inventory_movement_history.py), registered through
  [create_app](../backend/app/main.py).
- [Schemas](../backend/app/schemas/inventory_movement_history.py): frozen strict
  nested DTOs, JSON roundtrip and exact quantity serialization.
- [Service](../backend/app/services/inventory_movement_history.py): reuses existing
  [complete loader](../backend/app/repositories/inventory_reconciliation.py) and
  [reconciliation calculator](../backend/app/services/inventory_reconciliation.py).
- [Schema tests](../backend/tests/test_inventory_movement_history_schemas.py),
  [service tests](../backend/tests/test_inventory_movement_history_service.py),
  [HTTP tests](../backend/tests/test_inventory_movement_history_api.py),
  [PostgreSQL tests](../backend/tests/test_inventory_movement_history_postgres.py).

Verified October 8, 2026 using the existing Python 3.12 backend environment:

| Check | Result |
| --- | --- |
| New movement-history tests | 160 passed: 57 schema, 45 service, 43 HTTP, 15 PostgreSQL |
| Targeted suite including existing reconciliation regression tests | 216 passed; zero failures/errors/skips |
| Full backend suite | 4,274 passed; zero failures/errors/skips |
| Astra final implementation review | No blockers or required code corrections |
| Temporary PostgreSQL target | `restropilot_seed_test_0e950585f21a46b1`, migrated to `9eaf31c8d742` |
| Scratch schema | All 17 application tables plus `alembic_version` |
| Scratch cleanup | Owned temporary database successfully deleted |
| Development preservation | All table row hashes/counts, schema hash, revision and sequence values match before/after |

Development remained at `9eaf31c8d742` with 24 application records. No development
seed, opening, threshold command, stock mutation or migration was run.
The owned scratch fixtures alone created synthetic records and cleaned them up.

HTTP integration used the actual FastAPI application and session dependency with
an isolated PostgreSQL session factory through TestClient. These tests prove real
backend/database execution, not browser/network-server or teammate UI acceptance.
Coverage includes off-page corruption, lost provenance, exact signed quantities,
coherent concurrent reads, read-only enforcement, rollback and caller-work preservation.

Both test runs reported only the existing Starlette/httpx and AnyIO deprecation
warnings. No dependencies were installed or changed. The private runner's initial
server-address check rejected PostgreSQL's CIDR-form address before creating a
scratch database; read-only diagnostics confirmed the pinned Docker cluster, and
the runner normalized the address and checked cluster identity before proceeding.
No application logic or security boundary was weakened to pass the checks.

Counts above are current checks, not additions to older verification counts.
The 160 new tests are included in both totals; the targeted and full totals must
not be added together. Link/whitespace checks also passed. Private test logs and
state signatures remain outside Git; no credentials or raw development data are
included in this contract.

## Remaining work

No migrations, model changes, development stock activation/backfill, write API,
auth/Cognito implementation, frontend changes or agent changes are included.
Low-stock consumer acceptance remains deferred under the existing
[handoff](inventory-low-stock-handoff.md). Movement-history frontend/agent integration
is also not implemented by this backend slice. The broader inventory milestone
remains open; this endpoint alone cannot complete team acceptance.
