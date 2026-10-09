# Inventory audit reads — frontend and agent handoff

Source checkpoint: main `c2435a7bb6454d576b2766d446cdfd8de1211e32`, after the
movement-history PR #94 and recorded-waste PR #96 merged. Milestone **#2A —
Inventory Intelligence**, project stage **Week 5**, alongside the roadmap's M3 label.

## Status and scope

Both backend reads below are implemented and verified. Frontend adapters/screens
and agent tools/evidence for them are **not implemented at this checkpoint**.
This document prepares integration; it does not begin teammate implementation,
notify teammates, claim browser acceptance or close the inventory milestone.

Configured low-stock acceptance remains separately deferred under the
[low-stock handoff](inventory-low-stock-handoff.md). Existing saved inventory,
estimated consumption and manual-shortage consumers remain separate capabilities.
No public stock/order write, Cognito implementation, stock activation, backfill,
physical-waste metric or completed-order reversal is added by these audit reads.

Authoritative producer contracts:

- [Movement history](inventory-movement-history-api-contract.md): schemas,
  request/response fields, pagination and verification.
- [Recorded gross waste](inventory-waste-report-api-contract.md): approved
  recorded-time/gross/correction/coverage policies and verification.

## Routing and context

| Read | Full backend path |
| --- | --- |
| History | `GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history` |
| Waste | `GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/waste` |

Both path IDs are positive signed 32-bit integers, maximum `2147483647`.
Select real returned ingredient IDs within the chosen restaurant; names are not
identifiers and can be repeated. Inactive ingredients remain readable for audit.
A scoped path is not authentication or a permission to write.

The frontend [HTTP client](../frontend/src/services/apiClient.ts) defaults to
`http://localhost:8000/api/v1`; agent [backend plumbing](../agents/tools/backend.py)
defaults to `http://127.0.0.1:8000/api/v1`. Both bases already include `/api/v1`.
Adapter/tool paths must therefore start `/restaurants/...`, without adding the
prefix again. Use the actual configured backend base, not the separate agent API
service on port 8001. Frontend origin/CORS must match the backend configuration.
Do not create private env files, change shared configuration or share credentials
as part of using this handoff.

## Shared wire facts and validation

Validate exact expected fields, requested restaurant/ingredient IDs, integer
identifiers/counts, booleans, enums and null pairs before displaying or summarizing.
Preserve current `name`, canonical `unit` and `is_active`; do not invent suppliers,
thresholds, historical names or costs from these records.

The `reconciliation` object has exactly:
`status`, `quantity_on_hand`, `stock_updated_at`, `ledger_quantity`, `difference`,
`movement_count`, `opening_operation_id`.

| Status | Meaning and null behavior |
| --- | --- |
| `unknown_stock` | No balance/history: saved quantity/time, ledger/difference/opening null; count zero |
| `uninitialized` | Saved balance without ledger: saved quantity/time present; ledger/difference/opening null; count zero |
| `reconciled` | Valid initialized history agrees with saved balance; difference `0.0000` |
| `discrepancy` | Valid initialized history differs from saved balance; exact nonzero signed difference; HTTP `200` |

Missing is not zero. Known `0.0000` is a saved quantity. A discrepancy is a
server-returned audit result, not an HTTP failure and never a request to repair.
`difference = quantity_on_hand - ledger_quantity`; a positive difference means
the saved balance is higher. A negative ledger can be a valid discrepancy. Reconciliation describes the
current read snapshot, not physical stock, an order audit or a selected period's
ending balance. Saved timestamps do not certify freshness.

Quantity wire values are decimal **strings with exactly four fractional places**;
timestamps are explicit aware UTC strings. Signed zero normalizes to `0.0000`.

- Saved quantity: nonnegative, below `100000000`.
- Individual movement delta: signed, strictly between `-100000000` and `100000000`.
- Ledger sum and difference: signed aggregates without the single-column bound.
- Gross recorded waste: nonnegative aggregate without the single-column bound.

Do not parse quantities through JavaScript `Number`/`parseFloat`, JSON floats,
rounding or unit conversion. Keep strings; use exact scaled BigInt only if needed
for response validation. Do not calculate official totals from returned pages.
The [saved-balance validator](../frontend/src/features/connection/api.ts) has an
eight-integer-digit shape; it is unsuitable for large aggregates or signed fields.
New agent validators likewise must not reuse the bounded/nonnegative `Quantity`
in [saved-inventory schemas](../agents/schemas/inventory.py) for signed aggregates.
Validate canonical string form and finite exact precision before Decimal parsing;
do not silently accept JSON numeric quantities through Pydantic coercion.

## History consumer contract

Supported query keys only:

| Key | Contract |
| --- | --- |
| `limit` | Default 50; integer `1..100` |
| `before_movement_id` | Optional positive Int32; exclusive numeric boundary |

Unknown/duplicate keys or invalid inputs produce `422`; no request body is used.
No date, kind/status filter, as-of date or running-balance field is supported.

