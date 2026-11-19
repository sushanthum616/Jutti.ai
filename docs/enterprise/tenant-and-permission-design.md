# Tenant, identity and permission proposal

Status DESIGNED for review. No membership schema, role or production authority is
created by this document.

## Current boundary

Cognito authenticates an issuer/subject. PostgreSQL links that identity to one
User with one restaurant_id, role and active flag. Active owner/manager users may
read their own protected low-stock and movement-history reports. Staff can
resolve account context and is denied those reports. Older APIs have independent
gaps. No organization or location membership table exists.
[Current user model](../../backend/app/models/user.py) ·
[Identity links](../../backend/app/models/user_identity_link.py) ·
[Current authorization](../../backend/app/api/inventory_low_stock.py)

## Evolutionary target

```mermaid
flowchart TD
  O[Organization as customer tenant] --> L[Restaurant locations]
  P[Application principal linked to Cognito] --> M[Memberships with status and scope]
  M --> O
  M --> L
  M --> R[Roles and action permissions]
  L --> D[Operational records]
```

Decide whether a principal may belong to multiple organizations, what location
ownership changes mean, and who may invite members. Preserve existing verified
issuer/subject associations. A future membership migration can retain location
IDs and domain services while separating identity from authorization.
A candidate backfill creates one organization per existing independent restaurant,
then adds memberships for existing users after ownership review. Do not guess
which restaurants belong to the same customer from matching names or emails.

Evaluate a shared PostgreSQL schema and explicit tenant/location predicates first.
Composite keys and, after a tested decision, RLS may add defense in depth. RLS needs
a non-owner application role, transaction-scoped context, pool reset behavior and
tests for policy bypass and maintenance roles. No current RLS is claimed.
[PostgreSQL row security](https://www.postgresql.org/docs/16/ddl-rowsecurity.html) ·
[AWS tenant isolation strategies](https://docs.aws.amazon.com/whitepapers/latest/saas-tenant-isolation-strategies/saas-tenant-isolation-strategies.html)

## Candidate permissions

All cells below describe the proposed commercial target. Organization owner,
administrator, inventory manager, finance manager, analyst and support permissions
are pending role review. Current code's exact owner/manager/staff behavior remains
as described above.

| Action | Org owner | Org admin | Location manager | Inventory manager | Finance manager | Staff | Analyst | Support |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Select accessible location | All owned | Assigned scope | Assigned | Assigned | Assigned | Assigned | Assigned | Diagnostic grant only |
| View stock/history | Yes | Scoped | Scoped | Scoped | Optional explicit grant | Explicit task grant | Read grant | No default |
| Receive/adjust/waste stock | Scoped | Scoped | Scoped | Scoped | No default | Limited task grant | No | No default |
| Read financial reports | Yes | Explicit grant | Explicit grant | No default | Scoped | No | Read grant | No default |
| Manage members/roles | Yes | Delegated, bounded | No default | No | No | No | No | No default |
| Configure integrations | Yes | Explicit grant | Explicit grant | No | No | No | No | Approved diagnostic operation |
| Billing and plans | Yes | Billing delegation | No | No | No | No | No | Restricted billing diagnostics |
| Export tenant data | Explicit export permission | Explicit grant | Scoped | Scoped grant | Scoped grant | No | Scoped grant | No default |
| Delete organization | Verified owner with reviewed procedure | No default | No | No | No | No | No | No default |

Prevent privilege escalation by constraining which roles a delegating actor can
grant. Require recent sensitive-operation verification where selected by the
security design. Keep support access time-bounded, purpose-bound and audited.
Membership or entitlement cannot be created by user-controlled restaurant IDs,
claims, model prompts, billing redirects or agent output.

## Propagation and revocation

- Resolve current eligible membership for each authorized operation, including
  background execution and replay. Document snapshot semantics and revocation
  windows for long-running work.
- Scope cache keys by organization/location, permission context, resource version
  and relevant date/source generation. Remove old workspace state on account
  switch or sign-out.
- Pass tenant/location as trusted job metadata. Recheck authority before business
  effects, and bind job uniqueness/retries to that context.
- Apply the same boundary to document retrieval, exports, aggregates, evidence
  links, webhook bindings and support diagnostics.
- Constrain foreign relationships in the DB after auditing existing rows. Every
  query or route accepting a resource ID still checks its tenant ownership.
- Derive cross-location aggregate scope from the intersection of current granted
  locations. Missing or denied locations cannot silently widen the report.

## Required acceptance

Two organizations with two locations each, users with overlapping/limited grants,
role removal after sign-in, disabled identity, concurrent requests, guessed foreign
IDs, cache switching, exports/jobs and tenant-specific RAG must have explicit tests
as those features enter scope. A two-restaurant pilot alone does not verify this
future organization model.

The next engineering milestone reuses the present one-restaurant-per-user model
for a bounded pilot. The organization migration requires its own architecture
decision, additive upgrade plan, rollback/forward recovery strategy and approval.

Cognito logout/revocation does not automatically make an already issued token
fail offline verification immediately. Define provider/local revocation
coordination and short-lived-token policy with the security baseline. Current
DB eligibility rechecks remain a separate enforceable control.
[AWS token revocation](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)
