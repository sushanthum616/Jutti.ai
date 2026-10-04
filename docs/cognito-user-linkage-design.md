# Cognito identity-to-User provisioning and lifecycle design

Status: **Proposed linkage/lifecycle design; pending team approval.**
Amazon Cognito is already the team-approved authentication provider.
Source checkpoint: `ee6ac6c` after the authorization design PR was merged.
Milestone: **#2A - Inventory Intelligence**; project stage: **Week 5**.
Retain the roadmap's M3 inventory designation alongside the M2A working label.
This document changes neither milestone scope nor feature order.

## 1. Purpose and current state

Define how a verified Cognito identity will map to an existing PostgreSQL User
without changing restaurant scope, role authority, order cancellation, completion
or inventory transaction invariants.

The current User model has no external identity linkage. There is no provisioning
interface, token verifier or HTTP authentication dependency. Internal operational
writers accept trusted local IDs and recheck active owner/manager eligibility
under a User SHARE lock. That check is authorization, not authentication.

This proposal is documentation only. It creates no AWS resource, identity record,
model, migration, dependency, endpoint or database change. Public-write rollout
remains blocked until authentication and authorization are implemented, tested and
approved, including coverage of existing unauthenticated restaurant mutations.

## 2. Approved boundary and proposed first slice

Approved architecture:

- Cognito handles authentication and managed user identity.
- Cognito identities map to existing PostgreSQL Users.
- PostgreSQL retains roles, restaurant membership and authorization rules.

Proposed first linkage slice:

- One immutable external identity per User; one User per external identity.
- Explicit trusted provisioning only; no automatic User creation or role promotion.
- Local disable and explicitly approved same-link activation/reactivation.
- Durable append-only lifecycle evidence and repeat-safe administrative commands.
- No identity replacement, reassignment, pool migration or self-service account
  linking. These require a later recovery design if needed.

These cardinality, lifecycle and administrative policies remain proposals. Provider
approval alone did not approve them. They do not create a new application-admin role.

## 3. Identity key and source of authority

Use the exact verified pair `(issuer, subject)` from accepted Cognito credentials.
Pin the permitted issuer to the separately approved environment/pool configuration;
do not accept an arbitrary issuer or fetch keys from a caller-controlled location.
The verifier contract, accepted API token type and recipient checks are later work.
A credential extractor or unverified JWT decode cannot establish identity.

Cognito `sub` is stable within its user pool. The issuer identifies the identity
namespace; subject alone is insufficient. A different pool/issuer is a different
identity namespace. Do not infer account continuity from a matching email after
account deletion/recreation or pool replacement.

Treat issuer and subject as opaque, exact, case-sensitive values. Do not lowercase,
trim into another identity, use an email alias as the key or accept username/email
matching as proof. Email may change or be reused. Federated-account linking inside
Cognito is separate privileged provider work, outside this proposal.

Local User ID, role, active state and restaurant membership come from PostgreSQL.
Cognito groups, token role claims, email, request bodies and custom identity headers
cannot create or override those permissions. Do not store role, restaurant ID or
email on the link as duplicate authorization authority.

## 4. Proposed persistence requirements - not implemented

Recommend a separate logical identity-link record rather than adding provider
credentials to User. Exact model/DDL and lengths need review before implementation.

| Link field | Proposed requirement |
| --- | --- |
| id | Stable primary key. |
| user_id | Required FK to users.id, deletion restricted; one link per User. |
| issuer, subject | Required exact identity key; immutable after creation. |
| state | Required constrained active/disabled value; default disabled. |
| version | Required positive lifecycle version; initial version 1. Advances for an applied link transition or coordinated User/link offboarding change. |
| created_at, updated_at | Required timezone-aware database-generated timestamps; updated_at changes for an applied lifecycle change, including User-only offboarding. |

Database uniqueness must cover `(issuer, subject)` and `user_id` across all records,
including disabled links. Do not use partial active-only uniqueness: a disabled
identity must not become available for reassignment. Empty identity values and
invalid states/versions must be rejected. No password, token, client secret or
refresh credential belongs in these records.

