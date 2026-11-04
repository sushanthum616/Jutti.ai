# Low-stock browser CORS — independent offline foundation

Status: **Bounded offline implementation approved November 2, 2026.**
Branch: `feature/low-stock-cors`, from updated main `c4ba3d2`.
Owner: Sushant Humagain — Backend / Database.
Milestone **#2A — Inventory Intelligence**, existing project-plan stage **Week 5**.

**Hold merge and live enablement until the combined private-read boundary and
consumer/runtime transition are reviewed and verified.** This independent branch
starts from main, where low-stock is still the legacy unauthenticated read.
Draft [PR #153](https://github.com/sushanthum616/RestroPilot/pull/153) contains the
mandatory private boundary separately. This CORS foundation does not copy that
implementation, authenticate callers or make the current route private.

## 1. Approved scope

Add a separate `CORS_LOW_STOCK_ENABLED=false` setting. When explicitly enabled,
select a GET-only browser policy at the exact effective route:

`/api/v1/restaurants/{restaurant_id}/inventory/low-stock`

- Use the existing configured explicit origin allowlist; add no origin value.
- Permit Authorization and Content-Type request headers, retaining framework
  safelisted headers. Cookies/credentialed CORS and exposed headers remain disabled.
- Preserve `CORS_AUTH_CONTEXT_ENABLED` as `/api/v1/auth/me` only.
- Preflight must execute no credential verifier, Session factory, database
  dependency or report reader. CORS does not validate the token or grant a role.
- The selected policy replaces legacy policy; denied preflights cannot fall
  through to the legacy POST/PATCH/DELETE permissions.

Both flags default false. The template adds only a disabled example setting;
filled local files, AWS settings, databases and live listeners are untouched.

| Context flag | Low-stock flag | Authorization GET preflight at `/me` | Authorization GET preflight at matching low-stock path |
| --- | --- | --- | --- |
| false | false | Legacy denial | Legacy denial |
| true | false | Context policy | Legacy denial |
| false | true | Legacy denial | Low-stock policy |
| true | true | Context policy | Low-stock policy |

The policies still require an exact allowed origin. Disabling either flag changes
browser permission only; it never disables the separate private authorization
boundary once PR #153 is integrated. Other paths retain their existing policy.

## 2. Path and response contract

Use the same effective-path calculation as existing scoped CORS and Starlette
routing, including `root_path` and mounted applications. Require the exact prefix,
one restaurant segment and exact suffix, with no added aliases or trailing slash.
The ASGI path is already decoded: never unquote it again or use `raw_path` as an
authorization source.

Validate that one segment with the existing non-strict Pydantic integer grammar
and bounds `1..2147483647`. Do not introduce a canonical ASCII-only identifier
rule; supported coercible spellings must follow the route's existing semantics.
Malformed/out-of-range segments and extra path components keep legacy CORS rather
than receiving a new Authorization permission. Query strings do not select an
actor or broaden path matching; the downstream endpoint retains input validation.

At an allowed origin, ordinary downstream responses retain status, body and
security headers while receiving the selected policy's CORS headers. This includes
controlled 401/403/404/422/500/503 so the browser can handle errors. Preserve
`Cache-Control: no-store` and `WWW-Authenticate` when supplied downstream; do not
promise exposure of non-safelisted response headers to browser JavaScript.
Denied origins receive no allow-origin header. Requests without Origin preserve
legacy behavior, including framework-dependent Vary handling. This does not cover
unhandled outer-server exceptions or certify proxy/access logging.

## 3. Verification and evidence boundary

Tests exercise configuration defaults/validation/environment precedence and app
isolation; independent flags; exact allowed origins/headers/methods; encoded and
coercible IDs; invalid/oversized IDs; root/mount/near-prefix paths; trailing/extra
segments; literal ASGI escapes; and non-HTTP pass-through.

Real `create_app` preflights verify wiring and zero verifier/factory/database/report
activity. Controlled ASGI success/error responses verify CORS/header preservation.
Those responses are deliberate test fixtures, **not authenticated low-stock
integration evidence**. Existing `/me` and legacy tests remain unchanged.

### November 2 implementation verification checkpoint

- **90** new low-stock CORS cases passed. An overlapping focused run including
  existing `/me` CORS, legacy CORS and current-user HTTP tests passed **272 tests**.
- **4,698 broader offline tests passed**, zero failures/errors/skips, across 84
  selected modules. Thirty-nine PostgreSQL/real-transport modules were excluded,
  not reported as skips. Engine/driver and TCP/DNS guards observed no attempts.
- Two existing Starlette/TestClient dependency deprecation warnings. Astra final
  source/documentation review found no blockers. Python syntax, local Markdown
  targets, credential/conflict-marker patterns and `git diff --check` passed.
- **6,112 full backend tests passed**, zero failures/errors/skips, one existing
  dependency warning, in the [hosted PostgreSQL run](https://github.com/sushanthum616/RestroPilot/actions/runs/41595645336)
  at exact implementation head `db2a115648c9b3711049b2ec266c91ed1ebd53b1`.
  All 90 new CORS cases passed. Existing migrations, migration-head/model-table
  parity and the complete no-skips report gate passed in disposable CI PostgreSQL.
- No local database, provider, filled environment, consumer source or live
  listener was changed. This source is based on main `c4ba3d2`, not PR #153;
  its count must not be presented as verification of those branches combined.

Counts overlap and must not be added. No local database or real provider
credential is required for this policy foundation.

### November 3 combined offline checkpoint

Git combined PR #153 at `6561c922aff9283fa78018a7f1c9fb24a6444173` with
the CORS branch at `7569e240d7e1129145782fd6594b8e31b1a3aab7` into tree
`0f662a1235f05e86d4f08175307d5bb32610297a` without conflicts. An isolated
export ran **389 passing cases**, with zero failures or skips and two existing
dependency warnings. The run included 375 existing authorization, low-stock,
current-user and CORS cases and 14 temporary composition probes.

The probes used the real FastAPI route and RS256 verifier with synthetic signed
tokens, a controlled key transport and controlled persistence. They verified
independent flags, exact preflight routing, no preflight side effects, owner
and manager success, staff and foreign-restaurant denial, missing and invalid
credentials, query rejection, and fail-closed behavior without a runtime.
They also verified allowed-origin response headers, the absence of an
allow-origin header for an unlisted origin, and preserved no-store and
Bearer challenge headers. The credential and storage fixtures enforce offline
test boundaries.

This result applies to the two pinned sources and their offline composition.
Consumer/runtime coordination and live browser acceptance remain release gates.

### November 3 combined PostgreSQL checkpoint

The combined tree `88c304c4eb9eb35f4847890bf653c69a0a806d92` joins PR #153
at `6561c92` and PR #154 at `d3bd901`. Its backend and environment
template match the previously tested offline tree. PostgreSQL 16.15 ran
from Ubuntu packages extracted into scratch space. The test runner verified
ownership and an empty schema before applying migrations. The migration head
and all model tables matched afterward.

The focused run passed **79 cases** with zero failures and two existing
dependency warnings. It included 33 low-stock HTTP/PostgreSQL cases, 24
low-stock PostgreSQL and target-guard cases, 18 current-user target-guard
cases, and four temporary composition probes. The probes used signed
synthetic credentials and real PostgreSQL membership and report rows.
All four flag combinations preserved authorized reads, staff and foreign
denials, invalid-token rejection and preflight isolation from SQL, session
creation and runtime verification. Sixteen current-user cases skipped under
their existing hosted-CI-only guard.

The scratch server stopped after the run. The joint browser, consumer and
configured runtime checks remain release gates.

## 4. Remaining integration and release gate

1. Review the combined result with PR #153. The November 3 checkpoint above
   verifies the offline composition. Recheck the composition if either branch's
   implementation changes before merge or live enablement.
2. Coordinate Samir's consumer/session work in
   [issue #134](https://github.com/sushanthum616/RestroPilot/issues/134#issuecomment-6597643968).
   Use authenticated PostgreSQL restaurant membership and the access token, with
   denied/expired/unavailable states and stale scoped data/request cleanup.
3. Obtain separate authorization for exact actual origins, callback/sign-out AWS
   registration, configured runtime use and live CORS enablement. This offline
   implementation does not authorize those operations.
4. Jointly verify actual browser -> provider -> configured API -> PostgreSQL ->
   rendered own-restaurant report, plus appropriate denied access. No browser/live
   acceptance or milestone closure follows from synthetic tests or a green PR.

No new public writes, roles, migration, model, dataset, frontend/ML/agent source,
provider resources or deployment is included. Existing public-route gaps remain.

## References

- [Approved private-read design and verification](inventory-low-stock-authorization-design.md)
- [Scoped current-user CORS design](authenticated-browser-cors-design.md)
- [Current-user handoff](current-user-api-handoff.md)
- [Low-stock consumer handoff](inventory-low-stock-handoff.md)
- [Browser-policy middleware](../backend/app/core/cors.py)
- [CORS configuration](../backend/app/core/config.py)
