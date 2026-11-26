# RestroPilot frontend

Restaurant operations workspace built with React, TypeScript, Vite, React Router,
Recharts, Lucide, and Zod. Fonts are bundled locally, so the UI does not depend on
Google Fonts or external images. Use Node.js 24 LTS.

The **Takeaway model** page (`/forecast`) now uses measured results from the
supplied datasets, not synthetic forecast fixtures. From the repository root,
run `.venv/bin/python -m ml.src.export_takeaway` after preparing and activating
the model ([ML setup](../ml/README.md)). Its generated local JSON is ignored by
Git. Missing exports show an unavailable state. Other operational demo pages
remain separate samples; they are not sourced from the takeaway CSVs.

## Run the dashboard

From the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite (normally http://127.0.0.1:5173). Keep the terminal
running. Stop with Ctrl+C. No Python, database, Docker, or AI key is needed for the
frontend demo. When running the demo for the first time, internet access is needed
for `npm ci`; fonts and fixtures then load locally.

## Screens and interactions

- **Landing page** (`/`): what RestroPilot is, what it does, how it helps, and
  links to the sample workspace and sign-in page. Public pages support light,
  dark and system themes on desktop, tablet and phone.
- **Sign-in page** (`/login`): visual entry point with an explicit setup-pending
  state. Authentication and private restaurant access are **not implemented**;
  the button is disabled and no credentials are collected. See the
  [frontend authentication handoff](../docs/frontend-landing-auth-handoff.md).
- **Live dashboard** (`/dashboard/live`): selected restaurant and explicit local
  dates, completed-order count and exact recorded sales revenue, zero-sales state,
  safe failures and retry. No profit, trend or comparison values are invented.
- **Overview demo** (`/dashboard/demo`): 7-/30-day reporting, revenue/order charts, chart data table,
  channel breakdown, menu snapshot, stock alerts, CSV export.
- **Sales & orders:** dish/order search, channel/status filters, pagination,
  order detail dialog, export of filtered results.
- **Live inventory** (`/inventory/live`): real restaurant/ingredient/balance reads,
  shared restaurant selection, exact quantities and units, active/inactive state,
  search/refresh, missing-record warnings, and timestamps in restaurant local time.
- **Estimated usage** (`/inventory/consumption`): explicit restaurant-local dates,
  exact ingredient quantities and saved units from completed orders using current
  recipes. Includes loading, empty, error, retry and refresh states; editing context
  clears obsolete results. This estimate never deducts saved stock.
- **Shortage preview** (`/inventory/shortages`): manual scoped menu selection,
  whole quantities and exact ingredient requirements compared with saved stock.
  Shows sufficient/shortage/unknown status and saved timestamps; never reserves
  or deducts stock. Edits clear results; failures retain the plan for retry.
- **Inventory demo** (`/inventory`): search, category and attention filters, stock/usage/waste tabs,
  ingredient detail, projected shortage, export.
- **Finance:** revenue, gross/operating profit, period comparison, expense mix,
  profit statement and CSV export.
- **Demand forecast:** 7-day estimates, previous-week comparison, illustrative
  uncertainty range, baseline/model metrics, version, ingredient requirements.
- **Menu performance:** categories, search, sorting, contribution margins,
  recipe detail, deep links and CSV export.
- **Ask RestroPilot:** scripted demo questions, supporting evidence, sample tool
  activity, explicit approve/modify/dismiss confirmations. Decisions only live
  in the current page session; they never place purchases or change inventory.
- **Backend connection:** actual read-only Restaurant and Inventory API adapters,
  explicit connect action, restaurant selection, exact decimal balances,
  loading/error/empty states and retry.

Navigation adapts to smaller screens. Tables scroll within their own containers.
Dialogs use native focus management and Escape dismissal. Search supports Cmd/Ctrl+K.
An explicit chart data table provides an alternative to the visual trend charts.

## Appearance and device layouts

Choose **System**, **Light**, or **Dark** in the top-bar Color theme selector.
System follows your device setting; explicit choices persist locally across reloads.
Phones and tablets (up to 1024px wide) use a dismissible navigation drawer, while
cards and charts rearrange for the available space. Shared buttons provide larger
touch targets, and wide tables scroll within their panels.

See [the visual comparison and validation report](../docs/frontend-responsive-themes.md).

## Data modes — read before integrating

Default: `VITE_DATA_MODE=demo`. Analytics and assistant screens use intentionally synthetic
fixtures with a fixed September 2026 period. The assistant is scripted, not an LLM.
Recent orders and menu performance are illustrative subsets, not the complete
ledger behind the dashboard aggregates. Fixture comparisons and model evaluation
values are demonstrations, not measured production performance.

**Live dashboard, Live inventory, Estimated usage, Shortage preview and Backend connection always call the real API**, even in demo mode.
Live inventory loads the restaurant list on entry, then loads ingredients and
balances after selection. Connection starts only after **Test connection**.
Live dashboard waits for a restaurant and both date inputs before requesting a
summary. Dates are inclusive local calendar dates, with a maximum range of 366
days. Editing dates clears previous totals; switching restaurants resets dates.
Estimated usage uses the same date rules and waits for explicit submission.
Shortage preview loads scoped menu choices after restaurant selection, then sends
its calculation-only POST only after an explicit valid manual plan. It has no dates
or forecast inference. Results use current recipes and saved balances, which may
be old; unknown stock never becomes zero. See [the live shortage evidence](../docs/live-shortage-verification.md).
Selection is shared between these screens for the current page session; reloading
the browser clears it. Analytics remain in their separate demo context.
The URL defaults
to `http://localhost:8000/api/v1`. To configure it:

```sh
cp .env.example .env.local
```

Edit only the public base URL. Never put `DATABASE_URL`, passwords, or AI keys in any
`VITE_*` variable: these variables are shipped to the browser.

The existing backend requires a configured database and explicit browser CORS
origins. Follow `../docs/database-operations.md` and
`../docs/restaurant-api-handoff.md`. Example backend command, after its dependencies,
database, and migrations are already ready, run from `backend/`:

```sh
CORS_ALLOWED_ORIGINS='["http://localhost:5173","http://127.0.0.1:5173"]' \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Use the actual frontend port in the allowlist. The backend's existing CORS policy
does not allow cross-origin credentials; the client intentionally omits cookies.
The current backend has no authentication. This is a local development integration,
not a production login system.

**Do not switch the entire workspace to `VITE_DATA_MODE=api` yet.** The current
repository implements restaurants, ingredient reads, and basic inventory reads.
The live inventory screen consumes all three read contracts. Live dashboard uses
the scoped `/restaurants/{id}/dashboard/summary?start_date=...&end_date=...` contract
without replacing the legacy demo overview adapter. The backend also has
scoped menu-item and recipe-item reads; these have not been connected to the demo
menu analytics. The analytics and assistant endpoints remain proposed contracts.
See `../docs/frontend-handoff.md` for the work
remaining. API mode never falls back to synthetic values when a service fails.
Restart Vite after changing environment variables.

## Separate agent service

To connect only the Assistant, use these public frontend settings and restart Vite:

```dotenv
VITE_DATA_MODE=demo
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_AGENT_MODE=api
VITE_AGENT_BASE_URL=http://localhost:8001/api/v1
```

`VITE_AGENT_MODE` defaults to `VITE_DATA_MODE` when absent. Explicit `demo` keeps
scripted responses; `api` uses the agent service, with no demo fallback on failure.
Do not point `VITE_API_BASE_URL` at port 8001: restaurant, dashboard, inventory, and
legacy recommendation-decision requests belong to the normal backend. The agent
currently returns no recommendations and has no decision endpoint.

The agent accepts only `{ "question": "..." }`. Restaurant scope comes from its
server configuration, not the dashboard dropdown. Sales evidence can now open
`/dashboard/live`; the selected restaurant persists within the workspace session,
but the evidence contract does not prefill dates. Confirm both services use the
same restaurant and enter the dates shown in the evidence label.

Backend requests time out after 15 seconds; Assistant questions after 90 seconds.
A cancellation stops browser waiting, not necessarily the server's model run.
Questions remain available for explicit retry. See the
[paired verification handoff](../docs/agent-dashboard-frontend-handoff.md) for
configuration, unavailable-backend checks, and the unverified teammate-service step.

`npm run test:e2e:agent` runs isolated desktop/mobile tests on port 5174. It uses
intercepted HTTP responses, not a live backend or model. Keep that port free.

## Development-data demo: daily sales and top dishes

For the labelled takeaway demo (`backend/SEEDING.md`), the live dashboard can also
show a daily **Net sales** chart (Revenue/Orders) and a **Top dishes** table. Turn it
on explicitly, next to the settings above, and restart Vite:

```sh
VITE_DEMO_SALES_DETAIL=true
```

It reads `/restaurants/{id}/sales/daily` and `/sales/items`
([daily](../docs/demo-daily-sales-contract.md), [items](../docs/demo-item-sales-contract.md)).
Those routes exist **only in the backend's legacy development app**, so leave the
setting off for the signed-in / real-restaurant setup. Off (the default), the page
behaves exactly as before and never calls them. The chart, table and footnote label
the numbers as replayed demo data. If a read fails, the totals stay and the chart
explains instead of guessing.

## Structure

```text
src/
  app/             Router, layout, reporting-period URL state, design styles
  components/      Shared cards, dialogs, badges, chart views, states
  features/        Each screen owns its page and API module
  hooks/           Abortable asynchronous resource loading
  services/        HTTP client and deliberately isolated demo fixtures
  types/           Runtime-validated request/response contracts
  utils/           Display formatting and safe CSV export
```

No SQL, secret keys, forecasting, or restaurant financial formulas run in the
frontend. Values such as margins and shortages are supplied by services (fixtures
in demo mode). Stock bars and currency formatting are display transformations.
The live summary displays the returned currency/timezone and preserves money as
an exact decimal string, including amounts beyond JavaScript's safe integer range.
The other proposed analytics contracts use USD and UTC dates; agree currency,
restaurant scope, and reporting timezone before introducing real analytics.

## Quality checks

```sh
npm run format:check
npm run lint
npm run typecheck
npm test
npm run build
```

Browser and accessibility smoke tests:

```sh
npx playwright install chromium
npm run test:e2e
```

The browser suite covers desktop and mobile layouts, CSV download, inventory
filters and dialogs, assistant approvals, navigation, and a menu accessibility
scan. See [the handoff](../docs/frontend-handoff.md) for current verification
results and remaining browser checks. Live inventory browser tests intercept
requests with contract-shaped responses; they cover scoped reads, exact values,
missing/empty/error states, search, selection and an axe accessibility scan.
Consumption browser tests also cover explicit requests, exact aggregate strings,
context changes, empty/error/retry states, keyboard use and axe accessibility on
desktop/mobile. See [the inventory intelligence handoff](../docs/inventory-intelligence-handoff.md)
for the current UI checkpoint and pending live verification.
Neither these mocks nor the jsdom suite prove a real
PostgreSQL → FastAPI → browser round trip.

## Build and deploy later

`npm run build` creates `dist/`. `npm run preview` serves that build locally.
Configure a hosting rewrite to `index.html` for client-side routes such as
`/inventory` and `/assistant`. Choose API origins and CORS intentionally.
No cloud resources were created and nothing has been deployed.
