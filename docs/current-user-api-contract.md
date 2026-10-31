# Authenticated current-user API — approved core contract

Status: **The team approved the core current-user contract: endpoint, backend
Cognito access-token transport, response, role eligibility and errors.**
The verifier, issuer-pinned provider/fetcher, runtime factory, explicit JSON
configuration loader and internal PostgreSQL context resolver are implemented.
The read-only HTTP boundary is implemented and verified with synthetic signed
credentials and PostgreSQL. Default application startup does not load or inject
authentication components; live provider, provisioning, browser and public rollout
acceptance remain separate gates. This document authorizes no AWS changes.
Originally prepared October 10, 2026 against main `d246404`.
Updated October 29, 2026 against main `5b05161`, after PRs #135 and #136.

Sections 10–12 retain dated historical evidence. Their absence statements and
earlier test counts do not describe the current HTTP implementation.
See the [current verification and team handoff](current-user-api-handoff.md).
Milestone **#2A — Inventory Intelligence**, project stage **Week 5**.
Initial proposal branch: `docs/current-user-api-contract`.
Offline implementation branch: `feature/cognito-token-verifier`, based on
main `8e69341` after PR #108 merged and the core contract was explicitly approved.

## 1. Why this task comes now

The internal inventory backend and its local read checkpoint are verified.
The merged current-user HTTP boundary now supplies the approved compact
user/restaurant interface when trusted components are explicitly injected.
This update records actual behavior and remaining integration gates; it does not
reorder milestones, resume deferred consumer acceptance, switch data or expand
internal cancellation behavior.

The current-user response is a database snapshot, not a resource authorization
grant. No new implementation or live-authentication approval follows from this
documentation update.

## 2. Approved architecture and actual implementation

Keep the team's approved decisions:

- Amazon Cognito authenticates managed external identities.
- Verified Cognito identities map to existing PostgreSQL User records.
- PostgreSQL owns roles, restaurant membership, account activity and authorization.
- Provisioning is restricted and auditable; email/name matching alone is insufficient.
- Public-write rollout requires implemented, tested and approved authentication
  and authorization, including existing unauthenticated restaurant mutations.

Current source contains User, Restaurant, UserIdentityLink and UserIdentityEvent
models. Links are unique by exact `(issuer, subject)` and by User, including disabled
links. They default to `disabled`, lifecycle version `1`. The identity-create helper
compares saved evidence only; it does not provision, activate or authenticate users.

The [current-user HTTP boundary](../backend/app/api/auth.py) is implemented.
The [app factory](../backend/app/main.py) accepts trusted `auth_runtime` and
`auth_session_factory` inputs, but the exported `app = create_app()` supplies
neither. The [JSON loader](../backend/app/core/cognito_runtime_config.py) and
[runtime factory](../backend/app/core/cognito_runtime.py) exist separately;
startup does not discover configuration or call them automatically.
Live Cognito acceptance and working real-user provisioning/activation are not
established.

Existing restaurant POST/PATCH/DELETE routes remain unauthenticated. Public-write
rollout is blocked by policy; these routes were not technically disabled by the
current-user work. A sign-in preview or fictional local account demo does not
protect APIs. Internal owner/manager actor checks are not HTTP authentication.

Historical linkage/authorization inventories predate the persisted models. Their
old absence claims are not current status; their unrelated pending decisions are
not silently approved here. The revised MVP administrative boundary remains the
source for administrator enrollment and later operational controls.

## 3. Approved endpoint and response contract

The approved endpoint is **GET `/api/v1/auth/me`**, a read-only context/bootstrap
interface, implemented in PR #135 and verified against PostgreSQL in PR #136.
It creates no browser/login session, issues no token and mutates no account,
link or data. A dedicated SQLAlchemy read Session is used per verified request.

Approved backend credential: one `Authorization: Bearer` **Cognito end-user
access token**. Browser storage, refresh and session lifecycle remain pending.
A later cookie/BFF choice would require a revised approved transport contract;
the current contract does not accept both credential modes.

No user ID, restaurant ID, role, identity override, query parameters or request
body is accepted. After identity resolution, unsupported query/body input returns
a sanitized 422 without reflecting input values. Credential errors take precedence
and never echo an Authorization header, token, query value or request body.

Approved HTTP 200 shape, **illustrative only, not provisioned demo records**:

