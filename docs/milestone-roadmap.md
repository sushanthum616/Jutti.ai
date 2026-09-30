# RestroPilot milestone roadmap

Based on the [September 22 repository review](repository-review-2026-09-22.md), HEAD `0309b2be089df298c9ff22777dd2725179fd2822`.

## Current navigation — September 29, 2026

M1 was accepted by the team per the September 27 handoff. Live dashboard,
inventory, consumption and manual shortage preview are now merged with recorded
verification. Use [the current review packet](inventory-intelligence-review.md)
for evidence and teammate acceptance; its next recommended frontend implementation
is scoped live orders/order-item adapters using existing routes. This does not
close broader inventory operations, finance, forecasting or assistant milestones.

The original recommendation/progress paragraphs below are historical planning
snapshots. In particular, their “M1 remains open” wording is not current status.
Retain the roadmap's M3 inventory numbering alongside the team's M2A working label
until the team explicitly reconciles them; no deadlines or scope reductions are
inferred here.

## Original recommendation and planning assumptions (historical)

**Start with M1: restore the existing frontend and prove a named inventory read from PostgreSQL through FastAPI to React.** It uses available backend capabilities and produces a small working product quickly. M2 then delivers the playbook's real dashboard/orders experience. Forecasting and agents come after reliable data and deterministic services.

This is a proposed milestone plan, not an assertion of team approval or GitHub status. The original review created no application changes or GitHub work items. There are no invented dates: deadline, weekly capacity, assessment rubric, cloud access/budget, and teammate availability have not been supplied. Before converting this into a dated schedule, collect those inputs and estimate the next milestone together. The playbook's Week 8/12 targets are reference checkpoints, not this team's current calendar.

**M1 frontend progress:** The frontend source, lockfile, tests, frontend CI definition and handoff/demo documents are restored. The ingredient adapter, named live inventory route, shared restaurant selection, read-error handling and stale-response tests are now implemented. See [the integration handoff](frontend-handoff.md) for checks and limits. M1 remains open: clean installation/CI proof, the Python/database quality gate and a real browser/API/database demonstration still need delivery. The linked repository review preserves its pre-recovery snapshot.

**Upstream update at feature-branch preparation:** Fetched `origin/main` at `19bf2a3` adds [menu-item reads](menu-item-api-contract.md), [recipe-item reads](recipe-api-contract.md), and an Ollama/LangGraph manager CLI whose sales tool is synthetic. These partially advance M2/M6's foundations; they do not complete dashboard/order reporting, frontend menu integration, grounded service tools or an assistant HTTP API. Reuse those APIs when M2 starts rather than reimplementing them. The original review remains tied to `0309b2b`.

Owners: **Frontend = you (P4)**; **Backend/database = P3**; **ML/data = P2**; **AI/agents = P1**, including lead/process coordination. One owner should take each concrete task; collaborators review shared boundaries.

Use the decisions D1–D8 in the review as a decision register. The proposed small read-only slice can use existing contracts while broader decisions are resolved. No new contract in this plan is automatically approved. Record substantive scope changes in ADRs, especially if the team defers a playbook deliverable.

## Sequence and gates

| Milestone | Result | Dependencies | Your primary deliverable |
| --- | --- | --- | --- |
| M1 | Restored frontend; real named inventory read | Existing API/DB setup, frontend recovery | Working live inventory view and browser evidence |
| M2 | Small operational dashboard with real orders/menu data | M1; agreed reporting contracts | Dashboard, orders/menu views and shared context |
| M3 | Deterministic inventory operations/intelligence | M2 data; agreed ledger/unit/auth policy | Usage, low-stock, shortage and waste views |
| M4 | Deterministic finance and menu profitability | M2 plus cost-history decision | Finance views with trustworthy labels and evidence |
| M5 | Honest forecast API/UI and ingredient requirements | M2 history; M3 recipes/stock; resolved forecast contract | Next-day item forecast view, model metadata/errors |
| M6 | First grounded assistant, then specialist orchestration | M3–M5 tools; auth/context and assistant contract | Assistant answers, real tool activity, evidence links |
| M7 | Durable manager decisions | M6; recommendation persistence/authorization | Approve/modify/dismiss UX backed by server state |
| M8 | Evaluated release candidate | Integrated M1–M7 or explicitly approved reduced scope | Browser/accessibility/reliability evidence and fixes |
| M9 | Deployed and presentation-ready release | M8, cloud access/budget/auth | Production frontend, walkthrough and backup demo |