A second logical append-only lifecycle-evidence record is needed because mutable
state/timestamps cannot preserve who approved earlier disable/reactivate decisions.
Minimum evidence:

- Event ID and link FK, with deletion restricted.
- Unique administrative command reference across lifecycle events.
- Action, explicit outcome (`applied` or `no_change`), prior/resulting link state
  and expected/resulting lifecycle version. Applied creation has no prior link state;
  it produces disabled version 1.
- Prior/resulting User.is_active for coordinated offboarding. Successful receipts
  also retain the observed User/link state needed to describe their outcome.
- Trusted operator identity/reference, team approval reference and bounded reason.
- Database-generated timezone-aware occurrence time.

Stored evidence must permit comparison of the original command input, including
operator, action, link target, expected version, approval and reason. Link identity
is immutable; creation evidence must retain the original identity/User target.
A command reference is not a credential. Never store bearer credentials in audit
fields. Applied lifecycle changes and their evidence commit atomically: no applied
event without its change and no change without evidence. Accepted no-change
commands reserve their command reference/input in an explicit no_change receipt,
without advancing version or claiming a transition. Existing business evidence
remains unchanged.

No ORM models, constraints, migrations or audit records are created by this task.
The exact schema, input representation and immutable-evidence enforcement must
be approved and tested before implementing this persistence proposal.

## 5. Trusted provisioning ownership

Propose a designated Backend / Database Engineer operating a separately reviewed,
restricted administrative runbook under explicit team authorization. The team must
name authorized operators and approve how their identity and approval are verified.
This is process ownership, not a new PostgreSQL User.role value or public endpoint.

The future routine may link only a deliberately selected existing User to an
independently verified approved Cognito identity. A request's email or assertion
of an operator ID is insufficient. No first-login auto-provisioning, demo fallback,
self-signup promotion or arbitrary SQL bypass is part of this design.

Provisioning must not create, activate, promote, reassign or delete User records.
User account provisioning and restaurant-administration permissions remain separate
approved operations. An owner/manager User cannot infer identity-administration
permission from current stock/order eligibility.

## 6. Provisioning and lifecycle command outcomes

Use a fresh administrative transaction, separate from request lookup and domain
writer sessions. Operations touching User and link lock in **User then link** order.
Lock multiple records in stable ID order if a later approved operation needs them.
Do not call an operational writer through this already-started transaction.

| Command | Proposed behavior |
| --- | --- |
| Create link | Validate operator/approval, existing User and exact identity; atomically create disabled version 1 and creation event. Activation is a separate explicit command. |
| Duplicate create, same immutable triple | Return existing link and its current state; record a no_change receipt for a new accepted command. Preserve creation evidence/version. A disabled link stays disabled. |
| Identity already linked to another User | Conflict; no reassignment or disclosure to an unauthorized caller. |
| User already linked to another identity | Conflict, including when either link is disabled. |
| Activate/reactivate | Require fresh explicit approval, same immutable link, expected current disabled version and currently active User. Commit active state, next version and event together. Never activate/promote User implicitly. |
| Disable link | Require approved command and expected current active version; atomically disable, advance version and record evidence. Does not deactivate User by itself. |
| Already desired state under a new command | After expected-version validation, record a no_change receipt reserving input/reference; report observed state without a transition or version advance. |
| Coordinated offboard | Lock User then link; validate expected lifecycle version; deactivate User and disable link. If either changes, advance lifecycle version and updated_at, recording both prior/resulting states in one applied event. If both already denied, record no_change. |
| Delete, remap or replace identity | Unsupported in the first slice; no update of issuer/subject/user_id or deletion of evidence. |

Unique constraints decide concurrent creation claims. If a transaction encounters
a constraint conflict, roll it back before rereading the committed winner in a
fresh transaction. Only the exact immutable triple is an existing-link outcome;
every other collision fails closed. No blind UPSERT may overwrite identity/state.
Concurrent transitions use the shared lock order and expected-version check.

