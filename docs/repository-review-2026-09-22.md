# RestroPilot repository review

Reviewed September 22, 2026 (America/Los_Angeles). Companion: [milestone roadmap](milestone-roadmap.md).

## Main conclusion

RestroPilot has useful backend/database foundations and substantial offline ML code, but the reviewed repository is **not yet an integrated application**. The earlier frontend exists outside the repository and is recoverable. Its source, package manifest, lockfile, tests, and CI workflow have **not been integrated into this checkout**. Most of its screens use synthetic fixtures, and its assistant is scripted.

The next milestone should restore that frontend into the team repository and demonstrate a small, read-only **PostgreSQL → FastAPI → React inventory workflow** using the already implemented restaurant, ingredient, and inventory endpoints. Follow that with a real dashboard/orders slice. Do not wait for advanced analytics or agents, and do not equate restoring a demo UI with completing those features.

## Scope, evidence, and limits

- Repository: `/Users/sameerkhadka/Documents/Projects/RestroPilot`.
- Reviewed branch: `main`; HEAD: `0309b2be089df298c9ff22777dd2725179fd2822` (ingredient API merge). Working tree was clean at the start.
- Original frontend: `/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend`. Its parent is an exported working copy without Git history, not another authenticated team checkout.
- Requirements: **S** = `/Users/sameerkhadka/Desktop/RestroPilot_Team_Engineering_Standard_v1.0.pdf` (14 pages); **P** = `/Users/sameerkhadka/Desktop/RestroPilot_Professional_Engineering_Playbook.pdf` (30 pages). Page references below identify the requirement, not a claim of implementation. Both were read; the API, frontend, and forecasting contract pages were also rendered and visually checked.
- Inspected all repository documentation, configuration, Python application/model/migration/ML source and test files; inspected the original frontend's routes, feature pages, adapters, shared components/hooks, contracts, fixtures, tests, configuration, relevant layout styles, and companion handoff/demo/CI files. No applicable `AGENTS.md` was found in the repository or its workspace ancestor paths. Dependency internals and generated bundles were not treated as project source.
- Repository links below are relative for portability; cited line numbers refer to the reviewed snapshot. **External frontend** links point to the original absolute location and will need replacing after integration.
- **Verified now** means a filesystem/Git comparison, source inspection, or specifically named check performed during this review. **Source implemented** means code exists and was inspected, not that its live behavior was exercised. **Historical claim** means a document records earlier execution. **Missing** means absent from this checkout, not necessarily absent from a teammate's branch or laptop.
- No network fetch, remote GitHub inspection, dependency installation, server startup, database access, migration, seeding, model training, application edit, commit, push, or issue/milestone creation was performed. Remote freshness, PR approvals, branch protection, project-board status, deployed services, and other branches' unpushed work remain unverified.

### Checks performed

| Check | Result and practical limit |
| --- | --- |
| Tracked frontend tree and local Git history | Only `frontend/.gitkeep`, `frontend/README.md`, and a newline-only regular file `frontend/frontend`; no application manifest/source/lockfile. The latter is not a folder or Git submodule. |
| Frontend README comparison | Checkout `frontend/README.md` is byte-identical to the external working copy's **root** `README.md` (SHA-256 `ca95f93cd28cbc3cbd29fdc973b08f222d862f58b3b06d8e2e7dd50c20b32a00`). This establishes a misplaced README; it does not establish how the upload happened. |
| Python syntax inspection | All 63 repository Python files parsed with Python AST without importing the application or writing bytecode. Syntax success is not a test-suite pass. |
| External frontend TypeScript | Passed: existing TypeScript binary, `--noEmit --incremental false --pretty false`. No build or `.tsbuildinfo` output generated. |
| External frontend ESLint and Prettier | Passed: existing binaries, `eslint .` and `prettier --check .`, with no fix/write flags. |
| External frontend lockfile | Lockfile v3 exists; its root dependency declarations match the manifest. A clean install and registry availability were not tested. |
| Backend/ML runtime tests | Not run. This checkout has neither root `.venv`, `backend/.venv`, nor root `.env`. The inspected bundled runtime lacks pytest, FastAPI, SQLAlchemy, pydantic-settings, scikit-learn, joblib, and Ruff. Its NumPy/pandas versions also differ from project pins. These are environment limitations, not test failures. |
| Database/browser/build/inference checks | Not run. No live persistence, migration parity, browser layout/accessibility, production build, forecast quality, or end-to-end success is claimed by this review. |

