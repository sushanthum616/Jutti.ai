# Current product and architecture audit

Assessed November 18, 2026 against main `29346fb`. Status applies to the bounded
behavior described, rather than an entire subsystem.

## Product capabilities

| Area and owner | Implemented assets | Working or verified scope | Partial, proposed or absent |
| --- | --- | --- | --- |
| Backend and DB — Sushant | Restaurant, user, ingredients, menu, recipes, orders/items, inventory and expenses; reporting services; transactional stock operations | Exact Decimal validation, completion/cancellation, receipts/waste/adjustments/reversals, threshold command/audit history and replay have tests | Complete commercial route authorization, org membership, self-service customer setup and administration |
| Identity — Sushant with Samir | Cognito RS256 verification, issuer-pinned JWKS runtime, DB identity links/events, audited local link/activation | Real first-manager sign-in and selected protected reads rehearsed locally | General invitations, supported operator authority, multi-location membership, real second-manager acceptance |
| Inventory — Sushant with Samir | Saved stock, order/recipe usage estimate, manual shortage plan, low-stock report, cursor movement history and waste read | Low stock uses inclusive threshold, exact compatible units, separate unknown/unconfigured states; protected low-stock/history | Full manager write UX, universal tenant constraints, replenishment and supplier workflow |
| Frontend — Samir | Landing/login/account, live read pages, illustrative overview/finance/menu screens, historical forecast and Assistant UI | Browser rehearsals for sign-in, low stock/history and sales; contract, browser and accessibility-oriented tests | Consistent account context across all pages, general onboarding, fully live forecasts and restaurant-specific assistant |
| ML/data — Swagat | Takeaway cleaning/selection/evaluation, model comparison protocol, registry, historical inference adapter | Historical recorded-quantity research and software checks documented | Current restaurant demand forecast API, governed live history, approved mapping, monitoring and retraining lifecycle |
| AI/agents — Ronish | Standalone manager HTTP API, deterministic backend tools, graph limits, evidence links, local policy search | Controlled API/contract tests and prior single-configured-restaurant tool checks | End-user authentication, request-local restaurant/tool scope, tenant document retrieval, commercial eval and telemetry policy |
| Integration/ops — shared, Sushant DB lead | Local PostgreSQL Compose, Python/React CI, migration guard and zero-skip backend CI gate | Main CI workflow results green at recorded runs | Staging/production deployment, release/rollback pipeline, billing, support, automated recovery and SLO measurement |

Source evidence is in [backend API assembly](../../backend/app/main.py),
[models](../../backend/app/models), [services](../../backend/app/services),
[frontend routes](../../frontend/src/app/App.tsx), [ML handoff](../ml-takeaway-backend-handoff.md),
[agent README](../../agents/README.md) and [capstone rehearsal](../capstone-inventory-demo.md).

## Actual architecture

```mermaid
flowchart LR
  UI[React browser] --> API[FastAPI operational API]
  UI --> ID[Cognito sign-in]
  API --> DB[(PostgreSQL)]
  API --> KEY[Cognito public signing keys]
  UI --> AG[Standalone local agent API]
  AG --> TOOLS[Deterministic tools and policy search]
  TOOLS --> API
  ML[Historical ML experiment] --> ART[Local approved model/history]
  UI --> EXPORT[Historical JSON export]
```

This diagram describes existing interfaces. Authorization coverage varies per API.
ML is not a live operational service and the default agent scope is configured on
the server. The browser forecast requires an exported local JSON artifact. Local policy
retrieval uses shared repository Markdown/BM25 passages and currently has no
tenant document ACL or customer corpus.
[Policy loader](../../agents/rag/loader.py)
See [ML delivery boundaries](../ml-takeaway-backend-handoff.md) and
[agent transport](../../agents/api.py).

## Integration map