For commands with existing operation evidence, authorize the operator again before
returning a result. Matching command input returns the original applied event or
no_change receipt plus current User/link state/version, explicitly separating past
result from current state. Same command reference with changed input conflicts,
including a different operator.
Replaying a successful old activation after a newer disable must never reactivate
the link. Lost-response retries create no extra event and make no second change.
A stale command without matching successful evidence conflicts and rolls back.

## 7. Request lookup and transaction isolation

Future authenticated request flow:

1. Validate an accepted Cognito API credential using the separately approved
   verifier contract before any identity mapping.
2. In one short-lived lookup query/transaction, resolve the exact active link and
   current active User. Verify unambiguous linkage and valid local scope.
3. Close that lookup Session. Pass only immutable context IDs to the domain layer,
   not ORM objects, token values or a claimed role.
4. Check requested restaurant scope; use a fresh Engine-bound mutation Session.
5. Existing writer owns its PostgreSQL READ COMMITTED transaction and User SHARE
   eligibility check before order/stock/replay evidence handling.

Missing/disabled/unmapped linkage fails closed. Malformed linkage or ambiguous
identity state is an integrity/configuration failure, never a demo-user fallback.
Reuse the parent document's proposed non-disclosing error categories; do not expose
link existence, foreign User IDs or administrative audit through public errors.

Keep auth lookup and mutation dependency sessions distinct. SQLAlchemy autobegin
means an auth query through the writer's Session violates fresh-session guards.
Do not weaken those guards or roll back unrelated work to hide that violation.

## 8. Disable, revocation and in-flight requests

**Proposed admission-snapshot boundary; requires explicit team acceptance before
public writes.** A link is checked during lookup, not locked by today's writers.

- A disable committed before a subsequent lookup snapshot denies that lookup.
- A request that already resolved an active link may still reach the writer after
  link-only disable commits. Today's writer checks User, not the future link.
- Link-only disabling does not invalidate all already-resolved request context.
  Stronger per-link transactional checks require a separate writer-seam design if
  the team rejects this boundary; do not pretend those checks already exist.

For offboarding requiring the stronger available local cutoff, propose an approved
administrative transaction that **deactivates User and disables the link together**,
with User-then-link locking and atomic lifecycle evidence. This distinct command
records prior/resulting User.is_active and link state. If User is active and the
link already disabled, User deactivation still advances lifecycle version and
updated_at with one applied event. Both-already-denied is a no_change receipt with
unchanged version. An already-disabled link does not imply prior User deactivation.
Replaying an old offboard command returns historical evidence plus current states;
it never reapplies deactivation after a newer explicitly approved account decision.

Existing writers deny new or retry execution if the deactivation commits before
their User lock/check. Writers already holding the User SHARE lock may finish;
deactivation waits for that boundary. Do not promise interruption of a committed
or in-flight transaction. Role or restaurant changes before the writer's lock/check
must also be revalidated; cached context cannot override current membership.

Cognito-side disable/revocation is a separate layer. AWS documents that revoked
JWTs can still pass a library's offline signature/expiry checks. Cognito-only
AdminDisableUser therefore does not prove immediate API revocation under such a
verifier. Token lifetime, provider status checking or app-side revocation policy
remain unresolved verifier-design decisions; no network status check is added here.

Local reactivation can make otherwise-valid existing credentials usable again.
Do not use it as account-compromise recovery or assume a new login/token is forced.
Reactivation after compromise or provider-side disable requires the separately
approved credential recovery/revocation policy. Neither link reactivation nor
Cognito reenable automatically reactivates a PostgreSQL User or restores its role.

## 9. Inventory, retry and attribution invariants

Link changes alone create no order, cancellation, inventory operation or movement.
They neither restore stock nor reverse order consumption. User IDs in all existing
completion/cancellation/stock attribution and request fingerprints remain unchanged.