## Implementation inventory

“Complete” in this table is deliberately limited to the indicated source-level deliverable. No subsystem is certified against the full team Definition of Done without current tests, peer review, CI, and integration evidence (S pp. 10–11; P p. 26).

| Area | Actual state | Evidence and remaining work |
| --- | --- | --- |
| Shared repository/editor foundation | Partially implemented | `.editorconfig`, `.gitattributes`, `.gitignore`, shared VS Code files, environment template, and DB Compose service exist. Missing CI, PR/issue templates, CODEOWNERS, central Python check configuration, ADRs, and useful root onboarding. |
| Frontend in this repository | Missing application; blocking integration | [frontend README](../frontend/README.md), lines 8–21, claims a ready React frontend and provides commands, but the manifest and source do not exist here. |
| Original frontend | Substantial demo source, unintegrated | Eight routed views: overview, orders, inventory, finance, forecast, menu, assistant, connection. Feature API modules, shared HTTP client, Zod validation, loading/error/empty components, chart tables, dialogs, CSV export, responsive CSS, and tests exist externally. Fresh static quality checks passed. |
| Backend HTTP foundation | Source implemented | [main.py](../backend/app/main.py), lines 10–31, registers restaurant, inventory, ingredient routers, CORS, and `/health`. Routers call services, which call repositories. `/health` returns a literal status and is not DB readiness. |
| Restaurant CRUD | Complete source surface; runtime unverified here | [restaurant routes](../backend/app/api/restaurants.py), [services](../backend/app/services/restaurants.py), [repository](../backend/app/repositories/restaurants.py), [schemas](../backend/app/schemas/restaurant.py). Transactions, validation, 404/409/422, sanitized SQLAlchemy failures, and guarded delete are implemented. No authentication, pagination, or concurrency versioning. |
| Ingredient/inventory reads | Complete narrow read surfaces | [ingredient routes](../backend/app/api/ingredients.py), [inventory routes](../backend/app/api/inventory.py); scoped list queries and strict Decimal response schemas. These are saved records, not stock intelligence. |
| Menu, recipes, orders, expenses | Database models only | [model exports](../backend/app/models/__init__.py), lines 1–23, include these entities, but no corresponding API/repository/service workflows exist. No dashboard, finance, stock-consumption, or profitability API. |
| Database schema and seed | Substantial foundation; incomplete business invariants | Nine models, [initial migration](../backend/alembic/versions/21719c1643d3_create_initial_schema.py), and [seed.py](../backend/app/seed.py). Schema has primary/foreign keys, Decimal money/quantities, checks, and scoped uniqueness. Current database state was not inspected. |
| Database documentation | Substantial, with stale fragments | ERD and full dictionary in [database schema](database-schema.md); operational and recovery runbook in [database operations](database-operations.md). `database/` itself contains only `.gitkeep`; actual implementation is in backend models/Alembic. |
| ML/data | Substantial offline implementation; no product integration | Synthetic generation, validation, weekly baseline, chronological evaluation, Random Forest training, serialization and next-day inference exist under `ml/src/`. No backend exporter, HTTP endpoint, ingredient mapping, tracked generated model, or measured report available in this checkout. |
| AI/agents | Missing implementation | `agents/` contains only `.gitkeep` and [requirements.txt](../agents/requirements.txt). No manager/specialists, prompts, typed tools, routes, traces, evaluations, or persistence. Backend has no agent package. |
| Tests | Partial coverage exists, not currently runnable here | Nine backend test modules and four ML modules. Static count: 87 backend and 43 ML `test_` functions; these are not collected test-case totals because of parametrization. Root `tests/` is only a placeholder; no integrated browser/API/DB suite. |
| Infrastructure/cloud | Missing beyond local DB Compose | [docker-compose.yml](../docker-compose.yml) defines PostgreSQL 16 only, bound to localhost with a volume and healthcheck. `infra/` is a placeholder; no application Dockerfile, cloud manifests, deployment workflow, monitoring, or teardown instructions. |

## Frontend integration finding and reusable work

**Verified: the earlier frontend is not integrated in the reviewed checkout.** Local history records `b2bf050 Add files via upload` and `3e7aae4 Create frontend`, but their presence does not mean the application was delivered. The tracked tree is decisive: there is no `package.json`, `src/`, or lockfile under repository `frontend/`.

