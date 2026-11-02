# Configured low-stock read integration handoff

Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Prepared October 7, 2026 against `7671392` after PR #92 merged.
Week labels describe the project plan, not the calendar.
Owners: **Sushant — backend/database; Samir — frontend; Ronish — agents**.
Status: **backend read and one configured synthetic API/PostgreSQL demonstration
verified; low-stock frontend/agent consumers and their acceptance remain pending**.

**November 2 private-read implementation:** the owner approved the
[authorization policy](inventory-low-stock-authorization-design.md). The feature
branch now requires a valid access token and current same-restaurant owner/manager.
**Hold merge/deployment until consumer/runtime cutover is coordinated.** CORS
still permits Bearer preflight only at `/me`; no live origins or AWS settings are
changed. Dated configured-demo evidence below predates this authorization change.

## 1. What is available now

Use the implemented read-only assessment:

`GET /api/v1/restaurants/{restaurant_id}/inventory/low-stock`

It returns saved stock and independently configured thresholds with an official
status for each restaurant ingredient. It does not calculate demand/recipe
requirements, place purchases, reconcile a ledger, configure thresholds or change
stock. No frontend form or agent write is authorized by this handoff.

Reuse the [producer contract](inventory-low-stock-api-contract.md),
[response schema](../backend/app/schemas/inventory_low_stock.py) and
[verified synthetic case](inventory-threshold-demo-verification.md).
The older contract's migration/test checkpoint remains historical; the local
configuration now includes the retained Rice policy described below.

The current frontend has saved inventory, usage and shortage adapters/screens,
but no consumer of this configured low-stock endpoint. Demo low-stock fixture
labels are not configured API evidence. The current manager graph has `get_stock_levels`
for saved balances, not threshold assessment. They are useful reuse points, not
claims that low-stock integration is already done.

## 2. Request, target and restaurant context

| Boundary | Contract |
| --- | --- |
| Method and full path | GET `/api/v1/restaurants/{restaurant_id}/inventory/low-stock` |
| Credential/role | One Bearer access token; active linked same-restaurant owner/manager after the coordinated cutover |
| ID | Parsed positive integer from `1` through `2147483647`, checked after identity/role |
| Query parameters | None; keys return generic 422 after identity/role/scope, before report SQL |
| Request body | None declared; supplied content is ignored, not validated |
| Result scope | All restaurant ingredients, including inactive and missing-fact rows; no pagination |
| Target | Existing backend API, not the separate agent query service |

When the configured base URL already ends in `/api/v1`, the relative path is
`/restaurants/{restaurant_id}/inventory/low-stock`. Do not append `/api/v1` twice.
The usual local backend is port 8000; the agent query API on 8001 does not supply
this route. Agree the actual public API base URL, reachable target and exact
browser CORS origin with the backend owner before live validation.

For the private cutover, use the restaurant from the trusted current-user context,
not an arbitrary picker value; send its access token only to the approved backend
route. Update denied/expired/unavailable and stale-request handling before cutover.
Samir PR #143's current report adapter has no token and must be coordinated.
Agent access requires a separate approved end-user scope contract.

Send no filters, dates, ingredient IDs, quantities, roles or threshold overrides
as query/body fields. Filter a fully validated result locally if needed, explicitly
labeling a subset. Do not claim server filtering or a dated reporting period.

For the private route, authenticated `/me` membership is authoritative. Samir's
selected-restaurant state must be constrained to that membership, never treated
as permission. Ronish's future tool must use separately approved trusted end-user
scope, never LLM-supplied restaurant IDs, custom URLs or actor claims. Validate
response scope too. These consumer checks supplement the implemented backend
owner/manager admission; they do not replace credential verification or authorize
broader access. Consumer/runtime cutover and any browser CORS extension remain gated.

## 3. Strict response and exact data handling

Top-level keys are exactly `restaurant_id`, `calculation_basis`, `ingredients`.
Require matching restaurant ID and literal
`saved_stock_and_configured_thresholds`. Ingredient IDs must be positive bounded
integers, unique and ascending. Do not combine assessment rows with earlier stock,
recipe or demo results to reconstruct official status.

Every item has all nine fields, including explicit nulls:

