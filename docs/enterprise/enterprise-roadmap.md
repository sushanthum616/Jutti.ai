# Prioritized enterprise roadmap

Status PROPOSED after discovery and Astra architecture review. This is a gated
sequence, not an approved implementation order or time estimate. The capstone
remains an interim delivery. The original project milestones are preserved in
[their historical roadmap](../milestone-roadmap.md).

## Priorities and sequence

| Priority | Gate | Customer result | Dependencies |
| --- | --- | --- | --- |
| P0 | M0 discovery and scope | Team agrees actual product and evidence gaps | This audit and Astra review |
| P0 | **M1 Authenticated two-restaurant operational read pilot** | Invited managers see only their own approved operational facts | Current Cognito/DB foundation and safe startup review |
| P1 | M2 Membership/onboarding and one complete stock workflow | A supported customer setup and receipt-to-history task | M1; organization/identity ADR; user/role decisions |
| P1 | M3 One governed POS connector and durable sync | Trustworthy imported order history with visible sync health | M1; provider terms, source identity/mapping, job and replay contracts |
| P2 | M4 Evaluated next-day forecast and grounded assistant | Manager can inspect one eligible forecast and ask authorized questions | M1, governed history/model gate; request-scoped agent tools |
| P1/P2 | M5 Commercial beta operating and billing gate | Customer pays for a supported, recoverable product | Completed chosen workflow, privacy/support, entitlements and deployment acceptance |
| P3 | M6 Multi-location intelligence and scale | Group owners manage granted locations reliably | Membership model, semantic reporting definitions and measured workloads |
| P4 | M7 Validated expansion | Extra vendors/invoices/workforce/advanced optimization | Customer evidence and sustainable support/economics |

Observability, secrets, privacy and recovery are cross-cutting gates. Minimal
diagnosis belongs in M1, and real customer data requires backup/incident readiness
before M2/M3 hosting. M5 completes operating evidence; it does not postpone all
security/operations until billing.

## Exactly one recommended next engineering milestone

### M1 — Authenticated two-restaurant operational read pilot

**Goal and customer value.** Two independent managers sign in and inspect their
own stock/history and the smallest agreed sales/order facts without exposing
another restaurant or an unprotected legacy capability.

**Scope.** Inventory every path/method in every supported startup profile.
Define a safe default/launch configuration that cannot accidentally register
legacy unauthenticated routes. Reuse current Cognito runtime, PostgreSQL membership,
low-stock/history services and session conventions. Protect only the minimum
dashboard/order/ingredient reads required by the selected UI, coordinated with
Samir's PR #169. Keep the standalone unscoped assistant outside this pilot surface.

**Owner.** Sushant leads API/runtime and verification. Samir owns account-driven UI
and cleanup. Ronish reviews agent separation/access requirements. Swagat validates
data meaning and test fixtures. No organization schema redesign is needed just
to prove the current two-user/two-restaurant boundary.

**Dependencies.** Explicitly confirmed two demo identities and restaurant
associations for live acceptance, permitted local test database, approved
read-surface list, compatible frontend PR, and separately reviewed configuration.
Controlled authorization tests can proceed before the second live sign-in.
Harbor linking remains deferred at the user's request until confirmation.

**Security implications.** Cover the default exported app and configured factory,
not only a new safe factory. Deny access before foreign-resource reads, preserve
current DB authority and role revocation, and avoid token leakage. Define the token lifetime and provider-versus-local
revocation window, including DB deactivation and long-running work. Legacy routes
must not be reachable through the advertised pilot deployment.

**Tests.** Missing/expired/wrong-purpose tokens; provider/DB outage; owner/manager/
staff; disabled identity or user; membership/role changes after sign-in; foreign
IDs including existent/absent records; concurrent users; stale UI results;
supported-startup route inventory and CORS; exact report parity.

**Acceptance and demo.** Run one documented supported startup, sign in as each
manager in separate sessions, show disjoint facts and denied cross-access, sign
out and verify old data disappears. Compare each result to its intended test
records and record commit/configuration/dataset. Ensure unsecured graph ingress
and legacy write methods are absent/denied through the pilot surface.

