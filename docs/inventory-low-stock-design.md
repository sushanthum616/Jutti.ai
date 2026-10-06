# Inventory low-stock policy proposal

Status: **Proposed; threshold semantics require team approval before implementation.**
Source checkpoint: `64bb410` after cancellation execution and MVP guidance merged.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Retain the roadmap's M3 inventory designation alongside the M2A working label.
Week labels describe the project plan, not the calendar.

## 1. Purpose and current state

Define the next small deterministic inventory capability: compare saved ingredient
stock with an explicitly configured quantity threshold. The stock design calls for
this separate proposal; the roadmap includes threshold boundary/unknown-stock cases.
This document does not assert approval or overall milestone completion.

Current backend provides saved balances, current-recipe consumption estimates,
manual planned-demand shortage preview, internal stock transactions, reconciliation,
order completion and open-order cancellation. There is no backend threshold field,
low-stock calculation, configuration writer or low-stock route. Frontend demo risk
labels are not evidence that this backend policy exists.

This task creates documentation only. No model, migration, service, route, test,
database, dependency, authentication or teammate-owned code changes are authorized
by the proposal. Existing internal M2A work remains unblocked by provisioning;
public-write rollout still requires its separate authentication/authorization gate.

## 2. Proposed policy and representation

Propose at most one configured policy for each ingredient in its owning restaurant.
The logical configuration records ingredient/restaurant identity, an explicit
nonnegative threshold quantity, and the ingredient's canonical unit at configuration.
Policy may be configured before a balance is recorded; do not attach its existence
to the presence of an Inventory row.

- No threshold value is inferred from stock, sales, recipes, forecasts or an LLM.
- No default cutoff or business threshold values are supplied by this design.
- Absence of policy means **unconfigured**, never an implicit zero threshold.
- An explicit zero threshold is valid and differs from unconfigured.
- Quantity uses exact Decimal arithmetic within the existing `Numeric(12, 4)`
  range: zero through `99999999.9999`. Reject excess precision, negative/nonfinite
  values and overflow; never round inputs to make them fit.
- Persist the configured unit with the quantity. It must exactly match the current
  ingredient unit before comparison. No conversion or silent reinterpretation.

Physical schema is a later bounded decision. Use one consistent absence
representation and reject partially populated configurations. This proposal does
not select a new table, alter Ingredient or introduce migrations.

Keeping the configured unit detects a stale threshold when ingredient units change;
it does not resolve unit changes for existing balances, recipes or ledger evidence.
No ingredient-unit editing is introduced here.

## 3. Proposed comparison and meaning

For an active ingredient with a valid configured policy and known saved balance:

**low stock = quantity_on_hand <= threshold_quantity**

The boundary is inclusive. A known saved balance greater than the threshold is
**above this threshold**, not a guarantee of healthy/reconciled stock or enough
stock for a menu plan. This is neither demand forecasting nor the existing
planned-demand shortage calculation. Do not subtract estimated consumption again.

The assessment is read-only: no deduction, reservation, receipt, waste, adjustment,
opening, repair or order transition. It does not reconcile or certify ledger health.
Use the saved balance and its timestamp; assessment time does not make that balance
fresh. An uninitialized saved balance may be compared without claiming it is an
activated/reconciled stock ledger.

## 4. Proposed statuses and precedence

First validate selected restaurant/ingredient ownership, row uniqueness, exact
quantities, configuration completeness and unit compatibility. Malformed or
foreign-scoped data must fail the assessment safely before any status is assigned.
Do not let `inactive` or `unknown_stock` conceal corrupt configuration.

For structurally valid records, propose:

| Priority | Condition | Status / meaning |
| --- | --- | --- |
| 1 | Ingredient is inactive | `inactive`: retained for visibility, excluded from active low-stock alerts. |
| 2 | Active ingredient has no recorded balance | `unknown_stock`: comparison cannot be performed; quantity/time remain null. |
| 3 | Active ingredient has stock but no configured threshold | `unconfigured`: quantity is known but no threshold assessment exists. |
| 4 | Active ingredient has both; quantity <= threshold | `low_stock`: saved stock is at or below this configured boundary. |
| 5 | Active ingredient has both; quantity > threshold | `above_threshold`: saved stock exceeds this threshold only. |

Preserve independent facts, not only the priority label: ingredient ID/name/unit,
restaurant ID, `is_active`, nullable saved quantity/time, and nullable threshold/unit.
An inactive ingredient with no balance still has null stock fields. An active
ingredient missing both stock and policy has `unknown_stock` and null threshold;
the missing policy must remain visible. Never fabricate zero for a missing row.

Later output representations should retain existing four-decimal JSON string and
UTC-aware timestamp conventions. No HTTP response schema or endpoint is created
by this document.

## 5. Scope, consistency and failure behavior

Resolve ingredients within the chosen restaurant. Validate every relevant balance
and configuration against its actual parent/restaurant; do not hide inconsistent
ownership behind filters and report it as ordinary missing stock. Duplicate
balances/configurations, invalid quantities and unit mismatches are integrity or
configuration errors, not ordinary healthy/unknown statuses. Current ingredient
units and, when policy exists, configured-unit snapshots must be nonblank strings
within the existing 50-character bound. Compare them exactly without trimming, case folding or
conversion; malformed units fail before status assignment, even without a threshold.

