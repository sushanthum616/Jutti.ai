# Inventory low-stock read API contract

Originally proposed October 6, 2026 against main `d9b63c8`.
HTTP slice verified October 6, 2026 on `feature/inventory-low-stock-api`, from main
`c190670`. Milestone: **#2A — Inventory Intelligence**, project stage **Week 5**.
Status: **Private-read boundary implemented on `feature/low-stock-read-authorization`,
from main `c4ba3d2`, under the owner's November 2 approval.** Merge/deployment waits
for coordinated consumer/runtime cutover; no live configuration is changed here.
See the [approved authorization design](inventory-low-stock-authorization-design.md).
Historical unauthenticated verification below remains tied to its original source.

Configured local checkpoint: [approved synthetic configuration/replay verification](inventory-threshold-demo-verification.md)
records revision `9eaf31c8d742` and the retained Rice policy. The earlier HTTP-slice
counts, empty-policy assumptions and migration checkpoint below are historical.
Use the [configured consumer handoff](inventory-low-stock-handoff.md) for current
frontend/agent integration work; browser/tool acceptance remains pending.

The team approved the low-stock business policy. The HTTP route now reuses its
implemented calculator, threshold persistence and restaurant-scoped read service.
This document records the verified read boundary without configuring real thresholds
or recording overall milestone acceptance.

## Request and scope

```text
GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock
```

- Parsed restaurant ID must be an integer from `1` through `2147483647`, following
  the existing backend path-validation convention.
- Require one `Authorization: Bearer <access-token>` using the configured Cognito
  runtime and current active PostgreSQL link/User membership. Only exact owner/
  manager roles may read their own restaurant; staff remains eligible for `/me`
  context but is denied this report.
- No query parameters are supported. After authentication, role/path/scope checks,
  reject supplied keys with generic 422 before **report** SQL, including filters,
  dates, ingredient IDs, stock/threshold overrides and repeats. Identity SQL occurs
  first; the old before-any-database-access guarantee is superseded.
- No request body is declared or parsed. Supplied body content, including malformed
  JSON, is ignored rather than validated. Client-provided quantities, units, roles
  or restaurant overrides never configure policy, authorize access or change the read.
- Assess all ingredients owned by this restaurant, including inactive ingredients
  and ingredients without stock or a configured threshold. No pagination or
  ingredient selection is introduced; do not imply partial results are complete.
- Reuse `get_inventory_low_stock(session, restaurant_id)` and the existing
  `InventoryLowStockRead` response. No alternate arithmetic or new migration.
- The saved-inventory, usage and planned-demand shortage endpoints remain unchanged.

A foreign parsed restaurant ID returns generic 403 before requested-target
existence/report access. There is no public fallback: default unconfigured startup
returns 401 for missing credentials and 503 for syntactically valid Bearer input.
The existing success payload and ignored-body behavior stay unchanged.

The scoped browser CORS policy still permits Authorization preflight only at `/me`
when enabled. This implementation does not extend it to this route, choose real
origins, modify AWS or complete browser acceptance. Other APIs retain their existing
access behavior. Public writes and wider privacy/deployment gates remain separate.

## Successful response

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

## HTTP errors

The router uses the existing backend error-envelope convention without changing
global handlers. These mappings are implemented and verified.

| HTTP | Condition | Response |
| --- | --- | --- |
| 401 | Missing/malformed/rejected credential, before Session creation | `{"detail": "Authentication required."}` |
| 403 | Unusable context, denied role or foreign restaurant | `{"detail": "Access denied."}` |
| 404 | Report returns None after successful matching-restaurant admission | `{"detail": "Restaurant not found."}` |
| 422 | Invalid path or query after authentication/role and applicable scope checks | `{"detail": "Unsupported request input."}`; no validation-list/request-value echo |
| 500 | Corrupt context/factory/result, report SQL/consistency or serialization failure | `{"detail": "Unable to assess inventory low stock."}` |
| 503 | Missing runtime/factory, provider/identity-store/factory outage or cleanup failure | `{"detail": "Authentication service unavailable."}` |