| Connection | Assessment | Evidence and limits |
| --- | --- | --- |
| PostgreSQL → FastAPI → saved-inventory React | WORKING locally | Recorded synthetic DB walkthrough and current API/service tests; older operational reads have access gaps |
| Cognito → /auth/me → protected reports | WORKING for first local account | Verified DB membership, owner/manager report authorization; two-account live acceptance pending |
| Completed orders + recipes → estimated usage | WORKING read calculation | Current recipes and completed-order facts produce estimates; recipe edits can change the estimate |
| Stock + explicit menu plan → shortages | WORKING bounded calculation | Manual whole-item quantities; no ML forecasting or reservation |
| Square Sandbox → preview reader | WORKING direct reader on unmerged branch | One completed USD12 test order; authenticated preview implemented with controlled tests; live account handoff pending |
| Operational DB → ML forecasting | NOT CONNECTED | Source keys/mapping, history meaning and freshness unresolved |
| ML inference → live browser forecast | NOT CONNECTED | Historical export UI exists; prior rehearsal export unavailable |
| Signed-in user → scoped agent tools | NOT CONNECTED | Backend two-account handoff test exists on unmerged branch; agent ingress remains unauthenticated |
| Agent → operational API | PARTIAL | Sales/stock/waste tools use server-configured restaurant; no end-user scope propagation |
| Organization → multiple locations/users | NOT CONNECTED | No Organization/Membership model |
| CI → staging → production | NOT CONNECTED | Existing jobs test/build; no declared cloud release pipeline |

## Strengths to preserve

- Internal command retries preserve durable outcomes and avoid duplicate stock
  effects or evidence. Completion and cancellation coordinate through order locks.
- Threshold eligibility is active-only. Preserved thresholds become eligible after
  reactivation. Read reports keep unknown stock and absent policy distinct.
- Identity verification and PostgreSQL membership are separate, with fresh
  authorization reads on the protected routes.
- Exact quantities, canonical-unit checks, restaurant-local dates and safe error
  handling are already present in important service boundaries.
- Frontend live pages have explicit input/loading/empty/error behavior and several
  stale-response/cancellation safeguards.

Inspect [stock services](../../backend/app/services),
[low-stock authorization](../../backend/app/api/inventory_low_stock.py),
[account resolution](../../backend/app/api/auth.py) and
[protected browser read](../../frontend/src/features/auth/protectedRead.ts).

## Ten highest-risk weaknesses

| Rank | Risk | Evidence | Consequence and next control |
| --- | --- | --- | --- |
| 1 | Default API includes unauthenticated legacy resource reads/writes | main.py and api/orders.py | Customer data disclosure or mutation if deployed; safe default and explicit protected route inventory |
| 2 | One protected factory still includes legacy routers | create_app_from_auth_config delegates to create_app | A correctly signed-in user does not secure the rest of the app; verify every supported startup profile |
| 3 | Agent has no end-user authentication and uses global restaurant scope | agents/api.py; tools/backend.py | Wrong-restaurant answers; request-local authorized allowlist before exposure |
| 4 | Tenant integrity varies across tables | models/order_item.py, recipe_item.py versus inventory_movement.py | Cross-linked records; read-only anomaly inventory before additive composite constraints |
| 5 | Organization and cross-location permission model absent | models/user.py | Single restaurant per user cannot support claimed commercial multi-location behavior |
| 6 | Current forecast evidence unavailable | ML handoff and forecast/api.ts | Misleading preparation advice; refuse absent/stale history and validate a new target |
| 7 | Production recovery and incident response unverified | local Compose, historical backup docs | Customer downtime/data loss; restore drill, backup owner and measured recovery |
| 8 | Provider/import lifecycle incomplete | Square feature branch | Duplicates, stale reports or double stock deduction; source/version/reconciliation contract |
| 9 | Logs, metrics and support correlation incomplete | health-only app and module logging | Failures hard to diagnose; minimal redacted telemetry and incident ownership |
| 10 | Provenance, dependency scanning and ownership evidence incomplete | manifests, CI and no complete SBOM | Security/licensing or IP exposure; package/model/data review before distribution |