A missing restaurant is distinct from an existing restaurant with no ingredients.
An explicitly selected missing or foreign ingredient cannot be silently assessed
or omitted. Exact error codes and public HTTP mappings are later contract work.

Use one coherent database snapshot for the eventual read. A single suitable joined
statement or an equivalent reviewed read-only transaction may provide it; separate
uncoordinated reads must not claim a coherent result during concurrent stock/policy
changes. Preserve source timestamps and expose no mixed old/new comparison.

Configuration must eventually be restricted to eligible trusted internal callers
under an agreed restaurant-scoped policy; no client role or arbitrary restaurant ID
authorizes a change. Do not expose a public configuration writer before the existing
public-authentication gate. Concrete configuration execution and permissions are
separate implementation decisions, not provisioning prerequisites for the pure
calculation or internal M2A development.

## 6. Acceptance matrix for later implementation

These are planned cases, not tests run or functionality implemented by this task.
Illustrative values below define arithmetic cases, not real restaurant settings.

| Case | Proposed expected outcome |
| --- | --- |
| Active: stock 9.0000, threshold 10.0000, matching unit | `low_stock`. |
| Active: stock 10.0000, threshold 10.0000 | `low_stock` at the inclusive boundary. |
| Active: stock 10.0001, threshold 10.0000 | `above_threshold`; no rounding across the boundary. |
| Active: known stock 0.0000, explicit threshold 0.0000 | `low_stock`; zero is recorded and configured. |
| Active: stock 0.0001, explicit threshold 0.0000 | `above_threshold`. |
| Active: no balance, valid threshold | `unknown_stock`; quantity/time null, threshold retained. |
| Active: known balance, no policy | `unconfigured`; saved quantity/time retained. |
| Active: no balance and no policy | `unknown_stock`, with stock and threshold independently null. |
| Inactive: valid present/missing stock and valid present/missing policy | `inactive`, with the actual nullable facts preserved and no active alert. |
| Minimum/maximum exact quantities | Accepted without float conversion or rounding. |
| Negative, nonfinite, excessive precision or overflow | Reject input/configuration; do not coerce into a valid cutoff. |
| Blank, non-string or overlength ingredient unit (even with no policy), or malformed unit on a configured policy | Reject before status assignment; absent policy itself remains valid. |
| Threshold unit differs from Ingredient.unit, including inactive ingredient | Integrity/configuration failure; no conversion or misleading status. |
| Missing/foreign parent, foreign balance/policy, duplicates or partial policy | Fail safely; no silent omission or invented zero. |
| Existing restaurant with no ingredients | Valid empty assessment; distinguish missing restaurant. |
| Concurrent stock/policy change | Output belongs to one coherent snapshot. |
| Read assessment and repeated read | No business records, balances, movements or sequences changed. |

## 7. Non-goals and implementation sequence

No automatic purchases, suppliers, expiry/batch tracking, unit conversion, safety
stock optimization, ML-derived thresholds, forecast-to-plan conversion, waste
metrics, movement-history API, frontend controls or agent tools are included.
No changes to existing inventory, consumption or shortage APIs are proposed.
No stock/order writer behavior or cancellation/reversal scope changes.

Keep one small task at a time after explicit policy approval:

1. Implement the pure comparison and strict representations with database-free
   boundary/absence/unit tests using accepted semantics.
2. Separately choose and validate the minimal persistence representation and
   migration, preserving existing rows and leaving thresholds unconfigured.
3. Add the restaurant-scoped read service and isolated snapshot/ownership tests.
4. Agree any read API/consumer contract and configuration execution separately.
   Public writes remain behind their existing auth gate.

This is a proposed sequence, not approval to perform those tasks or reorder other
agreed team work. No real threshold values or production administrator assignments
are inferred. Team/owner selects the next implementation step after review.

**Single next task:** approve or revise this low-stock policy, especially the
inclusive boundary, unit retention and inactive/unknown/unconfigured semantics.
This proposal does not replace the pending overall M2A teammate acceptance record.

## Repository evidence

- [Stock design: thresholds and later intelligence](inventory-stock-design.md#authorization-and-later-intelligence-scope)
- [Roadmap inventory milestone](milestone-roadmap.md#m3--inventory-operations-and-deterministic-intelligence)
- [Current ingredient model](../backend/app/models/ingredient.py)
- [Current saved-balance model](../backend/app/models/inventory.py)
- [Current balance representation](../backend/app/schemas/inventory.py)
- [Existing saved-stock API](../backend/app/api/inventory.py)
- [Current-recipe consumption contract](ingredient-consumption-api-contract.md)
- [Manual shortage-preview contract](inventory-shortage-api-contract.md)
- [Implemented internal cancellation contract](order-cancellation-execution-contract.md)
- [Approved MVP authentication boundary](identity-admin-invocation-design.md)
