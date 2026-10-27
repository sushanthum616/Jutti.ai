# Development Cognito setup and configuration plan

Status: **Proposed for team review. Documentation only.**
Prepared October 26, 2026 against main `3e190a7`, after PR #129.
Milestone: **#2A — Inventory Intelligence**, project-plan stage **Week 5**.
Keep the roadmap's parallel M3 inventory label; this plan changes no milestone,
feature order, dataset or operational transaction contract.

This plan authorizes no AWS resources, configuration changes, live authentication,
provisioning, database changes, application wiring or frontend implementation.
Its merge alone does not approve the choices or later execution gates below.

## 1. Current state and unchanged decisions

| Area | Current repository evidence |
| --- | --- |
| Offline authentication components | Token verifier, issuer-pinned key provider, HTTPX fetcher and [runtime factory](../backend/app/core/cognito_runtime.py) are implemented. The factory validates explicit inputs and performs no I/O during construction. |
| Transport evidence | [Controlled loopback TLS verification](cognito-fetcher-transport-verification.md) is complete. It does not establish real Cognito connectivity or production trust. |
| Identity and local context | Identity-link/evidence persistence and a create-input/evidence helper exist. The [current-user resolver](../backend/app/services/current_user.py) reads current PostgreSQL eligibility; it does not provision or activate links. |
| Runtime/HTTP gaps | No Cognito environment/configuration adapter, registered `GET /api/v1/auth/me`, authenticated request principal or working real-user provisioning/activation path is present. |
| Browser | [Sign-in](../frontend/src/features/auth/LoginPage.tsx) is a disabled preview. [API requests](../frontend/src/services/apiClient.ts) omit credentials and have no Bearer-token integration. Backend CORS explicitly allows only `Content-Type`, not `Authorization`. |
| AWS environment | The owner's **October 24 report** said no development user pool or app client existed. This task does not inspect the AWS account or independently reverify that report. |
| Existing API exposure | Restaurant POST/PATCH/DELETE remain unauthenticated. Public-write **rollout is blocked by policy**; existing routes are not technically blocked by this plan. Read privacy remains a rollout decision too. |

Amazon Cognito authenticates managed identities. Exact verified issuer/subject
pairs map to existing PostgreSQL Users. PostgreSQL remains authoritative for
activity, restaurant membership, roles and action authorization.

The approved future current-user credential is a **Bearer Cognito end-user access
token**, under the [current-user contract](current-user-api-contract.md). ID tokens,
email matching, client-selected restaurant IDs and token groups do not replace
that boundary. The exact `owner`/`manager`/`staff` current-user eligibility
allowlist is not a resource permission matrix.

Trusted internal inventory/order development can continue independently.
Unfinished Cognito work must not block internal Milestone #2A work.

## 2. Decisions and the gate each controls

Every entry below remains pending unless explicitly marked approved. Record the
team decision and its owner/date in the later approved setup record; this table
does not appoint an administrator or choose real values.

Resource-affecting pool/client settings gate AWS creation/configuration.
Administrative controls gate provisioning; API/agent authorization gates public
rollout. Later provisioning and rollout decisions are not prerequisites for
creating an explicitly approved isolated development pool.

| Decision | Proposed approach / evidence needed |
| --- | --- |
| Account, development environment and operator | Team chooses the AWS account, commercial Region, development-only purpose, authorized AWS operator and budget/feature-plan limits. No teammate is appointed a production administrator. |
| Pool sign-in and account policy | Review sign-in identifiers, case sensitivity, required attributes, self-registration, password/recovery and MFA choices before creation. Recommend restricted onboarding for this MVP; no automatic application enrollment. |
| Client type and grants | Recommend a public browser client **without a client secret**, using authorization code with PKCE S256 only. Disable implicit and client-credentials grants for that client. This browser-flow proposal still needs team approval; retain trusted evidence of the actual configured grants. |
| Managed login | Decide whether the proposed browser flow will use Cognito managed login and its development domain. No custom-domain/certificate project is required by this plan. The sign-in domain is not automatically the token issuer. |
| Redirects and origins | Samir and backend agree exact callback/logout URLs and frontend origins. No callback route exists merely because a URL is registered. Register only reviewed development URLs; deployed callbacks use HTTPS. Loopback HTTP exceptions are testing-only. |
| Audience and scopes | Explicitly choose ordinary or resource-bound access tokens. Ordinary mode intentionally supplies `None` for resource audience; resource-bound mode needs the exact approved audience. Approve required scopes, including an intentional empty set if chosen. OAuth scopes never assign PostgreSQL roles or restaurant permissions. |
| Token/session lifetime | Approve access/refresh lifetime, refresh handling, browser storage, session restoration, logout and offboarding semantics. PKCE alone does not resolve token storage or XSS/session risks. No immediate global revocation promise. |
| Administrative onboarding | Finalize a restricted administrative entry point, operator verification, trusted association evidence and link activation controls before enabling real-user provisioning. Follow the [revised MVP administrative boundary](identity-admin-invocation-design.md). |
| Rollout coverage | Decide read privacy and action-by-action authorization, including existing restaurant mutations and separate agent-service identity propagation. A working `/me` endpoint alone does not secure these surfaces. |