```json
{
  "user": {"id": 42, "name": "Example User", "role": "manager"},
  "restaurant": {
    "id": 9,
    "name": "Example Restaurant",
    "currency": "USD",
    "timezone": "America/Los_Angeles"
  }
}
```

Every field comes from PostgreSQL, not Cognito groups/custom claims or frontend
selection. Exactly these nested fields are approved; omit email, issuer, subject,
link/event IDs, raw claims, tokens, secrets and inferred capabilities.

IDs must be positive signed-32-bit integers. Names, role, currency and timezone
must satisfy the existing model bounds and agreed response validation. Missing or
invalid required context fails safely, without a default restaurant/role/timezone.
Existing `User.restaurant_id` provides **one restaurant per User**; a multi-restaurant
membership table or picker permission is not introduced.

The approved `/me` eligibility allowlist is exact `owner`, `manager`, `staff`.
The User model currently has an unconstrained role string; this is
not an existing database enum or permission matrix. Valid unsupported roles are denied;
do not normalize case/whitespace or grant staff data/write access by implication.

## 4. Credential verification contract

The verifier and runtime components implement signature/claim checks and bounded,
issuer-pinned key retrieval. The default application selects no live deployment
profile and provides no real-provider acceptance evidence. Configuration loading
and runtime construction remain explicit caller operations.
Provider verification requirements follow
[AWS JWT verification guidance](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html):

- Verify signature with a matching `kid`, permitted `RS256` signing key and exact
  configured issuer; decoding or Bearer extraction is insufficient.
- Require valid typed expiry and token-purpose claims, `token_use=access`, and
  an approved `client_id`. Reject ID/refresh tokens and unsupported algorithms.
- Use configured trusted HTTPS key locations only. Ignore token-supplied key URLs;
  bound key refresh, timeout/cache behavior and unknown-key retries.

The authorized offline slice sets a 16 KiB token limit, a 4 KiB encoded-header
limit, a 128-character key-ID limit, and zero default clock tolerance configurable
only from 0 through 60 seconds. It uses the pinned PyJWT crypto dependency.
Real deployment/network policy remains a separate decision. Reject unsupported
critical headers; verification uncertainty never becomes a successful identity.

[AWS access-token documentation](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html)
explains that ordinary access tokens use `client_id`; resource-bound tokens also
carry `aud`. Require the approved client in either mode. If resource binding is
selected, require the exact configured API audience. Reject a present unsupported
or wrong audience rather than silently ignoring it. The resource/scope mode is
pending; required configured scopes complement PostgreSQL authorization.

Cognito machine-to-machine tokens also contain access-token purpose and a subject.
Accept only approved interactive end-user client configurations, excluding
client-credentials/M2M clients. A subject alone or UUID-like shape is not proof of
a human identity. Preserve verified issuer/subject as opaque, exact values.
Do not use client claims to invent a PostgreSQL user.

## 5. Implemented internal PostgreSQL context resolution

The HTTP boundary verifies the credential before creating a read Session and
calling the internal resolver. Only the verified exact `(issuer, subject)` is used.
Resolve link, User and the User's current Restaurant in **one coherent read snapshot**:

1. Find exactly one stored identity link; preserve inactive/disabled facts for
   validation rather than hiding corruption with an active-only filter.
2. Validate link identity/binding, state and lifecycle representation. Reject
   ambiguous/corrupt records; do not select an arbitrary match with `LIMIT 1`.
3. Require an active link and existing active User. Require an eligible exact
   database role under the approved `/me` allowlist and a valid existing Restaurant.
4. Return the compact current context. Never create/link/activate accounts,
   promote a role, change membership or record provisioning evidence during lookup.

Missing/disabled linkage, inactive User and valid unsupported roles receive the
same generic internal denial. Corrupt/ambiguous relationships are inconsistent
context failures, not successful absence or permission fallback. The HTTP mapping
is implemented as described in section 6. The internal lookup requires a newly
created dedicated Engine-backed SQLAlchemy Session, with no existing transaction or pending new/dirty/deleted state. External
Connection bindings are rejected; the effective Engine is pinned without opening
a connection during validation.
One scalar outer-joined SELECT is consumed fully inside `no_autoflush`, without
ORM cache loading. No mutation or transaction management belongs to the resolver;
the caller owns the read transaction and Session lifetime. The HTTP caller
revalidates and serializes the response, then rolls back and closes the accepted
Session without committing. Verification, resolution, serialization and Session
cleanup run on one worker thread. Runtime checks cannot prove Session history:
the trusted factory must create a new dedicated Session every time. Invalid
factory results are left untouched because they may contain borrowed work.
Do not cache database roles, membership or active state across requests.

