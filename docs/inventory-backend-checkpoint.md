# Inventory Intelligence — backend acceptance checkpoint

Reviewed: October 9, 2026
Source: main `0eacded4da91adb509c8507f6292a86369cfffa6`, after PR #98.
Owner: Sushant Humagain — Backend / Database.

## Milestone → stage → task

- **Milestone:** #2A — Inventory Intelligence. Retain the roadmap's parallel
  **M3** inventory label; this checkpoint does not renumber or close milestones.
- **Project stage:** Week 5, a project-plan label rather than the calendar week.
- **Backend task:** consolidate implemented capabilities, verified evidence and
  remaining acceptance boundaries after the integrated golden flow merged.
- **Why now:** separate backend readiness from deferred consumer/team acceptance,
  so later work neither duplicates services nor silently exposes public writes.
- **Acceptance criteria:** statements trace to current source/contracts; test
  counts distinguish fresh from historical runs; outstanding work has explicit
  boundaries; no application, database or teammate implementation changes.

**Result:** the documented internal inventory slice and its read APIs are
implemented and have backend verification evidence. **Overall Milestone #2A
acceptance remains open.** This is a backend checkpoint, not a new team sign-off,
a percentage estimate, or permission to begin a later milestone.

## Implemented backend capabilities

| Capability | Supported scope and authoritative evidence |
| --- | --- |
| Ledger and reconciliation | Saved balance plus durable operations/movements; exact canonical units; current ledger comparison and explicit unknown/uninitialized/discrepancy states. [Stock verification](inventory-stock-verification.md), [reconciliation source](../backend/app/services/inventory_reconciliation.py). |
| Openings and batch openings | Trusted reviewed saved balances become opening evidence without rewriting balances; batch execution is atomic. [Opening contract](inventory-opening-contract.md), [batch contract](inventory-opening-batch-contract.md). |
| Receipt, waste and adjustment | Guarded internal transactions, saved evidence and operation-specific retry/rollback checks. [Receipt](inventory-receipt-contract.md), [waste](inventory-waste-contract.md), [adjustment](inventory-adjustment-contract.md). |
| Non-order reversal | Full inverse of eligible single-ingredient receipt, waste or adjustment only; original evidence is retained. No opening, completed-order consumption or reversal-of-reversal support. [Reversal contract](inventory-reversal-contract.md). |
| Order completion | Atomic open-order completion and recipe-based stock consumption; order/ingredient locking, reconciliation, insufficient-stock rejection and matching retry checks. [Completion contract](order-completion-contract.md). |
| Order cancellation | Internal consistent `open → cancelled`, including eligible empty orders; durable evidence, eligibility rechecks, compatible completion locking and retries. No stock movement/restoration. [Execution contract](order-cancellation-execution-contract.md). |
| Initial threshold configuration | Durable command registry and successful audit, original-result replay and changed-input conflicts. New configuration is active-only; inactive policies are preserved, and reactivation makes them eligible again. This is initial configuration, not policy replacement/deletion. [Execution contract](inventory-threshold-configuration-contract.md). |
| Configured low-stock read | Inclusive `current_quantity <= configured_threshold` in exact matching units; inactive, unknown-stock and unconfigured-policy outcomes remain distinct. [Read contract](inventory-low-stock-api-contract.md). |
| Movement-history read | Scoped paginated movement evidence and full current reconciliation, including inactive ingredients. Not running balances or commit/physical chronology. [History contract](inventory-movement-history-api-contract.md). |
| Recorded-waste read | Restaurant-local recorded-date gross waste before corrections; current reversal counts and explicit ledger coverage. Not net/physical waste, cost or historical ending balance. [Waste-report contract](inventory-waste-report-api-contract.md). |
| Existing calculation surfaces | Saved inventory, current-recipe completed-sales usage and manual whole-menu-item shortage preview remain separate. Preview persists nothing. [Inventory](inventory-api-contract.md), [usage](ingredient-consumption-api-contract.md), [shortage](inventory-shortage-api-contract.md). |

Offline metadata inspection at this checkpoint confirms **17 application tables**
and one Alembic head, `9eaf31c8d742`. `alembic_version` is additional migration
metadata, not an application table. Current source/migrations are not proof that
every developer or shared database has been upgraded.

Internal operational callers use trusted local actor context and fresh
engine-bound PostgreSQL Sessions under the existing writer protocol. Active,
same-restaurant owner/manager eligibility is rechecked, including on retries.
This is internal authorization, **not HTTP authentication**.

## Existing inventory acceptance gates

The [roadmap](milestone-roadmap.md)'s inventory criteria are assessed without
changing their scope or the user's deferred-consumer decision.

| Gate | Backend evidence now | Remaining boundary |
| --- | --- | --- |
| Deterministic recipe consumption | Golden flow verifies two bowls plus one rice side consume 400 g Rice, 200 g Chickpeas and 100 g Tomato. | Synthetic scenario, not proof of normal development stock activation. |
| Atomicity, retries and integrity | Existing PostgreSQL writer/cancellation tests cover rollback, competing completion/cancellation, actor/scope rejection and repeat safety; the integrated flow preserves original results and evidence. | Public HTTP permissions and future route behavior are separate, unimplemented gates. |
| Exact stock/policy edge cases | Low-stock and configuration tests cover equality, zero, missing stock/policy, inactive/reactivation, unit mismatch and corrupt evidence; waste/reversal have dedicated tests. | Initial configuration does not implement active-policy changes or unconfiguration. Those require a separate approved slice if selected. |
| Movement and waste explanation | Real FastAPI history/waste reads match the integrated PostgreSQL evidence and perform no writes. | Frontend/agent consumers and real consumer acceptance for these reads remain outstanding. |
| Consumer display and team acceptance | Existing saved-inventory/usage/manual-shortage evidence is linked in the [inventory handoff](inventory-intelligence-handoff.md). | Configured low-stock acceptance is explicitly deferred. New audit consumers were not found by current source inspection; no overall team acceptance is recorded here. |

