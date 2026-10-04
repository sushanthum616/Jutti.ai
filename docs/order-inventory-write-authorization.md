# Order and inventory public-write authorization boundary

Status: **Amazon Cognito approved for the current architecture; implementation and
public permissions remain pending.**
Source checkpoint: `ff7e9c9f8f7d4b53e092cc91389bc3ddb293e854`.
Milestone: **#2A - Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Retain the roadmap's
M3 inventory designation alongside the team's M2A working label until the team
explicitly reconciles the numbering.

This document prepares the remaining authorization gate. It does not implement
HTTP authentication, expose operational write endpoints or complete the milestone.
Existing internal transaction contracts remain intact.

## 1. Current implementation and gap

| Area | Verified repository state |
| --- | --- |
| Order lifecycle | Internal completion and open-order cancellation exist, with actor checks, order locking, durable evidence and repeat-safe behavior. Neither has a public HTTP lifecycle route. |
| Stock writes | Internal opening, batch opening, receipt, waste, adjustment and eligible non-order reversal services exist. They are not registered public write routes. |
| Actor eligibility | Internal operational writers require an active, same-restaurant User with exact role `owner` or `manager`, including retries. Caller-supplied internal IDs are trusted context, not authentication. |
| Identity | User contains restaurant, email, role and active state. No external identity link, password authentication, token verifier or login flow exists. Email is unique within a restaurant, not globally. |
| Existing HTTP mutations | Restaurant POST, PATCH and DELETE currently use `get_db` without identity or role enforcement. Public rollout must address these routes as well as future operational writes. |
| Read-only POST | Inventory shortage preview calculates a result without persistence. Its POST method does not make it a stock write. Reads and reports need a separate deployment/privacy policy. |
| Browser boundary | CORS allows explicit origins, selected methods and Content-Type; credentials are disabled. Frontend requests omit credentials and do not carry an Authorization header. |

Older stock design leaves completion roles undecided. The later approved order
completion design and current execution code establish internal owner/manager
eligibility. This progression does not approve public route permissions.

## 2. Scope and preserved invariants

Design the identity-to-actor boundary for future order/inventory HTTP writes.
Reuse current routes, schemas, repositories and service transaction ownership.
Do not add an independent business-rule or stock calculation layer.

Preserve these rules:

- Completion and cancellation competing for an open order cannot both succeed.
- Cancellation is open -> cancelled only and never changes or restores inventory.
- Stock writes remain atomic, reconciled, attributed and idempotent under their
  existing operation-specific contracts.
- A retry must be authorized again; an idempotency key is not a credential.
- No agent may acquire operational write permission through this design.

Completed-order cancellation, order-consumption reversal, restoration, public
lifecycle routes, frontend controls, auth implementation and database changes
remain outside this document's implementation scope.

## 3. Approved provider and remaining team decisions

### Final architecture decision - October 4, 2026

The team has approved **Amazon Cognito** as RestroPilot's authentication provider
for the current architecture. This supersedes the earlier pending-provider status.
Approval was confirmed by the backend owner on behalf of the team.

- Amazon Cognito handles authentication and managed user identity.
- Cognito identities map to existing PostgreSQL User records.
- Roles, restaurant membership and authorization rules remain in PostgreSQL.
- Public write endpoints remain blocked for rollout until authentication and
  authorization are implemented, tested and approved. Existing unauthenticated
  restaurant mutations still require enforcement; this decision does not add it.

Provider approval does not authorize AWS resource creation or Cognito implementation
as part of the current order-cancellation task. No pool, client, identity link,
credential, dependency or application change is created by this document update.

Before implementation approval, decide:

1. Cognito token/session verification strategy, trusted issuers and intended API
   recipients, environments, and credential expiry/revocation policy.
2. Explicit identity provisioning, immutable linkage rules, link disable/remap
   behavior, account recovery and administrator ownership.
3. Local-only demo versus deployed access boundaries, including read privacy.
4. Restaurant creation/bootstrap, PATCH and DELETE permissions. Existing inventory
   owner/manager eligibility does not grant restaurant-administration authority.
5. Browser transport: bearer or cookie/session strategy; CORS and CSRF requirements
   must follow that decision rather than be chosen incidentally.

No platform-admin role exists in current code. Do not invent one, automatically
promote a sign-in to owner, or treat seed/demo IDs as authenticated identities.

## 4. Proposed identity and scope contract

Authenticate a credential before resolving a local actor. A credential extractor
such as FastAPI HTTPBearer is not a token verifier.

For later Cognito identity verification, use validated issuer and subject as the
stable external identity. The separate implementation design must specify the
accepted API credential and its signature, algorithm, issuer, intended-recipient,
time and token-purpose checks using Cognito's supported guidance. A valid token
issued for another purpose must not grant API access. Do not trust an unverified
decode or identify a person by email alone. Selecting Cognito does not approve a
browser grant, token transport or verifier implementation in this task.

