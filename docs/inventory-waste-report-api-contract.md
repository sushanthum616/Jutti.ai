# Recorded ingredient waste report API contract

Milestone #2A — Inventory Intelligence / Week 5, alongside roadmap M3.
Implements the [approved policy](inventory-waste-report-design.md), approved by the
backend owner on October 8, 2026. This remains a trusted local read; it does not
implement Cognito or grant production read/write authorization.

## Request

`GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/waste`

- Both path IDs: positive signed 32-bit integers, maximum `2147483647`.
- Required `start_date` and `end_date`, exactly one of each query key.
- Valid calendar dates in `YYYY-MM-DD` form; inclusive restaurant-local interval,
  start not after end, maximum 366 inclusive days. No automatic today/last-week window.
- Valid future periods are accepted; only visible stored records contribute.
  No wall-clock cutoff, forecast or invented future entry.
- Invalid/missing dates or path IDs, unknown or duplicate query keys: `422` before
  service/database reads. No client timezone, quantity, unit or actor override.
- GET has no declared body; its contents cannot replace query scope or dates.
- POST, PATCH, PUT and DELETE are not exposed for this resource.

## Meaning and response

Top-level fields:

| Field | Meaning |
| --- | --- |
| `restaurant_id`, `ingredient_id` | Verified scope |
| `name`, `unit`, `is_active` | Current ingredient facts; inactive history remains readable |
| `start_date`, `end_date`, `timezone` | Requested inclusive dates and current stored restaurant timezone |
| `calculation_basis` | `recorded_gross_waste_before_corrections` |
| `gross_recorded_waste_quantity` | Exact nonnegative four-place decimal string, or null without initialized history |
| `qualifying_waste_operation_count` | Original waste operations recorded in the requested local-date interval |
| `reversed_qualifying_waste_count` | Those originals with a validated compensating reversal visible now, regardless of reversal date |
| `coverage` | `ledger_unavailable` or `recorded_entries_only` |
| `opening_recorded_at` | Opening parent's aware UTC recorded timestamp, or null without history |
| `reconciliation` | Full current-history balance summary, not a period-end balance |

The reconciliation object retains the history contract's `status`,
`quantity_on_hand`, `stock_updated_at`, `ledger_quantity`, `difference`,
`movement_count`, `opening_operation_id` fields and exact/null semantics.

For original `waste` operations, select by:

`start_date <= created_at.astimezone(restaurant_timezone).date() <= end_date`.

Gross is the exact sum of each selected original movement's negated delta.
It does not include receipt, adjustment, opening, order-consumption or reversal
quantities. An original waste's matching command retry creates no extra evidence
and contributes once. No reason-text deduplication is used.

Reversals do not reduce gross. The correction count uses validated references
from the complete current ingredient ledger; original and corrective counts are
integers with `0 <= reversed_count <= qualifying_count`. Validation verifies this
ingredient's inverse delta and reference, not sibling movements or whole-operation
completeness. No net waste, financial loss, percentage or physical disposal metric.

As an illustrative example, recorded originals `125.2500` and `10.0000` grams
produce gross `135.2500`. A later reversal of the first leaves gross unchanged and
raises the correction count to one. These are arithmetic examples, not development
records. Movement history supplies detailed original/correction evidence.

## Exact quantities, dates and coverage

All quantities serialize as exact four-place strings; signed zero normalizes to
`0.0000`. Aggregates can exceed a single Numeric(12,4) column. Computation uses an
independent exact Decimal context, including delta negation; no float arithmetic,
rounding, unit conversion, historical-cost valuation or cross-ingredient totals.

Use the current stored restaurant timezone from the same read snapshot. DST uses
ZoneInfo date conversion, not fixed 24-hour UTC windows. A timezone change can
reassign older recorded instants to local dates. Unrepresentable conversion fails
safely instead of being clamped. Timestamps are aware; returned opening and saved
balance timestamps normalize to UTC.

Operation `created_at` is database transaction-start record time, not physical
stock-event, commit, effective-service or disposal time. Aware records are not
excluded merely for being future-dated. No event-time/backdating field or API,
timestamp rewrite, recipe inference or synthetic sales-to-waste inference is added.

| Ledger state | Report |
| --- | --- |
| No balance/history | `unknown_stock`, `ledger_unavailable`, null gross/opening time and zero recorded counts |
| Balance without ledger | `uninitialized`, `ledger_unavailable`, null gross/opening time and zero recorded counts |
| Valid initialized ledger | `recorded_entries_only`; exact gross, including `0.0000` if no original waste qualifies |
| Structurally valid saved-balance mismatch | Aggregate remains available with the separate current `discrepancy` summary |
| Invalid units, ownership, links, values, timestamps or reasons | Entire report fails; no partial/filtered success |

Zero means no qualifying original recorded entries, not observed zero physical
waste. Opening proves initialization, not continuous recording or completeness.
Its timestamp is provenance context, not a cutoff/coverage watermark. Inactive
ingredients retain their recorded audit history. Existing legacy balances are not
activated or backfilled by this read.

## Snapshot, retries and errors

