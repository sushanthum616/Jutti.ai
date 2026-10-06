# Inventory low-stock read API contract proposal

Prepared October 6, 2026 against main `d9b63c8`.
Milestone: **#2A — Inventory Intelligence**, project stage **Week 5**.
Status: **Proposed HTTP/consumer contract; endpoint not implemented.**

The team approved the low-stock business policy. Its pure calculation, threshold
persistence and restaurant-scoped read service are implemented. This document
proposes the next HTTP boundary without changing that policy, adding routes,
configuring real thresholds, or recording overall milestone acceptance.

## Proposed request and scope

```text
GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock
```

- Parsed restaurant ID must be an integer from `1` through `2147483647`, following
  the existing backend path-validation convention.
- No query parameters are supported in this first slice. Reject any supplied
  query parameters with 422 before database access, including filters, dates,
  ingredient IDs, stock/threshold overrides and repeated keys.
- The request has no body. Client-provided quantities, units, roles or restaurant
  overrides never configure thresholds, authorize access or change the result.
- Assess all ingredients owned by this restaurant, including inactive ingredients
  and ingredients without stock or a configured threshold. No pagination or
  ingredient selection is introduced; do not imply partial results are complete.
- Reuse `get_inventory_low_stock(session, restaurant_id)` and the existing
  `InventoryLowStockRead` response. No alternate arithmetic or new migration.
- The saved-inventory, usage and planned-demand shortage endpoints remain unchanged.

This first exposure is for the existing trusted local development environment.
Restaurant IDs and ownership checks are not authentication or authorization.
Approved Cognito/PostgreSQL identity decisions remain unchanged; broader access
requires its separately implemented and verified access boundary. This proposal
adds no auth mechanism and does not block internal Milestone #2A development.
Public threshold/stock writes remain behind the existing auth/authorization gate.

## Proposed successful response

`200 OK` returns one object with exactly these fields:

| Field | JSON representation |
| --- | --- |
| `restaurant_id` | Requested restaurant's positive bounded integer ID. |
| `calculation_basis` | Literal `saved_stock_and_configured_thresholds`. |
| `ingredients` | Array ordered by ascending, unique `ingredient_id`; includes every selected ingredient. |

An existing restaurant with no ingredients and no inconsistent relevant child
records returns `ingredients: []`. A missing restaurant is 404, not an empty
assessment. Corrupt relevant children are failures, not ordinary empty results.

Every ingredient contains all nine keys, including explicit nulls:

| Field | JSON representation |
| --- | --- |
| `ingredient_id` | Positive bounded integer ID; unique within the returned array. |
| `name` | Stored string, at most 150 characters; no invented or normalized name. |
| `unit` | Stored nonblank canonical-unit string, at most 50 characters; preserve exactly. |
| `is_active` | Boolean, not a number or string. |
| `quantity_on_hand` | Four-decimal string from `0.0000` through `99999999.9999`, or null when no saved balance exists. |
| `stock_updated_at` | Saved balance timestamp normalized to UTC, ISO 8601 with `Z`, or null with absent stock. |
| `threshold_quantity` | Explicit configured four-decimal string in the same range, or null when no policy exists. |
| `threshold_unit` | Exact configured unit snapshot, matching `unit`, or null with absent policy. |
| `status` | One of `inactive`, `unknown_stock`, `unconfigured`, `low_stock`, `above_threshold`. |

Quantity and stock timestamp are present together or both null. Threshold quantity
and threshold unit are present together or both null. Zero is an explicit value;
absence never becomes zero. JSON quantities remain exact strings; finite Decimal
validation happens before serialization without rounding malformed inputs to fit.
The internal tuple serializes as a JSON array. No cost, threshold-record ID,
configuration timestamp, forecast, ledger total or freshness certificate is added.

## Status precedence and meaning

Validate the entire selected state before assigning statuses. Wrong-restaurant or
orphan children, duplicate records, malformed quantities/timestamps/units and a
stale threshold unit fail the whole assessment, even for inactive ingredients or
missing stock. Do not return an apparently successful partial assessment.

For valid records, the implemented priority is:

| Priority | Condition | Status |
| --- | --- | --- |
| 1 | Ingredient inactive | `inactive`; exclude from active alerts but retain actual nullable facts. |
| 2 | Active ingredient, no saved balance | `unknown_stock`; retain the independent policy facts if present. |
| 3 | Active ingredient, saved balance, no policy | `unconfigured`; retain saved quantity and timestamp. |
| 4 | Active ingredient, both facts, quantity <= threshold | `low_stock`; equality and explicit zero/zero qualify. |
| 5 | Active ingredient, both facts, quantity > threshold | `above_threshold`; no claim of enough stock for a menu plan. |

An active ingredient missing both stock and policy is `unknown_stock` with both
facts absent. `inactive` never hides invalid data. Comparisons use exact compatible
units without conversions, trimming or case folding.

Illustrative response only; these are not current development records or approved
real threshold settings:

```json
{
  "restaurant_id": 1,
  "calculation_basis": "saved_stock_and_configured_thresholds",
  "ingredients": [
    {
      "ingredient_id": 1,
      "name": "Synthetic rice",
      "unit": "grams",
      "is_active": true,
      "quantity_on_hand": "10.0000",
      "stock_updated_at": "2026-01-15T18:00:00Z",
      "threshold_quantity": "10.0000",
      "threshold_unit": "grams",
      "status": "low_stock"
    },
    {
      "ingredient_id": 2,
      "name": "Synthetic chickpeas",
      "unit": "grams",
      "is_active": true,
      "quantity_on_hand": null,
      "stock_updated_at": null,
      "threshold_quantity": "5.0000",
      "threshold_unit": "grams",
      "status": "unknown_stock"
    }
  ]
}
```