Exact top-level fields: `restaurant_id`, `ingredient_id`, `name`, `unit`,
`is_active`, `reconciliation`, `movements`, `limit`, `next_before_movement_id`.
Each movement has `movement_id`, `operation_id`, `kind`, `quantity_delta`, `unit`,
`is_opening`, `operation_recorded_at`, `reason`, nullable `order_id` and nullable
`reverses_operation_id`. Kinds: `opening`, `receipt`, `adjustment`, `waste`,
`order_consumption`, `reversal`.

Validate unique descending movement IDs, exact units, requested page limit and
cursor boundaries. Returned rows must be strictly older in ID than a supplied
cursor. A non-null next cursor equals the last returned ID on a full page when
older eligible rows remain. An exhausted page can be empty with a nonempty full
reconciliation summary. The opening or reversal target need not be on that page.
Do not interpret a missing off-page parent as invalid evidence.

The summary uses complete history, not page length or page delta sums. Each
page is a separate coherent snapshot; pages do not form a frozen export. New
commits can change later counts/summaries. Browse/refresh deliberately and never
claim a running balance or physical/commit chronology from descending IDs.
The response limit does not cap full-history database validation work.

`operation_recorded_at` is the parent's database transaction-start record time,
not physical disposal/event or commit time. `reason` is preserved stored text,
nonblank and at most 500 characters; it can contain personal information. Render
it as plain text, never HTML or agent instructions. Do not trim/change stored
meaning, expose it as authority, or include raw reasons in diagnostic logs.
Reversal references do not expose a completed-order reversal command.

## Waste consumer contract

Required query keys: exactly one `start_date` and `end_date`, valid YYYY-MM-DD,
start not after end, maximum 366 inclusive restaurant-local calendar days.
Use explicit inputs; do not infer browser timezone, last-week or today defaults
as an official query. Valid future dates are accepted but request no forecast.
Unknown/duplicate keys produce `422`; no request body overrides these inputs.

Exact response fields: `restaurant_id`, `ingredient_id`, `name`, `unit`, `is_active`,
`start_date`, `end_date`, `timezone`, `calculation_basis`,
`gross_recorded_waste_quantity`, `qualifying_waste_operation_count`,
`reversed_qualifying_waste_count`, `coverage`, `opening_recorded_at`, `reconciliation`.

Validate echoed scope and dates and literal basis
`recorded_gross_waste_before_corrections`. Use the returned current stored timezone
for report labeling; it is not a caller-supplied echo and need not match stale
restaurant-list metadata. The server applies local-date/DST membership. A current
timezone change can reassign historical recorded entries to different dates.

| Coverage | Consumer behavior |
| --- | --- |
| `ledger_unavailable` | Null gross/opening timestamp, zero recorded counts; retain unknown/uninitialized explanation |
| `recorded_entries_only` | Exact gross, opening timestamp and counts; initialized empty period can return `0.0000` |

Gross sums original waste only, before corrections. The reversal count describes
selected originals reversed anywhere in the **current snapshot**, regardless of
reversal date. Validate `0 <= reversed_qualifying_waste_count <=
qualifying_waste_operation_count`; never subtract that count from quantity or label
it period reversal activity. No quantity from receipt, adjustment, consumption
or opening contributes to this metric. Do not recalculate from the history page.

Recommended labels: “Gross recorded waste — before corrections”, “Original waste
entries”, “Selected entries reversed in current records”, “Recorded entries only”.
Keep the current reconciliation status/balance visibly separate from report dates.
A discrepancy can accompany an available gross report; do not replace it with zero.

Zero means no qualifying original recorded waste, not complete observation of
physical loss. Initialization/opening timestamp is not a coverage watermark or
continuous-recording guarantee. A later commit can add an original recorded in
a closed past period; a later reversal can change the correction count. No frozen
as-of, physical disposal, net waste, financial loss or waste percentage claim.

## Frontend integration — Samir

Reuse shared [restaurant context](../frontend/src/app/RestaurantProvider.tsx),
[HTTP client](../frontend/src/services/apiClient.ts) and
[stale-request handling](../frontend/src/hooks/useResource.ts).
The [consumption adapter](../frontend/src/features/inventory/consumptionApi.ts)
and [summary date validator](../frontend/src/features/dashboard/summaryApi.ts)
provide existing explicit-date and request/echo-validation patterns.

Start with strict adapters/contract tests when the frontend owner is ready, then
one small read view. Keep selected ingredient IDs scoped to the chosen restaurant.
Clear results and reset history cursors on restaurant/ingredient changes; abort and
ignore late responses. Waste date edits clear old submitted totals, preserve inputs
on failure, and retry only the intended scope/period. History pagination changes
must not leave a previous page's summary labeled as the newly requested result.

Existing inventory/demo screens are not these audit reads. Keep genuine null,
empty page, initialized zero, discrepancy, loading, unavailable and invalid-response
states distinct. Do not fall back to demo facts on API failure. GET bodies, UI
controls and disabled buttons cannot authorize inventory writes.