Fresh Core restaurant columns and complete ingredient records are loaded within
one owned PostgreSQL repeatable-read, read-only transaction. The Core lookup avoids
a stale timezone from an unexpired ORM identity map. Complete history validation
runs before period selection, including out-of-window parent reasons/timestamps
and reversal targets, even though reasons and actors are omitted from the response.

The pure movement-history builder supplies validation and reconciliation; waste
aggregation uses all source rows, never its bounded movement page. Full-ledger
query/validation work remains proportional to complete history. The date-range
cap does not bound database work.

Materialize and validate the response before rolling back the owned transaction
on success/failure. Reject existing transactions or pending caller work untouched
before ownership. No row locks, flush, commit, repair, stock mutation or sequence
advancement. Retrying a read creates no new evidence.

Separate requests have separate snapshots. A transaction recorded within an old
period but committed later can add a newly visible original; a later reversal
can change corrective context. Reports are not immutable historical/as-of exports.

| HTTP | Detail / behavior |
| --- | --- |
| `422` | Normal input-validation response, before service/database reads |
| `404` | `Ingredient not found.` for missing restaurant or absent/foreign-scoped ingredient |
| `500` | `Unable to read recorded inventory waste.` for stored/database/arithmetic/transaction failures |
| `200` | Valid report, including ledger-unavailable or current discrepancy states |

Logs contain exception classes, not SQL, credentials, raw reason text or traceback.
Current scope/path IDs are not authentication. Public inventory/order writes remain
blocked under the [existing boundary](order-inventory-write-authorization.md).

## Implementation and verification

- [Route](../backend/app/api/inventory_waste_report.py), registered through
  [create_app](../backend/app/main.py).
- [Schemas](../backend/app/schemas/inventory_waste_report.py): frozen, strict query/
  response DTOs; validated date range, count/coverage invariants and JSON roundtrip.
- [Repository](../backend/app/repositories/inventory_waste_report.py): fresh
  restaurant ID/timezone scalar mapping, with no shared restaurant-helper change.
- [Service](../backend/app/services/inventory_waste_report.py): reuses existing
  complete reconciliation loader and pure movement-history validator.
- [Schema tests](../backend/tests/test_inventory_waste_report_schemas.py),
  [service tests](../backend/tests/test_inventory_waste_report_service.py),
  [HTTP tests](../backend/tests/test_inventory_waste_report_api.py),
  [PostgreSQL tests](../backend/tests/test_inventory_waste_report_postgres.py).

Verified October 8, 2026 with the existing Python 3.12 backend environment:

| Check | Result |
| --- | --- |
| New waste-report tests | 149 passed: 32 schema, 48 service, 46 HTTP, 23 PostgreSQL |
| Targeted report/history/waste/reversal suite | 312 passed, zero failures/errors/skips |
| Full backend suite | 4,423 passed, zero failures/errors/skips |
| Astra implementation review | No implementation blockers; one cross-restaurant test fixture correction applied |
| Scratch PostgreSQL target | `restropilot_seed_test_06e1c2c1cf57451a`, migrated to `9eaf31c8d742` |
| Schema | 17 application tables plus `alembic_version` |
| Scratch cleanup | Temporary database successfully deleted |
| Development preservation | Row hashes/counts, schema hash, revision and all sequence states unchanged |

After the full run, the targeted suite was rerun with Astra's corrected scope
fixture: the foreign-ingredient case now uses an existing second restaurant,
not the missing-restaurant shortcut. All 312 targeted checks passed again.
Application code was unchanged after the full run. These counts overlap; the
149 new tests are included in both suite totals and must not be added to them.

Development stayed at `9eaf31c8d742` with 24 application records. The existing
local container was restarted after it was found stopped, before recording the
baseline. No development migration, seed, opening, threshold configuration or
stock operation was run. Fixtures created and cleaned only owned synthetic
records in the temporary database. Private runner reports remain outside Git.

The PostgreSQL checks use real waste/reversal services and the actual FastAPI
application with a scratch session factory through TestClient. They verify exact
gross/counts, original matching retry, outside-period correction context, cached
ORM timezone avoidance, current timezone changes, out-of-window corrupt metadata,
NaN handling, late-commit visibility, consistent concurrent reads, read-only
protection, rollback, and unchanged rows/sequences for endpoint reads.
These results do not prove browser/network-server or teammate UI acceptance.

Two existing Starlette/httpx and AnyIO deprecation warnings remain. No dependency
was installed or changed. Source/document links and diff whitespace checks passed.
No credentials, raw development records or private configuration are committed.

## Remaining work

No migration/model change, development seed/opening/threshold write, Cognito/auth
implementation, public stock-write endpoint, completed-order reversal, frontend,
ML or agent code change is included. Test-fixture recorded timestamps are controlled
only in isolated synthetic tests; they do not introduce product backdating.

Low-stock consumer acceptance remains separately deferred under the existing
[handoff](inventory-low-stock-handoff.md). Waste UI/agent consumption and real-browser
acceptance are also not implemented by this backend slice. Milestone #2A remains
open; merge and backend test success alone do not complete team acceptance.