M3 and M4 can proceed concurrently after their contracts are agreed. ML/data can prepare aligned historical data during M2–M4, and AI/agents can draft bounded tool schemas/evaluation cases without delaying M1. Do not let unfinished advanced screens prevent the first live demo. This sequencing is a proposed replan from actual state, not completion of the PDFs' numbered weeks.

## M1 — Restore frontend and prove one read-only end-to-end flow

**Objective/deliverables:** One team checkout starts the frontend; a manager selects a returned restaurant and sees ingredient names, units, exact saved quantities, and timestamps from the existing API. Deliver source integration, corrected setup/handoff docs, frontend quality workflow, shared Python check plan/configuration, and a reproducible browser/API/DB demonstration. This is a foundation milestone, not the full analytics dashboard milestone.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Recover the external frontend's source, public assets, tests, manifest/lockfile, Node/config/ignore/example-env files into the actual `frontend/` directory. Review every imported file; preserve newer backend/ML work. Exclude dependencies/build output/private files. Correct the misplaced README and newline-only `frontend/frontend` file. | **Frontend**; backend/database reviews integration boundaries |
| Bring over and update the external handoff/demo docs and frontend CI definition; correct root onboarding and stale frontend claims. Include screenshot/test evidence in the eventual PR. | **Frontend**; AI/agents coordinates shared documentation/review |
| Add a typed ingredient read adapter alongside the restaurant and balance adapters. Keep wire schemas exact; preserve four-place quantity/cost strings. Compose display records by restaurant and ingredient ID. | **Frontend**; backend/database confirms current schemas |
| Provide a normal live inventory route with restaurant selection, search and refresh. Show active/inactive state, missing balance, and missing-detail errors explicitly. Mark other feature screens as demos/unavailable. Fix the shared every-404 “endpoint unavailable” message. | **Frontend** |
| Supply reproducible backend commands, approved local environment/interpreter convention, intended disposable/demo data setup, and actual browser origin/CORS. Verify `/health` separately from data availability. No schema/API redesign is required for this slice. | **Backend/database** |
| Agree quality commands/import paths; introduce Python and frontend CI checks with a migrated disposable PostgreSQL test service and skip detection. Add review/template ownership conventions. Keep this a separate focused change if needed. | **AI/agents** coordinates; backend/database owns Python/DB job; **frontend owns frontend job** |
| Verify independent expected seed values and explain that balances are current snapshots, not automatically derived from sample orders. | **ML/data** |

**Dependencies/blockers:** The source exists externally but is not tracked here. This checkout lacks configured Python environments/root `.env`. First live demonstration needs a teammate-authorized local PostgreSQL/API setup and explicit CORS origin. Resolve D5 enough to document reliable commands; no AI key/model/analytics service is required. Ingredient read is already implemented, so adding names/units does not require inventing an enriched inventory endpoint.

**Acceptance criteria:**

1. A teammate can follow repository docs on a second machine/clean checkout without the original Codex path. Manifest and lockfile are present; all source is in the team repository. Later installation/build execution is part of implementation, not this planning session.
2. Frontend format, lint, typecheck, component/contract tests and production build pass in the integrated checkout; CI repeats them. Python checks distinguish passed, failed and skipped DB tests, with a real isolated DB job.
3. Browser requests use only the documented read routes for this slice: restaurant list, selected restaurant's inventory and ingredients. The selected ID comes from the API, not a hard-coded `1`.
4. For an unchanged approved seed, UI displays Rice `5000.0000` grams, Chickpeas `3000.0000` grams and Tomato `2000.0000` grams. Validate against actual API/DB records rather than assuming these values exist. An ingredient with no inventory record is “not recorded”, not `0.0000`.
5. Tests cover loading, existing-empty, missing restaurant, server/network failure, invalid response shape, inactive ingredient, unknown linked ingredient, and switching restaurants during an in-flight load. Errors never become successful empty lists or demo balances; stale results do not overwrite the selected restaurant.
6. At least one **real browser → FastAPI → PostgreSQL** test or recorded reproducible smoke check succeeds. Fixture-only/jsdom tests do not satisfy this criterion. At desktop and mobile widths, keyboard navigation, visible focus, legibility and table overflow are checked.
7. No live screen claims low-stock risk, supplier, usage/waste, stock valuation or ML results unsupported by the service. The recovered CSS's unnecessary Google Fonts import is removed or its documented network dependency is explicitly reconciled.

