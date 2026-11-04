# Current-user API — verification and team handoff

Updated **November 2, 2026**, America/Los_Angeles, against main `c4ba3d2`, with
the approved private low-stock slice on `feature/low-stock-read-authorization`.
The default-off `/me` CORS foundation is merged through PR #151. Earlier,
[PR #148](https://github.com/sushanthum616/RestroPilot/pull/148) added the explicit
configured development launcher. The earlier HTTP/PostgreSQL, application-composition
and restricted identity-create/first-activation implementations remain in place.
Milestone **#2A — Inventory Intelligence**, project-plan stage **Week 5**.

**Status:** read-only HTTP account context, explicit app composition and the
restricted local onboarding/activation paths are implemented. One real Cognito
credential has resolved the intended PostgreSQL account over loopback HTTP
through the actual configured launcher; see the
[live startup verification](live-configured-startup-verification.md). This was a
brief controlled process, not an installed standing service or browser acceptance.
Live browser acceptance and broader resource authorization remain pending.
The first low-stock resource policy is approved for bounded branch implementation.
The scoped CORS foundation changes backend browser policy and a disabled template
setting only; filled local configuration, data and the milestone plan remain unchanged.

The approved [private low-stock read implementation](inventory-low-stock-authorization-design.md)
on `feature/low-stock-read-authorization` reuses the verifier/context lifecycle and
adds owner/manager plus restaurant checks for that report only. Staff `/me`
eligibility is unchanged. Consumer/runtime coordination is required before merging
that access-breaking replacement; no low-stock CORS/live configuration is enabled.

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

The development provider/account association was subsequently checked through
approved onboarding and the [audited create](development-identity-create-contract.md)
and [activation](development-identity-activation-contract.md) paths. A real credential
and provider signing keys were used by the November 1 loopback `/me` diagnostic.
Its explicitly selected private profile/read-only factory does not establish an
installed development service or an approved deployment profile.
The dated [development setup proposal](cognito-development-setup-plan.md) predates
these implementations; its absence/next-step statements are historical. Browser,
resource-authorization and deployment acceptance are not silently granted here.

CORS remains default-off for Bearer preflight, with credentials disabled.
The [approved offline scoped policy](authenticated-browser-cors-design.md) adds
`CORS_AUTH_CONTEXT_ENABLED=false`: only an explicit opt-in permits GET Authorization
preflight at `/api/v1/auth/me`, using the existing origins after every one is
reviewed. Other routes retain their existing policy. No real setting was enabled;
callback registration alone does not configure API CORS or establish browser acceptance.

## 4. Latest verified evidence


### Private low-stock implementation checkpoint — November 2, 2026

The approved resource boundary is implemented on its feature branch; see the
[low-stock implementation checkpoint](inventory-low-stock-authorization-design.md#10-implementation-verification-checkpoint).
The broad offline selection passed **4,681 tests** across 84 modules with zero
failures/skips. Database and real-transport modules were excluded; connection
guards observed no external attempts. These overlapping counts must not be added
to prior totals. The separate [hosted PostgreSQL run](https://github.com/sushanthum616/RestroPilot/actions/runs/41547294652)
passed **6,103 full backend tests**, zero failures/errors/skips, one existing
warning, at code head `ee47a1783b15530e54c828d35ac74cdb315f7a24`. Existing migrations
and table parity passed; no local development database was accessed. Consumer/
runtime cutover remains gated before merge/deployment.

### Scoped CORS offline checkpoint — November 1, 2026

The explicitly approved backend policy is implemented on
`feature/auth-context-cors`, based on main `c8fc9f2`, with its switch still false
and no selected real origins. See the [implementation record](authenticated-browser-cors-design.md).

- **65** new scoped-policy cases; **182** targeted and **359** existing
  startup/composition/configuration regressions passed in separate overlapping runs.
- **4,608** broader offline tests passed across 83 modules, zero failures/skips;
  39 database/real-transport modules excluded. Connection guards observed no I/O.
- Two existing dependency warnings; Astra found no code blockers. No full local
  PostgreSQL suite or real browser/provider/database check was run for this slice.
  Hosted full-suite results must be tied to the exact implementation commit.

The helper's earlier live launcher evidence below remains distinct. This feature
permits a reviewed browser preflight only when explicitly enabled; it does not
authorize operational APIs or change the default unconfigured `app.main:app`.

### Configured launcher checkpoint — November 1, 2026 (PST)

Application main: `b6793c212cd02774c2e88616040797ffa2227e5f`.
The [exact-launcher record](live-configured-startup-verification.md) documents the
real-credential receipt, distinct from the earlier app-factory diagnostic below.

- Actual `app.dev_auth` child: health 200, missing/malformed credential 401,
  authenticated `/me` 200 with exact User 1 / Restaurant 1 / manager; no-store.
- Owned loopback listener checked; child stopped before final public-row,
  selected-schema-metadata and sequence comparison, which remained unchanged.
- Full existing API briefly reachable; launcher Sessions not enforced read-only.
  No standing service, browser/CORS or resource-authorization acceptance.
- **84 private helper tests and 42 subtests passed**, separate from **5,957 hosted
  backend tests passed** in [PR #148](https://github.com/sushanthum616/RestroPilot/actions/runs/41286890494/job/124789898472).
  The hosted result has one existing warning; counts overlap and must not be added.
  No full backend suite was rerun for this documentation-only update.

### Earlier app-factory live checkpoint — November 1, 2026

Application main: `a6e589a24212d5a5f3a1d5de727cb7128cb0d8ad`.
The [full live record](live-current-user-verification.md) describes conditions,
source integrity and evidence coverage.

| Evidence | Verified result | Boundary |
| --- | --- | --- |
| Real Cognito -> loopback HTTP -> PostgreSQL `/me` | Authenticated 200; intended User 1 / Restaurant 1 / manager | Private configured diagnostic, real credential/signing keys and existing demo records |
| Missing credential and cache handling | 401 without credential; both `/me` responses no-store | These observed cases only; not every live negative/rotation scenario |
| Compared public database evidence | Unchanged in the live check | Public rows, selected schema metadata and sequence state; separate read-only transactions |
| Private helper checks | 27 diagnostic + 26 reused sign-in checks passed | Offline helper checks, separate from backend suite totals |
| Historical activation implementation suite | **5,909 passed, zero skips** | [PR #146 job](https://github.com/sushanthum616/RestroPilot/actions/runs/41282248362/job/124776356719); one existing dependency warning |
| Astra final review | No blockers after corrections | Source review; observed execution remains primary/user evidence |

The temporary server stopped. No application files, persistent startup settings,
AWS settings, identity state or operational records were changed by the check.
The active association came from the earlier separately approved activation task.
Entered sign-in passwords and bearer tokens were not persisted. The private
connection file, profile, receipt and manifest remain outside Git. The separate
read-only preflight observed 18 public tables / 17 sequences; the live receipt
records coverage categories rather than counts. Browser login, standard product
startup and public-write readiness are not established. No full backend suite was
rerun for this documentation update; historical counts below remain separate.

### Historical composition checkpoint — October 31, 2026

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

That historical synthetic-credential evidence establishes the tested HTTP
account-context path. The newer live record adds one observed real-credential
backend flow; neither establishes browser sign-in, resource isolation, logout
revocation or agent identity propagation.

## 5. Remaining team dependencies

| Owner | Next dependency for live authentication |
| --- | --- |
| Sushant — backend/database | Coordinate exact real origins and browser/session acceptance with Samir before enabling the implemented default-off scoped CORS policy. Keep resource authorization independently scoped. |
| Samir — frontend | Implement the separately approved development callback/sign-out/PKCE/session contract in [issue #134](https://github.com/sushanthum616/RestroPilot/issues/134#issuecomment-6590509787), then coordinate Bearer context handling and live CORS acceptance. No frontend change is made here. |
| Authorized AWS operator/team | Review any broader client/configuration or deployment decisions separately. A successful diagnostic profile is not deployment approval; no production administrator is appointed here. |
| Ronish — agents | Later agree end-user identity propagation and restaurant scope at the separate service boundary. Frontend or backend `/me` does not automatically authorize agent tools. |

Swagat's data/ML work needs no change for this handoff. Keep the existing dataset
and deferred consumer acceptance scope unchanged.

The [development startup adapter](authenticated-development-startup.md) reuses the
configured app factory and existing shared `SessionLocal`. Its later
[controlled live acceptance](live-configured-startup-verification.md) now proves
one actual real-credential launch; offline tests remain separate evidence. It
requires explicit trusted files and a fresh process, fails without serving the
legacy app on configured-construction errors, and leaves CORS/resource permissions
unchanged.

**Smallest next backend dependency:** coordinate exact real origins and browser/
session acceptance with Samir before enabling the scoped policy for live use.
The approved offline implementation is default-off. This handoff does not verify
current frontend/issue status, install a standing service or approve deployment.
Keep public resource authorization independently gated.
The [scoped authenticated-browser CORS foundation](authenticated-browser-cors-design.md)
records the explicitly approved offline policy implementation. Real origin enablement and
live acceptance remain pending; the default switch is off. The development
browser/session design was separately approved in issue #134; implementation and
real configuration are distinct from that design approval.

The earlier live-provider/onboarding prerequisites were satisfied for this one
development account and diagnostic. Browser integration, resource authorization,
agent scope and deployment remain later acceptance gates. Retain one explicitly
configured runtime across requests, without implicit discovery/defaults/hot reload
or a pre-provisioned fallback actor.

## 6. What remains blocked or out of scope

- No installed development/deployment startup profile or broader AWS configuration
  change is approved by this check. Approved local onboarding/activation happened
  earlier; this diagnostic selected a private profile and performed read-only lookup.
  Entered sign-in passwords and bearer tokens were not persisted or committed.
- The separately approved development browser contract is recorded in
  [issue #134](https://github.com/sushanthum616/RestroPilot/issues/134#issuecomment-6590509787).
  This backend slice implements no frontend callback/session code, AWS callback
  registration, live CORS rollout or agent identity propagation.
- Public-write rollout remains blocked by policy. Existing unauthenticated
  restaurant POST/PATCH/DELETE routes are still present and were not technically
  disabled or protected by `/me`. Read privacy and action permissions need their
  own implementation and acceptance.
- No new order/inventory lifecycle endpoint, completed-order reversal or dataset
  replacement. Internal trusted Milestone #2A work may proceed independently.
- Optional production provisioning hardening remains later work, not an MVP gate.

The pending live-authentication gates do not change the milestone plan or expand
the approved internal cancellation scope.