| Field | Required handling |
| --- | --- |
| ingredient_id | Positive bounded integer; stable identity within this response |
| name | Stored string, max 150; preserve it rather than fabricate/normalize names |
| unit | Nonblank string, 1–50; preserve exact spelling/case/whitespace |
| is_active | Actual boolean, never coerced from text/numbers |
| quantity_on_hand | Exact four-place nonnegative decimal string, or null |
| stock_updated_at | Saved UTC ISO timestamp, or null paired with absent quantity |
| threshold_quantity | Exact four-place nonnegative decimal string, or null |
| threshold_unit | Exact unit equal to `unit`, or null paired with absent threshold |
| status | One of the five supported status labels, consistent with the facts |

Both quantities are bounded by `0.0000` and `99999999.9999`. Canonical text has
one to eight integer digits, no unnecessary leading zeros and exactly four decimal
places. Zero is `0.0000`, not absence; floats, exponent notation, signed strings,
NaN/infinity, missing keys and malformed null pairs are not accepted response data.
No client rounding or unit conversion may change these saved facts.

Keep quantities as strings or exact decimals. Existing frontend shortage validation
uses scaled BigInt comparisons; that pattern can validate status consistency
without binary floats. Agent schemas can use exact Decimal validation. Use the
returned backend status for presentation; validation is not a new business formula
or permission to choose a cutoff. Reject the entire malformed assessment rather
than show partially validated rows as successful data.

Do not invent currency, forecast horizon, request timestamp, threshold-record ID,
policy configuration timestamp, risk score, days remaining or shortage quantity:
none of those fields exists in this response. `stock_updated_at` is not request
time and does not certify current stock freshness or ledger health.

## 4. Status precedence and display meaning

All facts must first pass integrity/unit checks, including inactive rows.
For a valid response, the priority is:

| Priority | Condition | Status / suggested label |
| --- | --- | --- |
| 1 | Inactive ingredient | `inactive` — Inactive; retain facts, exclude active alerts |
| 2 | Active, missing saved balance | `unknown_stock` — Stock unknown; retain any independent threshold |
| 3 | Active, balance exists, policy absent | `unconfigured` — Threshold not configured |
| 4 | Active, both facts, stock <= threshold | `low_stock` — At or below configured threshold |
| 5 | Active, both facts, stock > threshold | `above_threshold` — Above configured threshold |

Missing both stock and policy is `unknown_stock`, not `unconfigured` or low/zero.
A known zero balance and zero threshold is low at equality. An inactive ingredient
may retain valid stock/policy facts but is not an active alert. A threshold-unit
mismatch is invalid even when inactive or stock is missing.

`above_threshold` does not mean enough for a menu plan. `low_stock` does not prove
a future stockout or specify a purchase quantity. Planned shortages and current-
recipe usage have their own contracts and must remain distinct.

## 5. Recorded configured synthetic case

This is the exact response captured after the approved internal creation/retry,
not a new request performed by this documentation task:

```json
{
  "calculation_basis": "saved_stock_and_configured_thresholds",
  "ingredients": [
    {
      "ingredient_id": 1,
      "is_active": true,
      "name": "Rice",
      "quantity_on_hand": "5000.0000",
      "status": "low_stock",
      "stock_updated_at": "2026-01-15T18:00:00Z",
      "threshold_quantity": "5000.0000",
      "threshold_unit": "grams",
      "unit": "grams"
    },
    {
      "ingredient_id": 2,
      "is_active": true,
      "name": "Chickpeas",
      "quantity_on_hand": "3000.0000",
      "status": "unconfigured",
      "stock_updated_at": "2026-01-15T18:00:00Z",
      "threshold_quantity": null,
      "threshold_unit": null,
      "unit": "grams"
    },
    {
      "ingredient_id": 3,
      "is_active": true,
      "name": "Tomato",
      "quantity_on_hand": "2000.0000",
      "status": "unconfigured",
      "stock_updated_at": "2026-01-15T18:00:00Z",
      "threshold_quantity": null,
      "threshold_unit": null,
      "unit": "grams"
    }
  ],
  "restaurant_id": 1
}
```

Recorded local revision: `9eaf31c8d742`, 17 application tables. Restaurant `1` is
`RestroPilot Demo (Synthetic)` in `America/Los_Angeles`. The approved Rice
threshold is an explicit synthetic equality demonstration, not a recommended
business reorder policy. Saved balances/timestamps were preserved; 21 original
records plus one threshold/command/event now total 24 application records.
IDs and this fixture are specific to the verified local environment.

The [verification record](inventory-threshold-demo-verification.md) proves the
real route **in-process with FastAPI TestClient and real PostgreSQL**. The only
session dependency override supplied read-only connections to the same verified
server; responses/data were not mocked. It does not prove a deployed/network
server, browser CORS, rendered UI, agent tool invocation or user authentication.
Samir and Ronish must collect their own consumer evidence without altering stock
or rerunning the already-consumed configuration command.