**Demonstrate:** From the team checkout, select the seeded restaurant, inspect named balances, show corresponding GET responses, refresh, and demonstrate a simulated unavailable API with visible error/retry. Identify which other screens are still demos. No database write is needed for the demonstration.

## M2 — Real dashboard, orders and menu data

**Objective/deliverables:** A small restaurant operations dashboard backed by deterministic reporting, plus basic read-only order/detail and menu/recipe views. Deliver approved Pydantic/OpenAPI contracts and matching fixtures/types, coherent reporting data, API tests and integrated UI. This closes the first product-like dashboard checkpoint in P pp. 12 and 15 without requiring AI.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Agree restaurant scope, explicit date/window semantics, completed-order definition, money strings, empty versus unavailable behavior, and bounded pagination. Start with revenue and completed-order count; add advanced metrics only when services exist. | **Backend/database**, reviewed by frontend and ML/data |
| Implement summary, order/list/detail, menu and recipe read services/repositories/routes. Use captured sale prices and completion date in the restaurant timezone. Validate ownership on related records. | **Backend/database** |
| Define independent expected-value cases, including the existing January seed and a coherent multi-day demo dataset. Specify coverage, synthetic provenance, and expected zero-sales days. | **ML/data**, backend/database handles persisted data |
| Add shared restaurant/date context; replace only supported dashboard/order/menu fixtures. Format currency/time with restaurant context, reconcile order status/ID shapes, and hide unsupported channel data. Remove unsafe assumptions about metrics array positions. | **Frontend** |
| Implement pagination/filter state, no-data versus missing-data UX, chart/table equivalence, and cross-view navigation. Keep official totals on the backend. | **Frontend** |
| Draft typed read-only tool signatures for these real services and early evaluation examples; do not introduce agent dependencies into the dashboard path. | **AI/agents** |

**Dependencies/blockers:** M1; D1/D8 reporting decisions; absent endpoints. The existing January seed will not populate an arbitrary current 7-day window. The fixture's `Preparing`, channel fields and display IDs do not match stored orders and must not drive unapproved schema changes. Any larger seed/export must preserve or explicitly replace the intended disposable dataset; current seed rejects mixed/changed data.

**Acceptance criteria:**

1. For January 15, 2026 in the seeded restaurant's timezone, the completed-sales summary gives **USD 27.00**, **one completed order**, and **three units**, independent of the menu's current bowl price of USD 12.00. Open/cancelled orders are excluded under the agreed definition.
2. Boundary tests cover local midnight/timezone conversion, no completed orders, missing restaurant, invalid date ranges, and related-record ownership. Money remains Decimal in backend calculations.
3. Browser dashboard and order/detail/menu views use real APIs; displayed chart/table totals reconcile to the same approved dataset. No fixture revenue or fake channel breakdown appears in live mode.
4. UI handles empty and failed reporting windows, navigation/refetch, and accessible loading states. Contract tests fail when a producer response becomes incompatible.

**Demonstrate:** Pick an explicit period, show a real revenue card, drill into the completed order and captured prices, switch to an empty period, and return without seeing invented data.

## M3 — Inventory operations and deterministic intelligence

**Objective/deliverables:** Trusted recipe usage, stock movements/current balances, configurable low-stock policy, projected shortages and simple waste metrics. Deliver migrations, transactional services, read/write contracts as approved, golden tests and inventory UI. This fulfills P p. 16 beyond today's saved-balance endpoint.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Decide stock movement versus balance authority, units/conversions, low-stock thresholds, receipt/consumption/waste reasons, opening balances, order transitions and reversal policy. Record schema-scope expansion (D3). | **Backend/database**, ML/data validates assumptions |
| Add Alembic migrations and services for the agreed ledger and same-restaurant relationships. Make order completion/stock consumption transactional and repeat-safe; define insufficient-stock behavior. Enforce authorization for any exposed write. | **Backend/database** |
| Supply recipe/stock/zero/shortage/waste/duplicate-completion scenarios with independent expected quantities. Separate historical usage from future required stock. | **ML/data** |
| Replace enriched inventory fixtures with approved API outputs; show stock, risk, usage/waste, units, assumptions and as-of time. Build operational forms only for agreed authorized endpoints. | **Frontend** |
| Wrap deterministic inventory queries as typed read-only agent tools; document failures and inputs. No raw SQL or prompt-based shortage arithmetic. | **AI/agents** |

