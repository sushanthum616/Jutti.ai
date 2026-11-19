# Authenticated operational read pilot

## Scope and status

Backend boundary implementation for the first enterprise engineering milestone.
It reuses existing Cognito verification, current-user resolution and private
inventory reports. It adds no new report API, schema, dependency, onboarding,
forecasting or assistant integration.

This is a bounded read pilot, not acceptance of the whole application as secure,
multi-tenant SaaS or production-ready. Backend automated verification and live
two-account acceptance are separate. Harbor Kitchen identity linking/activation
and rehearsal remain deferred until Samir confirms his first sign-in.

## Default server surface

All normal entry points use the same surface: module export `app.main:app`,
`create_app()`, `create_app_from_auth_config()` and `python -m app.dev_auth`.

| Method | Path | Admission |
| --- | --- | --- |
| GET | `/health` | Public liveness only |
| GET | `/api/v1/auth/me` | Verified access token and active mapped user |
| GET | `/api/v1/restaurants/{restaurant_id}/inventory/low-stock` | Active same-restaurant owner/manager |
| GET | `/api/v1/restaurants/{restaurant_id}/ingredients/{ingredient_id}/inventory/history` | Active same-restaurant owner/manager; ingredient scoped by existing service |

No other resource routes are registered. Old restaurant, ingredient, order, sales,
expense and inventory write/read APIs are absent even for a valid manager token.
There is no agent or forecast endpoint in this app. HTTP `/docs`, `/redoc` and
`/openapi.json` are disabled as surface reduction; this is not authentication.
Programmatic `application.openapi()` remains available for contract inspection.

Default construction has no configured verifier/session factory. Missing credentials
receive 401; well-formed credentials with unconfigured dependencies receive 503.
Configured construction fails closed on invalid settings, never serving another app
as fallback. Assembly does not connect to the provider or database.

Each accepted request obtains a fresh owned session, resolves the current persisted
identity/user/restaurant context, enforces the report role and restaurant, and
rolls back/closes the session. No report accepts client-selected identity or role.
Eligibility changes are checked on the next request; requests already admitted are
not retroactively cancelled. Existing JWT expiry/key-cache policy still applies;
this slice does not implement immediate Cognito logout/token revocation detection.

## Consumer impact and compatibility

The signed-in account plus protected low-stock/history flow uses these existing
contracts. Samir's account-dashboard work should derive restaurant identity from
`/me`, send the access token to the protected reads and handle 401/403/503 honestly.
No frontend changes are included here.

Anonymous `/dashboard/live`, `/inventory/live` and any older tools that call removed
routes will receive 404 against the normal server. This is a deliberate boundary,
not a database failure. Do not restore those routes implicitly to make an old screen
load. New operational endpoints need their own approved permission contracts.

`create_legacy_development_app()` is an explicitly selected compatibility factory.
It keeps legacy routes and HTTP schema access for controlled local development and
regression tests. Those resource routes retain existing authorization gaps.
There is no module-level legacy app, environment switch or additional launcher.
The factory itself does not restrict listener binding or network access; operators
must not expose it as a protected service. Production rollout is not approved.

CORS behavior is unchanged. Existing flags separately enable bearer preflight for
account, low-stock and history. The legacy middleware may approve OPTIONS for an
absent write path; the actual request remains 404. A successful preflight neither
registers a route nor authorizes an operation.

## Verification

Targeted tests cover exact route exposure for module/default/configured/injected
apps and fresh-process launcher assembly; absent operations perform no verifier or
store work. Legacy regression tests explicitly select the compatibility factory
and retain their business assertions. Existing private API, CORS, token and
composition tests continue exercising their existing boundary.

Offline account-pilot tests use real signed RS256 credentials and genuine
unconnected SQLAlchemy sessions with controlled context/report facts. They cover
overlapping managers with different restaurants, own reports, cross-restaurant
denial before report access, next-request membership and eligibility changes,
expired credentials before session creation, provider/store failure and cleanup.
They are not live Cognito or PostgreSQL acceptance.

Hosted backend CI separately applies existing migrations and runs the full suite
against its disposable PostgreSQL 16 database. Local offline runs must leave
`RESTROPILOT_TEST_DATABASE_URL` unset so they do not select a development database.
No database provisioning or account change is part of this implementation.

## Remaining milestone acceptance

Once the second account is confirmed, use separately authorized audited linking/
activation and a controlled two-account rehearsal: each manager sees their own
restaurant and stock/history, cross-restaurant requests fail, sign-out/expiry and
unavailable-service states are clear, and compared local development records remain
unchanged by reads. Confirm the frontend uses only supported routes. Record the
actual outcome before calling the integrated milestone complete.

References: [startup](authenticated-development-startup.md),
[current-user contract](current-user-api-handoff.md),
[low-stock authorization](inventory-low-stock-authorization-design.md),
[app factories](../backend/app/main.py),
[exposure tests](../backend/tests/test_authenticated_read_pilot.py),
[account isolation tests](../backend/tests/test_authenticated_read_pilot_accounts.py).