The external [frontend README](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/README.md), [handoff](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/docs/frontend-handoff.md), and [demo checklist](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/docs/frontend-demo.md) explicitly distinguish demos from real services. Reuse this work through a reviewed frontend integration change; do not replace the current backend/ML tree with the older exported project.

Include frontend source/configuration/public assets/tests, `package.json`, `package-lock.json`, `.nvmrc`, and its example environment/ignore files. Review and bring over the companion handoff/demo documents and [frontend workflow](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/.github/workflows/frontend.yml), adapting stale statements. Exclude `node_modules`, `dist`, private environment files, reports, and `tsconfig.tsbuildinfo`. Fix the misplaced README and empty `frontend/frontend` artifact as part of that later change, not by copying the entire exported repository.

### What the original screens actually consume

All proposed HTTP paths below have the `/api/v1` base prefix. Sources: external [feature API modules](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/features), [contracts.ts](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/types/contracts.ts), and current [main.py](../backend/app/main.py).

| Screen | External frontend request/behavior | Current backend match |
| --- | --- | --- |
| Connection: restaurant list | `GET /restaurants`; runtime schema and returned ID selection | Yes, source-level contract aligns. No actual browser round trip verified. |
| Connection: balances | `GET /restaurants/{id}/inventory`; preserves four-place Decimal strings | Yes. Displays ingredient IDs rather than names/units. |
| Ingredient details | No adapter in external frontend | Backend now has `GET /restaurants/{id}/ingredients`; add this consumer. |
| Overview | `GET /dashboard/summary?period=7d\|30d`; default fixture | Missing route and agreed full summary schema. |
| Main inventory page | `GET /inventory-items`; expects enriched stock/risk/usage/waste/supplier fields | Missing. Existing scoped balance response is not this shape. |
| Orders/menu | `GET /orders`, `GET /menu-items`; fixture arrays | Missing. Order fixture uses string IDs, `Preparing`, and channels; DB has integer IDs, `open/completed/cancelled`, and no channel field. |
| Finance | `GET /finance/summary?period=7d\|30d`; fixture aggregates | Missing deterministic services and HTTP contract. |
| Forecast | `GET /forecasts?days=7`; weekly orders, intervals, MAPE, ingredient needs | Missing and semantically incompatible with current next-day menu-unit inference. |
| Assistant | `POST /agent/query` with question; keyword-selected scripted replies in demo | Missing backend endpoint and live agents. |
| Recommendation decision | `POST /recommendations/{id}/decision`; demo modifies React state only | Missing schema, endpoint, authorization, durable decision, and audit trail. |

The shared [apiClient.ts](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/services/apiClient.ts), lines 2–59, defaults to demo unless mode is exactly `api`, omits cookies, validates JSON, and uses a 15-second timeout. API failures do not fall back to fixture data. **Changing one environment variable to `api` cannot integrate the application.** The connection screen always calls real HTTP after an explicit connect action, regardless of demo mode; connecting it does not make the dashboard live.

### Frontend findings to carry into the integration work

1. **First useful adaptation is now possible:** add an ingredient adapter and display join by `inventory.ingredient_id == ingredient.id`, checking restaurant context. Names can duplicate; do not join by name. Missing balances are unknown/not recorded, not zero. Unknown ingredient references must remain visible as data errors. This is display composition, not a stock valuation or shortage calculation.
2. **HTTP errors need resource context:** the shared client's every-404 message says the endpoint is unavailable (lines 32–38). The implemented inventory endpoint also uses 404 for a missing restaurant. Preserve structured error/status information and distinguish those cases. Before later CRUD, add FastAPI `detail` string/array handling and explicit empty-204 support; the current client always calls `response.json()`.
3. **Currency/date context is hard-coded:** [format.ts](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/utils/format.ts), lines 1–16, uses USD and UTC. Restaurant selection currently lives only in the connection page. Establish shared restaurant context before real analytics; do not silently relabel or convert amounts. Keep per-unit ingredient cost precision separate from two-place bill amounts.
4. **Forecast UI cannot be wired directly:** [forecast schema](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/types/contracts.ts:111) and [forecast page](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/features/forecast/ForecastPage.tsx:56) require orders, seven days, lower/upper estimates, and MAPE. None of those can be fabricated from the current ML output.
5. **Demo details remain in product copy:** static weekend headlines, sample-period subtitles, menu snapshots, and scripted evidence must be replaced or clearly marked when individual screens become live. A read-only live route with unavailable advanced sections is better than mixing real balances with fixture shortages.
6. **A small schema/rendering robustness gap exists:** `dashboardSchema.metrics` permits an empty array, while [DashboardPage.tsx](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/features/dashboard/DashboardPage.tsx) dereferences `data.metrics[1].value`. An accepted incomplete response can therefore throw and hit the global error boundary. Agree required metrics or render missing data safely when replacing the demo contract.
7. **Offline-font claim is inconsistent:** the external README says fonts are bundled and do not depend on Google Fonts. Local font imports exist in `src/main.tsx`, but [styles.css:1](/Users/sameerkhadka/Documents/Codex/2026-09-19/i-a/outputs/RestroPilot/frontend/src/app/styles.css:1) still imports Google Fonts. Local fonts may render successfully, but the unnecessary remote request contradicts an entirely local asset story.
8. **Accessibility is implemented in part, not verified:** skip link, focus styling, native dialogs, chart data tables, reduced-motion CSS, and responsive breakpoints exist. Dialog behavior is mocked in jsdom. Playwright uses Chromium for both desktop and mobile emulation, so it is not cross-browser coverage or proof of iOS Safari behavior. Browser checks remain an acceptance gate.

