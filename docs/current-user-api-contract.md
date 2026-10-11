# Authenticated current-user API — team-review proposal

Status: **PROPOSED; endpoint, credential transport, response and error policy await
team approval. No implementation or AWS authorization is granted by this document.**
Prepared October 10, 2026 against main `d246404`.
Milestone **#2A — Inventory Intelligence**, project stage **Week 5**.
Branch: `docs/current-user-api-contract`.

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

There is **no current-user endpoint, token verifier, authenticated request principal
or working provisioning/activation service**. Existing restaurant POST/PATCH/DELETE
routes are unauthenticated. The disabled sign-in UI does not protect APIs. Internal
owner/manager actor checks are not HTTP authentication.

Historical linkage/authorization inventories predate the persisted models. Their
old absence claims are not current status; their unrelated pending decisions are
not silently approved here. The revised MVP administrative boundary remains the
source for administrator enrollment and later operational controls.

## 3. Proposed endpoint and response

Propose **GET `/api/v1/auth/me`** as a read-only context/bootstrap endpoint.
It creates no session, issues no token and mutates no account, link or data.

Recommended backend credential: one `Authorization: Bearer` **Cognito end-user
access token**. This choice is pending, alongside the browser's credential/session
architecture. A cookie/BFF choice requires a revised approved transport contract;
this proposal does not quietly accept both credential modes.

No user ID, restaurant ID, role, identity override, query parameters or request
body is accepted. After identity resolution, unsupported query/body input returns
a sanitized 422 without reflecting input values. Credential errors take precedence
and never echo an Authorization header, token, query value or request body.

Proposed HTTP 200 shape, **illustrative only, not provisioned demo records**:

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
selection. Exactly these nested fields are proposed; omit email, issuer, subject,
link/event IDs, raw claims, tokens, secrets and inferred capabilities.

IDs must be positive signed-32-bit integers. Names, role, currency and timezone
must satisfy the existing model bounds and agreed response validation. Missing or
invalid required context fails safely, without a default restaurant/role/timezone.
Existing `User.restaurant_id` provides **one restaurant per User**; a multi-restaurant
membership table or picker permission is not introduced.

A proposed `/me` eligibility allowlist is exact `owner`, `manager`, `staff`, pending
team approval. The User model currently has an unconstrained role string; this is
not an existing database enum or permission matrix. Unknown roles would be denied;
do not normalize case/whitespace or grant staff data/write access by implication.

## 4. Proposed credential verification

This is a future verifier contract, not a JWT-library choice or installation plan.
Provider verification requirements follow
[AWS JWT verification guidance](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html):

- Verify signature with a matching `kid`, permitted `RS256` signing key and exact
  configured issuer; decoding or Bearer extraction is insufficient.
- Require valid typed expiry and token-purpose claims, `token_use=access`, and
  an approved `client_id`. Reject ID/refresh tokens and unsupported algorithms.
- Use configured trusted HTTPS key locations only. Ignore token-supplied key URLs;
  bound key refresh, timeout/cache behavior and unknown-key retries.

Proposed local bounds include maximum header/token size, clock tolerance and
validation of applicable time claims. Exact values, library and network policy
remain approval/implementation decisions. Reject unsupported critical headers;
verification uncertainty never becomes a successful identity.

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

## 5. Proposed PostgreSQL principal resolution

After credential verification, use the verified exact `(issuer, subject)` only.
Resolve link, User and the User's current Restaurant in **one coherent read snapshot**:

1. Find exactly one stored identity link; preserve inactive/disabled facts for
   validation rather than hiding corruption with an active-only filter.
2. Validate link identity/binding, state and lifecycle representation. Reject
   ambiguous/corrupt records; do not select an arbitrary match with `LIMIT 1`.
3. Require an active link and existing active User. Require an eligible exact
   database role under the proposed `/me` allowlist once approved, and a valid
   existing Restaurant.
4. Return the compact current context. Never create/link/activate accounts,
   promote a role, change membership or record provisioning evidence during lookup.

