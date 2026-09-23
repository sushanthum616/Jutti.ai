# Frontend integration handoff

## Delivery and integration status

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
- Inventory balances remain four-place decimal strings, never rounded through
  JavaScript arithmetic. Ingredient names and units are not invented.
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

## Proposed endpoints — not implemented or approved by backend yet

All paths below are relative to `VITE_API_BASE_URL` (`/api/v1` by default).
Schema source: `frontend/src/types/contracts.ts`.
Example payloads: `frontend/src/services/fixtures.json`.
These are reviewable frontend proposals, not replacements for existing contracts.

| Method and path | Response schema | Owner |
| --- | --- | --- |
| GET `/dashboard/summary?period=7d\|30d` | `dashboardSchema` | Backend + data |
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

## Quality evidence

Fresh checks in this checkout, using Node.js 24.14.0 and the original frontend's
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

## Next frontend work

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

## Suggested pull request

Title: `feat: restore frontend and connect named inventory reads`

The repository contained frontend placeholders without application source. This
restores the earlier React/TypeScript workspace, lockfile, tests and CI definition,
and corrects setup documentation. Live inventory consumes the existing scoped
ingredient and balance APIs with shared restaurant selection, exact quantities,
missing-data handling and tests. Analytics remain fixture-based and the assistant
remains scripted. No backend or ML implementation is changed.

Include local check results and screenshots from desktop/mobile after running the
browser suite, then request review from the backend and agent owners.