## Backend, database, and business logic findings

### Existing HTTP behavior

| Route | Source-defined response | Frontend implication |
| --- | --- | --- |
| `GET /health` | `200 {"status":"ok"}` | Liveness only; show actual data-request failure separately. |
| `GET /api/v1/restaurants` | Array ordered by ID, `[]` valid | Use returned IDs; no assumption that seed ID is 1. |
| `POST /api/v1/restaurants` | Validated name/currency/timezone, `201` saved object | Writes exist, but are unnecessary for first read-only demo. |
| `GET/PATCH /api/v1/restaurants/{id}` | Object; `404` missing, `422` invalid | PATCH requires at least one non-null allowed field. |
| `DELETE /api/v1/restaurants/{id}` | `204` empty; `409` if referenced | Never automatically delete dependent data to bypass conflict. |
| `GET /api/v1/restaurants/{id}/inventory` | IDs, `quantity_on_hand` Decimal string, UTC `updated_at` | No names, units, thresholds, usage, waste, or shortage in this response. |
| `GET /api/v1/restaurants/{id}/ingredients` | IDs, name, unit, four-place `unit_cost`, active flag | Includes inactive ingredients and those with no balance. |

Source contracts: [restaurant](restaurant-api-contract.md), [inventory](inventory-api-contract.md), [ingredient](ingredient-api-contract.md). Both scoped reads distinguish existing-empty from missing restaurant and sanitize query errors. There is no pagination/filtering API yet. CORS defaults to no allowed cross-origin browser access; [main.py](../backend/app/main.py), lines 13–18, allows configured origins, GET/POST/PATCH/DELETE and Content-Type, with credentials disabled. Adding authentication later requires coordinating this policy and the frontend client.

### Database foundation and gaps

- The initial migration creates nine tables with 9 primary keys, 15 foreign keys, 3 composite unique constraints and 8 checks, consistent with the documented dictionary. Models use `Numeric`/`Decimal`, positive/nonnegative constraints, and timestamps. These are **source declarations**, not a live schema inspection.
- [seed.py](../backend/app/seed.py), lines 31–108, defines 21 synthetic records: one restaurant/user, two menu items, three ingredients/balances, four recipe lines, two orders, three order lines, and two expenses. IDs are allocated normally. It inserts only into empty domain tables or verifies an exact unchanged demo; unrelated/partial/changed data makes it refuse rather than repair.
- The seed's completed order is two bowls at historical USD 11.50 plus one side at USD 4.00: **USD 27.00**, one completed order and three sold units. The open order must not count as completed revenue. Expenses total **USD 115.50**. These values are independently derivable from source and asserted in [test_seed.py](../backend/tests/test_seed.py), lines 55–85; they are not measured current database values or existing analytics endpoints.
- **Cross-restaurant consistency is not enforced by independent foreign keys.** [RecipeItem](../backend/app/models/recipe_item.py), [Inventory](../backend/app/models/inventory.py), [OrderItem](../backend/app/models/order_item.py), and user references can point to existing parents from another restaurant. The limitation is acknowledged in [database-schema.md](database-schema.md), lines 291–316. Add transaction-level validation and an agreed database enforcement approach before broader writes/multi-restaurant access; do not mistake filtered GETs for tenant security.
- Order nonemptiness, valid status transitions, completion timestamp consistency, and historical sale-price immutability are not enforced. There is no order service to supply these missing rules. `Inventory.updated_at` has ORM `onupdate`, not a database trigger. No stock ledger or order-completion consumption exists.
- Current ingredient cost is not historical purchase/COGS data. Historical profitability and “why profit changed” need a written cost policy: snapshot costs or explicitly label a current-cost estimate. Current recipes/costs must not silently masquerade as historical financial facts.
- `User.role` is just stored text; there are no login credentials, authentication dependencies, authorization checks, or session/token flows. All current routes, including writes, lack these controls. Local read-only integration can proceed; public/mutating product access needs backend enforcement first.

