# Authenticated current-user API — approved core contract

Status: **The team approved the core current-user contract: endpoint, backend
Cognito access-token transport, response, role eligibility and errors.**
The offline verifier, injected key-provider foundation and internal PostgreSQL
context resolver are implemented and verified. HTTP implementation,
provisioning, real provider configuration and public rollout remain later gates.
No AWS resource creation is authorized.
Prepared October 10, 2026 against main `d246404`.
Milestone **#2A — Inventory Intelligence**, project stage **Week 5**.
Initial proposal branch: `docs/current-user-api-contract`.
Offline implementation branch: `feature/cognito-token-verifier`, based on
main `8e69341` after PR #108 merged and the core contract was explicitly approved.

## 1. Why this task comes now

The internal inventory backend and its local read checkpoint are verified. The
merged frontend sign-in preview needs an agreed user/restaurant context before
real authentication can be implemented. This proposal supplies that small interface;
it does not reorder milestones, resume deferred consumer acceptance, switch data
or expand internal cancellation behavior.

Acceptance for this documentation task: trace the response to existing models,
separate approved architecture from proposed choices, define fail-closed identity
resolution and test cases, and record every decision needed before implementation.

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

There is **no current-user endpoint, live Cognito key provider, authenticated
request principal or working provisioning/activation service**. The separately
authorized offline verifier and internal context resolver are described below.
The merged [offline key-provider foundation](cognito-key-provider-design.md#8-implemented-offline-foundation-and-handoff)
also exists; these helpers do not create a usable authenticated HTTP boundary.
Existing restaurant POST/PATCH/DELETE routes are unauthenticated. The disabled sign-in UI does not protect APIs. Internal
owner/manager actor checks are not HTTP authentication.

Historical linkage/authorization inventories predate the persisted models. Their
old absence claims are not current status; their unrelated pending decisions are
not silently approved here. The revised MVP administrative boundary remains the
source for administrator enrollment and later operational controls.

## 3. Approved endpoint and response contract

The approved endpoint is **GET `/api/v1/auth/me`**, a read-only context/bootstrap
interface. It is not yet implemented.
It creates no session, issues no token and mutates no account, link or data.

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
not an existing database enum or permission matrix. Unknown roles would be denied;
do not normalize case/whitespace or grant staff data/write access by implication.

## 4. Credential verification contract

The offline component implements a bounded portion of this contract; real issuer,
client, key-provider and deployment policies remain unconfigured.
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

The internal resolver is implemented; HTTP wiring is not. After credential
verification, use the verified exact `(issuer, subject)` only.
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
context failures, not successful absence or permission fallback. HTTP mapping is
a later boundary. The internal lookup requires a newly created dedicated
Engine-backed SQLAlchemy
Session, with no existing transaction or pending new/dirty/deleted state. External
Connection bindings are rejected; the effective Engine is pinned without opening
a connection during validation. Runtime checks cannot prove complete Session
history.
One scalar outer-joined SELECT is consumed fully inside `no_autoflush`, without
ORM cache loading. No mutation or transaction management belongs to the resolver;
the caller owns commit/rollback/close and the read transaction left by the SELECT.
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

The team approved these outcomes for the future endpoint; they are **not yet
implemented HTTP guarantees**:

| Condition | HTTP | Approved generic detail |
| --- | ---: | --- |
| Missing/malformed credential, bad signature, wrong issuer/client/audience/purpose, expiry or disallowed machine credential | 401 | Authentication required. |
| Verified identity with no usable local mapping, disabled link, inactive User or unsupported role | 403 | Access denied. |
| Identity store outage, unavailable required verification keys/status check or missing rollout prerequisites | 503 | Authentication service unavailable. |
| Corrupt/ambiguous stored identity or invalid required response context | 500 | Unable to resolve account context. |
| Unsupported input after identity checks | 422 | Unsupported request input. |

The approved Bearer contract includes its authentication challenge on 401.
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

## 8. Decisions required before implementation

| Decision | Review owner / boundary |
| --- | --- |
| Endpoint, exact response/errors and `/me` role eligibility | Approved core contract; implement only in a later authorized HTTP slice, with no inferred resource permissions |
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
completed. Live configuration/key retrieval, HTTP boundary, new controlled
identity fixtures and
provisioning prerequisites still require their own authorization.
This documentation update creates no test user, identity link, account or role.
The prior disposable fixture scope is recorded in section 12.

## 9. Future end-to-end acceptance — not yet established

Internal verifier/resolver coverage is recorded below. Later HTTP/provider/browser
tests must establish:

- Valid interactive user token plus approved active mapping returns exact database
  context; token groups/role/email/custom IDs cannot override it.
- Missing, tampered, expired, wrong issuer/client/purpose/algorithm and unsupported
  audience/scope credentials fail; M2M tokens and UUID-based user guessing fail.
- Key rotation, unknown keys, verifier outages, bounded refresh and missing config
  fail closed with the approved invalid-versus-unavailable distinction.
- Disabled/unmapped identity, inactive User, unknown role and corrupt/ambiguous
  records fail without side effects or account disclosure.
- Same subject in another issuer cannot resolve this User; changed role/membership
  or activity is reread on later requests; response snapshot limits are explicit.
- Success/failure have no-store headers and sanitized errors/logs; unsupported
  input cannot choose user, role or restaurant or leak submitted credentials.
- Lookup performs no writes/flush/provisioning; controlled database snapshots and
  sequences remain unchanged. Existing internal lifecycle tests remain valid.
- Separately approved two-user/two-restaurant fixtures demonstrate actual resource
  isolation on every rolled-out API, including direct URL/body tampering.
- Browser restoration/expiry/logout/context switches clear prior data; agent facts
  and evidence retain the same authorized restaurant under the approved mechanism.

New fixtures, Cognito access and live user activation require separate authorization.
The completed disposable fixture approval is not a standing grant.
Unit mocks alone will not establish live provider or browser acceptance.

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

**Task result:** record the merged, verified credential/context foundations without
changing behavior or approvals. The separately approved one-line frontend demo
browser-test correction in PR #109 preserved its assertion and application behavior;
the verifier implementation inventory above describes its original commit scope.

**Stage progress:** Week 5 has verified internal identity/context and offline
key-provider foundations (PR #115), plus the separately approved, unwired HTTPX
fetcher. It is tested only with injected responses; live retrieval remains unverified.
There is still no `/api/v1/auth/me` route, configured live key provider,
authenticated request principal or real-user provisioning/activation path. HTTP no-store, challenges and
error mapping remain approved requirements, not implemented guarantees.

**Milestone progress:** #2A remains open. Trusted internal inventory work is not
blocked by unfinished authentication. Consumer acceptance and dataset changes
remain deferred; existing unauthenticated restaurant writes/read privacy remain
rollout gaps. These helpers do not protect existing APIs.

**Current timeout decision:** the owner approved the [MVP cooperative policy](cognito-key-provider-design.md#94-approved-mvp-cooperative-timeout-policy)
on October 17, 2026: five seconds is a result-acceptance budget, not hard DNS/OS
cancellation. No automatic provider-instance replacement may abandon a blocked
callback. Existing validation, freshness and authorization boundaries remain.

**Latest offline adapter checkpoint:** the owner separately approved the seven-file
HTTPX fetcher slice and promotion of the existing exact `httpx==0.28.1` pin into
runtime requirements. No package installation or application wiring occurred.
**479 targeted** and **3,926 broader database-free** tests passed, with zero
failures/errors/skips and two existing warnings in the broader run. Totals overlap.
The broader selection excludes database-backed modules and the unchanged localhost
experiment; this is not a new full PostgreSQL/CI or live authentication result.
See [the exact adapter handoff](cognito-key-provider-design.md#10-implemented-offline-httpx-fetcher-and-verification-handoff).

**Single recommended next task:** prepare a separately reviewed controlled
transport-verification plan for this adapter. Do not open a listener or make
network calls under the completed offline scope. Preserve the other eleven numeric
limits and issuer/client, audience/scope, browser and provisioning choices as
pending; do not create AWS resources.
Later work needs separate bounded authorization. Temporary fixture approval and
merging these foundations grant no real-user activation or public rollout scope.

## Repository sources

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