**Dependencies/blockers:** M2 menu/recipe data; D3 ledger decision and cross-restaurant invariants; a selected auth policy before writes are exposed. Actual supplier ordering is outside this milestone. Forecast-driven needs are connected in M5; use explicitly labeled deterministic scenarios initially.

**Acceptance criteria:**

1. A golden scenario of two bowls and one rice side consumes **400 g rice, 200 g chickpeas, 100 g tomato** under the existing recipe definition. These are scenario expectations, not a claim that existing seed balances have already been decremented.
2. A simulated mid-transaction failure leaves order/stock state unchanged; repeat completion does not consume twice. Cross-restaurant references and invalid quantities are rejected.
3. Threshold boundary, zero stock, missing balance, inactive item, canonical-unit mismatch, waste and reversal cases have expected outputs. A missing balance is not assumed healthy/zero.
4. UI shows returned quantities and statuses without independently calculating official shortages. Ingredient movement history explains the current balance under the approved policy.

**Demonstrate:** In an authorized disposable dataset, complete a sample order, inspect ingredient consumption and movement history, show a configured shortage and recorded waste, and repeat the operation to prove no duplicate deduction.

## M4 — Finance and menu profitability

**Objective/deliverables:** Agreed definitions and tested services for revenue, expense, food cost, gross/operating profit, food-cost percentage, menu contribution and period comparisons; real finance UI. Deliver a formula dictionary, cost-policy decision, golden cases, routes and consumer tests.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Agree completed-sales accounting, expense recognition, rounding, zero-revenue percentages, recipe/cost history and missing-cost behavior. Choose snapshots or explicitly labeled current-cost estimates before interpreting past profit. | **Backend/database**, ML/data validates; frontend reviews labels |
| Implement Decimal service calculations and expense/profitability/comparison APIs; add migrations if historical cost facts are required. Avoid counting ingredient purchases twice as COGS and operating expense. | **Backend/database** |
| Independently calculate expected totals for normal, zero-sales, changed-price/cost, missing-expense and invalid-input cases; create period-comparison evidence. | **ML/data** |
| Connect finance charts, statement, expense table and menu contribution detail to approved contracts. Display period, currency, cost basis, unavailable metrics and supporting records; remove demo comparisons. | **Frontend** |
| Add bounded finance tools backed by the same services and tests prohibiting invented numbers. | **AI/agents** |

**Dependencies/blockers:** M2 orders/expenses/menu data and the cost-history policy. M3 can proceed independently where finance does not depend on the ledger. A financial explanation is blocked until real comparison data exists.

**Acceptance criteria:**

1. Deterministic golden cases match 100% of approved expected results using Decimal. Revenue continues to use captured sale prices; all derived totals use one canonical backend implementation.
2. Zero revenue has an explicit undefined/nullable percentage policy; missing expenses/costs are identified and not silently interpreted as complete zero cost.
3. For an explicitly approved **current-recipe/current-cost seed illustration**, food cost is USD 2.80 (two USD 1.25 bowls plus one USD 0.30 side), gross profit USD 24.20, and operating profit USD -91.30 after USD 115.50 expenses. Use this acceptance case only under that labeled policy; historical-cost reporting needs independent snapshots instead.
4. Finance totals and period comparisons reconcile to underlying records; the UI shows the cost basis and offers useful empty/error states. Any write path enforces backend permissions.

**Demonstrate:** Drill from revenue to captured order lines, from food cost to recipe/cost evidence, and from operating profit to expenses. Compare two coherent periods and explain the measured drivers.

## M5 — Forecast integration with honest semantics