No additional stock-service redesign, schema migration, authentication setup or
development stock activation is needed to use the **already implemented internal
slice** in an appropriately authorized, compatible runtime.

## Authorization and deferred work

The team-approved provider remains **Amazon Cognito**. PostgreSQL remains
authoritative for User roles, restaurant membership and authorization. Link/event
persistence and identity-create representation/evidence helpers exist; they are
not a completed provisioning system, token verifier, login flow or AWS deployment.

The newer [MVP administrative boundary](identity-admin-invocation-design.md)
supersedes mandatory production-host/two-person-approval infrastructure. Concrete
administrator enrollment and operational verification controls remain for the
later Cognito implementation task; no teammate is assigned production authority
by this checkpoint. Authentication must not block trusted internal M2A work.

- No public completion, cancellation, opening, receipt, waste, adjustment,
  reversal or threshold-configuration write route is registered.
- Existing restaurant POST/PATCH/DELETE routes still lack identity/role enforcement.
  Their existence is an unresolved rollout gate, not evidence that public writes
  are safely blocked in application code.
- Public-write rollout stays blocked until authentication, PostgreSQL-authoritative
  action/scope enforcement, token/transport policy and boundary verification are
  implemented and approved. Read privacy has its own deployment decision.
- Active-policy updates/deletion, completed-order cancellation/consumption reversal,
  frontend operational forms, agent writes and production recovery hardening are
  separate scope. This checkpoint approves none of them.

Samir's frontend and Ronish's agent integration remain teammate-owned. The
[low-stock handoff](inventory-low-stock-handoff.md) and
[audit-read handoff](inventory-audit-handoff.md) retain exact contracts and evidence
requirements. Their deferred acceptance resumes when owners are ready; no
notification, consumer change or deadline is implied.

## Verification evidence

| Evidence | Result and interpretation |
| --- | --- |
| Latest integrated PostgreSQL checkpoint | [Golden flow](inventory-golden-flow-verification.md): **208 targeted / 4,424 full backend tests passed**, zero failures/errors/skips. After Astra's test-only preservation correction, the affected test passed again. Full-suite execution preceded that final assertion strengthening. |
| Golden-flow isolation | Owned scratch migrated to `9eaf31c8d742`, 17 application tables plus metadata verified, then deleted. Development's 24 application records, schema/revision and sequences matched exact before/after snapshots. These are that run's recorded results; no database call was made by this document task. |
| Remote quality at merged PR #98 | Backend PostgreSQL, frontend, ML and agent checks all passed. This is CI evidence for the golden-flow commit, not a new consumer demonstration or this documentation branch's future checks. |
| Fresh checks for this document task | **674 database-free tests passed**, zero failures/errors/skips, covering low-stock/history/waste producer boundaries, initial threshold configuration and cancellation execution. Database URL variables were unset; no PostgreSQL or full-suite rerun. |
| Fresh source/configuration checks | Base metadata and Alembic head inspected offline; links, whitespace, task diff and documentation/source consistency checked. Explorer performed read-only cross-checks. Final Astra source/documentation review found no blockers; execution evidence was supplied by the primary agent. |

Two existing Starlette/httpx and AnyIO dependency deprecation warnings remain.
Counts overlap and must not be added. Older contract counts, migration heads and
local data snapshots remain historical checkpoints rather than current-run claims.
No dependencies, database state, AWS resources or application files changed here.

## Guidance drift recorded, not silently rewritten

- The protected local `docs/backend-progress.md` still describes Week 2/Milestone
  #1 and earlier Git/migration blockers. It is stale relative to current code and
  user-directed #2A/Week 5 work; it remains untouched.
- Older stock/linkage/authorization proposals contain pre-implementation or
  pending-approval wording, including claims that identity-link persistence is
  absent. Current source, later contracts, explicit approvals and the revised MVP
  administrative boundary supersede those historical inventories.
- Some handoffs still name low-stock consumer coordination as the next task.
  The user has deferred that work. Preserve it as deferred rather than restarting
  it, closing the milestone or duplicating teammate implementations.
- The roadmap retains its M3 numbering and older navigation notes. This document
  preserves the parallel #2A label and existing feature order.

No current implementation conflict was found. Historical text is identified here;
the older documents and protected tracker are not edited by this task.

## Task result → stage progress → milestone progress → next task

**Task result:** documented backend evidence and open gates in one checkpoint;
no new capability or permission is created.

**Stage progress:** the implemented Week 5 internal inventory/lifecycle and read
slices have automated and integrated backend evidence. Remaining public-rollout
and consumer boundaries are explicit.

**Milestone progress:** #2A remains in progress until the team accepts the
applicable end-to-end deliverables. Backend test success and a PR merge are not
overall milestone completion.

**Single recommended next task:** review this checkpoint pull request and its
quality checks, then use the existing plan to select one approved backend slice.
Keep deferred consumer acceptance paused until its owners are ready. No Cognito,
public-write or later-milestone implementation is authorized by this document.