AWS documents that sign-in options, case sensitivity and required attributes
cannot simply be changed in an existing pool; review these before creation
([configuration constraints](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pool-updating.html)).
Public clients and PKCE behavior are documented in
[app-client settings](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-client-apps.html)
and [PKCE](https://docs.aws.amazon.com/cognito/latest/developerguide/using-pkce-in-authorization-code.html).
Callback rules are documented in the
[client API reference](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_UserPoolClientType.html).
Recheck the selected Region, feature plan and current costs before creation
([feature plans](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-sign-in-feature-plans.html)).

## 3. Explicit backend configuration boundary

Reuse the existing `CognitoIssuerProfile`, `CognitoTokenPolicy`,
`CognitoKeyProviderLimits` and `build_cognito_runtime`. Do not introduce another
configuration framework or duplicate their validators.

The later adapter must load an explicitly approved server-owned configuration
source outside the offline factory. Environment-variable names, file/secret-store
selection, precedence and deployment values are not selected by this plan.
Do not edit `.env` files or copy test constants into deployment configuration.

Required inputs/evidence:

- Region, pool ID and original/updated issuer type, verified against trusted pool
  records. Derive the exact issuer and fixed JWKS URL; never use a token-selected
  host, arbitrary endpoint or runtime discovery.
- Exact interactive-client allowlist with reviewed grant evidence. A client ID
  or display name alone does not establish interactive eligibility.
- Explicit token issuer, audience mode, resource audience, scopes and leeway
  within the existing 0–60-second range. The constructor's convenience defaults
  are not deployment approval.
- All twelve limits listed below, plus shared trusted monotonic and separate
  timezone-aware wall-clock callables. Retain one runtime per process/configuration;
  do not recreate it per request or add hot reload/startup fetching.

| Existing runtime input | Decision status |
| --- | --- |
| `total_timeout` | Five-second cooperative result-acceptance policy approved; not hard DNS/OS cancellation or an active runtime default. |
| `connect_timeout`, `read_timeout` | Deployment values pending. |
| `cache_ttl`, `refresh_cooldown`, `failure_backoff` | Deployment values pending. |
| `absence_window`, `wait_timeout`, `max_waiters` | Deployment values pending. |
| `max_response_bytes`, `max_keys`, `max_rsa_bits` | Deployment values pending. |

The [existing candidate limit profile](cognito-key-provider-design.md#92-one-candidate-limit-profile-for-review)
supplies proposals, not approved defaults. No new values are selected here.
The cache/absence/rotation tradeoffs and per-process bounds remain unchanged.
Missing/invalid configuration must fail the future authentication boundary
without a demo actor, permissive fallback or partial assembly. Whole-application
startup/readiness behavior still requires an explicit integration decision.

The managed-login domain and issuer/JWKS have different purposes
([AWS issuer/endpoints](https://docs.aws.amazon.com/cognito/latest/developerguide/federation-endpoints.html)).
Review resource audience and scope settings deliberately
([AWS resource binding/scopes](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html)).
Live fetching must preserve the existing exact endpoint, normal certificate/
hostname verification, no ambient proxy/credential/CA configuration, no redirects,
bounded body and cooperative timing behavior. Any required custom trust/proxy
arrangement needs separate review; do not disable TLS verification.

## 4. Separate execution gates — future work, not authorization

### Gate A — bounded offline configuration adapter

**Recommended next implementation slice after separate approval.** Define the
small adapter interface and approved configuration source/precedence first.
Use synthetic inputs to test complete loading, omission/conflict rejection,
sanitized errors, existing-validator reuse and stable runtime lifetime.
Real AWS resources and active user links are **not prerequisites** for these
offline tests. Keep settings loading outside the offline factory; no public route,
AWS call, provisioning or implicit deployment default belongs in that slice.

### Gate B — separately approved development resource setup

After approval of the resource-affecting settings in section 2 and explicit AWS
execution approval, the designated authorized operator can:

1. Confirm the approved account/Region, available features and budget. Review the
   final pool settings before creating one development pool and public app client.
2. Configure only the approved grants, scopes, lifetimes and managed-login domain.
   Keep any client secret out of the browser; the proposed public client has none.
3. Register reviewed callback/logout URLs and retain sanitized configuration
   evidence establishing client-grant eligibility and the pool's issuer type.
4. Record the exact pool/client/issuer/JWKS metadata for the later approved local
   configuration. Store credentials, tokens and operator access material only in
   appropriate private tools; never in repository documents or screenshots.

This plan supplies no executable AWS creation commands or real resource values.
Resource deletion/replacement, imported identities, seeds and migrations are not
authorized by it. A pool replacement changes the identity namespace; do not
silently relink Users by email.

### Gate C — live provider and verified local identity prerequisites

Separately authorize the fixed-endpoint live connectivity/rotation checks and
record observed results. Controlled loopback TLS is not AWS acceptance.

Before a positive real-user `/me` demonstration, implement and verify the approved
restricted onboarding/activation path. Verify exact issuer/subject association
with trusted records, then verify the intended existing PostgreSQL User,
restaurant, role and activity. Email/name matching or a browser assertion is
insufficient. New links remain disabled until a separately authorized activation.
Do not use direct SQL, role promotion or demo-ID shortcuts to manufacture success.

Preserve immutable one-to-one linkage and durable audit evidence. An incorrect
association remains reserved/disabled for the approved correction process; do not
erase or silently reassign it. Production SSH hosts, two-person approval platforms
and immutable approval manifests remain optional later hardening, not MVP gates.

### Gate D — current-user HTTP and browser integration

Implement the already approved Bearer access-token `GET /api/v1/auth/me` contract
only in a separately approved slice. Establish verifier provenance before local
context resolution; own/close its dedicated read Session correctly. Preserve the
approved generic 401/403/503/500/422 outcomes, Bearer challenge and no-store headers.

Frontend integration separately needs the approved PKCE/callback flow, token
lifecycle and authorized context handling. Review an explicit CORS `Authorization`
allowance and exact API origins; OAuth redirect registration does not configure
API CORS. A cookie/BFF replacement would reopen the approved transport contract.
Clear restaurant data and cancel stale requests on logout or identity change.

Offline JWT signature/expiry checks do not detect every Cognito revocation.
Decide and test logout/offboarding bounds rather than claiming immediate API
invalidation ([AWS revocation boundary](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)).
Agent identity propagation remains a separate service-boundary task.

## 5. Acceptance before claiming working authentication

| Checkpoint | Required evidence |
| --- | --- |
| Offline adapter | Synthetic valid/invalid configuration tests; no unexpected source reads, live calls, account changes or permissive defaults. |
| Development setup | Approved settings plus sanitized pool/client/grant and issuer metadata, recorded by the authorized operator after separately approved creation. |
| Live verification | Actual fixed-endpoint/provider evidence with the approved limits and trust policy; no tokens, raw responses or credentials in shared logs. |
| Verified mapping | Restricted, audited onboarding and activation. Conflicting associations are rejected; accepted same-triple duplicates/matching retries preserve existing linkage and evidence. Disabled links deny authentication and never auto-activate. No automatic remapping or promotion. |
| Current user | Valid credential plus active mapping returns exact database context; denial/unavailable/corrupt cases, no-store/challenge and zero lookup writes are verified. |
| Browser | Real sign-in/expiry/logout/context changes; no stale restaurant data or fabricated success. Fixture-only UI tests do not establish live acceptance. |
| Resource rollout | Two approved users/restaurants demonstrate direct-API isolation and approved actions. Existing restaurant mutations and read privacy are addressed; agent scope is independently verified. |

Failure at a gate does not authorize weaker TLS, token checks, local roles,
database safety or public access. Setup approval is not blanket deployment approval.

## 6. Evidence and handoff

PR #129 added the offline factory and its tests only. Its verified branch run
[40435309517](https://github.com/sushanthum616/RestroPilot/actions/runs/40435309517)
reported **5,329 full backend tests passed**, zero failures/errors/skips and one
dependency deprecation warning. PR #129's backend, frontend, ML and agent checks
also passed. These are historical verification results, not tests rerun by this
documentation task and not live Cognito/browser evidence.

The [key-provider design's section 11](cognito-key-provider-design.md#11-proposed-runtime-assembly-rules--october-24-2026)
describes the pre-PR #129 proposal; its factory-absence statement is superseded
by the merged implementation. The [current-user handoff](current-user-api-contract.md#13-task-result-remaining-gates-and-next-step)
still points to controlled transport planning that is now complete. Their dated
test records remain valid as historical evidence; this plan supersedes only those
stale next-step/absence pointers, not approved behavior or pending rollout gates.

**Immediate team review:** approve or revise the pending choices in sections 2–3
and the bounded configuration-adapter interface/source before implementation.
No AWS operator or production administrator is assigned here. Leave the current
demo dataset and deferred frontend/ML/agent acceptance work unchanged.

Official sources linked above were checked October 26, 2026. Recheck applicable
AWS documentation/features before later execution. Documentation validation and
Astra review results are reported with this change; no new authentication result
is inferred.
