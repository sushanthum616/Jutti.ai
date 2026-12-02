# RestroPilot

RestroPilot is a restaurant operations intelligence platform using software, data, ML forecasting, and an AI assistant that runs on a local LLM (Ollama).

This team capstone contains a React/TypeScript frontend, FastAPI restaurant and
ingredient/inventory/menu/recipe APIs, PostgreSQL models and migrations, and offline ML
forecasting code, and a LangGraph agent service (`agents/`). Most screens still use
demo data. The Assistant page uses a scripted demo by default and the live agent
when `VITE_AGENT_MODE=api` (see [agents/README.md](agents/README.md) and
[frontend/README.md](frontend/README.md)); every number in a live answer comes from
a tool result, shown as an evidence card.

The active ML workflow now uses the supplied takeaway order datasets. Synthetic
ML generators and local models have been retired. See the [ML guide](ml/README.md)
and [migration record](docs/ml-takeaway-migration.md). The model evaluates historical
recorded quantities; it is not a current completed-sales forecast or an inventory
model.

## Run the frontend demo

Use Node.js 24 (see `frontend/.nvmrc`). From this repository:

```sh
cd frontend
npm ci
npm run dev
```

Open the local URL printed by Vite. The demo needs no database or AI key.
**Live dashboard** (`/dashboard/live`) reads the selected restaurant's completed
order count and exact recorded sales revenue for explicit local dates.
**Live inventory** (`/inventory/live`) reads restaurants, ingredients and saved
balances from the API. The Backend connection screen provides a separate explicit
**Test connection** check. These live screens require the separately configured API/database and CORS.
The normal backend startup now serves only health and the authenticated account,
low-stock and ingredient-history pilot. Older anonymous live dashboard/inventory
screens and agent tools that call legacy routes are incompatible with that bounded
startup. They require the explicit legacy development factory for regression work;
that factory retains authorization gaps and must not be treated as a secure service.
Use the signed-in account/report flow for pilot acceptance. See
[authenticated read pilot](docs/authenticated-read-pilot.md) and
[configured startup](docs/authenticated-development-startup.md).
Keep `VITE_DATA_MODE=demo` until the analytics contracts are implemented. Never put
database credentials or AI keys in frontend environment variables.

## Project guides

- [Frontend setup and checks](frontend/README.md)
- [Frontend recovery handoff and remaining work](docs/frontend-handoff.md)
- [Frontend demo checklist](docs/frontend-demo.md)
- [Live dashboard frontend checkpoint and real-data checklist](docs/frontend-dashboard-checkpoint.md)
- [Milestone roadmap](docs/milestone-roadmap.md)
- [Repository review at the pre-recovery snapshot](docs/repository-review-2026-09-22.md)
- [Database setup and operations](docs/database-operations.md)
- [Database schema](docs/database-schema.md)
- [Restaurant API handoff](docs/restaurant-api-handoff.md)
- [Ingredient read contract](docs/ingredient-api-contract.md)
- [Inventory read contract](docs/inventory-api-contract.md)
- [ML setup and checks](ml/README.md)

Database setup, migrations and seeding are separate steps documented in the
database runbook. They are not required to explore the frontend demo. The agent
(local Ollama model + LangGraph, [agents/README.md](agents/README.md)) reads sales,
stock, waste, top dishes, the demand forecast and restaurant policy documents through
tools and serves the Assistant page over a streaming HTTP API. Cloud deployment remains future
work; see the roadmap for owners and acceptance criteria.