Map the verified external identity to one explicitly provisioned local User.
Current single-restaurant User membership remains the source of restaurant scope;
do not introduce multi-restaurant membership as part of this boundary.

Return an immutable internal context containing the resolved User ID and
restaurant ID. It must not expose the raw token. HTTP clients cannot choose actor
ID, role, restaurant membership, or impersonation through body fields, query
parameters or custom identity headers. Route restaurant IDs are requested scope,
not proof of membership. Reject mismatched scope before loading target details.

The current schema has no external identity link. Any required linkage fields or
table, uniqueness, migration and provisioning workflow require a separate design
review before implementation. Provider selection is final; no schema change is
approved here.

## 5. Proposed action policy

| Action | Current internal behavior / proposed public boundary |
| --- | --- |
| Opening, batch opening, receipt, waste, adjustment | Active same-restaurant owner/manager only; preserve existing service checks. Public permission policy still needs acceptance. |
| Eligible inventory reversal | Same actor policy, limited to existing supported non-order operations. Never make order-consumption reversal available implicitly. |
| Order completion | Active same-restaurant owner/manager; existing order, stock and evidence checks remain authoritative. |
| Open-order cancellation | Active same-restaurant owner/manager; no completed-order cancellation or stock movement. |
| Staff, unknown role, inactive or foreign actor | Denied operational writes; no fallback to a demo owner. |
| Restaurant POST/PATCH/DELETE | Permission and provisioning policy pending for every operation. Gate before public rollout; do not infer permissions from the stock matrix. |
| Reads, reports, shortage preview | Separate privacy/access policy pending; preserve their read-only semantics. |
| Agents | No operational write authority. Future grounded read access has its own scoped contract. |

Do not accept token role claims as a replacement for the current local User role
and membership checks. An initial mapping result cannot authorize a later replay
without checking current local eligibility again.

## 6. Session isolation and transaction ownership

SQLAlchemy queries can automatically start a transaction. Operational writers
reject an already-started, dirty or connection-bound session and require an
Engine-bound PostgreSQL READ COMMITTED transaction that they own.

Proposed request sequence:

1. Verify the external credential without touching the mutation Session.
2. Resolve identity and membership in a separate short-lived lookup Session.
   Close that Session and carry only immutable context, not ORM objects.
3. Check requested route scope against trusted context.
4. Supply a fresh mutation Session to the existing internal writer.
5. Inside its transaction, the writer locks and rechecks User eligibility, then
   follows its existing order/stock locks, integrity checks and replay rules.
6. Return the result after the writer's transaction commits; otherwise roll back.

FastAPI dependency reuse must not cause the auth lookup and writer to receive the
same Session from `get_db`. Do not solve a started-session failure by rolling back,
committing or expunging unrelated lookup work, or by weakening fresh-session guards.

User SHARE locking protects eligibility through the write transaction. Disabling
or changing the User may wait for a transaction already holding that lock. This
is not a promise to cancel an in-flight write instantly.

Provider revocation and external link disable/reassignment have different races:
a boundary lookup is a snapshot; current writers do not lock a nonexistent future
identity-link table. Define those lifecycles and any stronger in-flight guarantees
before exposing writes. Never claim that the existing User check proves immediate
token/link revocation. Do not cache role/membership as permanent authorization.

## 7. Retries and evidence

Authorize every request, including lost-response retries. Preserve actor IDs in
existing fingerprints and saved attribution. A matching eligible retry returns
original evidence; changed input, different actor or conflicting key follows the
existing service's conflict contract. Do not broaden replay permissions to any
manager merely because the original actor has become inactive.

An unauthorized request must not disclose key existence, original cancellation
reason, saved actor details or another restaurant's records. HTTP error translation
must preserve domain outcomes without exposing raw exceptions or credentials.
No automatic transaction replay is introduced. A later retry must preserve the
same input/key and pass authorization again.

## 8. Proposed HTTP outcomes and precedence

These outcomes are design proposals for future routes, not implemented responses.

| Condition | Proposed outcome |
| --- | --- |
| Missing, invalid or expired credential | 401; appropriate authentication challenge for the selected scheme. For bearer auth, WWW-Authenticate: Bearer. |
| Valid external identity with no usable local mapping; inactive User or denied action | Generic 403 without account or role details. |
| Foreign requested restaurant scope; missing or foreign scoped target | Indistinguishable 404 after identity/action checks, without foreign record details. |
| Authorized terminal-state, idempotency or stock business conflict | 409 with the reviewed operation-specific safe code. |
| Invalid request representation | 422 through request validation; no writes. Framework validation may occur before dependency checks; do not promise one universal error ordering. |
| Recognized transient transaction failure | Proposed 503 with safe transaction_retry_required code; no automatic retry. Final adapter contract must distinguish this from a business 409. |
| Verifier/identity-store temporarily unavailable | Fail closed with generic 503; never fall back to an internal demo actor. |
| Invalid server configuration, fresh-session/programming bug, corrupt evidence or unexplained DB failure | Fail closed with generic 500 and private diagnostics; do not relabel as a business conflict or transient outage. |

