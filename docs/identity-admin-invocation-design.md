# Internal identity-create administrative invocation design

Status: **Proposed invocation contract; operational decisions pending team approval.**
Source checkpoint: `6c9d78d` (identity-create evidence helper merged).
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Retain the roadmap's M3
inventory designation alongside the team's M2A working label.

## 1. Purpose and scope

Define the trust boundary required before a future internal command may create a
Cognito identity link for an existing PostgreSQL User. This document implements
nothing and approves no operator, verifier, invocation mechanism or write access.

Scope is **create a disabled link only**, including accepted duplicates and
matching retries. Activation, disabling, offboarding, identity replacement, User
creation or promotion, HTTP authentication and public endpoints remain separate.
No AWS resources, dependencies, schema changes or database writes are required by
this documentation task. Public-write rollout remains blocked until authentication
and authorization are implemented, tested and approved.

## 2. Approved policies and actual implementation

The team has approved Cognito as the authentication provider and the linkage and
lifecycle policies in the earlier design. Preserve these decisions:

- Cognito handles authentication and managed identity. PostgreSQL remains the
  authority for User roles, restaurant membership and local authorization.
- An exact, immutable `(issuer, subject)` maps to one existing User, and each User
  has at most one link, including disabled links. No email-based auto-linking,
  reassignment, self-provisioning or role promotion.
- New links are disabled at lifecycle version 1. Creating a duplicate never
  implicitly activates or changes the existing link.
- Applied changes and accepted no-change receipts require durable, atomic evidence.
  Matching retries preserve original input and recheck administrative eligibility.

Current source contains link/event models, the `b73e96a4812f` migration, create
request/receipt/snapshot schemas, and pure fingerprint/evidence comparison helpers.
It does **not** contain a database-backed identity-create service, approved operator
configuration, executable administrative runbook, operator/approval verifier or
independent Cognito identity verifier.

The older [linkage design](cognito-user-linkage-design.md) header, persistence status
and next-task paragraph are historical: team approval and merged persistence have
superseded them. Its unresolved provisioning-ownership decisions remain relevant.
The protected local backend-progress tracker is also historical and is not changed
here. This addendum does not alter the milestone roadmap or earlier transaction
invariants.

## 3. Separate administrative authority from audit input

Identity administration is separate from operational `owner`/`manager` eligibility.
Neither role, an active User, repository access nor an arbitrary operator string
proves permission to provision identities. The proposed process owner remains the
Backend / Database Engineer under explicit team authorization; process ownership
alone does not authorize an individual.

A future trusted composition must independently establish:

1. The operator's authenticated identity and current permission to run this exact
   administrative action in the intended environment.
2. The accepted approval for the exact command and deliberately selected existing
   User/identity target.
3. Independent provenance of the approved Cognito issuer/subject pair under an
   approved environment/pool configuration.

`operator_ref` and `approval_ref` are bounded audit references, not credentials or
verification results. A request-body role, `authorized=True`, caller-created
"verified" object, email assertion or untrusted caller-supplied callback cannot
establish this boundary. Trusted dependency injection may implement a reviewed
verifier later; the presence of an interface or Python object is not proof.

Do not put passwords, bearer tokens, client secrets or raw credentials in requests,
fingerprints, event fields, errors or logs. Actual credentials, if required by an
approved mechanism, must remain confined to that mechanism.

## 4. Proposed command-bound approval

Approval must bind the intended environment, action `create`, command UUID, exact
User ID, issuer, subject, verified operator reference, approval reference and reason.
It must agree with the fixed version-1 canonical fingerprint used by the merged
helper. Expected lifecycle version is explicitly null for create.

The fingerprint deliberately excludes the command UUID. Therefore approval must
bind **both UUID and fingerprint**, with exact original-field agreement; the hash
alone is neither approval, identity proof nor administrative authority. Environment
binding belongs to the approval/invocation boundary, not a change to the existing
fingerprint payload.

Avoid circular approval-reference generation: allocate a stable approval reference,
assemble the final immutable command input, compute its digest, then have the
approved mechanism attest to that reference, UUID, digest and exact target/input.
Reference allocation is not approval. Whether this uses a restricted runbook,
reviewed artifact or another mechanism remains a team decision; none is selected
or implemented here. Do not define the reference as the digest of a payload that
already contains the reference.

Every invocation, including a matching retry, rechecks current operator eligibility
and whether the original command-bound approval and identity provenance remain
acceptable under the approved freshness/revocation policy. It does not automatically
require live Cognito calls, fresh credentials or a new approval reference.

A retry keeps its original operator, approval reference and all other command input.
A changed approval reference or reason is changed input, not a matching retry. If
an old approval is no longer acceptable, deny invocation; do not bypass that gate
because saved success exists. How approval may be renewed without changing its
bound command, and which changes require a new command, must be explicitly agreed
before implementing such behavior.

## 5. Future invocation and transaction sequence

1. Validate the create input representation and exact audit text. Validation does
   not authenticate the operator, verify identity or prove approval.
2. Independently establish the three trust facts above and their environment/input
   binding through reviewed composition. Reject absent or failed verification.
3. Only after authorization, enter the future writer's fresh Engine-bound PostgreSQL
   READ COMMITTED transaction. Keep any verification/lookup Session separate; do
   not pass an already-started Session or perform external verification under locks.