Every controlled success/error is `Cache-Control: no-store`; final 401 responses
also carry `WWW-Authenticate: Bearer`. Authentication/role failures outrank invalid
path/query, and foreign scope outranks query errors. Ordinary cleanup failure can
replace a prepared response with 503. Nonmatching routes/methods/framework redirects
retain their own behavior; do not extend this precedence to all 404/405 responses.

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
changes isolation, commits or rolls back the caller transaction. The private
HTTP boundary owns one fresh conventional Session bound to one Engine for context
and report. Both reads/serialization/rollback/close share one worker, without
commit/autoflush. Context and report are separate READ COMMITTED statement
snapshots: an admitted request may finish after identity changes; next requests
resolve again. The router no longer uses ordinary `get_db` for this protected read.

Assessment does not configure policy, update timestamps, reconcile the ledger,
restore/deduct/reserve stock, create movements or purchases, or transition orders.
`stock_updated_at` is the source balance's saved timestamp, not the assessment time.
An uninitialized balance may be assessed without being certified as ledger-backed.
Concurrent changes may make a later request differ; repeated requests against
unchanged state retain the same facts and statuses.

## Consumer responsibilities and acceptance handoff

Frontend and agent owners review this implemented contract before integration. They must:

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

The earlier unauthenticated HTTP/SQL counts and validation precedence below are
historical. Current tests preserve the exact business cases under trusted
synthetic context, add signed identities and denial-before-report evidence, and
check fresh permissions, single-Engine ownership, cleanup and admission races.
See the [implementation checkpoint](inventory-low-stock-authorization-design.md)
for observed local/hosted evidence and exclusions. Consumer/browser acceptance
remains separate.

## Verified foundation versus pending work

Historical verification for read-service commit `2b040ab` (merged in PR #74):

- **227** targeted database-free tests passed.
- **24** targeted PostgreSQL tests passed.
- **3,871** full backend tests passed, zero failures/errors/skips, two warnings.
- Astra final review found no blockers. Owned scratch database was deleted;
  development schema, rows and sequences were unchanged.
- Coverage includes coherent atomic balance/policy updates, stale ORM objects,
  pending work, prior repeatable-read snapshots and caller-owned flushed writes.

These historical results verify the internal foundation. The earlier documentation
checkpoint also passed **187** database-free tests and validated the example/links;
it did not exercise an HTTP endpoint.

Historical unauthenticated HTTP-slice verification — October 6, 2026:

- **257** targeted database-free HTTP/service/schema/calculation tests passed,
  including **30** new HTTP tests.
- **25** PostgreSQL HTTP tests passed using the real route, service and repository.
- **3,926** full backend tests passed, zero failures/errors/skips, two existing
  dependency deprecation warnings.
- Tests verified all 15 application tables at Alembic revision `66026180a7bf` in
  an owned temporary database; that database was deleted after the run.
- Development database schema, rows and sequences were unchanged. No migrations
  were applied to development, no dependencies installed, and no real thresholds set.
- An actual SQL failure returned the safe 500 response, released its request session,
  and a following request recovered through a new session.

Runtime prerequisite for the private implementation: apply the existing current
migration chain, including threshold and identity-link persistence. The guarded
PostgreSQL fixture expects head `54e79c2ab610`; `66026180a7bf` above is an earlier
historical checkpoint, not a sufficient private-route prerequisite. No new
migration is added or applied locally by this slice. Missing identity storage
fails account resolution; missing report storage fails the assessment, never a
successful unconfigured report. Verify target revision/schema separately; any
development migration requires its own authorization.

Consumer integration and real browser acceptance remain unverified by this slice.
Configuration execution, public writes/auth rollout, forecasting, frontend and
agent consumers remain separate tasks. Milestone #2A remains in progress.

The previously recommended local migration task is complete for the recorded
synthetic environment; check other targets independently. **Single next task:**
use the configured consumer handoff to coordinate read acceptance with frontend
and agent owners, without configuration or stock writes.

## Source references

- [Approved low-stock policy](inventory-low-stock-design.md) — its proposal header
  and pre-implementation inventory are historical; the user's explicit approval
  and merged implementation supersede those status statements.
- [HTTP route](../backend/app/api/inventory_low_stock.py)
- [HTTP boundary tests](../backend/tests/test_inventory_low_stock_api.py)
- [PostgreSQL HTTP tests](../backend/tests/test_inventory_low_stock_api_postgres.py)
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