## Proposed HTTP errors

Keep the existing backend error-envelope convention; no global handler redesign.
These HTTP mappings require implementation and tests after contract agreement.

| HTTP | Condition | Response |
| --- | --- | --- |
| 404 | Restaurant missing in the selected scope. | `{"detail": "Restaurant not found."}` |
| 422 | Invalid path ID or any unsupported query parameter. | Standard FastAPI validation list in `detail`, with path/query locations; reject before SQL. |
| 500 | Database failure or `InventoryLowStockConsistencyError`. | `{"detail": "Unable to assess inventory low stock."}` |

The internal consistency code is `low_stock_state_inconsistent`. It is not a new
public success status or a claim of a stable public error-code envelope. Log only
safe exception class/code information; do not return stored rows, SQL, connection
credentials, full exception text or traceback. Missing stock/policy is not a 404
or 500. Read/consistency failures must not become `ingredients: []`, zero quantities,
demo data or partial successful results.

## Consistency and preservation guarantees

The implemented repository executes one typed scalar SELECT for restaurant
existence, selected ingredients and relevant stock/policy rows. Child reads include
both ownership directions so a selected-restaurant balance pointing to a foreign
ingredient, or a foreign-restaurant balance pointing to a selected ingredient,
cannot be silently omitted. Scalar reads avoid stale ORM identity-map values.

A result belongs to one database statement snapshot. An existing caller transaction
may supply an older snapshot and its own already-flushed writes; coherent does not
mean latest. The service neither flushes pending work nor refreshes ORM objects,
changes isolation, commits or rolls back the caller transaction. The future router
will use the existing request-scoped database dependency and session lifecycle.

Assessment does not configure policy, update timestamps, reconcile the ledger,
restore/deduct/reserve stock, create movements or purchases, or transition orders.
`stock_updated_at` is the source balance's saved timestamp, not the assessment time.
An uninitialized balance may be assessed without being certified as ledger-backed.
Concurrent changes may make a later request differ; repeated requests against
unchanged state retain the same facts and statuses.

## Consumer responsibilities and acceptance handoff

Frontend and agent owners review this proposed shape before integration. They must:

- Verify restaurant context, calculation basis, unique sorted ingredient IDs,
  required nullable pairs and supported status labels. Preserve exact quantities
  and units; do not independently recalculate official status from floats.
- Display unknown stock and unconfigured policy separately. A successful empty
  restaurant is distinct from a failed load. Never substitute demo values or
  present `above_threshold` as enough stock for demand or as reconciled inventory.
- Preserve source timestamps without calling the assessment fresh/live inventory.
  Clear stale assessments when restaurant context changes; retain explicit
  unavailable/error/retry states for failed requests.
- Do not add threshold-edit controls, stock writes, automatic ordering or agent
  actions through this read. Frontend and agent changes are separate owned tasks.

Future HTTP acceptance must cover route/OpenAPI registration; positive ID bounds;
422 before SQL for unsupported/repeated queries; 404 versus valid empty; every
status/nullable-pair/boundary case; exact four-place strings and UTC timestamps;
whole-response failure for malformed or foreign-scoped state; sanitized database
errors; and an unchanged original inventory API. Against an owned scratch database,
verify one SELECT, no commits, and unchanged rows/sequences. Consumer checks and
real browser evidence require their own later verification.

## Verified foundation versus pending work

Historical verification for read-service commit `2b040ab` (merged in PR #74):

- **227** targeted database-free tests passed.
- **24** targeted PostgreSQL tests passed.
- **3,871** full backend tests passed, zero failures/errors/skips, two warnings.
- Astra final review found no blockers. Owned scratch database was deleted;
  development schema, rows and sequences were unchanged.
- Coverage includes coherent atomic balance/policy updates, stale ORM objects,
  pending work, prior repeatable-read snapshots and caller-owned flushed writes.

These results verify the internal foundation, not this proposed HTTP endpoint.
Documentation verification today: **187** existing database-free schema/calculation
tests passed; the illustrative JSON round-trips exactly through the existing
response schema, and all ten local source links resolve. Astra documentation
review found no blockers. No database operations or full-suite rerun were performed.
These checks do not verify an HTTP route, consumer integration or new team
milestone acceptance.

**Single next backend task after this contract is agreed:** add the read-only HTTP
route using the existing service/response and verify the proposed HTTP behavior.
Configuration execution, public writes/auth rollout, forecasting, frontend and
agent consumers remain separate tasks. Milestone #2A remains in progress.

## Source references

- [Approved low-stock policy](inventory-low-stock-design.md) — its proposal header
  and pre-implementation inventory are historical; the user's explicit approval
  and merged implementation supersede those status statements.
- [Low-stock response and projections](../backend/app/schemas/inventory_low_stock.py)
- [Calculator and scoped read service](../backend/app/services/inventory_low_stock.py)
- [Single-statement repository](../backend/app/repositories/inventory_low_stock.py)
- [Service tests](../backend/tests/test_inventory_low_stock_service.py)
- [PostgreSQL verification tests](../backend/tests/test_inventory_low_stock_postgres.py)
- [Threshold persistence](../backend/app/models/inventory_threshold.py)
- [Existing saved-inventory contract](inventory-api-contract.md)
- [Planned-demand preview contract](inventory-shortage-api-contract.md)
- [Milestone roadmap](milestone-roadmap.md) — retain its M3 inventory designation
  alongside the working M2A label; no milestone sequence is changed here.
