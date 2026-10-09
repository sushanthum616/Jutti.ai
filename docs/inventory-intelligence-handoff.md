# Inventory intelligence integration handoff

Current teammate review: [walkthrough, acceptance record and next frontend scope](inventory-intelligence-review.md).
The earlier consumption/shortage consumers are merged; team review entries remain
pending until the people named in that record confirm them.

## Inventory audit read handoff

Movement-history and recorded gross-waste backend reads are merged. Use the
[inventory audit handoff](inventory-audit-handoff.md) for exact request/response,
pagination, coverage, error mapping and frontend/agent acceptance boundaries.
Their consumers are not implemented at this checkpoint. Configured low-stock
consumer acceptance remains separately deferred under its handoff below.
Backend verification and merged contracts do not close the team inventory milestone.

## Configured low-stock handoff — October 7, 2026

The backend now provides the implemented low-stock read route, with a verified
retained synthetic Rice policy and original-result retry. See the
[configured read handoff](inventory-low-stock-handoff.md) for exact status/unit,
error, scope and current consumer acceptance requirements.
The existing agent `get_stock_levels` is a saved-balance tool; a low-stock tool
and frontend consumer are still pending. Earlier sections below preserve their
historical consumption/shortage scope and checkpoints.

## Shortage UI and live verification — September 29, 2026

The `/inventory/shortages` screen now consumes the validated menu/preview adapters:
manual add/remove plan, whole quantities, inactive labels, explicit submitted plan,
exact requirements/balances/shortages and saved timestamps. Unknown stock remains
unknown. Edits and restaurant changes invalidate old results; failures preserve
inputs and offer retry. All 244 frontend tests and 26 desktop/mobile browser tests
passed, with axe checks and screenshot inspection.

Real PostgreSQL → FastAPI → browser verification also passed on both viewports
using the unchanged migrated synthetic demo: 60 Rice Sides required 6000.0000 g
rice against 5000.0000 g saved stock, producing 1000.0000 g shortage. Database
snapshots matched before/after. See [the evidence and limitations](live-shortage-verification.md).

Next: teammate review and demonstration of consumption plus shortage preview,
then agree the next scoped integration. Agent consumers and overall milestone
acceptance remain separate. Earlier sections below preserve historical status.

## Shortage adapter checkpoint — September 29, 2026 (historical)

On `feature/shortage-preview-adapter`, based on main at `3a15c0b`,
[the new adapter](../frontend/src/features/inventory/shortageApi.ts) provides
`getMenuItems(restaurantId, signal)` for scoped menu choices and
`previewShortages(restaurantId, plan, signal)` for the calculation-only POST.
The interactive menu-selection and preview UI are not implemented in this slice.

The menu loader preserves inactive records, duplicate names under distinct IDs,
saved text/category and exact prices. It rejects duplicate IDs and foreign scopes.
The preview validates 1–100 distinct menu IDs and positive Int32 whole quantities
before HTTP, then checks all returned fields and the exact echoed plan/order.
It preserves large four-place aggregate strings, saved-stock bounds, UTC timestamps
and explicit unknown-stock nulls. BigInt comparisons enforce stock/status consistency
without rounding values or recomputing the backend's shortage formula. Empty
ingredient lists and malformed responses fail rather than become an empty success.
Both calls reuse the shared timeout/cancellation and safe HTTP error handling.

Validation: **91 new contract tests; all 229 tests across nine files passed**,
plus formatting, ESLint, TypeScript and production build. Tests use controlled
responses, including malformed fields, wrong scope/plan, unknown versus zero stock,
large decimals, invalid plans, HTTP errors, network/JSON failures, retry,
cancellation and timeout. No browser UI changed; browser tests were not rerun
locally. No live menu/shortage API verification is claimed for this checkpoint.
No services, databases, dependencies or `AGENTS.md` were changed.

**Next frontend step:** build the explicit manual menu plan using these scoped
choices, show inactive status, validate whole quantities, and render sufficient,
shortage and unknown stock distinctly. Keep submitted plan and saved timestamps
visible. Clear results/cancel pending requests on restaurant or plan edits;
preserve inputs for error correction and retry. Then add component/browser checks
and separately verify the real API/dataset. Do not add dates, inferred forecasts,
stock deductions, automatic purchases or menu prices as shortage costs.

