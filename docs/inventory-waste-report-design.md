# Recorded ingredient waste report — proposed first read slice

Status: **approved by the backend owner on October 8, 2026**.
The original proposal below is retained as the decision record. See the
[implementation contract](inventory-waste-report-api-contract.md) for current
behavior and verification; the policy approval gate is satisfied.
Source checkpoint: `be02ae55d61081a52ba70eecba9c698a97e66193`.
Prepared October 8, 2026.

## Milestone and task

- Milestone: **#2A — Inventory Intelligence**, retaining the roadmap's M3 label.
- Project stage: **Week 5**, the existing project-plan stage.
- Backend task: agree the first recorded-waste reporting contract.
- Why now: [inventory milestone criteria](milestone-roadmap.md) include waste
  metrics. The internal waste/reversal writers and movement-history read are
  implemented, but period reporting is not. The [stock design](inventory-stock-design.md)
  explicitly requires timestamp/backdating policy before historical waste reporting.
- Acceptance for this design: define recorded-time, units, corrections, coverage,
  safe read behavior and future tests; receive architect review before implementation.

Low-stock frontend/agent acceptance remains deferred under its existing handoff.
This independent backend proposal does not replace that work, renumber milestones,
change existing stock writers or declare the team inventory milestone complete.

## Existing facts and recommended scope

The [waste service](../backend/app/services/inventory_waste.py) records one negative
non-opening movement per successful command. Its [contract](inventory-waste-contract.md)
already preserves exact units, trusted internal actor checks, durable evidence and
matching retries without double deduction. It does not accept a physical-event date.

The [reversal service](../backend/app/services/inventory_reversal.py) appends a full
compensating entry for an eligible receipt, waste or adjustment; original evidence
is unchanged. [Completed-order cancellation/reversal](inventory-reversal-contract.md)
is not made available by this proposal.

[InventoryOperation](../backend/app/models/inventory_operation.py) has an aware
`created_at` with a database current-timestamp default. That is transaction-start
record time, not commit time or the moment stock was physically discarded.
The [movement-history API](inventory-movement-history-api-contract.md) exposes this
recorded evidence and current balance reconciliation, but has no date filter or
waste-period summary. No waste-reporting route exists at the source checkpoint.

**Recommend a read-only, single-ingredient gross recorded-waste report.** It adds
no monetary loss, waste percentage, physical-event claim, net-correction metric,
unit conversion or combined total across different ingredients/units.

## Decisions proposed for approval

| Decision | Recommended first-slice policy |
| --- | --- |
| Time basis | Original waste operation `created_at`; explicitly recorded transaction time |
| Period | Required inclusive `start_date` / `end_date` in the current stored restaurant timezone |
| Date limit | Reuse existing valid YYYY-MM-DD and 366 inclusive local-day range rules |
| Future periods | Accept existing valid date domain; select only visible stored records, with no now cutoff |
| Backdating | No event/effective-time field, client timestamp override or backdating in this slice |
| Metric | Gross positive sum of original recorded waste deltas within the period, before corrections |
| Reversals | Preserve gross evidence; show count of selected originals reversed in the current read snapshot |
| Coverage | Recorded ledger entries only; never certify all physical waste or operational completeness |
| Missing ledger | Null quantity rather than a fabricated observed zero; explain unknown/uninitialized status |
| Inactive ingredients | Include their existing audit records, preserving the current inactive flag |
| Persistence | Reuse existing tables; no migration or historical backfill required for this proposal |

These are recommendations, not approved business rules. Approval must cover the
recorded-time basis, gross-before-corrections interpretation and coverage limits
before schemas, services, routes or tests are implemented.

## Proposed request

`GET /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/waste`

- Positive signed 32-bit restaurant and ingredient IDs.
- Required `start_date`, `end_date`; exactly one of each query key.
- Reuse [DashboardSummaryQuery](../backend/app/schemas/dashboard_summary.py):
  valid calendar dates, start not after end, maximum 366 inclusive days. No default
  today/last-week period. Dates do not request a forecast, even if in the future.
- Unknown/duplicate query keys, malformed/missing dates or invalid path IDs yield
  `422` before service/database reads. No query override for timezone, units,
  actor, calculation basis, cost or stock quantity.
- No declared request body or public write operation.

Load the scoped restaurant and its current timezone inside the same owned read
snapshot as the ingredient/ledger. For this route, missing restaurant or absent/
foreign-scoped ingredient returns generic `404 Ingredient not found.`
An invalid stored timezone or invalid stored records is `500`, not an empty report.
Scope is not authentication; retain the existing trusted local read boundary.
Public inventory/order writes remain blocked by the existing
[authorization boundary](order-inventory-write-authorization.md).

## Time-window semantics

For each original waste operation, convert its aware `created_at` to the current
stored restaurant timezone, then compare the resulting local date inclusively:
`start_date <= recorded_local_date <= end_date`.