For valid-shaped requests, identity and action checks precede target/replay evidence
disclosure. Preserve internal global-ID integrity checks, but translate them without
disclosing foreign links. Logs may carry a safe correlation ID and classified code;
never log authorization credentials, passwords or raw sensitive database exceptions.

## 9. Browser and deployment gate

CORS is a browser access policy, not server authorization; non-browser callers
still require all identity/action checks. Keep explicit allowed origins.

If bearer transport is accepted, coordinate the explicit Authorization header
allowlist and frontend behavior, then verify actual preflights and requests. Do not
assume current Content-Type-only configuration supports it. If cookie transport is
accepted, separately approve credentialed CORS, cookie properties and CSRF protection.
No CORS, frontend or authentication settings change in this task.

Every mutating route, including existing restaurant create/update/delete, must be
covered before public rollout. Reads and reports cannot be declared safe for public
exposure until the separate privacy decision is resolved. Local demonstration
success does not establish deployed security or complete this milestone gate.

## 10. Future verification and implementation sequence

After remaining provisioning/action/verification decisions are accepted, implement
one bounded boundary slice at a time. Start with explicit action-policy tests, then the verified
identity lookup/session seam. Add one public operation only after those gates pass.
Do not skip existing restaurant mutations in the rollout audit.

Future acceptance checks must cover:

- Missing/malformed/expired/tampered credentials and wrong issuer/audience when
  applicable; extractor-only acceptance must fail.
- Unmapped identities, spoofed actor/role IDs, unknown roles, inactive Users and
  cross-restaurant paths/children, with non-enumerating errors.
- User deactivation, role change or restaurant reassignment between boundary
  lookup and writer lock acquisition; stale context must not authorize a write.
- Role/membership revocation on retries; mapping disable/remap and in-flight races
  under the separately approved identity lifecycle contract.
- Same-key matching replay, changed-input/different-actor conflicts and lost-response
  retries without duplicate evidence or stock changes.
- Closed lookup Session followed by a fresh writer Session, one owned transaction,
  rollback on failure and no write/evidence disclosure after failed authorization.
- Completion/cancellation race invariants and inventory preservation using the
  existing PostgreSQL tests, supplemented with future HTTP boundary tests.
- Provider/store outage, safe error translation, no credential logging, and no
  operational agent write path.
- Every existing/new mutation gated; shortage preview still creates no records.
- Selected browser transport, explicit trusted origins, preflight and real request
  behavior; server-side denial remains effective outside a browser.

**Single recommended next task:** design and obtain team approval for the Cognito
identity-to-User provisioning and linkage lifecycle, including disable/remap rules.
Public action, token-verification and deployment boundaries remain separate gates;
provider approval alone does not authorize implementation or public writes.

## Repository evidence

- [User identity fields](../backend/app/models/user.py)
- [Current API registration and CORS](../backend/app/main.py)
- [Existing restaurant mutations](../backend/app/api/restaurants.py)
- [Current Session dependency](../backend/app/api/dependencies.py)
- [Read-only shortage preview](../backend/app/api/inventory_shortage.py)
- [Completion transaction](../backend/app/services/order_completion.py)
- [Cancellation transaction](../backend/app/services/order_cancellation.py)
- [Cancellation execution PostgreSQL checks](../backend/tests/test_order_cancellation_execution_postgres.py)
- [Stock design](inventory-stock-design.md)
- [Approved internal completion design](order-completion-design.md)
- [Inventory integration review](inventory-intelligence-review.md)
- [Existing deployment decision register](repository-review-2026-09-22.md)
- [Milestone navigation](milestone-roadmap.md)

## Official references

- [FastAPI security reference](https://fastapi.tiangolo.com/reference/security/): credential extraction and security declarations.
- [FastAPI authentication error status codes](https://fastapi.tiangolo.com/how-to/authentication-error-status-code/): current built-in 401 behavior.
- [SQLAlchemy Session transaction management](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html): autobegin and transaction ownership.
- [FastAPI CORS guidance](https://fastapi.tiangolo.com/tutorial/cors/): browser-origin and credential/header configuration.
- [HTTP semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html): 401/403/404 and error semantics.
- [Bearer-token usage, RFC 6750](https://www.rfc-editor.org/rfc/rfc6750.html): conditional bearer challenges and errors.
- [JWT security guidance, RFC 8725](https://www.rfc-editor.org/rfc/rfc8725.html): conditional JWT verification requirements.
- [OpenID Connect Core, section 5.7](https://openid.net/specs/openid-connect-core-1_0.html): issuer/subject identity stability for the future identity-verification design.