If actual records differ, document the agreed target's actual data and independent
expected result. Do not reseed, overwrite policy, delete balances or change activity
on development to manufacture this example. Unknown/inactive/zero/above-threshold
fixtures belong in controlled consumer tests or separately authorized scratch data.

## 6. Errors, empty results and unavailable data

| Result | Consumer behavior |
| --- | --- |
| 200 with ingredients: [] | Valid existing restaurant with no ingredients; distinct empty state |
| 200 with unknown/unconfigured rows | Valid facts with missing stock/policy; not request failure |
| 401 | Clear expired/invalid credentials and stale report; require sign-in, no demo fallback |
| 403 | Clear report and show access denied; a valid staff `/me` context does not imply this permission |
| 404 with exact `detail: Restaurant not found.` | Matching admitted target disappeared; clear report and refresh trusted context |
| Other/unknown 404 | Endpoint/target/configuration unavailable; do not claim a restaurant was deleted |
| 422 | Reject/correct bounded ID or unsupported parameters; no guessing or hidden query retry |
| 500 with `detail: Unable to assess inventory low stock.` | Unavailable assessment with safe retry/error state |
| 503 | Authentication/configuration/store/cleanup unavailable; no public/report fallback |
| Network, timeout, non-JSON, malformed or mismatched response | Unavailable; no partial data, demo fallback, zeros or empty-success replacement |

The private boundary uses sanitized string `detail` for 422 instead of the legacy
FastAPI validation list; no request values or new machine-code envelope. Identity
SQL can precede validation, but denied requests never query the report. Do not expose raw exceptions, stored rows, SQL,
credentials or tracebacks in UI/tool error text. Unknown stock is a successful
status, while database/consistency failure rejects the whole assessment.

**Existing agent plumbing gap:** `agents/tools/backend.py:get_json` currently
labels every 404 as restaurant-not-found and discards the original response detail.
Ronish should make a scoped adaptation that preserves the 404 detail, or handle
the raw HTTP response in the low-stock consumer before the shared helper discards
its detail. Wrapping the existing sanitized
error alone cannot recover discarded detail. Do not inherit the blanket
interpretation for unknown endpoint/proxy failures.
This handoff changes no agent code. The frontend shared `ApiError` preserves HTTP
status/detail, allowing the same precise distinction in its new adapter.

## 7. Samir — smallest frontend consumer steps

1. Add a strict read adapter and contract tests first. Reuse
   [request/ApiError](../frontend/src/services/apiClient.ts),
   [restaurant/balance patterns](../frontend/src/features/connection/api.ts),
   [existing live adapter](../frontend/src/features/inventory/liveApi.ts) and
   [shortage exact-value validation](../frontend/src/features/inventory/shortageApi.ts).
   Assessment supplies names/units/facts itself; it needs one GET, not a new
   ingredient/inventory join. Use the real endpoint even when separate analytics
   views stay in demo mode; failed reads must never switch to fixture values.
2. In a subsequent UI task, constrain selected restaurant context to authenticated
   `/me` membership; reuse
   [RestaurantProvider](../frontend/src/app/RestaurantProvider.tsx) and
   [resource/cancellation handling](../frontend/src/hooks/useResource.ts).
   The picker is not an authorization source. Clear old data on identity/context
   changes and cancel/ignore obsolete responses. Keep
   loading, valid empty, missing-fact, unavailable and retry states distinct.
3. Present saved quantities, exact units, configured thresholds, semantic text
   labels and saved timestamps. Never show an unknown quantity as zero or hide
   inactive data as if it were corrupt. If filtering active low alerts, keep an
   explicit route/view for the other statuses and label filter scope.
4. Test keyboard access, mobile/desktop table readability and delayed/error paths.
   Then perform a real API/database/browser demonstration against an agreed target.
   Captured mock responses and screenshots alone do not prove that round trip.

No threshold-edit controls, stock writes, supplier ordering, inferred forecasts
or API contract expansion belongs to this read adapter/UI slice.

## 8. Ronish — smallest agent consumer steps

1. Review the producer contract and add a dedicated typed read result/tool in a
   bounded task. Reuse
   [existing stock tool](../agents/tools/inventory_tools.py),
   [shared HTTP helper](../agents/tools/backend.py) and
   [inventory schema patterns](../agents/schemas/inventory.py).
   Existing `get_stock_levels` cannot identify low stock from quantity alone.