## Live consumption checkpoint — September 29, 2026 (historical)

The merged usage screen passed real PostgreSQL → FastAPI → browser verification
on desktop/mobile Chrome at application commit `d7040f3`. Exact quantities matched
independent SQL; CORS, refresh, empty periods, error/retry and shared selection
passed. All database records/schema/sequences were unchanged during the browser
check. The isolated demo was first upgraded to `0278b1d6bd85`, preserving its 21
synthetic records. See [the complete evidence and limits](live-consumption-verification.md).

Next frontend slice: the planned-demand shortage-preview adapter and scoped menu
selection, followed by its UI. Agent consumers and overall milestone acceptance
remain separate. Earlier checkpoints below preserve historical status.

## Frontend usage UI checkpoint — September 29, 2026 (historical)

The consumption adapter now feeds the **Estimated usage** screen at
`/inventory/consumption`, linked from navigation and Live inventory. It shares
restaurant selection, requires explicit local dates, preserves exact quantities
and saved units, and labels the result as a current-recipe estimate. Date edits
and restaurant changes clear obsolete results and cancel pending requests.
Loading, valid empty periods, failures, retry and refresh have distinct states.
The screen does not deduct stock or claim historical ledger accuracy.

Implementation checkpoint: `051b537`; browser tests: `be0f07f`; mobile unit
readability fix: `7d5cade`. Validation: **138 tests across eight files passed**,
formatting, ESLint, TypeScript and production build passed. All **22 desktop/mobile
browser tests passed** using installed Chrome and the Vite development server;
after the mobile fix all four consumption browser cases passed again. The new
screen passed axe WCAG 2 A/AA checks, keyboard submission and table scrolling,
and desktop/mobile screenshot inspection. Browser responses were intercepted
contract fixtures, including huge quantities and duplicate ingredient names.

**Next checkpoint:** verify PostgreSQL → FastAPI → this screen against an agreed,
current migrated dataset, including exact independently calculated quantities,
CORS, empty periods and unchanged records. This UI checkpoint did not start the
backend or database, migrate or reseed data, or install dependencies. The retained
local demo's earlier verification used revision `21719c1643d3`; current source
includes the later `0278b1d6bd85` migration. Check the actual database revision
before claiming current-schema integration. Live consumption verification remains
pending. Shortage-preview UI and agent consumers remain separate work.
`AGENTS.md` is excluded from commits.

## Frontend adapter checkpoint — September 29, 2026 (historical)

On `feature/consumption-adapter`, based on main at `4cfeead`, the first frontend
slice adds [the consumption adapter](../frontend/src/features/inventory/consumptionApi.ts)
and [its contract tests](../frontend/tests/ingredientConsumption.test.ts).
`getIngredientConsumption(restaurantId, period, signal)` reuses the dashboard's
explicit date validator and the shared HTTP client. It validates all six response
fields, unique ingredient IDs, matching restaurant/dates, saved text/units and
positive four-place decimal strings without imposing a saved-balance size limit.
Empty usage remains a valid contextual result; failed reads never become empty
or demo data. Caller cancellation and the shared 15-second timeout are covered.

Validation: **55 new tests; 125 total tests across seven files passed**, plus
formatting, ESLint, TypeScript and the production build. Responses were controlled
test fixtures; this is not evidence of live API/database integration. Existing
UI/client code, dependencies, backend and database were unchanged; no services
were started or packages installed for this slice. `AGENTS.md` is excluded.

**Next frontend step at that checkpoint (now implemented above):** wire this adapter to an explicitly labelled current-recipe
usage view with shared restaurant selection, date inputs, loading/empty/error
states, retry and stale-request protection. Then verify the real API flow. The
shortage-preview adapter/UI and agent consumers remain pending. The checklist
below spans both endpoints and is not complete merely because this adapter passes.

## Backend handoff checkpoint — September 27, 2026 (historical)