## ML, data, and agent findings

The ML module goes well beyond a placeholder. [daily_sales.py](../ml/src/data/daily_sales.py) checks required columns, valid whole quantities/IDs, duplicate keys, dates/gaps, and synthetic provenance. [generate_sample.py](../ml/src/data/generate_sample.py) reproducibly generates five fictional item series. [baseline.py](../ml/src/evaluation/baseline.py) evaluates exact previous-week observations with chronological holdouts and MAE/WAPE. [demand.py](../ml/src/features/demand.py) builds grouped historical lags/rolling means. [train_demand.py](../ml/src/training/train_demand.py), lines 70–200, fits two fixed Random Forest candidates on training data, selects by validation MAE, and evaluates the frozen choice against the same baseline item-days. Metadata and artifact parity code exist.

[ForecastService](../ml/src/inference.py), lines 64–202, loads a trusted artifact, validates versions/provenance/trained pairs, copies history, and returns `menu_item_id`, `date`, fractional `predicted_quantity`, and `model_version`. It requires at least 28 consecutive days ending exactly one day before the target and rejects training/selection-period targets and unknown items. It does not query PostgreSQL or retrain on requests.

Remaining integration blockers:

- **Three separate demo worlds:** DB seed is January 15, 2026, with two generated-ID menu items; ML generator is five fictional IDs across 2025; UI is The Olive Table, September 2026, with six dishes and ten ingredients. IDs/names/dates are not a shared dataset. No mapping is established by matching small integers.
- The DB → daily sales aggregation in [ml-data-contract.md](ml-data-contract.md), lines 33–47, is a proposal only. It requires completed orders, restaurant-local completion dates, consistent ownership, and known coverage; missing observations must not become zeros.
- One completed seed day is insufficient for current inference (28 days) or default training (168 complete days per series including warm-up/holdouts). A coherent reproducible historical demo dataset and mapping are needed.
- Model/reports/generated-data directories are absent in this checkout and ignored by policy. Do not conclude they should be committed; establish regeneration or trusted artifact distribution. The version label `demand-random-forest-v1` is constant across experiments, so release provenance also needs a run/artifact identifier or checksum.
- No measured metrics were reproduced here. The sample output in `ml-inference.md` and the frontend's demo MAE/MAPE values are not current evaluation evidence. Rolling one-day evaluation cannot substantiate a fixed-origin seven-day forecast or calibrated intervals.
- No AI/agent implementation exists. Dependency pins alone do not provide tools, manager orchestration, grounded answers, approvals, or traces. The external assistant's strings naming services are sample evidence, not actual tool invocations. Tool/service work must follow deterministic business services, and action decisions must be stored/enforced server-side before being represented as durable.

## Requirements comparison and conflicts to resolve

