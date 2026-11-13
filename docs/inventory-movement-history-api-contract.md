# Ingredient inventory movement-history API contract

Milestone #2A — Inventory Intelligence / Week 5, alongside roadmap M3.
Implements the [approved read design](inventory-movement-history-design.md).
The configured API admits an active owner or manager of the requested restaurant
using verified Cognito access tokens and current PostgreSQL membership.

## Request

`GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history`

Send an `Authorization: Bearer <access-token>` header on every page request.
The backend checks the credential, active identity link, current role and
restaurant membership before reading ingredient records. Both path IDs are
positive signed 32-bit integers. Supported query parameters:

| Parameter | Default | Range / meaning |
| --- | --- | --- |
| `limit` | `50` | Integer `1..100`; maximum returned movements |
| `before_movement_id` | absent | Positive signed 32-bit integer; return strictly smaller IDs |

For an otherwise eligible same-restaurant caller, unknown or duplicate query
parameters and invalid path/page inputs yield `422` before any ingredient or
history lookup. A valid foreign restaurant ID is denied with `403` first. The
response retains the validation-detail array. A GET body cannot override scope,
pagination or permissions.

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

Account membership is checked at request admission. The backend ends that
transaction before opening the report snapshot on the same request-owned session.
Every subsequent page request checks membership again.

The report loads and validates the full history, including parent reasons and
timestamps outside the page. Summary and page are materialized in one fresh,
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
| `401` | Missing or invalid access token. Includes `WWW-Authenticate: Bearer`. |
| `403` | Ineligible identity, role or restaurant scope. |
| `422` | Invalid path or query input. No ingredient or history reads. |
| `404` | `Ingredient not found.` for absent or foreign-scoped ingredient |
| `500` | `Unable to read inventory movement history.` for stored/database/arithmetic/transaction failures |
| `503` | Authentication service, configured session factory or session cleanup unavailable. |
| `200` | Valid result, including discrepancies and unknown/uninitialized states |

Responses from the history handler include `Cache-Control: no-store`.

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

The original history implementation was verified October 8, 2026 using the
existing Python 3.12 backend environment:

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

The counts above are historical results for the original history implementation.
The 160 new tests are included in both totals; the targeted and full totals must
not be added together. Link/whitespace checks also passed. Private test logs and
state signatures remain outside Git; no credentials or raw development data are
included in this contract.

## Authorization verification — November 10, 2026

The configured route uses the same explicit verifier and request-owned session
factory as the low-stock read. Missing or invalid credentials, inactive or
disabled accounts, ineligible roles and foreign restaurant scope are denied
before ingredient history is loaded. Each page rechecks current membership.

- The related database-free authorization, history, schema and CORS selection
  passed 402 tests. After adding explicit owner success and membership changes
  between pages, all 62 history HTTP tests passed.
- The broader local suite passed 4,956 tests and skipped 1,250 PostgreSQL or
  environment-gated cases. Collection preceded the final six HTTP coverage
  additions, which were verified in the 62-test run.
- The earlier isolated PostgreSQL run passed 16 history and inventory golden-flow
  tests with this route implementation. Its interrupted full-suite result was
  unavailable on resumption. Docker Desktop then failed to initialize its
  Secrets Engine socket, so a fresh complete PostgreSQL run is required in CI.
- Both local runs reported the existing Starlette/httpx and AnyIO deprecations.
  Astra source review found no backend blocker and requested the added role and
  next-page eligibility coverage.

## Browser handoff

Enable `CORS_MOVEMENT_HISTORY_ENABLED=true` only for the agreed browser
origins listed in `CORS_ALLOWED_ORIGINS`. The setting defaults to false and
allows `GET` preflight with `Authorization` on the history path only.

The current browser history adapter uses the legacy request helper. Coordinate
its bearer-token update with Samir before merging the route change. In account
mode, use the restaurant from `/auth/me`, preserve the existing ingredient ID
and cursor, and clear pending requests and displayed history when the session
ends or changes. Use the same account access handling as the low-stock view.

### Two-page acceptance fixture

The PostgreSQL test `test_browser_page_size_with_synthetic_rice_ledger` uses
the existing demo seed and a synthetic manager in a disposable database. Open
Rice at `5000.0000` grams and add 50 receipts of `2.1250` grams each. This gives
51 movements and a saved and ledger balance of `5106.2500` grams, with a
reconciled difference of `0.0000`.

| Request | Expected result |
| --- | --- |
| First page with `limit=50` | 50 receipts in descending movement ID order. The cursor is the last returned movement ID. |
| Next page with `limit=50` and `before_movement_id` set to that cursor | The opening movement at `5000.0000` grams, the same full-ledger summary and a null next cursor. |
| History request without an access token | `401` and a Bearer challenge. |

Use the returned cursor instead of assuming fixture IDs. The automated check
covers the real API and PostgreSQL with a signed synthetic test credential.
For browser acceptance, run the integrated adapter against an isolated ledger
with the same seed facts, open **Inspect ingredient**, and confirm both pages
match the API. After sign-out, confirm history clears and cannot load again.