4. Resolve and lock the existing User before its link, following the approved lock
   order. Do not create or alter User, role or restaurant membership.
5. Use existing immutable-link and original-evidence rules. A global command-key
   collision for another action is a command conflict before using the create-only
   helper. Malformed saved create evidence fails closed, not as a valid duplicate.
6. Atomically persist an applied disabled creation or an accepted no-change receipt.
   Matching old input returns the original receipt plus current User/link state,
   with no new event or lifecycle change. The pure helper alone cannot do this.
7. A uniqueness collision rolls back the entire attempt, including any provisional
   link. Reread the winner in a fresh transaction. For a new command, only the
   exact immutable triple qualifies as a duplicate; a same-command replay also
   requires the original operator, approval and all input to match. Never overwrite
   a conflicting link or audit event.

This sequence is a future contract, not an implemented service. It requires
approved invocation semantics before becoming callable. It does not grant public
HTTP access or promise interruption of an in-flight administrative transaction.
Admission timing, proof expiry and operator revocation during execution are pending
policy decisions, not guarantees of immediate revocation at commit.

## 6. Fail-closed outcomes and disclosure

Missing operator identity, permission, approval, environment binding or acceptable
identity provenance denies invocation before target/replay disclosure. A missing
verifier must not become a permissive fallback. Failed authorization must not reveal
whether a User, identity link or previous receipt exists.

After that gate, distinguish validated changed-input command conflicts from corrupt
saved evidence and ordinary target failures. Preserve sanitized errors and the
existing helper's `identity_input_invalid` / `identity_evidence_inconsistent` codes.
A final administrative error interface is not implemented or selected here.

Do not log complete requests, raw verifier failures or credentials. Rejected or
rolled-back attempts must leave application records unchanged. A failure after
commit, or an uncertain commit outcome, may leave a successful creation recorded.
Resolve it through reauthorized inspection/retry using the original command; do
not assume rollback or delete committed evidence. No stock movement, order
cancellation/completion or consumption reversal is part of this administrative
command.

## 7. Decisions required before execution implementation

All entries remain **pending**. No operator names, credentials or AWS configuration
are recorded by this document.

| Decision | Team must establish |
| --- | --- |
| Operators | Named authorized operators, stable audit-reference mapping, permission scope and removal process. No inferred owner/manager or developer access. |
| Invocation | Reviewed restricted entry point and trusted composition; who may execute it and how untrusted command data reaches it. |
| Operator proof | Independent authentication and current eligibility verification; proof validity, expiry, revocation and in-flight admission policy. |
| Approval | Authorized approver/process, command and environment binding, verification/storage mechanism, validity/revocation and retry policy. Decide whether separation of duties is required. |
| Identity provenance | Approved issuer/environment configuration, independent verification of the exact subject and its approval for the selected User; freshness and revocation requirements. Email alone is insufficient. |
| Evidence access | Administrative database/access policy protecting existing immutable linkage and retained evidence; persistence mappings alone do not enforce append-only history. |

Provider and lifecycle policy approval do not automatically approve these mechanics.
Record the team decisions and review their composition before implementing a
write-capable create service or executable administrative command.

## 8. Future verification and acceptance gate

These are planned checks, not tests run by this documentation task:

- Spoofed operator strings, roles, flags, forged contexts and untrusted callbacks
  fail before target or saved-evidence disclosure.
- Absent/failed verifiers and missing, expired, revoked or wrong-environment approval
  fail according to the approved policy, without fallback or partial writes.
- Approval matches UUID **and** digest/exact input; a new UUID with the same digest,
  different operator/target/reason or identity provenance mismatch is rejected.
- A matching lost-response retry is reauthorized using its original input and returns
  historical evidence plus current state, without new events or activation.
- Changed input, a globally reused key for another action, corrupt evidence, conflicting
  identity/User claims and invalid targets fail safely without evidence corruption.
- Concurrent same-triple creation, conflicting claims, audit insertion failure and
  uniqueness recovery verify atomic rollback and the approved User-before-link order.
- Verification Sessions remain separate from the writer; approved proof expiry and
  revocation/admission races are tested without claiming stronger guarantees.
- User roles/membership, existing business attribution, all inventory quantities
  and movements remain unchanged. Public operational writes remain gated.

Current schema, helper and persistence tests establish only their respective layers.
They do not verify this proposed trusted invocation boundary. No backend test rerun
is needed for adding this document; perform document/link review and Astra review.

**Single next task:** team approval of the pending administrative decisions above.
Then separately plan the smallest internal create execution slice and its isolated
PostgreSQL verification. No activation, public endpoint or AWS setup is implied.

## Repository evidence

- [Approved provider and public-write boundary](order-inventory-write-authorization.md)
- [Approved linkage/lifecycle policies and historical planning](cognito-user-linkage-design.md)
- [Create representations](../backend/app/schemas/user_identity.py)
- [Pure fingerprint and original-evidence comparison](../backend/app/services/user_identity_create.py)
- [Identity link mapping](../backend/app/models/user_identity_link.py)
- [Lifecycle evidence mapping](../backend/app/models/user_identity_event.py)
- [Identity persistence migration](../backend/alembic/versions/b73e96a4812f_add_user_identity_links.py)
- [Current roadmap navigation](milestone-roadmap.md)