This response is context at the lookup snapshot, not a durable permission grant.
Concurrent disable/offboarding can occur after admission. Subsequent APIs must
independently verify credentials and current database scope/activity; operational
writers retain their existing fresh-session locks and authorization rechecks.
The existing approved admission/offboarding boundary is not replaced by `/me`.

Links currently default disabled. A separately approved, implemented and verified
provisioning/activation mechanism is required before any live user can satisfy
this endpoint. Do not activate a link by direct SQL to manufacture acceptance.

## 6. Approved error contract, privacy and availability

These generic outcomes are implemented for the controlled GET boundary:

| Condition | HTTP | Approved generic detail |
| --- | ---: | --- |
| Missing/malformed credential, bad signature, wrong issuer/client/audience/purpose, expiry or disallowed machine credential | 401 | Authentication required. |
| Verified identity with no usable local mapping, disabled link, inactive User or unsupported role | 403 | Access denied. |
| Missing runtime/factory, unavailable verification keys/service, Session-factory/store outage or ordinary Session-cleanup failure | 503 | Authentication service unavailable. |
| Corrupt/ambiguous stored identity or invalid required response context | 500 | Unable to resolve account context. |
| Unsupported input after identity checks | 422 | Unsupported request input. |

401 includes `WWW-Authenticate: Bearer`. Controlled success and error responses
include `Cache-Control: no-store`. With default `app = create_app()`, missing or
malformed credentials return 401; a syntactically accepted Bearer credential
returns 503 because trusted auth components are absent, without a database lookup.

Invalid verifier results, unsupported Session bindings/state, response validation
or serialization faults and unexpected ordinary internal errors return sanitized
500 responses. Cleanup failure can supersede a prepared result with 503.
Process-control exceptions are preserved after cleanup attempts; they are not
converted into ordinary HTTP success/error guarantees.

Query/body rejection occurs only after successful credential and context checks,
including Session cleanup. A denial or unavailability takes precedence over 422.
The body stream is checked without buffering the whole body and stops at the first
nonempty chunk.
Do not expose account existence, role, restaurant, provider claims or detailed
token failures in error bodies. A verified subject with no mapping is not 404
and does not trigger auto-enrollment.

Apply `Cache-Control: no-store` to success and failure. Logs may retain sanitized
failure categories and request correlation; never retain raw tokens, password,
Authorization headers or full identity/row dumps. Frontend treats errors as
unavailable/denied context, not demo success or an empty authorized workspace.

## 7. Browser, agent and revocation boundaries