**Objective/deliverables:** The existing offline forecasting work becomes a usable backend service and truthful UI, then feeds deterministic ingredient requirements. Recommended initial scope: next-day menu-item quantities, MAE/WAPE metadata, no claimed uncertainty interval. D2 must be agreed before dependent UI implementation.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Sign off target, horizon, valid forecast dates, metric meanings, provenance, forecast origin and artifact identity. Decide how the eventual weekend scenario will be supported. | **ML/data**, backend/database, frontend and AI/agents |
| Build/test daily-sales export from completed order lines with restaurant-local dates, ID mapping and explicit coverage; never fill unknown days as zero. Produce a coherent historical synthetic demo set aligned to DB menu/recipes. | **Backend/database** for export; **ML/data** for validation/dataset |
| Reproduce baseline/model comparisons, save report and artifact provenance, verify leakage/series coverage and trusted model packaging. Keep training outside requests. Define model choice if it fails to beat baseline. | **ML/data** |
| Add a validated scoped forecast API around `ForecastService`, history refresh policy, trusted model load/lifecycle and stable error mapping. Feed predicted item units to recipe/stock services for requirements/shortages. | **Backend/database**, ML/data reviews parity |
| Adapt forecast page/types/charts to supported next-day item units; display model version, origin/date, synthetic label and real evaluation evidence. Remove weekly-order/MAPE/interval assumptions unless separately implemented and validated. | **Frontend** |
| Add a forecast tool consuming the same service and propagating missing-history/model errors without fabricated values. | **AI/agents** |

**Dependencies/blockers:** D2; M2 historical data/export; M3 recipe/stock policy. Current seed is too small and unrelated to model IDs. Inference requires 28 consecutive historical days; default training requires at least 168 complete days per series. No artifact is bundled in this checkout. Fixed-origin multi-day forecasts, order-count models, cold-start support and prediction intervals are additional work, not label changes.

**Acceptance criteria:**

1. Approved input data maps to actual demo menu identities and has explicit complete coverage/provenance. Export tests cover timezone boundaries, cancelled/open sales, gaps and ownership.
2. Backend result matches saved-model Python inference for a known case without fitting or mutating history. Artifact hash/run identifier, version, features, dates, dependencies and evaluation report can be reproduced.
3. Unknown item, insufficient/stale history, model incompatibility and unavailable artifact return typed, user-visible failures; there is no synthetic fallback in live mode.
4. UI says **expected menu-item units**, distinguishes actuals from forecasts, labels WAPE correctly, and preserves fractional expectations. Any purchase rounding happens in an approved backend policy, not the chart.
5. At least one item's forecast drives a verified recipe requirement and stock shortage. If the team keeps only next-day inference, Saturday is requested from finalized Friday history; do not claim a Wednesday-to-weekend outlook. Full weekend/multi-day scope needs its own backtest gate or an explicit deferral ADR.

**Demonstrate:** Compare baseline/model errors on chronological holdouts, run a versioned next-day prediction through the API/UI, trace it to ingredient needs, and show the missing-history failure state.

## M6 — Grounded assistant before advanced orchestration

**Objective/deliverables:** First integrate a single real read-only tool through the Manager Agent and UI. Then add inventory, finance and forecast specialists as tools under manager control, using only deterministic services. Deliver typed tool/assistant contracts, prompts, traces and initial evaluation cases.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Agree agent package location, request context, structured answer/evidence/error format, run IDs and safe activity events. Implement one read-only tool first, then the three specialists. | **AI/agents**, backend/database and frontend review |
| Enforce restaurant/user authorization in the endpoint/service layer; add query endpoint, run handling and reliable failure/time-limit semantics. Keep keys server-side. | **Backend/database** |
| Connect assistant input/response/loading/cancel/error UI and real tool activity/evidence links. Agree whether bounded request/response is sufficient or long runs need polling/streaming; revisit the current 15-second client timeout. | **Frontend** |
| Check every forecast/derived quantity against raw model/service outputs; supply normal and unavailable-data evaluation scenarios. | **ML/data** |

**Dependencies/blockers:** At least one working deterministic service for first-tool demo; M3–M5 for complete cross-domain scenario; D4/D7 and assistant contract. An SDK dependency or scripted UI answer is not completion. Approval actions remain unavailable until M7.

**Acceptance criteria:**

