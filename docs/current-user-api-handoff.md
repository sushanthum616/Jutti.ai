# Current-user API — verification and team handoff

Updated **October 31, 2026** against main `7cd07e6`, after
[PR #141](https://github.com/sushanthum616/RestroPilot/pull/141) merged the
approved offline application-composition helper. Earlier HTTP/PostgreSQL work
from PRs [#135](https://github.com/sushanthum616/RestroPilot/pull/135) and
[#136](https://github.com/sushanthum616/RestroPilot/pull/136) remains in place.
Milestone **#2A — Inventory Intelligence**, project-plan stage **Week 5**.

**Status:** read-only HTTP account context and explicit offline app composition
are implemented. The HTTP account-context path has synthetic-credential and
PostgreSQL verification; composition has synthetic offline integration coverage.
Live Cognito sign-in, real onboarding, browser integration and public resource
authorization are not accepted.
This handoff changes no code, configuration, data, milestones or approvals.

## 1. What is safe to rely on

`GET /api/v1/auth/me` implements the
[approved contract](current-user-api-contract.md#3-approved-endpoint-and-response-contract):

- One case-insensitive Bearer scheme in exactly one Authorization header, with
  strict ASCII credential syntax and a 16 KiB token limit. Verification precedes
  database Session creation. Cookies are not an alternative credential mode.
- A valid credential resolves exact issuer/subject through PostgreSQL. An active
  identity link and active User must have an exact eligible role: `owner`,
  `manager` or `staff`. The User's current Restaurant supplies membership.
- 200 contains only `user: {id, name, role}` and
  `restaurant: {id, name, currency, timezone}`. No email, token, provider claims,
  issuer/subject or inferred capabilities are returned. Names are not normalized.
- Each verified lookup uses a new dedicated conventional Engine-bound Session,
  one scalar outer-joined SELECT and no autoflush/commit/provisioning.
  The HTTP caller revalidates/serializes, rolls back and closes accepted Sessions.
  Invalid factory results remain untouched to preserve potentially borrowed work.
- Verification and the accepted Session's entire lifecycle share one worker
  thread. The trusted factory must create new Sessions; observable freshness
  checks cannot prove their complete history.

Roles, membership and activity are fresh at the lookup snapshot, not cached
permission grants. Each operational API still needs independent admission,
ownership and action authorization. A later disable can occur after this read.

## 2. Actual response and failure behavior

| Outcome | HTTP | Generic detail |
| --- | ---: | --- |
| Missing/malformed credential; verifier rejects signature/claims | 401 | Authentication required. |
| Verified identity unmapped, disabled, inactive or valid but unsupported role | 403 | Access denied. |
| Missing injected prerequisites, unavailable verification/store/factory or ordinary cleanup failure | 503 | Authentication service unavailable. |
| Corrupt context, invalid verifier/Session result or unexpected ordinary internal failure | 500 | Unable to resolve account context. |
| Query input or nonempty body after successful context resolution and cleanup | 422 | Unsupported request input. |

Controlled GET responses carry `Cache-Control: no-store`; 401 also carries
`WWW-Authenticate: Bearer`. Errors do not reflect submitted values or credentials.
Credential/context denial takes precedence over unsupported-input rejection.
Body inspection stops at the first nonempty chunk without buffering the full body.
Cleanup attempts both rollback and close; ordinary cleanup failure overrides a
prepared result with 503. Process-control exceptions remain process controls.

## 3. Default startup is not live authentication

[create_app](../backend/app/main.py) accepts `auth_runtime` and
`auth_session_factory` explicitly. The exported `app = create_app()` injects
neither: absent/malformed credentials receive 401; syntactically accepted Bearer
input receives 503 without a context lookup.

The [runtime factory](../backend/app/core/cognito_runtime.py) and
[explicit JSON loader](../backend/app/core/cognito_runtime_config.py) exist.
The loader reads one caller-selected trusted local file, validates complete exact
objects and composes existing validators. The default app does not call it, read
an auth config path, fetch keys at startup or activate identities.

The merged [create_app_from_auth_config helper](../backend/app/main.py) now joins
the loader to the existing app factory. Its required keyword inputs are
`config_path`, `auth_session_factory`, `monotonic_clock` and `wall_clock`, with
optional existing `cors_settings`. It rejects a non-callable factory before file
loading, loads once per constructed app and retains the runtime/factory through
the existing router closure. Separate constructions have independent caches.
A callable factory remains a trusted obligation to create a fresh dedicated
Session; construction does not prove its return type, freshness or availability.

Configured construction reads the explicit local file and preserves existing
CORS settings behavior, which may consult `.env`. It does not invoke the Session
factory, sample clocks, create transport, fetch provider keys or connect to a
database. Ordinary assembly errors expose only `TokenPolicyInvalid` with its
generic message and suppressed cause; no default/partial app is returned.
Process-control exceptions and native missing-keyword `TypeError` remain intact.

The helper does not change exported startup or choose a configuration path,
launcher, real provider profile or deployment values. File changes do not reload
an existing app. Successful construction proves configuration assembly only;
`/health` remains liveness, not authentication/provider/database readiness.
The earlier [composition proposal](cognito-app-composition-plan.md) is historical
for its unimplemented-helper statements; PR #141 implements only its explicitly
approved offline slice, not its remaining live-operation gates.

The owner reported creating a development Cognito pool/public client on October
28. This is owner-supplied setup context, not independently verified AWS evidence
or an accepted live deployment profile. No AWS account was queried for this task.
The dated [development setup proposal](cognito-development-setup-plan.md) predates
the JSON loader and HTTP implementation; its absence/next-step statements are
historical. Its pending integration, provisioning and rollout gates are not
silently approved or removed here.

Current CORS allows `Content-Type`, not `Authorization`, with credentials disabled.
A cross-origin browser Bearer flow therefore needs a separately approved CORS
change; callback URL registration alone does not configure API CORS.

## 4. Latest verified evidence

### Latest implementation checkpoint — October 31, 2026

Implementation head: `af0af217e1be96c03ad1dcb35825c45d2562581c`, merged in
main `7cd07e6` through PR #141.

| Evidence | Verified result | Boundary |
| --- | --- | --- |
| Full hosted backend suite | **5,637 passed**, zero failures/errors/skips; one existing dependency warning | Existing disposable CI PostgreSQL environment |
| New composition module | **24 passed** | Synthetic configuration, signed credentials, in-process transport and controlled resolver rows; no live provider/database connection |
| Targeted local regression | **382 passed**; two existing dependency warnings | Six modules covering composition, loader, runtime, HTTP boundary, CORS and health; internet/database connections blocked |
| Broader local offline selection | **4,271 passed**, zero failures/errors/skips; two existing dependency warnings | 76 selected modules; database/loopback-transport modules excluded; connections blocked |
| Astra final source review | No blockers | Source review, not an independent test execution |

- [Exact-commit backend run](https://github.com/sushanthum616/RestroPilot/actions/runs/41226040643).
- [Composition tests](../backend/tests/test_cognito_app_composition.py).

The captured backend job log reports `5637 passed, 1 warning`; the complete-report
gate confirms all 5,637 tests passed with no skips. Existing migration/head/schema
checks and the backend, frontend, ML and agent PR checks passed. These results
belong to the implementation checkpoint, not a fresh run for this documentation
update. Counts overlap and must not be added.

New composition tests use real synthetic RS256 verification and the real context
resolver with controlled rows, not real PostgreSQL lookup through the new helper.
They cover one-time loading, no construction-time probes, per-app cache reuse and
isolation, file-edit/no-reload behavior, fresh Session cleanup, verification/error
precedence, sanitized assembly failures and preservation of the default/prior app.
The hosted full suite also retains the existing HTTP/PostgreSQL module below;
that does not turn the new composition tests into a live provider demonstration.

### Historical HTTP/PostgreSQL checkpoint — October 28, 2026

Code head: `92e7e9a584e37673fa42d98b64cb24f3274b634a`, merged in main
`5b05161`. Verification date: **October 28, 2026**.

| Evidence | Verified result | Boundary |
| --- | --- | --- |
| Full hosted backend suite | **5,613 passed**, zero failures/errors/skips; one existing deprecation warning | Existing disposable GitHub CI PostgreSQL environment |
| Added HTTP/PostgreSQL module | **34 passed: 16 HTTP/PostgreSQL + 18 database-free guard checks** | Real signatures/resolver/SQL/Sessions with synthetic identities |
| Local safety checks | **18 passed**; all 34 cases collected | No PostgreSQL fixture activated locally |
| Broader local offline selection | **4,247 passed**, zero failures/errors/skips; two existing warnings | 75 modules; DB/internet connections blocked, 37 DB/network modules excluded |
| Astra final source review | No blockers | Review of source/results; no independent test execution |

- [Exact-commit hosted run](https://github.com/sushanthum616/RestroPilot/actions/runs/40781956102).
- [PR #136 backend run](https://github.com/sushanthum616/RestroPilot/actions/runs/40784010811).
- [HTTP boundary tests](../backend/tests/test_current_user_api.py).
- [CI-only HTTP/PostgreSQL tests](../backend/tests/test_current_user_api_postgres.py).
- [Underlying resolver/PostgreSQL fixture](../backend/tests/test_current_user_postgres.py).

Counts overlap and must not be added. Earlier 5,579 HTTP-foundation and 5,005
resolver totals describe historical checkpoints. No suites were rerun for this
documentation change; these are recorded implementation-verification results.
Counts come from previously captured exact-commit implementation evidence.
October 29 metadata checks reconfirmed backend-job and complete-report-gate
success; they are not a fresh extraction of execution totals.

The added PostgreSQL cases exercise successful owner/manager/staff context,
invalid signatures/expiry/foreign issuers, unmapped/disabled/inactive/unsupported
accounts, corrupt stored context and input-error precedence. Repeated requests
reread changed role/membership/link/activity. Request-only SQL instrumentation,
row/sequence snapshots and pool/Session checks verify read-only behavior and
cleanup. Separate synthetic HTTP fault tests cover outages, cleanup faults and
process controls; do not mislabel them as real PostgreSQL outage experiments.

Before database fixture activation, the HTTP/PostgreSQL module requires GitHub Actions and
raw equality of both database URL settings with the exact CI destination.
Outside CI, its 16 database cases skip; in CI, absent/invalid/mismatched destination
settings fail rather than skip. Existing CI requires a complete no-skips report.
It does not create a local database, migrate development, reset sequences or grant
permission for future database work.

This evidence establishes the tested HTTP account-context path. It does not
establish live Cognito fetching, real user activation, browser sign-in, resource
isolation, logout revocation or agent identity propagation.

## 5. Remaining team dependencies

| Owner | Next dependency for live authentication |
| --- | --- |
| Sushant — backend/database | Use the merged composition helper; review explicit development launcher/profile selection and bounded live-provider verification scope before execution. Restricted audited identity linkage/activation and resource authorization remain separately scoped. |
| Samir — frontend | Agree exact callback/sign-out URLs and PKCE/session lifecycle, then coordinate Bearer context handling and authenticated CORS. [Issue #134](https://github.com/sushanthum616/RestroPilot/issues/134) is open with no replies when checked October 31. No frontend change is made here. |
| Authorized AWS operator/team | Review actual pool/client grants, issuer/profile, scopes/audience, limits and lifecycle evidence before live wiring/verification. No production administrator is appointed by this document. |
| Ronish — agents | Later agree end-user identity propagation and restaurant scope at the separate service boundary. Frontend or backend `/me` does not automatically authorize agent tools. |

Swagat's data/ML work needs no change for this handoff. Keep the existing dataset
and deferred consumer acceptance scope unchanged.

**Smallest next backend dependency:** review a bounded development launch/profile
plan using the merged helper before selecting real configuration or running live
verification. Agree who chooses the trusted local file and configured entrypoint,
and verify provider/client/grant evidence plus explicit policy/limit values.
A launcher must not catch configured-construction failure and serve the legacy
unconfigured app instead. No launcher or real profile is selected by this handoff.

Retain one explicitly configured runtime across requests, with a newly created
dedicated Session per verified request; no implicit discovery, defaults, hot reload
or pre-provisioned demo actor. Live provider verification and restricted audited
identity activation remain separate prerequisites for a successful real-user
`/me` demonstration. Browser integration and resource authorization remain later
acceptance gates, not consequences of successful offline assembly.

## 6. What remains blocked or out of scope

- No live Cognito configuration selection, AWS changes, real account enrollment,
  activation, token capture or development database modification.
- No frontend callback/session implementation, CORS rollout or agent identity
  propagation is approved by this handoff.
- Public-write rollout remains blocked by policy. Existing unauthenticated
  restaurant POST/PATCH/DELETE routes are still present and were not technically
  disabled or protected by `/me`. Read privacy and action permissions need their
  own implementation and acceptance.
- No new order/inventory lifecycle endpoint, completed-order reversal or dataset
  replacement. Internal trusted Milestone #2A work may proceed independently.
- Optional production provisioning hardening remains later work, not an MVP gate.

The pending live-authentication gates do not change the milestone plan or expand
the approved internal cancellation scope.