Missing/disabled linkage, inactive User and unsupported role receive the same
access-denied response. Corrupt/ambiguous relationships are server failures, not
successful absence or permission fallback. The lookup uses a fresh read-only request
session; no pending writes, ORM flush or business/audit mutation belongs here.
Do not cache database roles, membership or active state across requests.

This response is context at the lookup snapshot, not a durable permission grant.
Concurrent disable/offboarding can occur after admission. Subsequent APIs must
independently verify credentials and current database scope/activity; operational
writers retain their existing fresh-session locks and authorization rechecks.
The existing approved admission/offboarding boundary is not replaced by `/me`.

Links currently default disabled. A separately approved, implemented and verified
provisioning/activation mechanism is required before any live user can satisfy
this endpoint. Do not activate a link by direct SQL to manufacture acceptance.

## 6. Proposed errors, privacy and availability

All outcomes below are **proposed**, not implemented API guarantees:

| Condition | HTTP | Proposed generic detail |
| --- | ---: | --- |
| Missing/malformed credential, bad signature, wrong issuer/client/audience/purpose, expiry or disallowed machine credential | 401 | Authentication required. |
| Verified identity with no usable local mapping, disabled link, inactive User or unsupported role | 403 | Access denied. |
| Identity store outage, unavailable required verification keys/status check or missing rollout prerequisites | 503 | Authentication service unavailable. |
| Corrupt/ambiguous stored identity or invalid required response context | 500 | Unable to resolve account context. |
| Unsupported input after identity checks | 422 | Unsupported request input. |

401 would include the proposed Bearer challenge if bearer transport is approved.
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
| Endpoint, exact response/errors and `/me` role eligibility | Backend + frontend; proposes bootstrap context only, no inferred resource permissions |
| Cognito environment, trusted issuer/key location and interactive client allowlist | Team AWS owner + backend; no resources are created by approval of this document |
| Resource binding/scopes and verification library/limits/key-rotation behavior | Backend + team; explicit accepted mode, no broad token acceptance |
| Direct bearer SPA versus alternative cookie/BFF session and browser lifecycle | Frontend + backend; approve transport, storage, refresh, callbacks/logout and CORS/CSRF together |
| Token lifetime/provider revocation and in-flight admission limits | Backend + team; distinguish local eligibility from provider/session revocation |
| Administrator enrollment, verified linkage and activation mechanism | Later provisioning task; no teammate is appointed administrator here |
| Read privacy and action-by-action permissions, including existing restaurant writes | Backend + team; scope every resource and gate public rollout |
| Agent identity propagation | Ronish + backend + frontend; separate service boundary |

No schema change is presently indicated for this proposed response. Implementation
still requires separate approval for verifier/configuration/dependencies, lookup,
HTTP boundary, controlled identity fixtures and provisioning prerequisites.
No test user, identity link, account or role is created by this proposal.

## 9. Future acceptance tests — not run here

Later tests must establish:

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

Fixtures, Cognito access and live user activation require separate authorization.
Unit mocks alone will not establish live provider or browser acceptance.

## 10. Proposal verification

Fresh existing database-free identity evidence, model, schema and migration-source
checks: **267 passed in 0.98 seconds**. Both database URL overrides were unset.
These confirm existing foundations only; they are not verifier, `/me`, provisioning
or live authentication tests. Local document links and whitespace passed. Explorer
cross-checked repository facts; official AWS documentation informed the proposed
credential boundary. Final Astra source/documentation review found no blockers;
that review is not team approval or implementation authorization. No full suite
or PostgreSQL fixture ran for this document.

## 11. Task result and next step

This document proposes a small identity-context interface supported by the current
models. It implements no endpoint, verifier, provisioning, login or new permissions.
Internal Milestone #2A work is not blocked by unfinished authentication. Consumer
acceptance and dataset changes remain deferred; overall milestone remains open.

**Single recommended next task:** team review of this proposed contract and its
named decisions. After approval, plan one bounded verifier/principal slice with
controlled tests; do not begin AWS, data, provisioning or public-write rollout
merely because this documentation is merged.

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