Every public operational retry must repeat credential and local-link checks,
followed by the writer's current User eligibility check. Original saved attribution
is preserved. A different identity/User must not adopt an old actor's matching
retry merely because that actor lost access. Account replacement/pool migration
must not repoint durable business evidence to a different actor.

## 10. Future acceptance checks

These tests are planned, not executed by this documentation task:

- Correct exact issuer/subject mapping; email changes/reuse and same-subject foreign
  issuers never auto-link. Caller identity/role fields cannot override trusted context.
- Missing/disabled link, inactive User, unknown role and wrong restaurant denied
  before target/replay disclosure; approved reads follow their later access policy.
- Concurrent same-triple provisioning produces one disabled link and one applied
  creation event; separate accepted duplicate commands have no_change receipts.
  Conflicting identity/User claims fail without partial records.
- Duplicate provisioning of a disabled link never activates it. No-change receipts
  reserve command references; changed-input reuse conflicts without a transition.
- Explicit activate/disable/reactivate transitions, expected versions, invalid
  operator/approval, conflicting command replay and lost-response replay.
- Old activation replay after later disable returns historical evidence/current
  disabled state without reversing the newer decision.
- Rollback after state or audit insertion failure leaves both unchanged.
- Lookup-vs-disable in both directions proves the documented snapshot boundary;
  no stronger revocation is inferred from successful lookup tests.
- Coordinated offboarding including already-disabled links: correct prior/resulting
  User/link evidence and lifecycle-version advance for User-only changes; both-denied
  no_change receipts; old-command replay never overrides later decisions. Atomic
  User/link/audit rollback and User-lock ordering against an in-flight writer.
- User deactivation, role/restaurant change after lookup but before writer lock;
  authorized matching domain retries still recheck current eligibility.
- Existing cancellation/completion races, rollback and stock preservation remain
  intact; fresh lookup/writer Session separation is verified.
- Credentials and provider errors never appear in public responses, audit or logs;
  offline JWT verification does not claim provider-revocation awareness.

## 11. Required decisions and next task

Before persistence implementation, accept or revise the proposed one-to-one
cardinality, immutable/no-replacement policy, administrative authority, lifecycle
evidence and replay rules, and admission-snapshot/offboarding semantics. Confirm
how compromise recovery and provider revocation will be handled before public use.

**Single recommended next task:** team review and approval of this linkage/lifecycle
proposal. Once approved, separately plan the smallest persistence foundation with
models, migration parity and isolated PostgreSQL tests. No schema implementation
or AWS setup is authorized by this document.

## Repository evidence

- [Approved provider and authorization boundary](order-inventory-write-authorization.md)
- [Current User model](../backend/app/models/user.py)
- [Shared User SHARE lock](../backend/app/repositories/inventory_opening.py)
- [Current cancellation transaction](../backend/app/services/order_cancellation.py)
- [Current completion transaction](../backend/app/services/order_completion.py)
- [Actor eligibility on initial execution and retry](../backend/tests/test_order_cancellation_execution_postgres.py)
- [Current Session dependency](../backend/app/api/dependencies.py)
- [Existing restaurant mutations](../backend/app/api/restaurants.py)
- [Milestone navigation](milestone-roadmap.md)

## Official references

- [Cognito user attributes](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-attributes.html): stable per-pool subject and mutable attributes/aliases.
- [Cognito issuer endpoints](https://docs.aws.amazon.com/cognito/latest/developerguide/federation-endpoints.html): configured issuer namespace.
- [OpenID Connect Core, section 5.7](https://openid.net/specs/openid-connect-core-1_0.html): issuer/subject identity stability; email is not a stable identity key.
- [Cognito JWT verification](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html): credential verification and token purpose.
- [Cognito token revocation](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html): limits of offline JWT revocation detection.
- [AdminDisableUser](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminDisableUser.html): provider-side disable behavior.
- [Managing Cognito users](https://docs.aws.amazon.com/cognito/latest/developerguide/how-to-manage-user-accounts.html): disable/reenable and session effects.