Reuse the existing explicit local-date reporting conventions, not a fixed 24-hour
UTC day or browser timezone. DST changes are handled by timezone conversion.
If a later SQL optimization uses UTC bounds, it must be equivalent to that rule;
do not add naive timestamps or silently clamp an unrepresentable conversion.

Echo the timezone used. Changing the restaurant's timezone can change how older
recorded instants are assigned to dates; there is no historical timezone snapshot.
The chosen dates do not describe physical disposal dates, service dates, commit
arrival dates or an as-of stock balance. Transactions that wait for locks can have
recorded timestamps earlier than their eventual commit or another opening entry.
Do not require timestamps to increase with movement IDs or reversal references.

Accept valid future date ranges consistently with the existing date contract;
select only stored records visible in the snapshot, without an invented now cutoff.
An aware stored timestamp is not rejected merely for being later than the request's
wall clock. No entry is created or inferred for future dates, and an empty future
period is not a forecast. Unrepresentable timezone conversion must fail safely.

Even a closed historical period is not frozen: a transaction can start within its
dates and commit after an earlier read, making a new original waste entry visible
on a later request. Later reversals can also change corrective counts. Repeatable
read gives coherence within one request, not immutable totals across requests.

No historical timestamp backfill, event date inference from reasons/orders,
client-supplied timestamp, UTC-offset substitution or existing evidence rewrite.
A future physical-event/backdating policy requires separate approval and a new
contract; it must not silently relabel this report's recorded-time metric.

## Metric and corrective context

Use the complete structurally validated single-ingredient ledger. Select original
operations of kind `waste` whose recorded local date is in the requested period.
Each qualifying movement must be non-opening, strictly negative, same-restaurant
and in the ingredient's exact canonical unit.

- `gross_recorded_waste_quantity = sum(-quantity_delta)` for those originals.
- `qualifying_waste_operation_count` counts each qualifying original once.
- `reversed_qualifying_waste_count` counts qualifying originals with a validated compensating reversal for this ingredient
  visible anywhere in the current snapshot, regardless of reversal date. Validation
  checks this ingredient's inverse delta and references; it does not certify sibling
  movements or whole-operation completeness.

Matching command retries already share durable operation evidence; do not sum
replayed results or count them as new waste. Do not deduplicate by reason text.

Require integer counts with `0 <= reversed_qualifying_waste_count <=
qualifying_waste_operation_count`.

Gross stays gross when an original is reversed. A later reversal may change
`reversed_qualifying_waste_count` on rereading the same date range while leaving gross
unchanged. This is current corrective context, not a period reversal total or a
historical as-of result. It never suggests that a reversed record still causes a
net stock deduction. Use movement history for the exact correction evidence.

**Example of proposed meaning:** waste entries of `125.2500` and `10.0000` grams
recorded on January 15 give gross `135.2500` grams and count 2. If the first is
reversed on January 16, that same January 15 report remains gross `135.2500`, with
reversed-original count 1 in a later snapshot. January 16 with no original waste
has gross `0.0000` in an initialized ledger, even though a correction was recorded
that day. This is illustrative contract arithmetic, not real development data.

Do not add net waste, effective waste, financial loss or waste rate in this slice.
Whether to restate an original period or attribute signed corrections to their own
period is a separate accounting/reporting decision; neither is implied here.

## Proposed response and exact representations

Return current `restaurant_id`, `ingredient_id`, `name`, `unit`, `is_active`,
requested `start_date`, `end_date`, the stored `timezone`, and
`calculation_basis = "recorded_gross_waste_before_corrections"`.

Include:

| Field | Meaning |
| --- | --- |
| `gross_recorded_waste_quantity` | Nonnegative exact four-place string, or null when no initialized ledger exists |
| `qualifying_waste_operation_count` | Count of period original waste evidence |
| `reversed_qualifying_waste_count` | Number of those originals reversed in the current snapshot |
| `coverage` | `ledger_unavailable` or `recorded_entries_only` |
| `opening_recorded_at` | Opening parent's aware UTC recorded timestamp, or null without history |
| `reconciliation` | Existing full-current-history status, saved quantity/time, ledger sum, difference, count and opening ID |

Do not return operation reasons, actor details, command keys, fingerprints or costs
in this aggregate. This is not an actor audit or financial report. Monetary
valuation cannot use current unit_cost as an undocumented historical loss estimate.

Use finite exact Decimal arithmetic independent of ambient precision. Serialize
quantities as four-place strings without floats, rounding, overflow or conversions.
Gross can exceed Numeric(12,4)'s single-movement bounds; use an aggregate type.
Never sum quantities across incompatible ingredients or canonical units.

## Coverage, zero and discrepancy