2. Keep restaurant and backend target outside model-supplied arguments. Use no
   endpoint query/body, validate matching scope and all rows, then optionally
   filter validated rows for the user's named ingredient. Say when results are a
   subset; no missing row becomes fabricated stock or an unconfigured threshold.
3. Return factual evidence: ingredient identity/name, official status, exact stock
   and threshold strings/units, calculation basis and saved stock time. Preserve
   unknown/inactive/unconfigured meanings, explicit unavailable errors and warning
   that above-threshold is not planned-demand sufficiency. Report no automatic
   purchase, configuration or stock mutation.
4. Reuse bounded HTTP timeout/error handling and manager/API loop controls. After
   tool contract tests, perform an actual backend/tool demonstration and verify
   any numbers/evidence match its response. Graph/assistant evidence wiring is a
   separate explicit owner task, not implemented by this document.

Do not write SQL, duplicate threshold policy in prompts, choose a cutoff, invoke
internal configuration, accept an actor from an LLM or imply a purchase occurred.

## 9. Pending acceptance and evidence ownership

| Owner | Evidence required | Current state |
| --- | --- | --- |
| Samir | Strict adapter tests, all states, stale/cancel/error handling, then accessible UI and real browser/API/database trace | Pending |
| Ronish | Exact scoped request, strict tool data/errors/evidence, then real backend/tool trace | Pending |
| Sushant with each consumer | Confirm intended server/schema/current dataset, exact independent expected values and unchanged source records | Backend fixture/API proof recorded; consumer demonstrations pending |
| Team | Review combined observations and remaining milestone gates | Overall #2A acceptance pending |

Contract cases should include scope mismatch; unsorted/duplicate IDs; missing/extra
keys; non-boolean activity; exact bounds/zero; large four-place quantities; invalid
numeric strings; wrong/null units; missing nullable pairs; invalid UTC timestamp;
all status priorities; equality; valid empty; 404 variants; 422/500; timeout,
cancellation and late response. Use controlled fixtures for unavailable/status
cases instead of modifying development. Agent cases should prove no model-selected
restaurant, invented threshold, false reassurance or guessed purchase amount.

Record owner/date and source commits, target, dataset provenance, exact request and
response, expected/actual rendered or tool output, test results, traces/screenshots
and limitations. Separate controlled mocks from real integration. Never put
credentials, private database archives or source-row dumps in shared evidence.

## 10. Verification boundary and next backend task

The original October handoff was documentation only and made no new live call or
teammate implementation. Its JSON example matched an unauthenticated response
captured in private local evidence storage, the response schema and exact-string
checks. “Private storage” did not mean an authenticated private-route check.

Historical producer regression for that handoff: **257 database-free HTTP,
schema, calculation and service tests passed**, with two existing warnings.
Those controlled-Session checks were not new PostgreSQL or frontend/tool evidence.
The earlier configuration/replay demonstration is also a historical checkpoint.

For the November 2 private implementation, see the
[current verification checkpoint](inventory-low-stock-authorization-design.md#10-implementation-verification-checkpoint):
**4,681 broader offline tests passed**, zero failures/skips. The separate
[hosted PostgreSQL run](https://github.com/sushanthum616/RestroPilot/actions/runs/41547294652)
passed **6,103 full backend tests**, zero failures/errors/skips, one existing
warning, at code head `ee47a1783b15530e54c828d35ac74cdb315f7a24`. All 33 low-stock
HTTP/PostgreSQL cases passed; counts overlap and must not be added.
No development database,
real configuration, frontend/ML/agent source or live consumer was changed.

**Single next backend task:** coordinate the configured low-stock read acceptance
with Samir and Ronish, confirming the intended local dataset and independently
checking returned evidence without writes. Their adapters/UI/tools remain owned
by them. Public write exposure, live consumer/runtime cutover and overall milestone sign-off
retain their existing separate gates and feature order.

## References

- [Read contract](inventory-low-stock-api-contract.md).
- [Configured synthetic verification](inventory-threshold-demo-verification.md).
- [Internal configuration contract](inventory-threshold-configuration-contract.md).
- [Low-stock source](../backend/app/services/inventory_low_stock.py).
- [Response schema](../backend/app/schemas/inventory_low_stock.py).
- [HTTP tests](../backend/tests/test_inventory_low_stock_api.py).
- [Inventory integration history](inventory-intelligence-handoff.md).
