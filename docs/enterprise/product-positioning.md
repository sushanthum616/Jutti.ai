# Product positioning and commercial gaps

Status DESIGNED hypothesis for customer validation. This preserves the current
stack and operational services while changing the long-term product target.

## Customer and value

**Initial ideal customer profile** is an independent restaurant or small group
with an existing supported POS and a manager who still combines stock counts,
recipes and sales manually. Validate a one-location pilot before selling group
analytics. High-volume chains, full payroll and accounting replacement are
outside the proposed initial segment.

The primary persona is the restaurant manager planning the next service.
Secondary personas are owner/operator, inventory lead and bookkeeper.
Each needs understandable facts and appropriate access at an affordable
onboarding and support cost.

Proposed value proposition — connect sales and stock to explain what needs
attention before service, with evidence the manager can inspect.

## Differentiators to validate

| Candidate | Existing asset | Missing proof | Pilot measurement |
| --- | --- | --- | --- |
| Traceable inventory decisions | Exact units, ledger and configured thresholds | Reliable POS/recipe mapping and manager action | Time to identify and explain a stock issue |
| Grounded restaurant answers | Deterministic tools and citation UI | Per-request permissions and factual/retrieval eval | Fraction of supported answers with correct authorized evidence |
| Transparent forecast readiness | Historical baseline comparison and refusal rules | Recent governed history and validated operational target | Coverage plus held-out error and over/under-preparation cost |
| Simple manager setup | Usable React workflows and Cognito sign-in | Invitations, POS consent, import reconciliation, usable checklist | Time and support effort to first useful report |
| Accountable operational changes | Domain command replay and durable evidence | Supported write UX and admin oversight | Duplicate-effect rate, reconciliation and support resolution time |

These are desired strengths. The competitor matrix does not prove competitors
lack them. Measured service outcomes and customer interviews must establish an
advantage.

## Proposed releases

| Release | Included customer outcome | Acceptance |
| --- | --- | --- |
| Capstone | Honest repeatable demonstration of supported local flows | Runtime test history visibly labeled; real-source results only when evidence permits |
| Commercial MVP | Invited manager, one supported location/POS, reliable stock and selected sales reports, one supported stock write, grounded read answer | Permission coverage, data reconciliation, restore and incident runbook, pilot agreement |
| Commercial V1 | Repeatable onboarding, suppliers/receiving, purchasing shortlist, more reports, evaluated forecasts, scoped assistant, support and paid plan | Measured adoption, reliability, correction workflows, customer data lifecycle |
| Enterprise V2 | Expanded multi-location memberships/delegation, consolidated analytics and larger workloads beyond the basic M2 onboarding model | Tested cross-location access, entitlements, recovery, admin controls and contracted targets |

Ordering can overlap where independent, but billing, multi-location claims and
production AI must follow their data and permission gates. See the
[roadmap](enterprise-roadmap.md) for dependencies.

## Feature opportunity register

| Capability | Source of truth and permissions | Proposed priority/decision |
| --- | --- | --- |
| Organization, locations, invitations | PostgreSQL memberships; invite/role actions restricted and audited | P0 design, P1 onboarding implementation |
| Inventory receipts/waste/adjustments | Existing ledger and commands; location-authorized actor | P1 complete one user workflow |
| POS connection/import | Provider IDs/version and approved local mapping; location-scoped consent | P1 one connector |
| Sales/expenses/menu profitability | Completed/corrected operational facts and cost basis; finance grant | P1 sales, P2 cost/profit after cost-history decision |
| Suppliers/PO/price history | Supplier catalog and received evidence; purchasing grants | P2, integrate invoice processing where useful |
| Forecast/preparation | Governed history/model generation; location read scope | P2 gate, capstone bounded demo in parallel |
| Notifications/reports/exports | Authorized report snapshot and destination consent | P1 failed-sync health, P2 scheduled outputs |
| Policy retrieval | Tenant/role-scoped document corpus with version/source | P2 after authenticated tool boundary |
| Subscription and entitlement | Billing-provider events plus independent entitlement store | P1 design for charging, P2 implementation before paid rollout |
| Support/admin | Purpose-bound operator permissions and durable audit | P0 diagnostic baseline, P1 small internal console |
| Multi-location analytics | Authorized location set, currency/time/business definitions | P3 after membership and reporting proof |
| Workforce/payroll/POS payment UI | External provider | INTEGRATE or IGNORE for initial product |

## Commercial decisions still needed

Validate the buyer and purchasing cycle through interviews and a small pilot.
Agree first POS, supported currencies/timezones, data ownership, service hours,
training permission, retention and support expectations. Pricing should cover
hosting, POS fees, onboarding, model/AI use and support. Evaluate location-based
subscription with transparent usage allowances as a hypothesis, then test it
with customers. No price, revenue projection or savings guarantee is approved.

The broader capstone deadline remains an interim presentation milestone.
It does not establish a paid-release deadline or waive authorization,
source-data permission and reliability acceptance.

## Subscription and entitlement sketch

Evaluate organization billing with a location-based base subscription and explicit
usage allowances. Validate trial duration, seat/AI/export limits and price through
customer discovery and cost measurement before choosing amounts. The plan is
DESIGNED at concept level, with no billing model implemented.

A future billing adapter must verify and deduplicate provider events, keep a
reconcilable subscription state, and derive server-owned entitlements separately
from domain transactions. Handle late events, upgrade/downgrade effective dates,
cancellation, grace periods, failed payment and billing portal access explicitly.
Plan cancellation and tenant deletion are separate lifecycles. A client redirect
from checkout cannot grant a plan or data permission.

## Customer onboarding sketch

An authorized owner establishes an organization/location, timezone and currency,
invites a bounded role, connects a permitted POS location, maps source menu items,
loads approved opening inventory and recipes, then reconciles the first report.
Display source freshness and unresolved mappings in the checklist. Support can
diagnose setup with a restricted purpose-bound view. This future flow requires
the membership and safe-default decisions first.