1. A query first proves one actual tool invocation and trace; multi-domain readiness then demonstrates manager orchestration of the required specialists.
2. Every numeric claim is traceable to returned service/model evidence, including period, restaurant and model version where relevant. No SQL or duplicated business formulas live in prompts/tools.
3. Missing data, tool failure, ambiguous dates, invalid context and LLM failure have defined behavior. Unsupported questions do not produce invented financial/stock/forecast numbers.
4. Frontend shows factual tool status and evidence, not hidden reasoning or a fabricated timeline. Browser receives no LLM/database secrets. Disallowed restaurant access fails server-side.

**Demonstrate:** Ask for current stock using one tool, then ask an appropriately scoped Saturday-readiness question and drill through real forecast, shortage and cost evidence. Disconnect/fail a tool and show an honest partial/failure response.

## M7 — Durable recommendations and manager decisions

**Objective/deliverables:** Approve/modify/dismiss becomes an auditable server workflow. Deliver recommendation/run/evidence/decision records and migrations, permission/transition validation, repeat-safe APIs and UI state restored after reload. Recording a decision does not imply supplier purchasing.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Define stored evidence, question/run/restaurant/user links, action types, statuses, timestamps, idempotency and concurrent decision policy. Implement migrations and transactional APIs with retrieval. | **Backend/database**, AI/agents reviews semantics |
| Emit structured recommendations with bounded allowed actions and approval requirement. Preserve original evidence and distinguish new/revised proposals. | **AI/agents** |
| Replace page-local decisions with server-backed confirmation forms and saved-state retrieval. Preserve pending/error state, prevent duplicate submissions, handle conflicts, and show revised estimates returned by the backend. | **Frontend** |
| Verify recomputed cost/quantity evidence and assumptions for modified proposals. | **ML/data**, backend/database owns calculation |

**Dependencies/blockers:** M6; D3/D7; no recommendation tables exist yet. Identity and authorization must work before real approvals are accepted. Actual purchase execution remains outside the initial scope unless explicitly approved and separately implemented.

**Acceptance criteria:**

1. Decision survives reload/navigation and records actor, time, original evidence, approved/modified quantity and note. Server validates role/restaurant/allowed transition.
2. Double click/retry/ambiguous timeout/concurrent decision cannot create duplicate actions or falsely report success; the client retrieves current saved state before retrying uncertain writes.
3. Modify requires valid positive quantity and agreed note policy on the server as well as UI. Revised cost is calculated by a service; an old estimate is never shown as the revised quote.
4. No stock/finance-changing action occurs automatically; all such actions require the team's explicit human approval policy. Dismiss and cancelled confirmations have no operational side effect.

**Demonstrate:** Approve one proposal, modify another, reload, inspect the persisted audit history, and show a blocked unauthorized/conflicting decision.

## M8 — Evaluation, reliability and release candidate

**Objective/deliverables:** Freeze feature scope and produce defensible evidence across all implemented layers. Testing runs throughout earlier milestones; this is the combined release gate, not the first testing phase. Deliver test/evaluation reports, triaged blockers and known limitations.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Run browser component/E2E flows, mobile/desktop layouts, keyboard/screen-reader/contrast checks and at least the agreed desktop browser plus a second browser engine. Fix real-data empty/error/slow-response behavior. | **Frontend** |
| Verify migrations from zero, scoped constraints/transactions/auth, fault handling, CI DB execution and reproducible setup; review secret history/dependencies/logging and backups. | **Backend/database** |
| Reproduce chronological baseline/model reports, per-item error segments, leakage review, artifact parity and limitations; distinguish synthetic evidence from real-world accuracy. | **ML/data** |
| Build/run 30–50 curated questions covering inventory, finance, forecast, cross-domain, ambiguity, unavailable data, failures and adversarial inputs. Measure routing/tool success, unsupported numeric claims and latency. | **AI/agents** |

**Dependencies/blockers:** Integrated prior milestones or a team-approved reduced scope; coherent dataset and available test infrastructure. Do not invent accuracy/latency targets after seeing results; agree targets/interpretation before the final evaluation.

**Acceptance criteria:** All deterministic golden cases match; required CI checks are green with database tests actually executed; no release-blocking defects remain; real browser/API/DB paths and failure cases pass; ML baseline comparisons and agent metrics are measured/reproducible; remaining limitations are disclosed. Browser accessibility results include tested routes/viewport/browser scope, not a claim inferred from one axe scan.

**Demonstrate:** Show the test/evaluation report and a failure-recovery drill, including DB/API/model/LLM failure behavior that preserves records and makes uncertainty visible.

