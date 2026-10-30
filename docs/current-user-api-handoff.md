# Current-user API — verification and team handoff

Updated **October 29, 2026** against main `5b05161`, after PRs
[#135](https://github.com/sushanthum616/RestroPilot/pull/135) and
[#136](https://github.com/sushanthum616/RestroPilot/pull/136).
Milestone **#2A — Inventory Intelligence**, project-plan stage **Week 5**.

**Status:** read-only HTTP account context is implemented and verified with
synthetic credentials and PostgreSQL. Live Cognito sign-in, real onboarding,
browser integration and public resource authorization are not accepted.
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

Before database fixture activation, the new module requires GitHub Actions and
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
| Sushant — backend/database | Propose bounded app/runtime composition and readiness behavior using existing loader/injection; agree trusted profile evidence. Restricted audited identity linkage/activation and resource authorization remain separately scoped. |
| Samir — frontend | Agree exact callback/sign-out URLs and PKCE/session lifecycle, then coordinate Bearer context handling and authenticated CORS. [Issue #134](https://github.com/sushanthum616/RestroPilot/issues/134) is open with no replies when checked October 29. No frontend change is made here. |
| Authorized AWS operator/team | Review actual pool/client grants, issuer/profile, scopes/audience, limits and lifecycle evidence before live wiring/verification. No production administrator is appointed by this document. |
| Ronish — agents | Later agree end-user identity propagation and restaurant scope at the separate service boundary. Frontend or backend `/me` does not automatically authorize agent tools. |

Swagat's data/ML work needs no change for this handoff. Keep the existing dataset
and deferred consumer acceptance scope unchanged.

**Smallest next backend dependency:** a bounded application-composition/readiness
plan, reviewed before implementation. Retain one explicitly configured runtime
across requests, with a newly created dedicated Session per verified request;
do not introduce implicit environment discovery, defaults, hot reload or a
pre-provisioned demo actor. Live provider verification and audited activation
remain separate prerequisites for a successful real-user demonstration.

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
