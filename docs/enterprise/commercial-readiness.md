# Commercial readiness scorecard

Assessed November 18, 2026 on main 29346fb. Status vocabulary is NOT STARTED,
DESIGNED, IMPLEMENTED, VERIFIED and PRODUCTION READY. VERIFIED is bounded to
the evidence in the same row. No category is marked PRODUCTION READY.

This is a gate-based scorecard rather than an estimated percentage. Domain
functionality, commercial workflow completeness and production reliability are
different dimensions. New proposals in this packet do not advance the baseline
implementation status. Explicitly labeled unmerged-branch rows are supplementary
assets and are not part of main.

| Category/capability | Current status | Evidence | Gap before commercial acceptance |
| --- | --- | --- | --- |
| Product value and ICP | DESIGNED | Product concept and operational UI | Interviews, pilot use, willing buyer and measured outcome |
| UX and design | IMPLEMENTED | React workspace, themes and live/demo separation | Consistent account scope, supported task paths and usability review |
| Backend core transactions | VERIFIED | Order/inventory/threshold command tests and CI | Public authorization and supported write workflows |
| Database integrity | VERIFIED | Selected scoped FKs, checks, Decimal and migrations in CI | Legacy relationship scope and retained-release upgrade proof |
| Authentication | VERIFIED | Signature/runtime tests and first-manager local sign-in | Supported hosted lifecycle/recovery and two-account acceptance |
| Authorization | VERIFIED | Account, low-stock and movement-history boundaries | All exposed methods and safe default launch path |
| Organization/location membership | NOT STARTED | Single restaurant_id on User | Approved org/membership migration and scoped role matrix |
| Billing/entitlements | NOT STARTED | No subscription/entitlement model or API | Provider choice, event replay, grace/deletion and server enforcement |
| Observability | IMPLEMENTED | Limited logging and agent run IDs | Shared metrics/correlation, redaction/retention, dashboards and alerts |
| Reliability | DESIGNED | Local setup and failure tests | Hosted readiness, dependency budgets, incident drill |
| Recovery | VERIFIED | Historical isolated local restore evidence | Scheduled protected backups/PITR and measured hosted restore |
| Performance/scale | NOT STARTED | Functional concurrency tests are present | Representative load, tail latency, pool/lock saturation evidence |
| POS integrations | IMPLEMENTED | Unmerged branch 24fa6cf, Square Sandbox reader and scoped preview tests | Live scoped acceptance, approved durable mapping/sync and provider lifecycle |
| ML research | VERIFIED | Historical experiment/software evidence and comparison protocol | Current target/history, per-restaurant generation and reproducible service parity |
| Live forecast product | NOT STARTED | No live authorized forecast API | Governed test and real history, evaluation, freshness/refusal, UI integration |
| AI tool prototype | VERIFIED | API/tool/RAG controlled tests and historical tool evidence | Per-request identity/scope, adversarial grounding and deployment controls |
| Restaurant-specific assistant | DESIGNED | Backend handoff test/plan on branch 988cbc2 | Scoped tools and evidence links, authenticated ingress, paired live test |
| Policy retrieval | IMPLEMENTED | Shared repository policy BM25 search | Tenant/document ACL, version/freshness, ingestion and poisoning tests |
| Testing/acceptance | VERIFIED | Main CI; bounded local rehearsals; fresh audit results below | Frontend local failures, broader E2E and failure/recovery acceptance |
| CI quality | VERIFIED | Four workflow families, DB guard and zero-skip gate | Supply-chain/security gates and stable local reproduction |
| CD/deployment | NOT STARTED | Local database Compose | IaC, HTTPS, staging/promotion, approved migrations and rollback |
| Privacy/data governance | DESIGNED | Existing data holds and proposed boundaries | Customer agreement, inventory/retention/export/deletion and training consent |
| Operations | DESIGNED | Runbooks and local operator flows | Named service hours/incident owner and hosted procedures |
| Support/admin | IMPLEMENTED | Restricted audited local enrollment runner | Hosted operator identity and bounded customer diagnostics |
| Documentation | IMPLEMENTED | Extensive contracts/handoffs and this audit | Clear current navigation, stale-reference retirement and reproducible operations |
| Suppliers/purchasing | NOT STARTED | No complete supplier/PO workflow | Supplier identity, receiving, price lineage and authorized purchasing |
| Expense reads | IMPLEMENTED | Expense API and records | Finance permissions and reporting integration |
| Profitability product | DESIGNED | Illustrative finance UI and cost-basis discussions | Approved cost history and reconciled financial meaning |
| Commercial onboarding | NOT STARTED | Manual existing-user linking and simulated signup | Trusted org/location creation, invitations and first-source setup |

[Current source audit](current-state-audit.md) ·
[Database](database-assessment.md) · [Security](../security/enterprise-security-baseline.md) ·
[ML handoff](../ml-takeaway-backend-handoff.md) ·
[Agent API](../../agents/api.py)

## Fresh and retained verification

- Fresh audit backend run on main 29346fb — **4,962 passed, 1,251 skipped,
  two dependency deprecation warnings**. No database test target was configured.
- Fresh frontend unit/component run — **615 passed, 14 failed across seven
  files, 629 total** using the existing environment and two workers. Reported
  failures include timeouts and missing expected workflow elements. Resource
  contention/environment compatibility may contribute; cause was not established.
  Tests/configuration were not changed to obtain a pass.
- Latest main backend CI — **6,213 passed, zero skipped**, with disposable
  PostgreSQL 16, schema/head validation and the zero-skip report gate.
- Relevant prior frontend main CI succeeded on 4eeb7f0. Main 29346fb has the same
  frontend tree. This does not erase fresh local failures.
- Agent and ML workflows on main succeeded. Their exact latest counts were not
  extracted here; older document counts are not represented as fresh audit runs.
- The audit did not repeat live Cognito/browser, real model/data evaluation,
  accessibility conformance, load testing or a hosted restore.

[Backend CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376585362) ·
[Frontend CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376528458) ·
[Agent CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376585322) ·
[ML CI](https://github.com/sushanthum616/RestroPilot/actions/runs/43376585359)

## Would we charge a restaurant now?

Commercial acceptance is blocked by incomplete API/agent isolation, customer
setup, governed data/inference, reliable release checks and demonstrated hosted
operability. Existing local transactions and UI remain assets. Passing the next
read pilot will prove a narrow integration/security gate; paid beta additionally
needs contractual, recovery, support and complete workflow acceptance.