## M9 — Deployment, documentation and capstone showcase

**Objective/deliverables:** A stable HTTPS demo and reproducible deployment, plus release documentation, presentation and offline backup. Follow the playbook AWS target unless the team records an agreed alternative: S3/CloudFront frontend, ECR/ECS Fargate API, RDS PostgreSQL, Secrets Manager and CloudWatch.

| Concrete task | Primary owner / coordination |
| --- | --- |
| Configure the production frontend build, public API origin, route fallback to `index.html`, and authenticated UI. Verify direct route reloads and production errors. Own product walkthrough/screenshots. | **Frontend** |
| Own API container/cloud/networking, restricted database, migrations, auth, secrets, logs/health/readiness, controlled deploy/rollback and restore/teardown runbook. | **Backend/database** |
| Package/version trusted model and history access; verify deployed/local forecast parity for known cases. | **ML/data** |
| Configure agent runtime keys, trace privacy/cost controls and deployed evals; coordinate architecture docs, release freeze/tag and contribution summary. | **AI/agents** |
| Rehearse primary readiness and secondary profit-explanation flows; record offline backup on two laptops and agree resource shutdown ownership. | All; **frontend owns user journey** |

**Dependencies/blockers:** M8, D7 authentication, cloud account/access/budget and agreed hosting architecture. No cloud infrastructure is implemented in the reviewed repo. Provisioning/deployment is later work, not authorized by this review task.

**Acceptance criteria:** Clean browser loads HTTPS app and direct feature URLs; login/context and authorized operations work; DB is appropriately restricted and keys stay server-side; local/deployed known cases match; logs identify failed requests/runs; deployment and rollback are documented/repeatable; budget alerts and teardown ownership exist. Final README, architecture diagram/ERD/ADRs, API overview, evaluation/limitations, tagged release, contribution summary, demo script and accessible offline recording are complete.

**Demonstrate:** Open the deployed URL on a clean browser, sign in, view live data, run the readiness scenario supported by the agreed horizon, inspect evidence/decision audit, then show evaluation results and the backup demonstration.

## Your first tasks and coordination checklist

Status of the original first frontend tasks:

1. **Recovered locally.** Source, lockfile/tests, handoff and corrected root setup guide are present; backend/ML implementation is unchanged. Clean installation and remote CI remain unverified.
2. **Live ingredient-and-balance frontend implemented.** `/inventory/live` provides the adapter, shared selection, display-only join, exact quantity/unit rendering and missing-data/error handling. Analytics remain separate demos.
3. **Next: prove the real round trip.** Boundary and mocked browser tests are implemented; schedule the actual browser/API/DB check with the backend owner. Record the real check results alongside the mocked test evidence, and complete shared quality gates before closing M1.

| You can work on without waiting for a new backend feature | Requires teammate agreement or delivery |
| --- | --- |
| Source recovery; layout/navigation/shared states; current three read adapters; ID-based display join; contract-shaped fixture tests; keyboard/responsive checks; documentation correction | Backend environment/database and CORS for live proof; selected environment/test commands for CI |
| Frontend preparation for dashboard/order/menu views | Backend/database reporting contract, money/date/status/ID/pagination policy; ML/data expected values |
| Finance/forecast/assistant prototypes with clearly marked agreed mocks | Finance formulas/cost basis; forecast D2/data/endpoint/artifact; actual agent and decision contracts |
| UI confirmations and disabled/pending/error states | Backend identity, permissions, idempotency, durable audit/decision semantics; client controls alone cannot enforce approvals |

Ask teammates for concrete handoffs: **Backend/database:** current OpenAPI/example responses, intended demo restaurant/date, startup commands and origin, then M2 contracts. **ML/data:** approved units/horizon/metrics and reproducible artifact/history plan. **AI/agents:** typed question/answer/evidence/activity/error and recommendation contracts, plus the approved action policy. Record unanswered dependencies with an owner; the playbook recommends pairing when blocked for more than a working day.

Keep reservations, payroll, POS/delivery integrations, real supplier purchasing, extra agents, multi-location product features, and unvalidated multi-day/interval forecasts out of the first working slice. If deadlines force cuts to required later features, record the scope decision and demonstrate the smaller system honestly rather than filling missing services with impressive-looking fixture values.