**Risks.** Old anonymous dashboard adapters, duplicate route registration, stale
workspace caches, unmerged frontend assumptions and dependence on local operator
profiles. The newly observed frontend failures must be diagnosed for a repeatable
gate. Do not broaden into write/business rewrites.

**Definition of done.** Route/profile tests and relevant PostgreSQL/contract/E2E
checks pass, two-account live evidence exists, supported runbook is reproducible,
Astra approves bounded scope, and the team reviews the branch. This proves a
read pilot. It does not itself approve public deployment or paid access.

Do not start M1 implementation until the user approves its concrete plan after
this audit. This discovery branch contains documents only.

## Following gates for planning

| Gate | Scope and customer value | Owner | Security and tests | Demo / definition of done / primary risk |
| --- | --- | --- | --- | --- |
| M2 | Decide org/principal/membership evolution, trusted invitation/setup, one receipt/history workflow using existing transaction services | Sushant + Samir | Audited role delegation, additive retained-release migration/rollback, command retry/race tests | Manager receives stock and sees exact durable evidence. Risk is scope/identity cardinality redesign. |
| M3 | One POS consent/location binding, source/version mapping, governed import and minimal durable worker | Sushant, Swagat reviews meaning | Signature/secret handling, tenant/job isolation, paginated retry, duplicate/late/refund semantics, reconciliation | A source order appears once, sync failure is visible, repeat preserves totals. Risk is double deduction or misread business dates. |
| M4 | One item, next-day target and authorized forecast read; one scoped assistant tool then eligible forecast tool | Swagat ML, Ronish AI, Sushant contract, Samir UI | Time-aware baseline/evaluation, immutable lineage, freshness/refusal, prompt injection, retrieval/citation/tenant concurrency, latency/cost budget | Manager sees source/cutoff and evidence for a supported answer. DoD includes real withheld evaluation and unavailable behavior. Risk is insufficient permitted history. |
| M5 | Supported hosted beta, subscription/entitlement boundary, small support diagnostics, retention/export/deletion and repeatable recovery | Sushant ops, Samir account UX, team pricing | Signed/replayed billing events, privilege isolation, artifact scans/SBOM, staged migration, backup/restore and incident drill | Approved beta customer completes chosen task after a recovery drill. Risk is unsupported service/economics promise. |
| M6 | Scoped organization rollups, location switcher, delegated access and representative high-volume reports | Sushant + Samir, Swagat metrics | Tenant-aware aggregation/cache/export/jobs, currencies/timezones, query/load tests and measured RPO/RTO | Group manager sees only granted locations and stable reporting under load. Risk is misleading totals or noisy-neighbor load. |
| M7 | Extra providers/invoice automation/suppliers/labor context and advanced recommendations | Owner assigned per validated need | License/provider/data/permission review, integration reliability and outcome measures | Customer-validated measurable benefit with sustainable cost. Risk is feature sprawl. |

Each gate requires a scoped acceptance document before implementation and a
recorded answer to “would we charge a real restaurant for this supported scope?”

## Build, buy and avoid

Build restaurant data meaning, audit-safe operational workflows and understandable
decision UX. Integrate POS/accounting/workforce identity and payment providers.
Evaluate managed database/queue/email/billing services as actual needs arise.
Avoid a second auth framework, accounting/payroll replacement, default
microservices, Kubernetes, Kafka, event sourcing everywhere or a broad ML platform
without workload evidence.

## Decisions before assigning dates

Confirm commercial pilot sponsor, team capacity, first provider/location,
customer-data rights, support hours, hosting budget and paid-release scope.
Separate capstone demo fixtures from customer production data. Current-day
forecasts require eligible recent history and evaluation, not a calendar promise.

## Astra corrections incorporated

The safe launch path, all-profile route tests, DB authority, organization design
boundary, agent ingress separation, early operability, POS reconciliation,
forecast evidence gate and license/pricing caveats are incorporated above.
See [review record](astra-review.md).
