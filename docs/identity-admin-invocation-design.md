# MVP authentication and administrative provisioning boundary

Status: **High-level architecture approved by the team. Administrator enrollment
and concrete operational controls will be finalized when Cognito implementation begins.**
Source checkpoint: `563bcfb`, followed by the team's revised MVP direction.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar. Retain the roadmap's M3
inventory designation alongside the team's M2A working label.

This revision supersedes the mandatory administrative mechanism proposed in the
previous version. It changes no application code, schema or existing transaction
contract, and it does not authorize Cognito implementation or AWS resource creation.

## 1. Approved architecture

- Amazon Cognito is the authentication provider and manages external identity.
- Cognito identities map to existing PostgreSQL User records.
- PostgreSQL remains authoritative for restaurant membership, roles and authorization.
- Future provisioning is restricted to authorized administrators and must be auditable.
- Identity association must be verified against trusted records. Email or name
  matching alone is insufficient.
- Public write endpoints remain blocked for rollout until authentication and
  authorization are implemented, verified and approved. Existing unauthenticated
  restaurant mutations still require that enforcement; this document does not add it.

These decisions do not create an application administrator role, enroll a teammate
as an administrator or make any current caller authenticated.

## 2. MVP provisioning requirements for the later Cognito task

Before enabling provisioning, establish an appropriately restricted administrative
entry point and a way to verify the authorized operator. Administrator enrollment,
permission scope and the practical verification mechanism belong to the Cognito
implementation task. No dedicated host or approval platform is selected here.
Do not assign Sushant or another teammate as a production administrator by default.

For the existing create-only identity foundation:

1. Select the existing PostgreSQL User deliberately and verify the exact Cognito
   issuer/subject association using trusted onboarding or administrative records.
   Do not infer that association solely from email, name or a client assertion.
2. Read the User's restaurant membership, role and activity from PostgreSQL and
   verify them against the intended approved account context. Linking does not
   create User records, assign or promote roles, change membership or activate User.
3. Preserve the approved immutable one-to-one identity mapping, including disabled
   links. A new link is disabled at lifecycle version 1; activation is separate.
4. Reject identity/User conflicts without reassignment. Accepted same-triple
   duplicates preserve the existing link. Matching retries preserve original input
   and evidence while rechecking the caller's eligibility under the eventual
   administrative policy. No automatic activation or second application of a command.
5. Record who performed the action, its target, reason, reference, time and outcome
   using durable evidence. Successful changes and their evidence remain atomic.
   Audit references are data, not proof of administrator identity or authorization.

Concrete administrator verification is still needed before the future provisioning
entry point is enabled. It is **not** a prerequisite for continuing trusted internal
order or inventory development in Milestone #2A.

## 3. Client input and audit boundaries

Never treat request-supplied operator identity, restaurant membership, role,
authorization flags, approval claims, decoded identity claims or identity association
as authoritative. Validate input, establish the trusted administrative context, and
use PostgreSQL for local permissions when provisioning is implemented.

Do not store or print passwords, API keys, bearer tokens or provider credentials in
event fields, references, errors or logs. Existing persistence and representation
checks alone do not implement authentication or an administrative access boundary.

Rejected or rolled-back operations leave application records unchanged. A lost
response or uncertain commit outcome may follow success: inspect or retry the
original command through an authorized path, never assume rollback or delete its
evidence. Wrong-target links remain disabled and reserved; do not silently remap
or erase them. The later Cognito task must define a practical correction process
within the existing immutable-link policy, without requiring production recovery
infrastructure for this milestone.

## 4. Optional production hardening — not MVP prerequisites

The following earlier proposals are deferred options for a later production review:

- A dedicated restricted SSH administrative host.
- Forced-command SSH accounts and additional host isolation.
- A GitHub-based two-person approval workflow.
- Time-limited administrative approvals, including the proposed 24-hour policy
  and approval-to-fingerprint binding.
- Immutable administrative approval manifests.
- A separate production verification journal, advanced audit retention/access
  controls, and production-grade recovery infrastructure.

None is required or implemented for the current capstone/MVP. Their removal as
administrative prerequisites does not weaken existing request fingerprints,
durable business evidence, idempotency, locking, rollback or inventory invariants.
The existing create schemas and fingerprint helper are unchanged; they represent
input and evidence comparison, not a required 24-hour administrative approval scheme.

## 5. Milestone #2A and internal order cancellation

Authentication and provisioning work **must not block Milestone #2A**.
Continue internal order and inventory services using the existing trusted internal
actor context. That context is not HTTP authentication and must not become a public
client-controlled actor identifier.

The internal `record_order_cancellation(session, restaurant_id,
cancelled_by_user_id, request)` implementation is already present:

- Only a consistent open order may transition to cancelled; an empty order is allowed.
- An active same-restaurant owner or manager is checked on execution and retry.
- The service owns a fresh PostgreSQL READ COMMITTED transaction and locks the Order
  compatibly with completion so both transitions cannot win.
- Cancellation evidence and the status transition commit atomically. Matching retry
  returns the original result; changed input conflicts; corrupt state fails safely.
- Order lines, prices and attribution are preserved. Cancellation never changes
  inventory, restores ingredients or reverses order consumption.

No Cognito dependency, public cancellation endpoint, completed-order cancellation,
stock restoration or AWS setup belongs in this internal execution slice. Existing
execution, schema, model, migration and PostgreSQL concurrency tests remain intact.
Inspection and database-free checks do not establish a new PostgreSQL race-test run.

The current internal execution task is implemented, not waiting on administrator
choices. Continue its verification using the existing tests; any runtime rerun must
respect the authorized isolated-database boundary. Do not duplicate the service or
invent additional cancellation scope because public authentication is unfinished.

## Repository evidence

- [Approved provider and public-write boundary](order-inventory-write-authorization.md)
- [Linkage policies and historical planning](cognito-user-linkage-design.md)
- [Current PostgreSQL User authority](../backend/app/models/user.py)
- [Identity create representations](../backend/app/schemas/user_identity.py)
- [Existing create fingerprint/evidence helper](../backend/app/services/user_identity_create.py)
- [Internal cancellation execution](../backend/app/services/order_cancellation.py)
- [Cancellation SQL and locking](../backend/app/repositories/order_cancellation.py)
- [Database-free cancellation execution tests](../backend/tests/test_order_cancellation_execution.py)
- [Isolated PostgreSQL cancellation and completion race tests](../backend/tests/test_order_cancellation_execution_postgres.py)
- [Current roadmap navigation](milestone-roadmap.md)