| Requirement | Source | Assessment |
| --- | --- | --- |
| One integrated codebase, stable main, first real DB/API/UI slice | S pp. 2, 8–12; P pp. 4, 12, 15 | Not achieved in this snapshot; frontend external and root setup misleading. Merge commits exist, but review/enforcement cannot be inferred. |
| React/TS feature structure, API modules, state handling | S pp. 3, 6 | External frontend largely follows this; absent in repository. Consumer schemas are mostly proposals rather than mirrored implemented APIs. |
| Router → service → repository; deterministic business logic | S pp. 5, 8 | Existing routes follow separation. Operational calculations and agent wrappers are missing. |
| Migrations, constrained Decimal data, reproducible seed | S pp. 6–7; P p. 13 | Source foundation present; schema/business invariant gaps and no fresh database proof. |
| Inventory usage, stock movement, shortage, waste | P p. 16 | Only saved balance/ingredient reads exist. Full milestone missing. |
| Finance formulas, profitability, period comparisons | P p. 17 | Missing services/endpoints; model fields and fixture UI are insufficient. |
| Baseline, chronological evaluation, reproducible inference | S p. 7; P p. 18 | Substantial offline source exists. API/history/recipe integration and reproducible result evidence remain. |
| Manager + inventory/finance/forecast specialists, safe failures, grounded numbers | S pp. 7–8; P pp. 19–21 | Missing. Scripted frontend is a prototype only. |
| Persistent recommendation evidence and approval audit | P p. 20 | Missing schema/services/API; only page-local frontend decisions. |
| Automated checks/CI, contract and end-to-end tests | S pp. 4, 10–12; P pp. 21, 26–27 | Partial local test source. No tracked CI; frontend checks/workflow external. |
| AWS, HTTPS, restricted DB, secrets, monitoring, reproducible deployment | P pp. 22, 28 | No deployment implementation/evidence in checkout. |
| README, ADRs, final evaluation, release and backup demo | S pp. 12–13; P pp. 23, 29 | ERD/API/database/ML docs useful; ADRs, product setup, release/evaluation/demo artifacts missing or external. |

These are decisions for the team, not silent corrections imposed by this review:

| ID | Conflict or unresolved requirement | Required coordination / proposed direction |
| --- | --- | --- |
| D1 | S pp. 5–6 examples use `/inventory-items`; P p. 10 uses `/inventory`; implemented API uses `/restaurants/{id}/inventory`. JSON shapes also differ. | Backend/database + frontend: keep consuming implemented scoped reads for the first slice. Document which future enriched contract is approved; do not treat illustrative PDF JSON as a drop-in response. |
| D2 | P p. 10 forecast example predicts restaurant orders; S p. 7 and current ML predict menu-item units. External UI expects seven-day order totals, MAPE and intervals; ML supports next-day item units, MAE/WAPE, no intervals. | ML/data + backend/database + frontend + AI/agents: approve target, horizon, metrics and metadata. Recommended first release is truthful next-day item quantities. Weekend wording must be scoped to a Friday-origin Saturday prediction or backed by separately evaluated multi-day work. Units sold cannot simply be relabeled as orders. WAPE is an allowed alternative metric in the PDFs, but is not MAPE. |
| D3 | P pp. 10, 16, 20 includes stock movements, forecast metadata and recommendation records; repository's nine-entity proposal explicitly excludes them. | Backend/database + affected owners: record staged scope and migrations in ADRs. Do not declare the broad playbook milestones complete under the narrower schema. |
| D4 | S pp. 2–3 puts agents under `backend/app/agents`, root `ml/`, versioned router folders, and structured docs; P p. 8 sketches backend ML/agents and a shared venv; checkout has root `agents/`, flat `app/api`, root ML, flat docs. | Backend/database + ML/data + AI/agents: agree canonical locations/import strategy before adding integrations. Existing API paths are versioned despite different filesystem layout. Avoid a large rename blocking the first slice. |
| D5 | Agent requirements comment says Python 3.10/root venv; ML says Python 3.12/root venv; DB runbook says Python 3.12/backend venv. | All owners, backend/database coordinating: agree interpreter/environment and reproducible commands. Validate dependency compatibility later; it was not installed or resolved here. Root `pytest backend/tests ml/tests` also needs an agreed import path for `app`, since current guides run backend tests from `backend/`. |
| D6 | S p. 8 uses `feature/<issue>-...`; P p. 25 uses `feat/...`. S plural-table rule conflicts with singular `inventory`. | AI/agents lead + backend/database: record naming exceptions/convention. This is lower priority than working integration; do not rename a table just for cosmetic consistency. |
| D7 | P p. 22 demo includes login; existing APIs are unauthenticated and external UI avatar is not a login. Approval behavior is promised before its persistence detail in P pp. 19–20. | Backend/database + frontend + AI/agents: agree local-demo versus deployed auth scope now; enforce identity/authorization and durable decisions before public write/approval use. Define recording approval separately from executing a purchase. |
| D8 | External UI fixes USD/UTC and relative periods; core data model requires restaurant currency/timezone; seed date is months before UI fixtures. | Backend/database + ML/data + frontend: agree explicit reporting window/date basis and shared demo date. A current-period empty result is not evidence the API failed. |

## Test coverage and documentation reliability

