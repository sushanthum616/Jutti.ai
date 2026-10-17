# Frontend integration handoff

Latest Assistant integration: [separate agent URL and live sales evidence handoff](agent-dashboard-frontend-handoff.md).
This frontend/agent compatibility task does not change the Milestone #2A backend sequence.

Latest order-read work: [frontend orders adapter checkpoint](frontend-orders-checkpoint.md).
The scoped adapters and contract tests are implemented; the live order list/detail
UI and real order API demonstration remain the next step.

## Current handoff checkpoint

**2026-09-29, main `a8a58a6`:** Consumption and manual shortage preview frontend
consumers are merged and have recorded live database/API/browser verification.
[PR #52](https://github.com/sushanthum616/RestroPilot/pull/52) passed frontend and
backend CI. Use the [review packet](inventory-intelligence-review.md) for a repeatable
team demonstration, pending owner decisions and the next live-orders adapter scope.
The [inventory intelligence handoff](inventory-intelligence-handoff.md) preserves
contracts and detailed implementation checkpoints.

M1 was accepted by the team on September 27. Acceptance of the broader inventory
milestone and agent consumers is separate; neither is established by the frontend
PR merge. Recovery/dashboard sections below are historical, including their
then-pending work. The protected local backend progress tracker remains unchanged.

The dashboard backend and React consumer merged through
[PR #31](https://github.com/sushanthum616/RestroPilot/pull/31). Its final feature
commit `fcb78b0` passed frontend and backend CI. The September 26 Mac verification
is recorded in [the live verification report](live-dashboard-verification.md);
the separate Windows/Compose evidence is preserved in
[the frontend checkpoint](frontend-dashboard-checkpoint.md). Earlier inventory
verification is recorded in [the inventory report](live-inventory-verification.md).


## Frontend recovery checkpoint (historical)

The earlier frontend has now been recovered into the actual team checkout from
`/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend`.
The original source remains unchanged. Before recovery, this repository's frontend
contained `.gitkeep`, a misplaced root README, and a newline-only `frontend` file.
Those placeholders have been replaced with source, assets, package manifest and
lockfile, configuration, and existing tests.

The companion demo document and frontend CI workflow are also restored. The
workflow runs for backend changes as well as frontend changes, so existing
consumer checks are not skipped solely because a change originates in the API.
These fixture/mock-based checks still cannot prove compatibility with a live API.
The root README now describes the actual project and links setup instructions.
The redundant Google Fonts import was removed; fonts already load from installed
local font packages.

The next frontend slice now adds **Live inventory** at `/inventory/live`, separate
from **Inventory demo** at `/inventory`. It consumes the implemented ingredient
endpoint and joins details to balances by restaurant and ingredient ID. Live
inventory shares selected restaurant context with Backend connection; analytics keep
their demo context. Names, units, inactive ingredients, exact decimal strings,
missing balances and orphaned balance references have explicit display behavior.
Search and refresh are read-only; timestamps use the returned restaurant timezone.
No stock valuation, unit conversion or shortage arithmetic was added.

The HTTP client retains error status/detail, distinguishes the backend's explicit
restaurant-not-found response from an unknown route, and identifies malformed JSON.
Scope mismatches and duplicate response keys are rejected. Late requests from a
previous selection cannot overwrite the new view. Reads are separate HTTP calls,
not an atomic database snapshot; the UI explains that refresh may be needed.
Browser checks also exposed and fixed shared subtitle/avatar contrast and the
mobile search button's accessible name.

This feature branch does not modify backend, database, ML or agent implementation.
No dependency installation or database operation was needed for the frontend work.
Source recovery is complete; **M1 is not complete**. See the
[roadmap](milestone-roadmap.md) and the remaining tasks below. The dated
[repository review](repository-review-2026-09-22.md) records the pre-recovery state.

Do not commit `node_modules`, `dist`, private environment files, Playwright reports,
or `*.tsbuildinfo`. Keep the lockfile. A clean `npm ci` on a teammate machine/CI
remains a reproducibility check separate from reusing existing local dependencies.

## Recovered UI coverage for Person 4

These are demo UI capabilities, not completed end-to-end playbook milestones.

| Milestone | Frontend implementation | Remaining dependency |
| --- | --- | --- |
| Week 4 | Routed responsive dashboard, sales/orders, inventory, shared states | Analytics/order services and real integrated data |
| Week 5 | Stock, risk, usage/waste tabs, ingredient detail | Enriched inventory service; current read contains IDs and quantities only |
| Week 6 | Finance trends, statement, expenses, menu contribution | Deterministic financial API outputs |
| Week 7 | Illustrative weekly order forecast and evaluation display | Resolve mismatch with ML's next-day menu-item quantities and MAE/WAPE; no intervals are implemented by ML |
| Week 8 | Assistant prompt, response, evidence and sample tool activity | Manager agent endpoint |
| Week 9 | Evidence links and approve/modify/dismiss confirmation | Persistent recommendations, authorization and decision API |
| Quality | Type checks, lint, format, component/contract tests, CI definition and browser smoke checks | Real database integration and clean CI execution |

## Implemented backend contracts used exactly

- `GET /api/v1/restaurants` → `RestaurantRead[]`.
- `GET /api/v1/restaurants/{restaurant_id}/inventory` → `InventoryRead[]`.
- `GET /api/v1/restaurants/{restaurant_id}/ingredients` → `IngredientRead[]`.
- `src/features/connection/api.ts` validates these responses at runtime.
- The selected ID comes from the restaurant list. No hard-coded seeded ID.
- Inventory balances remain four-place decimal strings in the API and adapters,
  never rounded through JavaScript arithmetic. Live inventory, connection balances,
  estimated usage and shortage results display at least two decimal places and
  remove only redundant trailing zeros: `5000.0000` becomes `5000.00`, while
  `0.0001` stays unchanged. Ingredient names and units are not invented.
- Ingredient fields follow [the existing contract](ingredient-api-contract.md).
  Stored names/units are not normalized; blank text gets an explicit unavailable
  label, duplicate names remain separate IDs, and a missing balance is not zero.
- Backend connection waits for Test connection; Live inventory loads restaurants
  on navigation and scoped details/balances only after selecting a returned ID.
  On each route entry/list refresh, the selection is checked against the returned
  restaurant list. Nothing persists across a full browser reload.
- Network failures, malformed JSON/shapes, non-2xx responses, empty success,
  loading, and retry have distinct behavior. No demo fallback on failure.

Existing Restaurant CRUD endpoints are not exposed as write controls in this
frontend; the user requested a dashboard, and operational writes need authorization.
The current backend has no auth. Do not present the manager avatar as a login.

## Dashboard sales summary handoff

**Checkpoint: 2026-09-25; backend merged in PR #28 at `d82f9e6`.**
Sushant owns the backend/database contract; Samir owns the frontend adapter and
display work. The current target is **Milestone #1 — working DB → FastAPI → React
dashboard**. This handoff supports the backend-to-frontend transition; it does not
mark a project stage or the overall team milestone complete.

The [canonical dashboard contract](dashboard-summary-api-contract.md) contains
the complete calculation, validation, integrity, and verification rules. Its
isolated PostgreSQL run passed **993 backend tests, including 17 dashboard
integration cases**, with two warnings and no skips. The temporary database was
deleted and development data was unchanged. These are recorded backend results,
not a fresh test run or browser-dashboard verification in this documentation task.
The earlier [live inventory verification](live-inventory-verification.md) proves
a separate inventory flow; it does not prove this dashboard flow.

### Request and exact response

Use:

```text
GET /api/v1/restaurants/{restaurant_id}/dashboard/summary
    ?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
```

Choose `restaurant_id` from `GET /api/v1/restaurants`; do not hard-code a seed ID.
The valid integer range is 1–2147483647. Both dates are required, inclusive
restaurant-local calendar dates, with start no later than end and at most 366
days including both endpoints. Send exactly one of each date parameter, with no
extra keys. There is no `period`, `status`, or timezone override.

The response has seven required, non-null fields. For the unchanged synthetic
demo on January 15, 2026, with an illustrative returned restaurant ID of 1:

```json
{
  "restaurant_id": 1,
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "start_date": "2026-01-15",
  "end_date": "2026-01-15",
  "completed_order_count": 1,
  "sales_revenue": "27.00"
}
```

The expected subtotal is `2 × 11.50 + 1 × 4.00 = 27.00`; the open order is
excluded. The count is completed orders, not items or units. The backend assigns
sales by `completed_at` in the restaurant timezone and uses captured sale prices,
not current menu prices. Revenue is a nonnegative decimal **string with exactly
two fractional digits**, and can exceed a JavaScript safe numeric range. Preserve
it through validation/display; do not use `Number`/`parseFloat` or recalculate
official totals in React. Display the returned currency, timezone, and date range.

With an already configured, migrated, seeded local backend running, a read-only
manual check is:

```bash
curl --fail-with-body 'http://127.0.0.1:8000/api/v1/restaurants'
# Use the ID actually returned for the synthetic restaurant:
RESTAURANT_ID=1
curl --fail-with-body --get \
  "http://127.0.0.1:8000/api/v1/restaurants/$RESTAURANT_ID/dashboard/summary" \
  --data-urlencode 'start_date=2026-01-15' \
  --data-urlencode 'end_date=2026-01-15'
```

These commands are instructions for a later check, not evidence they ran here.
Do not reseed, reset, or modify development records to force the example result.
Use the selected dataset's actual dates; a current-day query need not include
the historical seed. Backend startup and exact-origin CORS instructions are in
[the existing backend handoff](restaurant-api-handoff.md#configure-browser-origins).
A successful `/health` response alone does not prove database readiness.

### Required frontend adaptation

The current `frontend/src/features/dashboard/api.ts` calls
`/dashboard/summary?period=7d|30d` and validates `dashboardSchema` from
`frontend/src/types/contracts.ts`. That proposal expects metrics, comparisons,
trends, channels, top items, and alerts. It is **not compatible** with this endpoint.

For the first live slice:

- Add a matching response validator and scoped request adapter using the existing
  HTTP client. With `VITE_API_BASE_URL=http://localhost:8000/api/v1`, the relative
  path starts `/restaurants/{id}/dashboard/summary`; do not repeat `/api/v1`.
- Reuse the selected restaurant context. Start with explicit calendar-date inputs;
  do not shift those date strings through UTC conversion or silently translate the
  old period selector into a new reporting policy.
- Show only **Completed orders** and **Recorded sales revenue** as live metrics.
  Keep other demo widgets visibly separate or unavailable. Missing profit, trends,
  comparisons, and forecasts must not become fabricated zeros.
- Keep the existing demo behavior and live inventory flow intact. Merely setting
  `VITE_DATA_MODE=api` does not fix the old adapter/schema, and switching the entire
  app would route other unsupported analytics requests to the backend.
- Validate returned restaurant/date context against the active request. Cancel or
  ignore obsolete requests after restaurant/date changes so late responses cannot
  replace the current result.

### Loading, empty, and failure behavior

| Result | Frontend behavior |
| --- | --- |
| Loading or selection changes | Show pending state; do not present an old scope/period's totals as current |
| 200 with count 0 and revenue `"0.00"` | Show “No completed sales recorded for this period”; retain restaurant/date context |
| 404 with `{"detail":"Restaurant not found."}` | Refresh restaurant selection; distinguish from an unknown API route |
| 422 with a validation-error list in `detail` | Show input guidance; retain dates for correction |
| 500 with `{"detail":"Unable to load dashboard summary."}` | Show unavailable/error state with retry; never substitute zero or demo totals |
| Network/CORS/timeout, invalid JSON, or wrong response shape | Show an explicit connection/contract error; preserve no fabricated success |

A completed order with zero-price lines may legitimately have positive count and
zero revenue. Missing completion times, empty completed orders, or inconsistent
restaurant ownership may yield 500; the UI must not repair data. Restaurant
scoping and CORS are not authentication.

### Frontend acceptance checklist — post-merge status

Implementation and controlled-test evidence are recorded in
[the frontend checkpoint](frontend-dashboard-checkpoint.md); the separate
[live verification report](live-dashboard-verification.md) now records the real
PostgreSQL → FastAPI → React run and its limits.

- [x] Load restaurants and request the selected ID with explicit local dates.
- [x] Validate all seven response fields and reject wrong scope/date context.
- [x] Show the synthetic day's count 1 and exact `"27.00"` from the real API,
  with USD and America/Los_Angeles context; no intercepted success or fixture fallback.
- [x] Cover loading, zero sales, missing restaurant, invalid dates, server/network
  failure, malformed responses, and successful retry. Use controlled mocks or an
  authorized isolated database for scenarios absent from development data.
- [x] Verify selection/date changes, late-response protection, and exact large
  decimal display; preserve existing live inventory behavior.
- [x] Run the existing frontend quality checks and confirm passing GitHub CI.
- [x] Record a real browser → FastAPI → PostgreSQL demonstration, including actual
  request/response and rendered metrics.
- [x] Record what was tested and remaining limits before requesting team milestone
  sign-off.
- [x] Team Milestone #1 acceptance was confirmed on September 27, as recorded in
  [the current inventory intelligence handoff](inventory-intelligence-handoff.md).
  That later team decision is separate from the September 26 local verification.

**Next task for Samir:** add the validated consumption adapter and contract tests
specified in [the inventory intelligence handoff](inventory-intelligence-handoff.md).
Preserve the existing live dashboard and inventory flows. The September 26 Mac
verification and [restart instructions](live-dashboard-verification.md#restart-this-macs-local-demo)
remain available as evidence and a local demo setup; they describe the tested
checkpoint, not validation of newer backend changes.

## Proposed endpoints — not implemented or approved by backend yet

All paths below are relative to `VITE_API_BASE_URL` (`/api/v1` by default).
Schema source: `frontend/src/types/contracts.ts`.
Example payloads: `frontend/src/services/fixtures.json`.
These are reviewable frontend proposals, not replacements for existing contracts.

| Method and path | Response schema | Owner |
| --- | --- | --- |
| GET `/dashboard/summary?period=7d\|30d` (legacy proposal; use the scoped contract above for the first live slice) | `dashboardSchema` (demo shape only) | Backend + frontend |
| GET `/inventory-items` | `inventorySchema[]` (enriched view) | Backend |
| GET `/orders` | `orderSchema[]` | Backend |
| GET `/menu-items` | `menuSchema[]` (menu analytics) | Backend |
| GET `/finance/summary?period=7d\|30d` | `financeSchema` | Backend |
| GET `/forecasts?days=7` | `forecastSchema` | Backend + ML |
| POST `/agent/query` body `{question}` | `assistantSchema` | Agents + backend |
| POST `/recommendations/{id}/decision` | `recommendationSchema` | Agents + backend |

Resolve restaurant scoping, reporting timezone and currency with Person 3 before
using these analytics endpoints for real data. The sample UI is USD/UTC. Move
the proposed paths under restaurant scope if that is the team decision, and
update the feature API modules together. Server-side pagination is also a future
contract decision; current demo orders use local pagination over a small array.
The existing inventory endpoint remains untouched; enriched inventory needs a
new contract or a coordinated versioned extension.

### Recommendation decisions

Request fields: `status` (`approved`, `modified`, `dismissed`), optional positive
`quantity`, and `note` (max 500 characters). The UI requires a note for modification
and shows a separate confirmation dialog. The service must enforce permissions,
valid transitions, validation, audit timestamps and persistence. It should supply
a revised estimate for modified quantity. A network failure is surfaced rather
than automatically retried; add idempotency and saved-state retrieval before
using decisions to trigger real purchasing or other irreversible operations.

The demo records only page-local decisions. Navigation or refresh clears them.
The UI states that no purchase or stock change occurred. It shows sample tool
names, not fabricated live agent traces or chain-of-thought.

### Backend responsibilities

Financial calculations, stock risk, consumption/waste, ingredient requirements,
forecasting and measured model evaluation belong to services. Return money as
fixed decimal strings, keep timestamps UTC, and validate response shapes. Provide
authentication/authorization before deployment; CORS is not authorization.

## Quality evidence from frontend recovery (historical)

Checks recorded at the frontend recovery checkpoint, using Node.js 24.14.0 and the original frontend's
existing dependency directory through a temporary local symlink:

| Check | Result |
| --- | --- |
| `npm run format:check` | Passed |
| `npm run lint` | Passed |
| `npm run typecheck` | Passed |
| `npm test` | Passed: 33 tests in four files |
| `npm run build` | Passed: TypeScript and Vite production build |
| Playwright/browser checks | Passed: 14 checks (seven scenarios × desktop/mobile), using installed Chrome, fixtures and intercepted API responses |
| Real browser → FastAPI → PostgreSQL | Not run; requires the intended configured API/database and CORS |
| Clean `npm ci` / GitHub Actions execution | Local checks reused installed dependencies; inspect the PR's workflow result separately for clean CI evidence |

Vite's initial test startup was blocked from writing its temporary config cache
beside the external dependencies. The authorized rerun passed. The dependency
symlink was removed after validation; generated build/compiler outputs remain
ignored. Teammates should use the documented `npm ci` rather than a machine-local
path. Earlier check results remain historical and are not evidence of a live
application in this checkout.

See the frontend README for commands. Contract and jsdom workflow tests cover
schema validation, exact balance serialization, API errors, network errors,
empty states and retry, fixture reconciliation, inventory filtering/detail,
orders pagination/detail, menu filtering/deep links, assistant approvals and
modifications, and selection of a backend restaurant. Live inventory coverage adds
maximum-precision and invalid costs, duplicate/cross-restaurant records, inactive
ingredients, unknown ingredient references, missing balance versus zero, local
date rendering, invalid JSON/shapes, network/server/404 failures, retry, stale
requests, list refresh, search and shared selection across navigation.

Playwright desktop/mobile smoke and axe checks are included. Both configured
projects use Chromium, including the mobile emulation; they do not cover Safari.
Real database-backed integration remains an explicit acceptance step. Do not
equate the jsdom suite or demo browser checks with that verification.

For this local browser run, the production build was served at
`http://127.0.0.1:5173`; a temporary Playwright config reused the tracked projects
with `use.channel = 'chrome'` and `webServer` disabled because the preview was
already running. No browser download was needed. All seven tracked scenarios
passed on both viewports (1440 × 1000 and iPhone 13 emulation). The first run found
contrast issues in the shared avatar/subtitles and an unnamed mobile search
button; these were corrected before the passing rerun. Axe scans found no WCAG
2 A/AA violations on the tested live-inventory and filtered-menu states. This is
not a full accessibility certification. Desktop/mobile inventory screenshots were
visually inspected; the mobile table scrolls inside its panel without page overflow.
The in-app browser automation tool itself failed to initialize on this host;
the successful checks used Playwright and the installed Chrome instead.

## Frontend roadmap context from recovery (historical)

The numbered list below preserves the earlier recovery plan. Live inventory has
since been verified locally, and the sales-summary backend is now merged. Use
the current dashboard handoff above for the next scoped integration task; this
document does not redefine the team milestone numbering.

The feature branch was brought up to fetched `origin/main` at `19bf2a3` before
publication. Upstream now includes scoped menu-item/recipe-item read APIs and a
local Ollama/LangGraph manager CLI with a synthetic sales tool. Those additions
are teammates' commits, not part of this frontend diff. They do not supply the
proposed menu analytics response or an HTTP assistant endpoint. The dated review
remains an assessment of its original `0309b2b` snapshot.

1. Coordinate the intended local API/database, dataset and browser CORS origin
   with backend/database. Prove a real browser/API/database read and complete M1's
   shared quality gates. No new analytics or AI service is needed for that slice.
2. Run a clean dependency installation/CI job on a teammate machine or CI, and add
   the Python/disposable-database quality gate with its owner. Browser mocks do not
   replace this gate or prove CORS behavior.
3. After M1 evidence is complete, agree the M2 dashboard/orders/menu contracts,
   reporting date window and currency semantics before replacing those fixtures.

For the live proof, follow [the manual checklist](frontend-demo.md#live-inventory-integration-check).

## Original frontend recovery pull request text (historical)

Title: `feat: restore frontend and connect named inventory reads`

The repository contained frontend placeholders without application source. This
restores the earlier React/TypeScript workspace, lockfile, tests and CI definition,
and corrects setup documentation. Live inventory consumes the existing scoped
ingredient and balance APIs with shared restaurant selection, exact quantities,
missing-data handling and tests. Analytics remain fixture-based and the assistant
remains scripted. No backend or ML implementation is changed.

Include local check results and screenshots from desktop/mobile after running the
browser suite, then request review from the backend and agent owners.