These are code/configuration findings and release risks, not results of an attack
against a deployed service. Hosting exposure and cloud configuration were not
tested.

## Ten highest-value improvements

1. Close unsafe API startup paths and prove the approved read surface.
2. Demonstrate two independent managers and concurrent restaurant isolation.
3. Add request/error correlation and dependency readiness for that surface.
4. Make a supported database restore drill repeatable.
5. Resolve organization/identity/membership and role scope before new onboarding.
6. Complete one stock receipt-to-history manager workflow using existing services.
7. Establish durable provider identity, mapping and sync status for one POS.
8. Provide one eligible next-day item forecast with baseline/freshness evidence.
9. Connect one request-scoped assistant tool with citations and refusal tests.
10. Validate willingness to pay and measurable manager time savings in a bounded pilot.

## Unfinished work and shared dependencies

Open [PR #169](https://github.com/sushanthum616/RestroPilot/pull/169) proposes the
account-scoped restaurant dashboard. Its listed CI checks were successful at
audit time. Review its actual backend assumptions before extending dashboard
authorization.

`feature/square-sandbox-preview` at `24fa6cf` contains the reader, restricted
demo app and second-manager runner. `codex/assistant-low-stock-handoff` at
`988cbc2` adds a handoff and a controlled two-manager backend test. Neither is
in inspected main and neither had an open PR in the returned list.

Other unmerged remote refs include old Cognito design/verification proposals,
frontend-account-integration, sales-date-periods and stock-evidence-live-link.
Their presence is an investigation cue. Equivalent merged implementations may
already supersede them. No branch was deleted or designated safe to merge.

Sushant supplies protected facts and durable ownership. Samir supplies authenticated
UI behavior and stale-state cleanup. Swagat supplies meaning, permitted history,
mapping and evaluation. Ronish supplies scoped tools, evidence and model behavior.
The integration milestone needs all four contracts.

## Documentation and evidence cautions

The old [roadmap](../milestone-roadmap.md) retains historical ownership and Week 5
labels. Several identity/CORS documents preserve earlier pending statements that
later dated evidence supersedes. Use source and dated verification together.
[frontend-account-demo](../frontend-account-demo.md) describes an in-memory signup
simulation and cannot establish commercial registration. The historical
[ML handoff](../ml-backend-handoff.md) is explicitly retired. The older
[ML data contract](../ml-data-contract.md) still contains synthetic proposal
language and should be clearly contextualized against the current ML guide.

The November 15 rehearsal confirmed first-account sign-in, configured Rice low
stock and sales for January 15, 2026. It found zero Rice ledger entries in the
normal demo, a scripted Assistant and missing historical export. Those findings
describe that configuration. A separate November 12 disposable-ledger rehearsal
did verify paginated history. A fresh live rehearsal was not performed during
this audit.

## Verification ledger

- Fresh backend run on main — 4,962 passed, 1,251 skipped, two existing dependency
  deprecation warnings. Database-specific tests had no configured scratch target.
- Fresh frontend run — 615 passed, 14 failed in seven files, 629 total with two
  workers. Failures included timeouts and missing expected elements. The cause
  was not isolated; resource contention and environment differences remain
  possible contributors. No application or test fixes were made during discovery.
- Retained main backend CI — 6,213 passed with PostgreSQL 16 and no skips.
  Frontend, agent and ML workflow status is recorded separately below.

CI on main `29346fb` recorded successful backend, agents and ML workflows.
Frontend's latest relevant main workflow was successful on `4eeb7f0`, whose
frontend source is subsequently unchanged by the merged documentation/ML work.
Local test outcomes and skipped database tests must be read separately from CI.
See [backend CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376585362),
[frontend CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376528458),
[agents CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376585322)
and [ML CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376585359).

No live penetration test, full accessibility assessment, benchmark, disaster
recovery acceptance or certification is established by this audit.