AWS recommends a public-client authorization-code flow with PKCE; this is a
recommended option, **not a newly approved browser/session design**.
[Official PKCE flow](https://docs.aws.amazon.com/cognito/latest/developerguide/using-pkce-in-authorization-code.html).
No browser client secret is allowed. Token storage, refresh, callback/logout URLs,
allowed origins, session restoration and CSRF protections for any cookie design
must be agreed before implementation. Current CORS permits Content-Type but not
Authorization; its eventual authenticated policy needs its own approved change.

Future frontend authentication integration must clear old scoped data and cancel
pending requests on identity change/logout. `/me` may populate the user/restaurant
header; every data API still needs server-side ownership/action enforcement. A selected restaurant or displayed
role is not authorization. Existing unauthenticated mutations and read privacy
must be covered by the rollout policy; exposing `/me` alone does not secure them.

The separate agent service needs its own approved end-user identity propagation
and scope enforcement. Its server-configured restaurant is not a per-user boundary;
do not pass spoofable user/role headers or assume frontend bearer verification
protects agent tools automatically.

AWS documents that offline signature/expiry checks cannot detect provider revocation
before expiry. [Official revocation boundary](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html).
Fresh PostgreSQL disable/activity checks provide the approved local admission gate,
not proof of Cognito revocation or cancellation of in-flight requests. Team policy
must explicitly select token lifetime, logout/offboarding behavior and any
revocation-aware mechanism. No instantaneous global logout is claimed.

## 8. Remaining integration and rollout decisions

| Decision | Review owner / boundary |
| --- | --- |
| Endpoint, exact response/errors and `/me` role eligibility | Implemented and verified with synthetic credentials; no inferred resource permissions |
| Cognito environment, trusted issuer/key location and interactive client allowlist | Team AWS owner + backend; no resources are created by approval of this document |
| Offline verification library and local limits | Authorized first slice: PyJWT crypto pin, bounded token/header/key ID and clock tolerance; not a production client configuration |
| Production resource/scopes and live key rotation | Backend + team; explicit accepted mode and refresh/network policy, no broad token acceptance |
| Browser integration and lifecycle | Backend bearer access-token contract is approved; frontend + backend must agree storage, refresh, callbacks/logout and CORS. Any cookie/BFF replacement requires a revised contract and CSRF policy |
| Token lifetime/provider revocation and in-flight admission limits | Backend + team; distinguish local eligibility from provider/session revocation |
| Administrator enrollment, verified linkage and activation mechanism | Later provisioning task; no teammate is appointed administrator here |
| Read privacy and action-by-action permissions, including existing restaurant writes | Backend + team; scope every resource and gate public rollout |
| Agent identity propagation | Ronish + backend + frontend; separate service boundary |

No schema change is presently indicated for this response. The offline verifier
and its pinned dependency were separately authorized. The internal PostgreSQL
lookup and its isolated synthetic verification were subsequently authorized and
completed. The HTTP boundary and CI-only synthetic HTTP/PostgreSQL verification
were subsequently authorized and merged. Live configuration/application wiring,
real provider verification, real identity onboarding/activation and rollout still
need their separately approved scope and prerequisites.
This documentation update creates no test user, identity link, account or role.
The prior disposable fixture scope is recorded in section 12.

## 9. Verified boundary versus remaining end-to-end acceptance

Merged synthetic HTTP tests and CI PostgreSQL tests establish:

- Signed credentials resolve exact database context; invalid credentials fail
  before Session creation. Mapping denial and corrupt context fail safely.
- Current role, restaurant membership, link state and activity are reread across
  requests. A signed credential for another issuer cannot select this mapping.
- Controlled responses have no-store headers and the 401 Bearer challenge.
  Query/body inputs cannot choose identity, role or restaurant.
- Real PostgreSQL requests issue one lookup SELECT after verification (zero for
  rejected credentials), preserve rows/sequences and release their read Sessions.
  Fault-injection tests separately cover cleanup, outage and process-control paths.

Still unverified as a live integrated product:

- Approved deployment inputs and application lifecycle/readiness wiring, followed
  by real fixed-endpoint Cognito verification and rotation/availability evidence.
- Restricted, audited real identity linkage and activation. Synthetic active links
  in a disposable CI database are not operational provisioning.
- Browser sign-in, restoration, expiry, refresh, logout and scoped-data clearing,
  plus separately approved authenticated CORS and callback/logout URLs.
- Resource-by-resource authorization and read privacy, including existing
  restaurant mutations; approved two-user/two-restaurant isolation evidence.
- End-user identity propagation and restaurant scope in the separate agent service.

New live fixtures, Cognito access and real user activation require separate
authorization. CI fixture approval is not a standing grant to touch development
data, activate users or roll out public writes. These results do not prove live
provider/browser acceptance.

## 10. Historical proposal verification

The initial proposal checkpoint ran existing database-free identity evidence,
model, schema and migration-source checks: **267 passed in 0.98 seconds**.
Both database URL overrides were unset.
These confirm existing foundations only; they are not verifier, `/me`, provisioning
or live authentication tests. Local document links and whitespace passed. Explorer
cross-checked repository facts; official AWS documentation informed the proposed
credential boundary. Final Astra source/documentation review found no blockers;
that review is not team approval or implementation authorization. No full suite
or PostgreSQL fixture ran for this document.

## 11. Historical offline verifier implementation checkpoint

Completion checkpoint: **October 11, 2026**, America/Los_Angeles.

The owner explicitly approved this bounded slice after the initial plan review.
The implementation is
[the offline verifier](../backend/app/core/cognito_token_verifier.py), with
[synthetic-signature tests](../backend/tests/test_cognito_token_verifier.py).

- `CognitoTokenPolicy` copies client/scope collections into immutable sets and
  requires explicit audience mode, issuer and scope policy. No environment loading
  or real client/pool configuration is added.
- `verify_cognito_access_token` uses supplied trusted RSA public keys and fixed
  RS256 verification. PyJWT retains signature, issuer and strict audience checks;
  its temporal checks are deliberately replaced by a mandatory strict validator
  immediately after signed decoding, using one server-owned aware clock.
- `VerifiedCognitoIdentity` contains only exact issuer/subject. It is not an
  authorized User or restaurant principal. Client allowlisting does not prove real
  AWS client-grant configuration or provider revocation status.
- Authoritative unknown key, invalid signature and invalid token claims produce
  generic `InvalidCredential`. Key-provider faults, including malformed key
  objects/metadata, produce sanitized `KeyProviderUnavailable`; trusted clock
  failure is `VerificationUnavailable`, and invalid policy is `TokenPolicyInvalid`.
  No raw token/claims or provider diagnostics are returned in errors.

Historical primary verification after Astra's key-provider correction:

- **142 targeted tests passed in 0.86 seconds**, zero failures/errors/skips.
- **3,589 broader offline backend tests passed in 23.62 seconds**, zero
  failures/errors/skips, with two existing Starlette/httpx and AnyIO warnings.
  This total includes the targeted tests and must not be added to them.
- Broader tests used `DATABASE_URL=sqlite://` with the PostgreSQL test URL unset.
  All `*_postgres.py` modules and the nine database-backed expense, ingredient,
  inventory, menu-item, order-item, order, recipe-item, restaurant and seed test
  modules were not collected. Existing in-memory SQLite tests were included.
  This is **not the full PostgreSQL backend suite**; its CI result is separate.
- `pip check` passed. Installed `PyJWT==2.15.1`, `cryptography==50.0.2`,
  `cffi==2.1.1` and `pycparser==3.11`; every previously installed package version
  was preserved. Requirements adds only `PyJWT[crypto]==2.15.1`.

Final Astra source/documentation review found no remaining blockers after the
key-provider correction. The primary agent ran the tests; Astra reviewed source
and recorded results without independent database or test execution.

The original verifier implementation commit changed only its module, test module,
dependency pin and this contract.
No HTTP route, database dependency, main/config/CORS file, model, migration, AWS
resource, account, frontend, ML or agent implementation changed. The verifier
has no key fetcher or network/database access; real signatures use newly generated
in-memory test keys. Local datasets and protected progress/presentation files
remain untouched. Private test reports and dependency evidence remain outside Git.

## 12. Internal resolver and PostgreSQL verification checkpoint

Checkpoint: **October 11, 2026**, America/Los_Angeles, against updated main
`aa5aa89`. [PR #110](https://github.com/sushanthum616/RestroPilot/pull/110) merged
`0ce5a8a` (resolver) and `c2c6e39` (PostgreSQL tests). Implementation and isolated
verification received separate explicit owner approvals.

- [Schemas](../backend/app/schemas/current_user.py),
  [repository](../backend/app/repositories/current_user.py) and
  [service](../backend/app/services/current_user.py) provide only the compact
  immutable database context. Exact identity, active link/User, eligible role,
  binding/lifecycle representation and required Restaurant facts are checked.
  No role/name normalization, default context, provisioning, audit write or cache
  is introduced. Valid disabled/inactive/unmapped/unsupported-role facts are
  denied; malformed/ambiguous facts are inconsistent; database failures are
  unavailable. Errors are sanitized internal exceptions, not HTTP guarantees.
- `VerifiedCognitoIdentity` is a publicly constructible dataclass, not proof of
  authentication. A future verified HTTP call path must establish provenance.
  Context is valid at the lookup snapshot, not a durable resource permission.
  No activation event or new lifecycle/timestamp ordering rule is inferred.
- Schema/service tests: **121 passed**. Broader offline selection: **3,710 passed**,
  two existing warnings; PostgreSQL-backed modules excluded from that selection.
- [PostgreSQL tests](../backend/tests/test_current_user_postgres.py): **24 passed**.
  Combined targeted run: **145 passed**. Full local backend suite: **5,005 passed**,
  zero failures/errors/skips; two existing Starlette/httpx and AnyIO warnings.
  Counts overlap and must not be added. The earlier 267 and 142/3,589 counts above
  are historical checkpoints, not current totals.
- PR #110 CI on `c2c6e39`: PostgreSQL backend **5,005 passed**, zero failures/skips,
  one existing warning; complete-report gate passed. Frontend quality/build/unit
  checks and **44 standard + 10 agent browser tests** passed; agent **203 passed**;
  ML tests/quality **69 passed**. These are not new consumer acceptance evidence.
- One owned temporary database applied existing migrations to `54e79c2ab610`;
  all **17 application tables** plus `alembic_version` matched metadata. Synthetic
  active/disabled identity fixtures existed only there. It was deleted afterward.
  No model/migration or real-user provisioning/activation change occurred.
- Development read-only snapshots matched: **24 application records**, row hashes,
  schema, triggers, **17 sequences**, revision and database/container identity.
  Evidence covers the observed window, not absence of transient activity. Private
  reports remain outside Git. This documentation task performs no database work.
- Real calls issued one SELECT with an empty ORM identity map and unchanged
  application rows/sequences. Rejected Sessions issued no SQL during resolution
  and retained caller state. Fresh calls reread committed role/membership/activity;
  staged `READ COMMITTED` writes demonstrated complete old context before commit
  and complete new context afterward. Eligibility can still change after lookup.
- Impossible missing joins/duplicate keys remain mocked corruption cases; real
  corruption tests used values permitted by existing columns without bypassing
  constraints. New resolver tests alter no triggers. Existing full-suite fixtures
  temporarily disable/restore named audit triggers during cleanup only in the
  authorized temporary database. No such operation touched development.
- Astra final review found no blockers after the Engine-binding safeguard. The
  primary performed verification; Astra reviewed source/results without independent
  execution. No live Cognito, provisioning or HTTP authorization was established.

## 13. Task result, remaining gates and next step

**Current result:** PR #135 implemented the explicitly injected read-only HTTP
boundary. PR #136 added CI-only signed HTTP/PostgreSQL acceptance tests. Both are
merged into main `5b05161`. See the
[verification and team handoff](current-user-api-handoff.md) for supported
behavior, test boundaries and owner dependencies.

**Latest verified code checkpoint — October 28, 2026:**

- PR #136 head `92e7e9a584e37673fa42d98b64cb24f3274b634a`.
- **5,613 full hosted backend tests passed**, zero failures/errors/skips;
  one existing dependency deprecation warning. Both the
  [exact-commit branch run](https://github.com/sushanthum616/RestroPilot/actions/runs/40781956102)
  and [PR backend run](https://github.com/sushanthum616/RestroPilot/actions/runs/40784010811)
  passed their complete-report gate.
- **34 added cases:** 16 HTTP/PostgreSQL cases and 18 database-free guard checks.
  The broader local offline selection passed **4,247 tests** with PostgreSQL and
  internet connections blocked. Counts overlap; do not add them.
- Astra source review found no blockers. The primary session executed validation;
  Astra did not independently execute the suite.
- PostgreSQL HTTP cases ran only in the existing disposable CI database.
  They did not access the local development database or live Cognito/AWS.
  This documentation task does not rerun those suites or access a database.

The 267, 142/3,589, 145/5,005 and intermediate adapter 479/3,926 results are
historical checkpoints, not current totals. The cooperative five-second
result-acceptance timeout remains the
[approved policy](cognito-key-provider-design.md#94-approved-mvp-cooperative-timeout-policy),
not hard DNS/OS cancellation.

**Next dependency:** separately review trusted runtime/application wiring and its
readiness/failure behavior using the existing explicit JSON loader and app
injection points. Real provider settings/evidence, restricted onboarding and
activation, and frontend callback/session/CORS decisions remain independent
prerequisites for a positive live sign-in demonstration.

**Milestone:** #2A remains open. Internal inventory/order work need not wait for
live authentication. Existing unauthenticated resource routes, deferred consumer
acceptance and dataset decisions are unchanged. No live auth or public-write
rollout is approved by this documentation update.

## Repository sources

- [Current HTTP verification and team handoff](current-user-api-handoff.md).
- [HTTP boundary](../backend/app/api/auth.py).
- [HTTP tests](../backend/tests/test_current_user_api.py).
- [CI HTTP/PostgreSQL tests](../backend/tests/test_current_user_api_postgres.py).
- [Frontend authentication needs](frontend-landing-auth-handoff.md).
- [Approved MVP administrative boundary](identity-admin-invocation-design.md).
- [Historical linkage and request/offboarding semantics](cognito-user-linkage-design.md).
- [Public-write authorization boundary](order-inventory-write-authorization.md).
- [User model](../backend/app/models/user.py).
- [Restaurant model](../backend/app/models/restaurant.py).
- [Identity-link model](../backend/app/models/user_identity_link.py).
- [Identity-event model](../backend/app/models/user_identity_event.py).
- [Evidence-only create helper](../backend/app/services/user_identity_create.py).
- [Current API dependencies](../backend/app/api/dependencies.py).
- [Backend acceptance and deferred work](inventory-backend-checkpoint.md).