Reviewed against main at b0b3b96 (PR #36), 2026-09-27.

- Milestone #1 was verified and accepted by the team, as confirmed by the project
  owner. This document does not rerun that acceptance.
- Current working label: Milestone #2A — Inventory Intelligence, Week 5.
- Backend consumption estimates and planned-demand shortage previews are merged
  and verified. Frontend and agent consumers for these endpoints are not implemented.
- The repository roadmap calls the broader inventory work M3. This handoff uses
  the team's current #2A label without renumbering the roadmap or declaring its
  ledger, waste, thresholds, or operational-write requirements complete.
- The protected local backend-progress.md still describes an older Week 2 blocker.
  It is not evidence of the current implementation and was not edited here.

Canonical sources:
[consumption contract](ingredient-consumption-api-contract.md),
[shortage contract](inventory-shortage-api-contract.md),
[menu-item contract](menu-item-api-contract.md), and
[broader roadmap](milestone-roadmap.md).

## Ownership and smallest next slice

| Owner | Contribution / next responsibility |
| --- | --- |
| Sushant Humagain — Backend / Database | Contracts and deterministic calculations delivered; support consumer questions and independently verify source records for the live demonstration. |
| Samir Khadka — Frontend | First add a validated consumption adapter and tests using the existing selected restaurant and date conventions. Then integrate its display, followed by an explicit-plan shortage preview. |
| Ronish Shrestha — AI / Agents | Add bounded, typed tools using these APIs when scheduled; preserve scope, input context, exact quantities and unavailable-data states. |
| Swagat Neupane — ML / Data | Independently check recipe/stock examples. A fractional forecast-to-plan policy is future coordination, not supplied by this API. |

One task at a time: the recommended next consumer task is Samir's consumption
adapter and contract tests. No frontend, agent or ML implementation is included
in this handoff, and no teammate has been messaged automatically.

## Two different questions

All paths below include the API prefix.

| Question | Endpoint | Input | Meaning |
| --- | --- | --- | --- |
| What ingredients do completed sales imply? | GET /api/v1/restaurants/{restaurant_id}/inventory/consumption | Explicit start_date and end_date | Current-recipe estimate for completed orders in that local-date window. |
| What would this menu-item plan require, and what would be short? | POST /api/v1/restaurants/{restaurant_id}/inventory/shortages/preview | JSON items list | Undated what-if comparison of current recipes with saved stock. |

Neither endpoint changes inventory, orders or sequences. The POST does not create
a saved resource or reserve stock. Never subtract the consumption estimate from
saved inventory again. Neither output is an ML forecast or evidence of historical
stock movements. Separate reads do not promise an atomic snapshot.

Get the restaurant from GET /api/v1/restaurants. For plan selection, get its menu
items from GET /api/v1/restaurants/{restaurant_id}/menu-items. Do not use IDs from
frontend demo fixtures, menu names as keys, or assumed seed IDs. Inactive flags
remain visible; they do not change the backend arithmetic or authorize a sale.

## Consumption integration

Send exactly one start_date and one end_date, canonical YYYY-MM-DD. Both are
required, start must not exceed end, and the range is at most 366 inclusive days.
Dates mean restaurant-local calendar days using order completed_at; do not shift
date inputs through UTC or silently choose a reporting window. Open/cancelled
orders are excluded.

Example request suffix:
inventory/consumption?start_date=2026-01-15&end_date=2026-01-15.

Illustrative unchanged synthetic-seed response; resolve actual IDs first:

```json
{
  "restaurant_id": 1,
  "timezone": "America/Los_Angeles",
  "start_date": "2026-01-15",
  "end_date": "2026-01-15",
  "calculation_basis": "current_recipes",
  "ingredients": [
    {"ingredient_id": 1, "name": "Rice", "unit": "grams", "estimated_quantity": "400.0000"},
    {"ingredient_id": 2, "name": "Chickpeas", "unit": "grams", "estimated_quantity": "200.0000"},
    {"ingredient_id": 3, "name": "Tomato", "unit": "grams", "estimated_quantity": "100.0000"}
  ]
}
```

Validate all six top-level fields, returned restaurant/dates against the submitted
request, recognized timezone, literal calculation_basis, unique positive Int32
ingredient IDs, saved text/unit fields and positive four-place quantity strings.
An existing restaurant with no qualifying usage returns ingredients: []; show
"No completed-order usage for this period", not fabricated zero rows.
An error is unavailable data, never that empty success.

Suggested label: **Estimated ingredient usage — current recipes**. Show restaurant,
returned timezone and dates. Recipe edits can change the estimate for old periods;
it is not a historical consumption ledger.

## Shortage-preview integration

Submit a JSON body with 1–100 distinct menu-item IDs and positive whole quantities.
IDs and quantities must be integers between 1 and 2147483647. Reject duplicate IDs,
unknown fields and fractional quantities; do not round ML forecasts into this
contract. No query parameters or dates are accepted.

Illustrative single-menu request, using the ID returned for the synthetic Rice Side:

```json
{
  "items": [{"menu_item_id": 2, "quantity": 60}]
}
```

Illustrative response:

```json
{
  "restaurant_id": 1,
  "calculation_basis": "current_recipes_and_saved_stock",
  "items": [{"menu_item_id": 2, "quantity": 60}],
  "ingredients": [
    {
      "ingredient_id": 1,
      "name": "Rice",
      "unit": "grams",
      "required_quantity": "6000.0000",
      "quantity_on_hand": "5000.0000",
      "shortage_quantity": "1000.0000",
      "stock_updated_at": "2026-01-15T18:00:00Z",
      "status": "shortage"
    }
  ]
}
```

Validate all four top-level fields, literal calculation_basis, matching restaurant,
and the echoed items list against the submitted plan, including order and quantities.
Require a nonempty list with unique ingredient IDs and all eight fields per row.
A valid nonempty plan with an entirely missing recipe fails; an empty list is not
a successful shortage preview.

| Status | Display / validation |
| --- | --- |
| sufficient | Known stock, zero shortage, saved timestamp. Say "Sufficient for this plan", not guaranteed availability. |
| shortage | Known stock, positive shortage, saved timestamp. Recorded zero stock is known and remains a shortage. |
| unknown_stock | quantity_on_hand, shortage_quantity and stock_updated_at are explicitly null. Display required quantity and "Stock unknown"; never mark it sufficient or invent zero stock. |

Suggested label: **Planned-demand shortage preview — current recipes and saved stock**.
Show the submitted menu plan, ingredient units and each returned stock timestamp.
The preview has no reporting timezone field; reuse the selected restaurant's
timezone when displaying timestamps. A recent request does not make an old saved
balance fresh. Do not show automatic purchase, deduction, waste or reservation controls.

## Shared consumer rules

- Keep quantities as exact decimal strings with four fractional places. Aggregated
  requirements, usage and shortages can exceed eight integer digits; do not reuse
  the saved-balance regex's size limit for those aggregates.
- Do not pass quantities through Number/parseFloat or recalculate official totals
  in React, agent prompts or tools. Use string-preserving display; comparisons
  needed for validation must use an exact decimal representation.
- Preserve canonical units and join by IDs. Do not combine same-named ingredients,
  convert units, infer missing recipes or silently drop rows.
- Incomplete recipes or inconsistent links fail the whole report. A partly missing
  recipe cannot be inferred; completeness of saved recipes is a data prerequisite.
- No authentication was added. Configuration/restaurant selection is not an
  authorization system. These are local development consumers, not production access control.

### Samir: reuse the current frontend patterns

The existing shared client is frontend/src/services/apiClient.ts. Its configured
base already ends in /api/v1; pass /restaurants/... paths without duplicating that
prefix. Reuse request(), ApiError, Zod runtime validation, cancellation and timeout
handling. POST options are method: "POST" and body: JSON.stringify(validatedPlan);
the client supplies Content-Type: application/json and omits credentials.

Reuse selected-restaurant context and the reporting-date conventions in
frontend/src/features/dashboard/summaryApi.ts. Keep existing Live inventory reads
and demo views intact. New live consumers must not substitute demo results on failure
or require switching every screen into API mode.

Only submit after valid explicit inputs. Clear old results and cancel/ignore stale
requests when the restaurant, dates or plan change. Keep inputs for correction or
retry after failures; never label a response for an older plan as current.
Use semantic labels plus text for statuses, keyboard-accessible controls and
readable desktop/mobile layouts.

### Ronish: extend the current read-only tool approach

The current agents/tools/sales_tools.py calls the backend sales-summary API;
no inventory-intelligence tool is implemented. Reuse its HTTP/typed-response
approach, not its sales-specific response schema or blanket 404 explanation.

Select restaurant scope from trusted application configuration/context, not an
LLM-supplied restaurant ID or URL. Use validated explicit dates or menu IDs/whole
quantities. Ambiguous requests require clarification, not invented plans.
Validate echoed restaurant, dates/plan and every response field. Return evidence
with exact numbers, units, calculation basis, dates or submitted plan, and saved
stock timestamps. Preserve unknown-stock rows and typed errors. Do not query SQL,
duplicate arithmetic, invent forecasts or claim a purchase was placed.

## Error and empty-state handling

| Situation | Expected consumer behavior |
| --- | --- |
| Consumption 200 with ingredients: [] | Valid empty-period state, not an error. |
| Shortage 200 with unknown_stock | Successful calculation with incomplete stock evidence. Preserve null fields. |
| 404, detail "Restaurant not found." | Refresh/reselect restaurant; clear stale results. |
| Preview 404, detail "One or more planned menu items were not found in this restaurant." | Refresh scoped menu choices; preserve the plan for correction. |
| Generic/unknown 404 | Endpoint/environment problem; do not claim the restaurant or menu was deleted. |
| 422 | Explain invalid dates/plan/extra fields; retain inputs. |
| 500, network failure or malformed/mismatched response | Unavailable result with retry; no zero/empty/demo fallback. |

The safe 500 details are "Unable to load ingredient consumption." and
"Unable to calculate inventory shortages." Do not expose raw exception messages,
SQL, keys or connection strings in UI/tool responses.

## Acceptance checks and evidence to collect

These are pending consumer checks, not completion claims.

- [ ] Samir: adapter tests reject malformed fields, context mismatches, duplicate
  ingredients, invalid statuses/nullability, and preserve large exact strings.
- [ ] Samir: component/browser checks cover loading, valid empty consumption,
  zero versus unknown stock, 404/422/500, retries, edits and late responses;
  verify keyboard use, desktop/mobile readability and real API CORS.
- [ ] Ronish: tool tests prove correct scoped requests, validated responses and
  factual evidence; ambiguous plans, malformed data, timeout/error and unknown
  stock do not turn into invented quantities or confident purchase advice.
- [ ] Sushant with consumer owners: demonstrate actual requests against an agreed
  migrated dataset, confirm source records independently, capture exact response
  and rendered/tool output, and confirm records remain unchanged.
- [ ] Record commit IDs, owner/date, dataset provenance, returned IDs, inputs,
  expected/actual values, screenshots or tool traces, test results and limitations.
  Label intercepted browser/tool tests separately from live database evidence.

For the unchanged synthetic dataset, independent golden cases are:

| Scenario | Rice | Chickpeas | Tomato |
| --- | --- | --- | --- |
| Jan 15 completed-order usage estimate | 400 g | 200 g | 100 g |
| Plan 40 bowls + 10 rice sides: required | 7000 g | 4000 g | 2000 g |
| Saved inventory | 5000 g | 3000 g | 2000 g |
| Same plan: shortage | 2000 g | 1000 g | 0 g |

Do not overwrite/reseed development data to force these expectations. If existing
records differ, document their actual values and recalculate independent expected
results. Missing/zero/corrupt-stock demonstrations needing fixture changes belong
in an explicitly authorized scratch database, not normal development data.

For local live proof, agree the reachable backend URL, dataset and exact frontend
origin first. Follow the [frontend setup](../frontend/README.md) and
[database runbook](database-operations.md). Only a public API base URL belongs in
VITE_* variables; database and LLM secrets remain server-side. Starting services,
installing dependencies and changing database data are not performed by this
documentation task.

## Existing verification versus remaining work

Recorded backend evidence (not rerun for this documentation change):

- Consumption: 23 PostgreSQL cases passed at its feature checkpoint.
- Shortage preview: 20 PostgreSQL cases passed; latest full backend suite at
  PR #36's verification checkpoint: 1,519 passed, zero failures/skips.
- Existing revision 21719c1643d3 and all nine application tables verified;
  temporary test database removed; development data unchanged.
- pip check passed; two existing dependency deprecation warnings remain.
- GitHub CI results for this documentation PR must be checked separately.

Backend readiness is not consumer completion. The whole inventory milestone
still includes separately agreed stock-authority/ledger, thresholds, waste,
write authorization and operational acceptance work described in the roadmap.
No stock movements, waste metrics, purchasing, forecast-to-plan conversion,
frontend/agent integration or overall milestone sign-off is claimed here.