- Backend tests cover schema boundaries/Decimal precision/UTC, CORS and OpenAPI, CRUD persistence/rollback/FK conflicts, scoped reads, nonmutation, and seed refusal/repeatability. DB fixtures explicitly skip if `RESTROPILOT_TEST_DATABASE_URL` is absent and require an empty migrated local `restropilot_seed_test_*` database. A green command with skipped DB tests must not be presented as persistence verification. See [test_restaurants.py:18](../backend/tests/test_restaurants.py#L18), [test_inventory.py:18](../backend/tests/test_inventory.py#L18), [test_ingredients.py:17](../backend/tests/test_ingredients.py#L17), and [test_seed.py:18](../backend/tests/test_seed.py#L18).
- ML tests cover data errors, series isolation, leakage checks, time splits/selection, reproducibility, saved-model parity, history errors and provenance. No current measured score is supplied by their existence. No DB-export or forecast-HTTP tests exist yet.
- External frontend has 14 contract/component test declarations plus five Playwright scenarios configured for two Chromium viewports. They test fixtures or mocked HTTP; there is no real API/DB browser test. No new frontend test suite/build run occurred here.
- [restaurant-api-handoff.md](restaurant-api-handoff.md), lines 229–254, records historical runs of 134 and then 170 backend cases, not counts verified at this HEAD. [database-operations.md](database-operations.md), verification record, reports a September 20 backup/restore in WSL; its archive availability and this Mac's database state were not checked. External handoff reports 14 prior frontend passes and explicitly unexecuted browser checks. Preserve their historical qualification.
- Missing quality infrastructure: no `.github/`, root `pyproject.toml`, Python CI DB setup, integration test harness, or central evaluation report. The external frontend workflow can be reused, but it has not run in this repository and only triggers on frontend/workflow paths; cross-boundary API changes need an agreed validation gate too.
- Stale statements: [root README:5](../README.md#L5) calls this a solo project with no features; [Alembic README:11](../backend/alembic/README#L11) says no revisions exist; frontend README claims a runnable app with nonexistent links; original connection page says ingredient details are unavailable although the newer ingredient endpoint now exists. `core-data-model.md` is explicitly a proposal, not a current implementation inventory. DB operations' six-skipped-seed-tests note is narrower than the current suite's database-dependent API tests.
- Environment files are ignored and tracked templates contain placeholders. This is not a full secrets-history audit, dependency vulnerability audit, or remote access-control review.

## Priorities and frontend ownership

| Priority | Finding / action | Suggested owner | Roadmap gate |
| --- | --- | --- | --- |
| Blocking first demo | Integrate original frontend source and correct misleading onboarding | Frontend, backend/database reviewer | M1 |
| Blocking first demo | Configure/document the intended local API/DB environment and browser origin | Backend/database + frontend | M1 |
| Immediate | Consume new ingredient read; show named exact balances and honest failure/empty states | Frontend | M1 |
| Immediate | Restore shared quality gates and demonstrate a real browser/API/DB read | Frontend + backend/database; AI/agents lead coordinates | M1 |
| Next product slice | Real dashboard/orders/menu read contracts and coherent reporting data | Backend/database + ML/data + frontend | M2 |
| Before operational writes | Ownership invariants, transactions, auth scope, stock movement and cost policy | Backend/database with ML/data | M3–M4 |
| Before live forecast UI | Resolve D2, align history/menu IDs and implement forecast endpoint | ML/data + backend/database + frontend | M5 |
| After deterministic tools | Implement agents and persistent audited recommendations | AI/agents + backend/database + frontend | M6–M7 |
| Before release | Full integration/evaluation/accessibility/security/deployment evidence | All owners | M8–M9 |

Your frontend responsibility is the routed product experience, shared restaurant/date context, API consumers and runtime types, truthful data labels, responsive/accessible views, loading/empty/error states, meaningful UI tests, and frontend build/deployment configuration. Official stock/finance formulas, data export/cleaning, model training, authentication enforcement, and agent orchestration belong to teammates' layers.

You can proceed next with frontend recovery and fixtures that mirror the **existing** restaurant/ingredient/inventory contracts. Real browser verification requires the backend teammate's ready local database/API and agreed origin. Dashboard/finance/forecast/assistant integration requires explicit producer contracts; use marked mocks only after agreeing them. The [roadmap](milestone-roadmap.md) supplies tasks, dependencies, acceptance checks, and demonstrations without invented deadlines.
