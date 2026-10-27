# Cognito trusted key provider: design and offline foundation

Status: **Behavior approved for the parameterized offline foundation on October 17, 2026.**
The owner also approved the [MVP cooperative timeout policy](#94-approved-mvp-cooperative-timeout-policy)
on October 17, 2026: five seconds is a result-acceptance budget, not hard cancellation.
The owner separately approved the offline HTTPX adapter and existing 0.28.1
runtime pin promotion; implementation and verification are recorded in section 10.
The other eleven deployment limits, actual configuration, live transport acceptance,
HTTP integration and rollout remain pending. Controlled loopback TLS verification
has since passed; see the [merged transport report](cognito-fetcher-transport-verification.md).
Section 11 adds proposed assembly rules only, not implementation/deployment approval.
Prepared October 17, 2026 against main `3f4cec6`.
Owner: Sushant Humagain — Backend / Database.
Original proposal: `docs/cognito-key-provider-design`, commit `5f3e35d`.
Implementation branch: `feature/cognito-key-provider`, based directly on main.

## Milestone and purpose

- **Milestone:** #2A — Inventory Intelligence; retain the roadmap's parallel M3 label.
- **Stage:** Week 5, a project-plan label, not the calendar week.
- **Current task:** review the runtime assembly rules for the existing verified components (section 11), before separately approved configuration or HTTP implementation.
- **Why now:** the offline verifier and read-only current-user resolver are merged and verified. The [current-user checkpoint](current-user-api-contract.md#13-task-result-remaining-gates-and-next-step) records the merged foundations and remaining rollout gates.
- **Acceptance:** source-compatible key lookup, strict JWKS validation, bounded cache/refresh/concurrency, synthetic tests and unchanged application wiring. The approved five-second cooperative policy is recorded below; other deployment values and live transport remain unapproved.

This proposal does not reopen cancellation, redesign inventory, change the dataset,
or resume deferred frontend/agent acceptance. Trusted internal inventory work does
not depend on implementing Cognito. The owner explicitly approved the parameterized offline foundation after review.
Merging this document alone does not approve pending deployment values, live
network access or subsequent HTTP implementation.

## 1. Existing behavior and unchanged decisions

Amazon Cognito remains the approved authentication provider. PostgreSQL remains
authoritative for User activity, roles, restaurant membership and authorization.

The [offline verifier](../backend/app/core/cognito_token_verifier.py) accepts an
explicit immutable `CognitoTokenPolicy` and a synchronous `PublicKeyProvider`
callback. It verifies RS256 signatures and strict claims/time rules, returning
only exact issuer and subject. It performs no network or database access.

The [current-user resolver](../backend/app/services/current_user.py) reads current
identity/User/Restaurant facts. It does not provision or activate identities.
A publicly constructed `VerifiedCognitoIdentity` is not proof of authentication;
a later HTTP boundary must establish verifier provenance before invoking it.

The provider and HTTPX fetcher exist as unwired components; there is no live
Cognito runtime configuration or `/api/v1/auth/me` route. Existing restaurant
mutations remain unauthenticated; these helpers do not
secure them. Public operational-write rollout remains blocked pending tested,
approved authentication and action/scope authorization.

## 2. Proposed configuration boundary

One provider instance serves one explicitly configured Cognito issuer. Load and
validate an immutable server-owned profile once when the future authentication
component is constructed. Do not fetch keys at module import or modify the
current application's startup in this offline foundation task.

| Input | Required policy; unresolved values remain pending |
| --- | --- |
| Environment and issuer profile | Team-approved pool, Region/partition and issuer type. Require the exact HTTPS issuer; no generic issuer acceptance, implicit environment fallback or client-selected issuer. |
| Key endpoint | One exact public JWKS URL derived from the approved issuer profile and checked against that pool's documented metadata. No arbitrary URL field supplied by a request. |
| Interactive client allowlist | Nonempty exact client IDs with reviewed evidence that their configured grants represent end users and exclude client credentials/M2M. Naming a client “interactive” is insufficient. |
| Audience mode | Explicit `ordinary` or `resource_bound`, preserving the verifier's existing distinction. Ordinary mode rejects any `aud`; resource-bound mode requires the exact configured resource audience. |
| Required scopes | Explicit immutable scope set; an empty set needs an intentional team decision. Scopes never replace PostgreSQL authorization. |
| Token clock tolerance | Explicit approved value within the verifier's existing 0–60-second range. No expansion or relaxed temporal validation. |
| Fetch bounds | Finite phase waits, byte/key/RSA bounds and finite waiter admission. The approved total policy is a five-second result-acceptance budget with cooperative checks, not hard DNS/OS interruption; see section 9.4. All inputs remain explicit, and the other eleven numeric deployment values require review before live use. |
| Cache bounds | Finite maximum key age, issuer-wide refresh cooldown/failure backoff and a short authoritative-absence window no longer than the key age. The foundation requires explicit values; deployment values require review before live use. |

No actual pool, client, audience, scope, endpoint or constructor default is
selected here. The approved five-second policy does not create a default or
activate a deployment; other numeric settings remain pending. Missing or invalid
required configuration fails component construction with `TokenPolicyInvalid`; it must not silently enable a demo actor,
accept all clients, or disable authentication. Do not invent environment variable names or change
`.env` files. The separate section 10 approval selects HTTPX 0.28.1 for the
unwired adapter; it does not select a deployment profile.

AWS documents original and updated issuer forms. Confirm the selected profile and
its `jwks_uri` against [Cognito endpoint documentation](https://docs.aws.amazon.com/cognito/latest/developerguide/federation-endpoints.html).
Do not assume a custom sign-in domain is the issuer, silently change issuer types,
accept arbitrary HTTPS hosts because the offline policy parses them, or discover
new issuers from token claims. This slice proposes a fixed reviewed endpoint;
runtime OIDC discovery and multi-issuer support are out of scope.

## 3. Proposed provider seam and key validation

Preserve `provider(configured_issuer, header_kid)` and the existing verifier API.
Reject an issuer different from the instance's configured issuer as provider
unavailability. The request supplies no endpoint, credentials, headers or proxy.
Treat `kid` as an opaque bounded lookup key, never as a path or URL. The existing
verifier rejects unsupported algorithms and token-directed key headers before
calling the provider.

Return a `TrustedVerificationKey` with the exact requested `kid`, `RS256`, `sig`
and a validated RSA public key meeting the verifier's minimum 2048-bit requirement.
The approved upper bounds must be enforced before expensive decoding/construction.
The verifier remains responsible for signatures, issuer, access-token purpose,
client, audience, scopes and time claims. A JWK does not establish token purpose;
Cognito's separate ID/access signing keys do not replace `token_use=access` checks.

Validate the complete bounded JWKS document before atomically replacing the cached
snapshot. Require an object with a nonempty `keys` array, unique exact key IDs,
well-formed public key material and unambiguous metadata. Reject duplicate IDs,
invalid RSA material, private-key fields, malformed relevant fields, oversized
inputs or a malformed document. Never select the first duplicate, publish a
partially validated snapshot, or follow JWK `jku`, `x5u` or certificate URLs.

A structurally valid, well-formed unsupported public key may be retained as
ineligible metadata rather than causing an arbitrary key substitution. If its ID
is requested, return provider unavailability, consistent with the existing
verifier's handling of incompatible key metadata. Unrecognized optional metadata
does not become authority or require a fixed JSON field order. Precise permitted
metadata and material bounds belong in the reviewed implementation contract.

## 4. Proposed fetch, cache and rotation behavior

Use one process-local, immutable snapshot per issuer and a trusted monotonic clock
for cache age, cooldowns and deadlines. Token expiry still uses the verifier's
separate trusted UTC clock. Clock failure, invalid age or uncertain state fails
closed. No shared cache, disk persistence, scheduler, background refresher or Redis
is required for this MVP slice.

1. Return a fresh cached matching eligible key without a network call. A provider
   outage does not invalidate an otherwise fresh cached key. Cache use is still
   subject to every verifier claim/signature check.
2. A missing, expired or unknown-key snapshot can cause at most one fetch subject
   to the cooperative bounds in section 9.4 per invocation. Every cold, expired
   and unknown-key refresh obeys the same issuer-wide cooldown/failure backoff. Suppressed calls without usable key or
   absence evidence fail unavailable, including after a failed cold/expired fetch.
   Random new key IDs cannot bypass these bounds.
3. Permit one in-flight fetch per provider instance and a reviewed finite cap on
   admitted waiters. Saturation fails unavailable immediately. Admitted callers
   wait only up to the configured duration, then recheck the snapshot or fail
   unavailable. Release admission on every success, failure and timeout path.
   No unbounded queue, per-request retry loop or automatic HTTP retry.
4. Fetch only the fixed approved HTTPS endpoint, with normal certificate/hostname
   verification, no redirects, no bearer token or cookies, and the configured
   response and timing bounds. Do not inherit request-controlled headers, URLs or
   proxy settings. Deployment proxy/trust policy requires separate explicit review;
   this task changes no network or certificate protections.
5. On a complete valid response, replace the snapshot atomically. Removed keys
   cease to be usable from the replaced snapshot. Concurrent readers must not see
   partial data. Do not extend freshness using failed or malformed responses.
6. A freshly fetched complete snapshot can establish key absence. Reuse that
   absence evidence only within the separately approved short absence window and
   while the snapshot itself is fresh. After that window, refresh before denying
   an unknown key; if refresh is suppressed or fails, report unavailability.
7. Never serve expired keys after a failed refresh. A failed unknown-key refresh
   may leave a still-fresh known key usable, but cannot manufacture proof that the
   missing key does not exist. Store no unbounded cache of attacker-chosen IDs.
8. Invalid signatures or claims do not trigger a second key fetch. The provider
   never sees the signature result; the verifier already has the selected key.

A newly rotated key might be denied during the short valid absence-evidence window,
or unavailable while refresh is suppressed. The team must accept and bound that
tradeoff before live deployment; the parameterized behavior is approved for this offline slice. Limits are process-local and multiply across
workers/restarts; this is not a deployment-wide rate-limiting guarantee.

AWS recommends public-key caching and unknown-key refresh, but does not prescribe
our timeout, TTL, response-size or cooldown values. Those remain application
policy decisions. A valid cached signature does not prove Cognito revocation
status, current local eligibility or permission to perform an operation.

## 5. Proposed outcomes compatible with the existing verifier

| Situation | Provider result | Existing verifier outcome |
| --- | --- | --- |
| Fresh matching eligible key | `TrustedVerificationKey` | Continue signature/claim verification; no success implied by key lookup alone. |
| Complete valid snapshot proves absence within the approved freshness/window policy | `UnknownSigningKey` | `InvalidCredential`. The existing protocol also maps `None` to invalid; the new provider should use the explicit exception. |
| No key and no usable absence evidence; failed/suppressed refresh or bounded-wait timeout | Provider exception | `KeyProviderUnavailable`. Never return `None` for an outage. |
| Malformed/ambiguous response, incompatible selected key, invalid material, transport/TLS/clock failure | Provider exception | `KeyProviderUnavailable`, with sanitized outward detail. |
| Missing/invalid trusted runtime profile | Fail component construction | `TokenPolicyInvalid`; do not run an unconfigured authentication component. |
| Correct key but invalid signature, token purpose or claims | No additional provider operation | Existing `InvalidCredential`; no refresh on signature failure. |

Keep the callback synchronous to match current code. A later async HTTP handler
must use an approved nonblocking integration seam, such as a synchronous dependency
run in the framework's worker thread. Do not block an event loop with this fetcher
or redesign the verifier as part of this proposal. There is no HTTP status/error
mapping, startup/readiness route or new principal type implemented here.

Log only bounded classifications, timing/counters and a safe correlation ID.
Do not log Authorization headers, tokens, claims, subject/email, key IDs from
requests, passwords, raw response bodies or raw provider exceptions. No audit or
User/identity write belongs in key lookup.

## 6. Verification boundaries before live-provider or HTTP rollout

Use injected transport and clocks with synthetic RSA/JWKS fixtures. No AWS calls,
real identities or PostgreSQL fixtures are needed for this proposed next slice.

| Case | Required evidence |
| --- | --- |
| Runtime policy | Missing/malformed configuration, wrong issuer/profile/endpoint, explicit audience/scope policy and immutable config fail or construct as specified. |
| Fresh key | Correct wrapper; repeated matching lookup uses the cache; claim/signature verification still runs. |
| Rotation | Unknown ID refreshes once and succeeds only with the validated new key; replaced/expired keys cannot persist through invalid refresh. |
| Unknown ID | Fresh authoritative absence is invalid; expired/failed/suppressed uncertainty is unavailable. Absence expiry and snapshot replacement invalidate old absence evidence. |
| Attacker input | Many different IDs do not bypass issuer-wide cooldown, grow unbounded state or choose a host/path. Invalid signatures never cause another refresh. |
| Concurrency | One in-flight refresh; finite waiter cap and wait duration; saturation fails immediately; admission recovers on all exit paths; complete snapshot publication. |
| Malformed keys | Duplicate IDs, incompatible selected metadata, weak/invalid/oversized RSA material and private fields fail safely without partial publication. |
| Transport | TLS/HTTP/parse errors, redirects, oversized bodies, observed elapsed-budget expiry and unavailable clocks fail closed. Cooperative checks do not establish hard cancellation; no credentials or token metadata sent upstream. |
| Outage and freshness | Fresh known key can still verify a valid token; expired key cannot. Cold/expired-cache failures obey shared backoff on subsequent calls. Failed refresh never extends key or absence freshness. |
| Boundaries | No HTTP route, database call, user activation, local-demo fallback, secret-bearing logs or permission inference. Existing verifier/resolver tests remain unchanged. |

The offline provider cases are recorded in section 8; section 10 records the
separately implemented adapter's mock-response tests. Subsequent
[controlled TLS checks](cognito-fetcher-transport-verification.md) establish the
recorded fixture-level TLS, cleanup and timing behavior; actual Cognito, production
trust and deployment acceptance remain pending. No production authentication result
follows from these offline/controlled tests.

## 7. Decisions and next implementation gate

The owner approved the parameterized offline foundation on October 17, 2026.
All numeric limits must be supplied explicitly: synthetic test inputs are not
production defaults. The owner subsequently approved the cooperative five-second
result-acceptance policy in section 9.4. Actual Cognito environment/issuer/client,
end-user grant evidence, resource/audience/scopes and the remaining eleven numeric
deployment values remain explicit gates.
Approving this testable foundation does not approve resources or live retrieval.

Keep browser storage/refresh/logout/CORS, administrator enrollment/provisioning,
revocation-aware policy, agent identity propagation, `/me` HTTP wiring and existing
route authorization as separate reviewed work. Preserve the approved
[MVP administrative boundary](identity-admin-invocation-design.md); no dedicated
SSH host, two-person workflow or production administrator appointment is added.

**Single recommended next task:** review and approve the proposed assembly rules
in section 11 before any separate configuration implementation. Controlled local
transport verification is complete; actual deployment decisions, development AWS
setup and HTTP integration remain separately gated.

## 8. Implemented offline foundation and handoff

- [Provider](../backend/app/core/cognito_key_provider.py): `CognitoIssuerProfile`,
  `CognitoKeyProviderLimits`, `JwksFetchRequest`/`JwksFetchResponse` and
  `CognitoKeyProvider`. The unchanged verifier can consume this callable directly.
- Profiles derive exact original/updated Cognito issuer and JWKS URLs for
  commercial AWS region forms only. China, GovCloud and isolated partition forms
  are rejected; supported syntax does not prove that a region/pool exists.
- All twelve limits are required. Strict finite positive values, integer caps,
  absence-window/key-age relationships, connection/read/total relationships and
  the platform condition-wait maximum are validated. There are no production defaults.
- The complete document is rejected on malformed/duplicate JSON fields, duplicate
  IDs, private/key-directed URL fields, ineligible RSA/RS256/signing metadata or
  invalid/weak/oversized RSA integers. This implementation chooses whole-document
  rejection rather than retention of unsupported keys as ineligible metadata.
  Unrecognized optional metadata is never used as authority.
- One immutable snapshot is published only after complete validation. Fresh known
  keys remain usable during an unrelated refresh/outage. Expired keys never serve
  as fallback; failed refresh does not extend freshness or absence evidence.
- One in-flight callback, finite admitted waiters, bounded waits and shared
  cooldown/failure backoff limit each instance. Only validated fresh snapshot
  lookup can report `UnknownSigningKey`; callback errors are unavailable.
- Clock regression/invalid values permanently invalidate the instance. Recovery
  needs a trusted clock and must follow section 9.4: do not replace an instance
  while its old callback is still blocked. Process-control exceptions are
  propagated after releasing fetch/waiter state, rather than reported as auth errors.
- The injected synchronous fetcher must cooperate with supplied URL/deadline/byte
  bounds. Returned URL/status/body and completion deadlines are checked, including
  after parsing, but this layer cannot interrupt a hung callback or prove TLS,
  redirect, proxy, streaming or socket behavior. No HTTP adapter is included.
- [Synthetic provider tests](../backend/tests/test_cognito_key_provider.py) cover
  signed-token integration, rotation/removal, absence expiry, outage/backoff,
  strict validation, monotonic/deadline failure, single-flight publication,
  fresh reads during refresh, saturation, waiter timeout and failure cleanup.
  Autouse guards reject network/database connections during these tests.

Verified locally on October 17, 2026: **404 targeted tests passed** (provider,
existing verifier and current-user schema/service), and **3,851 tests passed**
across 71 database-free backend files; zero failures or skips. The new provider
file contributes 141 tests. Broader validation reported two existing dependency
deprecation warnings (Starlette/httpx and anyio portal alias). Existing verifier,
resolver, application/configuration and dependency files remain unchanged.

The complete PostgreSQL backend suite was **not** rerun: 34 database-backed test
files were excluded and development PostgreSQL was not accessed. These results
prove the offline foundation, not live Cognito, public authentication, rollout or
permission to expose operational writes. No AWS, database or HTTP route changes
are included. Final Astra review found no blockers. Its optional future coverage
note concerns interrupted waiter admission; the existing `finally` releases it.
The guarded targeted and broader selections were rerun successfully after review.

<a id="9-deployment-and-transport-review-proposal--not-approved"></a>

## 9. Deployment and transport decisions — limited policy approval

Prepared October 17, 2026 on `docs/cognito-transport-policy`, based on main
`ce96e4c` after PR #115 merged. This section proposes the next bounded slice; it
is not a configuration file, implementation authorization or live acceptance.
Merging it does not approve its values, dependencies, network access or rollout.
The approved offline foundation and all existing milestone boundaries remain.
The owner subsequently approved only the cooperative timeout policy and its
five-second duration in section 9.4, then separately approved the offline adapter
and exact runtime dependency promotion recorded in section 10. Remaining deployment
choices and live rollout stay pending. The legacy section anchor is retained.

### 9.1 Required deployment decisions

| Decision | Current state and evidence required |
| --- | --- |
| Target environment | Pending. Name the intended development/demo deployment; do not assume the current synthetic database identifies a Cognito environment. |
| Issuer profile | Pending. Confirm commercial Region, existing user-pool ID, original/updated issuer type and exact derived issuer/JWKS URI against trusted pool records. No AWS resource creation is authorized. |
| End-user clients | Pending. Supply exact client allowlist plus trusted grant/configuration evidence excluding M2M/client-credentials use; a client name is insufficient. |
| Audience | Pending. Explicit ordinary/resource-bound mode; exact resource audience when bound. Do not silently accept both or ignore `aud`. |
| Scopes and clock tolerance | Pending. Explicit required scopes (including intentional approval if empty) and token leeway within the verifier's 0–60-second range. PostgreSQL still owns action/restaurant authorization. |
| HTTP transport/dependency | HTTPX 0.28.1 selected for the separately approved offline-tested adapter (section 10). The existing exact pin moved from development-only to runtime requirements; no package was installed or upgraded. Live transport acceptance remains pending. |
| Network/proxy/CA policy | Proposed direct verified HTTPS, with ambient proxy/credential/CA configuration disabled. A required corporate proxy or custom CA needs separate review, not disabling verification. |

Record approval owner/date/evidence when each decision is actually made. No team
member is appointed as a production administrator here. Do not put passwords,
tokens, client secrets, private keys or raw credentials in this document. Values
used in tests are synthetic and must never become a production fallback.

### 9.2 One candidate limit profile for review

Only `total_timeout` has an approved policy value: five seconds as a cooperative
result-acceptance budget. The other eleven entries remain **tentative**. None is
an active default, measured service target or AWS recommendation. All twelve
fields stay mandatory explicit constructor inputs; no configuration is changed.
Existing test constants remain unchanged. Reject invalid/missing values; do not
replace them automatically with this table.

| Existing field | Proposed value | Reason and tradeoff |
| --- | --- | --- |
| `connect_timeout` | 2 seconds | Short connection phase budget; not proof of bounded DNS resolution. |
| `read_timeout` | 2 seconds | Short wait for a response chunk; repeated timely chunks can outlive it. |
| `total_timeout` | 5 seconds — policy approved | Cooperative result-acceptance budget for fetch/validation. Results observed at or after expiry cannot publish keys. This is not hard callback/resource cancellation; see section 9.4. |
| `cache_ttl` | 300 seconds | Limits cached-key age while reducing retrieval demand. An outage beyond freshness prevents verification; no stale-key fallback. |
| `refresh_cooldown` | 30 seconds | Issuer-wide minimum between attempt starts; random key IDs do not bypass it. May delay recognition of a new key. |
| `failure_backoff` | 15 seconds | From failure completion; next attempt also respects the existing attempt-start cooldown. |
| `absence_window` | 5 seconds | Fresh complete snapshots can briefly deny a newly rotated key; after expiry, suppressed refresh means unavailable rather than authoritative absence. |
| `wait_timeout` | 1 second | Admitted callers can fail unavailable before a slower successful leader finishes. |
| `max_waiters` | 8 | Finite waiting callers per provider, in addition to one leader. Saturation fails immediately. |
| `max_response_bytes` | 65,536 bytes (64 KiB) | Bound the identity-encoded JSON body while streaming; reject excess, do not truncate. Not a cap on headers/framing/TLS traffic. |
| `max_keys` | 8 | Finite rotation set. A valid larger document fails closed; confirm against the selected pool before live use. |
| `max_rsa_bits` | 4,096 bits | Limits RSA construction cost above the existing 2,048-bit minimum. Confirm selected pool compatibility; never silently discard out-of-bound keys. |

Cache/absence ages start at successful complete snapshot publication; a failed
refresh never resets them. These bounds apply per process/provider and multiply
across worker instances and restarts. They are not global throttling, revocation
checking, or authorization. No new service retry-count limit is introduced.

### 9.3 Proposed transport contract

- Fetch one fixed derived JWKS URL using a dedicated GET-only client. Send no
  bearer token, cookies, client secrets or request-controlled URLs/headers. Do not
  reuse a client/session shared with authenticated calls. Prevent cookie carryover
  from responses; a reused client must not acquire credential state.
- Verify certificates and hostnames. For the candidate HTTPX adapter, require
  explicit `verify=True`, `trust_env=False`, `follow_redirects=False` and transport
  `retries=0`. Do not inherit ambient proxy, netrc or CA environment settings.
- Accept only HTTP 200 and the exact configured final URL. Reject redirects,
  authentication challenges and 304 responses; conditional retrieval is out of
  scope. Use finite connection/pool/write waits within the remaining budget;
  their exact mapping to the existing limits needs adapter review, not hidden
  library defaults or an unbounded connection queue.
- Request `Accept-Encoding: identity` and reject non-identity content encodings.
  Do not add decompression machinery. Count streamed body bytes before buffering
  or JSON parsing; `Content-Length` is only an early rejection hint. Reject
  over-limit or truncated/malformed bodies; the provider still validates all keys
  before publishing. A body cap does not cap response headers or total traffic.
- Close response resources on success, non-200 status, oversize, timeout, parse
  failure and cancellation. Define client lifecycle/shutdown explicitly before
  pooling. Preserve bounded sanitized exceptions, never raw responses/tokens,
  request key IDs, subject/email or transport exception details in logs.
- Preserve synchronous provider semantics and the existing verifier/resolver.
  Later HTTP wiring must not run blocking fetch work on an event loop. No route,
  settings loader, startup fetch, provisioning or public-write permission is added.

### 9.4 Approved MVP cooperative timeout policy

**Decision:** the owner explicitly approved this policy on October 17, 2026,
after reviewing the [localhost experiment](cognito-jwks-transport-verification.md).
This replaces the former hard whole-fetch cancellation requirement for the MVP.
It does not claim that HTTPX gained a hard-deadline feature or that a live adapter
has been implemented or accepted.

1. Keep finite connect/read/write/pool waits, a bounded streamed response body,
   one in-flight fetch and finite waiter admission/waiting. Exact phase/pool
   mappings and the other eleven deployment values still require approval.
2. Five seconds is the MVP **result-acceptance budget**, starting when the leader
   begins its fetch attempt. It is not an end-to-end HTTP response-time promise,
   a background-job timeout or a constructor default. Use the same trusted
   monotonic clock domain as the provider's absolute deadline.
3. A future adapter must check elapsed budget before operations it controls and
   between streamed chunks, and reject expiry when control returns. Such checks
   do not run inside an already-blocked library or OS call. The provider
   must still validate the whole snapshot and recheck time after fetch/parsing.
   Results observed at or after the deadline must not be accepted or published.
   Section 10 records adapter checks tested with mock responses; those checks
   are not proof of actual DNS/TLS/socket behavior.
4. Checks cannot interrupt a DNS/OS call already in progress. Blocking work and
   its resources may outlive the five-second budget. Finite phase waits reduce
   occupancy; they do not establish a hard bound on all resolver or OS behavior.
   Do not present a caller/future timeout as cancellation of underlying work.
5. A stuck callback retains its provider's leader slot. Fresh cached keys remain
   usable only until their existing expiry and under all signature/claim checks.
   Calls needing refresh obey admission/wait limits and fail unavailable. Never
   publish late keys, extend freshness after failure or serve expired fallback.
6. **Do not automatically replace or reconstruct a provider instance while its
   old callback is blocked.** Doing so could accumulate abandoned work and defeat
   the concurrency bound. Recovery requires the old work to finish or a controlled
   process restart. This describes the recovery boundary; it does not authorize
   a restart or add an automatic recovery mechanism. Normal validated snapshot
   publication after timely completed work remains allowed.
7. Preserve strict JWKS/key validation, fixed issuer-derived endpoints, monotonic
   clock checks and existing PostgreSQL-authoritative authorization boundaries.
   No process isolation, custom networking, background-worker subsystem, relaxed
   TLS verification or expired-key fallback is introduced by this decision.

**Policy approval scope:** policy and five-second duration only. Adapter
implementation and exact HTTPX runtime promotion were separately authorized later
(section 10). Deployment configuration/defaults, AWS resources, live requests,
database access, provisioning, public endpoints and public-write rollout remain
outside both approvals. Trusted internal Milestone #2A inventory work remains independent.

Policy-record verification: local links/anchors, task scope and whitespace passed;
protected runtime, tests and dependencies are unchanged. Astra final review found
no blockers. No application tests were rerun for this documentation-only decision.

### 9.5 Verification and rollout gates

| Layer | Evidence required; not established by this proposal |
| --- | --- |
| Offline adapter tests | Injected responses/errors: exact URL/options, no ambient credentials/cookies, non-200/redirect handling, byte/encoding bounds, cleanup and sanitized unavailable outcomes. No actual network or DB. |
| Separately authorized controlled transport checks | Test certificate/hostname failure, redirects, slow connect/headers/body and continuous trickle, blocked resolver/TLS where feasible, socket/resource cleanup and deadline behavior. Mock transports alone do not prove these properties. Any loopback/listener/network use needs its own authorization. |
| Explicit live Cognito acceptance | Approved profile/limits/dependency, trusted real pool/client settings, controlled egress and observed public JWKS lookup/rotation/error handling. No user activation or provisioning follows from retrieving keys. |
| Later HTTP/auth rollout | Separate approved `/me` wiring, response/challenge/cache behavior, database eligibility and action/scope authorization. Existing unauthenticated routes remain a rollout gap. |

No runtime, dependency, network, database, AWS or frontend changes are included in
this documentation slice. PR #115's backend, frontend, ML and agent CI checks all
passed; section 8 preserves its exact local offline results. No new test run or
live authentication result is implied. Local links, limit-field coverage and
whitespace are the checks for this proposal. Astra final review found no blockers
in the proposal; this is not transport implementation or live acceptance.
Trusted internal M2A inventory work
and deferred consumer acceptance/data decisions remain independent and unchanged.

Official transport references (checked October 17, 2026):

- [HTTPX timeouts](https://www.python-httpx.org/advanced/timeouts/): phase/inactivity semantics, not an absolute total deadline.
- [HTTPX streaming responses](https://www.python-httpx.org/quickstart/#streaming-responses): raw versus decoded body iteration.
- [HTTPX environment variables](https://www.python-httpx.org/environment_variables/): ambient trust behavior.
- [HTTPX transports](https://www.python-httpx.org/advanced/transports/): explicit connection retry configuration.
- [HTTPX 0.28.1 client source](https://github.com/encode/httpx/blob/0.28.1/httpx/_client.py): version-pinned defaults; public documentation is rolling.
- [Python 3.12 socket connection behavior](https://docs.python.org/3.12/library/socket.html#socket.create_connection): resolver and socket phases; no inferred hard DNS deadline.

## 10. Implemented offline HTTPX fetcher and verification handoff

**Historical offline checkpoint:** the subsequent [controlled TLS verification](cognito-fetcher-transport-verification.md)
merged in [PR #126](https://github.com/sushanthum616/RestroPilot/pull/126).
It exercises the real fetcher through generated-CA loopback TLS and does not prove
live Cognito or production trust. Its observed results supersede the next-step
pointer about preparing that experiment; the offline counts below remain dated
historical evidence. No tests are rerun for the section 11 documentation addition.

Checkpoint: **October 17, 2026**, based on main `53c6ff8`, branch
`feature/cognito-jwks-fetcher`. The owner explicitly approved this seven-file slice
and promotion of the existing exact HTTPX 0.28.1 pin. No installation or upgrade
was performed. This section supersedes earlier adapter-pending status only.

- [Fetcher](../backend/app/core/cognito_jwks_http.py): `HttpxJwksFetcher` copies and
  revalidates the explicit issuer profile and all twelve limits. Its monotonic
  clock must share the provider's domain. It accepts only the exact derived URL,
  matching request limits and a still-valid absolute deadline; it never restarts
  that budget at callback entry. No real environment, pool or production default
  is selected.
- Each invocation uses a fresh dedicated synchronous client and one GET. The
  private transport factory fixes certificate/hostname verification on, ambient
  proxy/netrc/CA trust off, no proxy and zero transport retries. Redirects are off;
  no bearer token or cookies are supplied or carried between calls. There is no
  added cache, waiter queue, background refresh or provider replacement mechanism.
- Initial connect/read waits are capped by the remaining absolute budget. Write
  and pool waits use the capped connect budget. Timeout extensions are not
  rewritten during a request. Checks surround adapter-controlled work, each raw
  iterator advance (including exhaustion), and final cleanup/result acceptance.
  Observed expiry, invalid/regressing clock or ordinary transport failure produces
  sanitized `KeyProviderUnavailable`. Process-control signals propagate after
  cleanup attempts. These checks cannot interrupt blocked DNS/OS/library work.
- Only status 200 at the exact final URL is accepted. Non-identity content encoding,
  malformed/ambiguous or oversized Content-Length, declared/actual length mismatch
  and streamed body overflow fail closed. Optional Content-Length is parsed only
  after a bounded decimal comparison; legal leading zeroes are accepted. The raw
  body cap applies with or without this header; it is not a header/traffic cap.
  Complete JWKS parsing/key validation and publication remain with the provider.
- Response and client/transport cleanup is attempted on success and failure,
  including construction failures. Cleanup or observed elapsed time cannot turn
  an unavailable/late result into success. This is mock-tested resource behavior,
  not proof of real socket release under every OS interruption.
- `httpx==0.28.1` now belongs to `requirements.txt`; development requirements inherit
  that same pin. `pip check` passed with no broken requirements. Existing provider
  executable behavior is unchanged; its docstrings clarify the cooperative policy
  and prohibition on replacing a provider with blocked outstanding work.

Primary verification using synthetic inputs and injected HTTPX mock transports:

- **479 targeted tests passed**, zero failures/errors/skips: new fetcher tests plus
  existing provider, token verifier and current-user schema/service tests.
- **3,926 broader database-free backend tests passed**, zero failures/errors/skips,
  two existing Starlette/httpx and AnyIO deprecation warnings. This includes the
  targeted tests; do not add the totals. The new fetcher module contributes 75
  tests; earlier 404/3,851 totals are historical provider-only selections.
- The broader selection collected 72 files with `DATABASE_URL=sqlite://` and both
  PostgreSQL test overrides removed. It excluded 34 database-backed modules and
  the unchanged 17-case localhost transport experiment. No database server,
  listener, real network call or AWS access was used. The new module explicitly
  blocks socket creation and SQLAlchemy engine connections during its tests.
- Coverage includes strict construction/request validation, fixed TLS/proxy/options,
  redirects/status/URL rejection, encoded/oversized/truncated bodies, streaming
  deadlines and clock faults, cleanup/process-control failures, no cookie carryover,
  and synthetic signed-token integration through provider and verifier. Late
  results cannot publish a snapshot. The first run exposed a test-fixture URL
  rebinding issue; correcting that injection produced the passing counts above.

Astra code review found no blockers. Its suggested send-failure cleanup coverage
was added, along with empty/exact-cap body checks, and both selections passed
again. Astra final documentation review also found no blockers; its source/result
review involved no independent test or database execution. No
full PostgreSQL suite, live TLS/JWKS retrieval, HTTP route or browser acceptance
is established here. The historical [transport experiment](cognito-jwks-transport-verification.md)
is unchanged. Public operational writes remain blocked; PostgreSQL continues to
own roles, restaurant membership and action authorization. Protected progress,
presentation and dataset files remain untouched.

## 11. Proposed runtime assembly rules — October 24, 2026

**Status: proposal only. No configuration loader, factory, application wiring or
deployment is implemented or approved by this section or its merge.** Based on
main `c883bd2`; branch `docs/cognito-runtime-assembly`.

The owner confirmed on October 24 that no development Cognito user pool or app
client exists yet. Prepare a development setup plan later; no AWS resources or
real deployment values are selected here. The existing input/decision matrices
in [section 2](#2-proposed-configuration-boundary) and
[section 9](#9-deployment-and-transport-review-proposal--not-approved) remain the
source for field validation and pending decisions. This section only clarifies
how those inputs must fit together; it introduces no extra authentication layer.

### 11.1 Binding and explicit choices

- Reuse `CognitoIssuerProfile`, `CognitoTokenPolicy` and `CognitoKeyProviderLimits`.
  Derive issuer/JWKS exclusively from the reviewed profile. Require exact equality
  between the token policy issuer and that profile's issuer; no token-directed
  host, discovery, custom endpoint, environment fallback or independent URL field.
- The provider and fetcher must use the same validated profile and limits. Copy
  and revalidate trusted inputs before publishing any immutable assembly; mutable
  caller-owned collections must not alter it afterward. Reuse the existing
  constructors/validators rather than duplicate their parsing or security policy.
- Require explicit audience mode, scope policy and token leeway at the future
  configuration boundary. Omitted scopes differ from an intentionally approved
  empty scope set. Ordinary audience mode requires intentional `None` for resource
  audience; resource-bound mode requires the exact approved audience. The current
  token-policy constructor's `leeway=0` convenience default is not an approved
  deployment selection. Preserve its existing 0–60-second validation range.
- A nonempty client-ID allowlist is necessary but does not prove end-user grants.
  Trusted reviewed app-client configuration must establish interactive eligibility
  and exclude M2M/client-credentials use. Client names, token groups/roles, email or
  client-supplied configuration cannot establish that authority. PostgreSQL retains
  user activity, restaurant membership, roles and action authorization.
- All twelve provider limits stay explicit inputs. Five seconds is the approved
  future deployment result-acceptance policy, not a constructor default or hard
  cancellation. The other eleven deployment values remain pending. Synthetic
  test limits do not approve deployment values or change existing constructors.

### 11.2 Clocks, lifetime and failure boundary

- Provider and fetcher share one trusted **monotonic clock domain** for deadlines
  and cache/refresh accounting. Token timestamps use a separate trusted
  **timezone-aware wall clock**. Neither clock comes from request input; do not
  use wall-clock adjustments to extend cache age or use monotonic values as JWT
  timestamps.
- Retain the intended provider instance across requests within each process and
  configuration. Do not construct a new provider per request, reset failure state
  to bypass cooldown, or replace an instance while its old callback is blocked.
  Existing recovery restrictions remain; bounds multiply across processes and
  are not deployment-wide rate limits. Hot reload/reconfiguration is not designed
  by this proposal.
- Construction/validation performs **no I/O**: no environment/file/secret loading,
  network/HTTP transport creation, startup key fetch, database lookup, account
  activation or provisioning. A future adapter that obtains configuration from
  environment or secret stores is a separate approved boundary; no variable names,
  `.env` edits, credentials or configuration precedence are selected here.
- Invalid, missing or inconsistent trusted inputs must prevent publishing a usable
  authentication assembly and produce sanitized `TokenPolicyInvalid`, without
  exposing submitted values. Never fall back to a demo actor, empty client policy,
  alternative issuer or relaxed verification. No half-assembled component becomes
  available to a request. Whole-application startup/readiness policy remains a
  later integration decision, not a claim that today's API now requires Cognito.

### 11.3 Compact future offline acceptance checklist

A separately approved, bounded assembly implementation can use explicit synthetic
inputs without creating a real pool or choosing deployment settings. Its tests
must cover:

1. Valid immutable input composition and exact profile/token-issuer/limit binding;
   malformed, missing or mismatched inputs fail before a usable result is returned.
2. Omitted versus intentional empty/`None` choices, explicit token leeway, copied
   collections and reuse of existing validation constraints; no hidden defaults.
3. Shared monotonic versus distinct token wall-clock purposes, with no new clock
   implementation or changes to existing provider/verifier semantics.
4. Zero construction-time environment/file/network/database/secret-store access
   and no import-time/application-global registration, settings, startup or routes.
5. Per-process component reuse available to a future caller, without constructing
   a provider per request or adding instance replacement/recovery machinery.

The future function/module interface and exact implementation files remain for
separate bounded approval. Do not invent a configuration framework or begin that
code as part of this documentation review.

### 11.4 Compatibility and review record

Newly merged PRs #124/#125 add read-only order views and dashboard presentation;
PR #123 narrows agent response scope. They change no backend authentication
interface. The new order page still uses existing scoped read adapters and has no
completion/cancellation controls. Its real database/browser acceptance is separate.
The backend's explicit CORS `allow_headers` list contains only `Content-Type`
(alongside framework-safelisted headers). Future browser Bearer integration
requires an explicitly reviewed change rather than silently assuming Authorization
is already permitted.

The [current-user handoff](current-user-api-contract.md#13-task-result-remaining-gates-and-next-step)
still points to the now-completed controlled-transport plan; the older frontend
sign-in handoff predates core `/me` contract approval. Those dated pointers are
stale, not authority to repeat completed work or claim working login. The current
transport report and this proposed section identify the present boundary without
rewriting earlier evidence.

Explorer confirmed no existing Cognito settings loader or authenticated request
dependency. Astra final review found no blockers after clarifying the completed
controlled-TLS evidence and explicit CORS header list. The review was read-only;
no application tests are rerun for this one-file documentation slice. Primary local
references/anchors, protected-file hashes, scope and whitespace checks passed before
the normal primary-only commit/push checkpoint.

Trusted internal Milestone #2A inventory work remains independent of unfinished
authentication. Public-write rollout stays blocked by its authentication/action
and restaurant-authorization gates. No AWS resources, live requests, provisioning,
new data work, frontend/ML/agent modifications or milestone changes are authorized.

## Sources and verification

Repository sources: [current-user approved contract/checkpoint](current-user-api-contract.md),
[offline verifier and provider protocol](../backend/app/core/cognito_token_verifier.py),
[verifier tests](../backend/tests/test_cognito_token_verifier.py),
[current-user schemas](../backend/app/schemas/current_user.py),
[context tests](../backend/tests/test_current_user_service.py),
[backend acceptance checkpoint](inventory-backend-checkpoint.md).

Official AWS references checked October 17, 2026:

- [Cognito issuer types and public key/discovery endpoints](https://docs.aws.amazon.com/cognito/latest/developerguide/federation-endpoints.html).
- [JWT verification, signing keys, caching and rotation](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html).
- [Access-token purpose, client and resource-bound audience](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html).
- [Token revocation limits](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html).

The earlier full backend/CI total of 5,005 belongs to the existing resolver
checkpoint. The earlier 263-test selection belongs to the proposal-only task.
Neither is a current full-suite/provider result. Historical provider-only evidence
is in section 8; section 10 preserves its offline adapter checkpoint. The separate
controlled-TLS report records later verification; section 11 is a proposal, not
new implementation or test evidence.