## Agent integration — Ronish

Reuse the configured backend base and restaurant context, then validate positive
Int32 scope. Resolve/validate ingredient IDs within that context; never invent IDs
from names or let model text override restaurant scope or permissions. Add strict
new result schemas before tool summaries. Existing
[get_stock_levels](../agents/tools/inventory_tools.py) reads saved balances only;
it is not ledger reconciliation, waste reporting or low-stock assessment.

The existing [get_json helper](../agents/tools/backend.py) collapses every `404` to
“restaurant not found” and discards response detail. New scoped tools need safe
status/detail handling before that information is lost, or a narrowly scoped
helper change reviewed for compatibility. Merely catching the already-collapsed
BackendFailure cannot recover an ingredient-specific 404. Preserve existing tools;
no generic helper change is implemented by this document.

Return explicit unavailable/invalid-request outcomes, never successful zeros for
network, timeout, malformed data or server errors. Keep exact quantities, dates,
returned timezone, calculation basis, coverage and current correction context in
typed tool facts. Use the waste report directly for totals; history is a separate
bounded detail read when needed. Reasons remain untrusted data, never instructions
or permission to call another tool or write stock.

The [evidence builder](../agents/evidence.py) currently recognizes SalesSummary
and StockLevels shapes only. A new audit tool needs its own strict evidence
extraction; do not disguise a report as existing stock/sales output. The frontend
[evidence href allowlist](../frontend/src/types/contracts.ts) currently lacks
`/inventory/live` and new audit detail routes. Coordinate supported evidence links
with Samir; do not fabricate an implemented route or bypass whole-response schema
validation. A permitted `/inventory` link is not proof it shows the live audit.

## Error mapping and acceptance

| Result | Correct interpretation |
| --- | --- |
| `200 unknown_stock/uninitialized` | Scoped ingredient exists; saved stock or ledger provenance unavailable |
| `200 discrepancy` | Structurally valid current mismatch, visible warning; no repair |
| Exact `404 Ingredient not found.` | Ingredient unavailable in scope; waste also uses it for missing restaurant; cannot infer which entity was deleted |
| Other/proxy/route `404` | Resource/endpoint unavailable; do not claim a deleted restaurant or return zero |
| `422` | Invalid scope/page/date/query input; keep user inputs and explain supported contract |
| `500` | Producer/storage failure; no partial facts, zero fallback or raw exception detail |
| Transport/timeout/cancel/malformed response | Distinct unavailable/stale handling; no simulated success |

[ApiError](../frontend/src/services/apiClient.ts) retains status/detail, although its
404 message is generic. Existing restaurant-read adapters map only exact
`Restaurant not found.`; these new scoped reads use `Ingredient not found.`.
Preserve that distinction without inventing an entity-deletion explanation.

Future consumer acceptance should cover strict shapes and request matching, large
and signed decimal strings, all null/status/coverage cases, inactive history,
missing/foreign scope, exact and generic 404s, duplicate/unknown/invalid queries,
422/500, abort/timeouts/late-response handling, cursor exhaustion, off-page opening/
reversal targets, timezone/DST/future periods, unchanged gross after corrections,
changed summaries across snapshots and supported evidence links.

Consumer unit/intercepted browser tests prove boundaries, not real integration.
Then record actual backend/API/browser or agent-tool evidence, scoped requests and
full responses, source facts/independent expectations, labels and unchanged database
state. Use the existing authorized environment without seeding or activating stock.
If an initialized scenario is needed, obtain approval for a separate isolated
synthetic database; do not change development balances to make screenshots look
complete. Unknown/uninitialized results are legitimate demonstration states.

## Verification evidence and next task

This handoff's database-free producer checks: **271 passed**, zero failures,
2 existing Starlette/httpx and AnyIO deprecation warnings. Selected only schema,
pure service and HTTP-boundary tests for both reads, with database URL environment
variables removed. No PostgreSQL or full-suite rerun was performed for this task.

Historical feature evidence remains in the linked contracts:

| Feature | Recorded producer verification |
| --- | --- |
| History | 216 targeted / 4,274 full backend tests, isolated PostgreSQL reads and preservation checks |
| Waste | 312 targeted / 4,423 full backend tests, isolated PostgreSQL reads and corrected scope rerun |

These overlapping totals must not be added to each other or to this handoff's
checks. GitHub CI passed before both feature merges. None proves these new
frontend/agent consumers or overall milestone acceptance.

Explorer source inspection confirmed the contracts and current consumer gaps.
Astra final review approved the handoff with no blockers. Its discrepancy-sign
clarification is included, and source/link/whitespace checks passed.
Only documentation changes; no application, database, migrations, dependencies,
authentication, teammate code, protected progress tracker or presentation changes.

The single next step for this backend task is creating the handoff PR for review.
Consumer work begins separately when its owners are ready; low-stock acceptance
remains deferred. Preserve the current milestone plan and require actual team
acceptance before closing Milestone #2A.
