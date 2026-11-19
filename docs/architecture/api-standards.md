# Proposed commercial API standards

Status DESIGNED, based on the existing FastAPI service boundaries. This document
changes no route, schema, global error format or retry contract.

## Preserve and extend

Use the current /api/v1 namespace and existing Pydantic/service/repository logic.
Keep exact decimal strings, restaurant-local date interpretation, successful
command replay and domain-specific audit evidence. Authentication, action
permission and resource ownership must be explicit on every exposed route.

A new safe launch/default configuration must not accidentally register legacy
unauthenticated routes. Verify the route inventory for every supported startup
command, including app.main:app and configured factories.
[Current assembly](../../backend/app/main.py) ·
[Protected reads](../../backend/app/api/auth.py)

## Contract decisions

| Concern | Current pattern | Proposed standard |
| --- | --- | --- |
| Tenant identity | URL restaurant plus fresh DB check on protected reads | Trusted current scope; validate all path/body child ownership; no client actor claims |
| Versioning | /api/v1 | Additive compatibility where possible; documented deprecation and explicit version for breaking changes |
| Errors | Route-specific sanitized detail string | Retain existing responses; evaluate a stable machine code/request ID envelope for new contracts without global breakage |
| Status codes | 401/403/404/422/500/503 on private reports | Define precedence and information-disclosure rule per contract |
| Pagination | Cursor on movement history, unbounded older lists | Stable bounded pagination, deterministic ordering, cursor scope and filtered aggregate semantics |
| Filtering/sorting | Explicit per-route fields | Allowlist fields/operators, validate cardinality and date range, retain current field meanings |
| Search | Limited list/UI search | Scope before search and avoid revealing foreign object existence |
| Commands | Stable domain command IDs/replay | Bind key to actor/scope/normalized input, conflict on changed input, atomic effects and evidence |
| Retry | Caller retry plus durable registry in important commands | Document retryable errors, uncertain commit outcome and exact-original-command recovery |
| Rate limiting | No uniform API policy | Bounded per-principal/tenant work and provider budgets; return documented retry guidance |
| Request IDs | No common runtime correlation | Validated server correlation ID in logs/responses; exclude tokens and private request payloads |
| OpenAPI | Generated route schemas | Enumerate auth/roles/errors/examples and default-denied capabilities per deployment surface |
| Cache | no-store protected account/report reads | Keep no-store where selected; future caches include tenant, grant, dates, parameters and data generation |
| Timeouts | Bounded provider clients and agent requests | Deadline per dependency, bounded concurrency, cancellation semantics and safe unavailable response |
| Exports | No general product API | Authorized snapshot/job with scoped storage key and expiring retrieval |
| Webhooks | No durable ingestion | Verify provider signature, bind merchant/location server-side, deduplicate source event/version and reconcile |
| Compatibility | Existing frontend and agent adapters | Contract tests and migration of consumers before retiring old fields/routes |

## Read-pilot acceptance

- Enumerate all deployed paths/methods. Only selected protected reads and safe
  health endpoints may be reachable through the pilot surface.
- Verify missing/expired/rejected credentials and provider/store unavailability.
- Verify role removal, disabled identities, current restaurant membership,
  guessed IDs, concurrent two-account requests and old cache/UI state.
- Compare each response to its DB/API truth and verify audit fields/identifiers
  appropriate to the caller.
- Rehearse browser requests with correct origin/preflight. CORS never replaces
  authorization.
- Keep legacy development access deliberately distinguishable and inaccessible
  through the supported pilot startup/deployment path.

## Integration and job contracts

Keep provider-specific schemas at an adapter boundary. Store external merchant,
location, object ID, version, event time, business date, source and mapping
version when needed. Same-event retries must not duplicate local orders,
payments or ingredient deductions. Refunds, voids and later edits require explicit
business semantics. Never infer recipe mapping from matching item names.

Background work needs durable status, tenant context, retry/backoff budgets,
failure visibility, source checkpoints and manual safe replay. A queue broker
does not provide exactly-once business execution.
[PostgreSQL transactions](https://www.postgresql.org/docs/16/transaction-iso.html) ·
[FastAPI dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/) ·
[AWS queue recovery](https://aws.amazon.com/builders-library/avoiding-insurmountable-queue-backlogs/)

## Current route inventory

Generated from route decorators on main 29346fb. Each row lists a route family
and its current handler module. Protected handlers still require explicit trusted
runtime/session configuration. This inventory excludes FastAPI's generated docs
and lists registered application methods rather than proposing access grants.

| Method | Path | Source | Current boundary |
| --- | --- | --- | --- |
| GET | /api/v1/auth/me | [auth](../../backend/app/api/auth.py) | Cognito + current DB context |
| GET | /api/v1/restaurants/{restaurant_id}/dashboard/summary | [dashboard_summary](../../backend/app/api/dashboard_summary.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/expenses | [expenses](../../backend/app/api/expenses.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/inventory/consumption | [ingredient_consumption](../../backend/app/api/ingredient_consumption.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/ingredients | [ingredients](../../backend/app/api/ingredients.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/inventory | [inventory](../../backend/app/api/inventory.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/inventory/low-stock | [inventory_low_stock](../../backend/app/api/inventory_low_stock.py) | Cognito + current owner/manager and matching restaurant |
| GET | /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history | [inventory_movement_history](../../backend/app/api/inventory_movement_history.py) | Cognito + current owner/manager and matching restaurant |
| POST | /api/v1/restaurants/{restaurant_id}/inventory/shortages/preview | [inventory_shortage](../../backend/app/api/inventory_shortage.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/waste | [inventory_waste_report](../../backend/app/api/inventory_waste_report.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/menu-items | [menu_items](../../backend/app/api/menu_items.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/orders/{order_id}/items | [order_items](../../backend/app/api/order_items.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/orders | [orders](../../backend/app/api/orders.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id}/menu-items/{menu_item_id}/recipe-items | [recipe_items](../../backend/app/api/recipe_items.py) | Legacy route; no end-user auth dependency in handler |
| POST | /api/v1/restaurants | [restaurants](../../backend/app/api/restaurants.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants | [restaurants](../../backend/app/api/restaurants.py) | Legacy route; no end-user auth dependency in handler |
| GET | /api/v1/restaurants/{restaurant_id} | [restaurants](../../backend/app/api/restaurants.py) | Legacy route; no end-user auth dependency in handler |
| PATCH | /api/v1/restaurants/{restaurant_id} | [restaurants](../../backend/app/api/restaurants.py) | Legacy route; no end-user auth dependency in handler |
| DELETE | /api/v1/restaurants/{restaurant_id} | [restaurants](../../backend/app/api/restaurants.py) | Legacy route; no end-user auth dependency in handler |
| GET | /health | [main](../../backend/app/main.py) | Static liveness only |

Generated documentation routes and the separate agent ingress must also be
considered in deployment admission tests. The agent POST /api/v1/agent/query
has separate unauthenticated ingress intended for local use; network exposure was not verified by this audit. Square preview exists only on
an unmerged feature branch and is excluded from this main inventory.