- No saved balance/history: `unknown_stock`, `ledger_unavailable`, null gross,
  null opening timestamp; counts zero describe absent recorded evidence, not
  observed zero physical waste.
- Saved balance without opening/history: `uninitialized`, `ledger_unavailable`,
  null gross/opening timestamp and zero counts. Preserve saved balance facts.
- Structurally valid initialized ledger: `recorded_entries_only`; calculate gross
  from recorded entries, including `0.0000` when none qualify. It means no
  original waste entry in that window, not proof of no physical disposal.
- An exact current balance discrepancy remains a separate `discrepancy` warning.
  It does not automatically invalidate the sum of structurally valid waste
  entries; return it alongside the recorded-only aggregate without repairing stock.
  The reconciliation summary describes the current snapshot, not a balance at
  the requested period's end.
- Invalid units, ownership, links, arithmetic or metadata fail the whole report.

An opening establishes recorded ledger initialization, not complete physical
coverage. `opening_recorded_at` is context, not a coverage watermark or cutoff:
never infer continuous recording after it, or invent waste before it. Historical
seed orders, current recipes and ML synthetic daily sales cannot reconstruct waste.

## Proposed consistent-read implementation

Use a fresh, clean, engine-bound PostgreSQL Session. Set repeatable-read and
read-only before any restaurant/timezone, ingredient or ledger query. Reject
pending caller transactions untouched before taking ownership.

Reuse the complete ingredient [loader](../backend/app/repositories/inventory_reconciliation.py)
and [reconciliation calculator](../backend/app/services/inventory_reconciliation.py),
plus the complete exposed metadata validation patterns in the
[history service](../backend/app/services/inventory_movement_history.py).
Retain nonblank, maximum-500-character reason validation for every parent, even
though reasons are omitted from this aggregate. Invalid out-of-window reasons
therefore fail safely. Validate full parent timestamps and reversal links before
selecting the period;
never hide corrupt out-of-window records through a date-filtered join.

Do not sum a paginated history API response or call its service and then query
restaurant/date context after it rolls back. Use complete source records from one
snapshot. Build and validate the result before ending the owned read transaction
with rollback, including failures. No row locks, flush, commit, stock repair,
movement creation or sequence advancement.

The 366-day cap bounds requested reporting dates, not full-history query cost.
Full-ledger validation remains proportional to all ingredient history; record
this limitation before a later approved performance optimization.

## Errors and future verification plan

Proposed safe details: `404 Ingredient not found.`; `500 Unable to read recorded
inventory waste.` Input errors use the normal `422` structure. Log sanitized
exception classes/codes only, without SQL, credentials or stored reasons.

After approval, targeted tests should verify:

1. Exact gross sums and original counts, repeated command evidence, no extra
   counting from receipt/adjustment/consumption/opening rows, and inactive history.
2. Local-date inclusivity, midnight boundaries, both DST directions, current
   timezone changes, invalid zones, malformed/missing/duplicate dates and range cap;
   future ranges and timezone overflow must follow the explicit rules above.
3. Waste reversal inside/outside the window; original outside the window;
   gross unchanged and corrective count based on the current snapshot only.
4. Unknown/uninitialized versus initialized empty-period zero; windows before/
   spanning opening; no physical coverage claim; legitimate discrepancy reporting.
5. Signed deltas, very large sums, low ambient Decimal precision, exact units,
   corruption or invalid timestamps outside the window, and foreign scope.
6. Coherent concurrent waste/reversal versus report reads; guarded fresh Session;
   rollback, read-only enforcement and unchanged rows/sequences on success/failure.
7. A transaction recorded within a past window but committed after the first read
   appears only in a subsequent snapshot; reports are not falsely labeled frozen.

Run targeted tests then the full backend suite in an authorized isolated migrated
PostgreSQL database. Seek Astra final review before declaring implementation done.
No tests were run for this documentation task; these are future acceptance cases.

## Non-goals and next gate

No application/schema/model/migration edits; no database inspection or changes;
no event-time/backdating implementation; no development stock activation; no waste
write endpoint; no Cognito, public-write authorization rollout or completed-order
reversal; no frontend, ML or agent work; no physical/financial loss estimates.
Protected backend progress and presentation files remain untouched.

Explorer confirmed the report is missing and the writers/history reader are reusable.
Astra plan review supported this slice and requested explicit future-date behavior,
current-snapshot correction naming, count bounds, current versus period-end balance
labels and late-commit visibility; those clarifications are incorporated here.
Final Astra review found no architectural blockers. Its clarifications on
single-ingredient reversal validation and omitted-reason validation are incorporated.
Source/document links and whitespace checks passed; no backend tests were rerun
for this design-only task.
The single recommended next task is **approval of the proposed waste-reporting
policies**, followed by their smallest complete backend read implementation.
Frontend/agent low-stock acceptance remains separately deferred.
