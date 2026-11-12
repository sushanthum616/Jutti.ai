# Toast ML pilot readiness

Status: planning only, November 12, 2026. Restaurant owner permission, Toast API
access, permitted locations and reporting entitlement are **unconfirmed**. No
live restaurant data was accessed for this plan. No import, mapping, training,
artifact transfer, backend endpoint or forecast is approved by this document.

The current takeaway model is an offline historical research result from a
different source. It predicts recorded item quantities on observed days, not
verified completed sales or present-day Toast demand. Its source keys must never
be treated as RestroPilot database IDs or Toast identifiers. The existing
[handoff](ml-takeaway-backend-handoff.md) and
[historical HTTP proposal](ml-historical-forecast-contract-draft.md) remain
separate. [Successor issue #139](https://github.com/sushanthum616/RestroPilot/issues/139)
is open without backend acceptance; the document-only merge of
[PR #122](https://github.com/sushanthum616/RestroPilot/pull/122) did not approve
an HTTP contract or lift the data-work hold.

## Gate 0: permission and purpose

- Obtain the restaurant owner's documented permission for a specific pilot
  purpose, locations, historical period, users, retention period and permitted
  processing and sharing. Record who may authorize each step. Do not assume a
  restaurant owner's willingness grants Toast API access or reporting rights.
- Sushant confirms the intended Toast access type and location scope with the
  owner. Toast documents read-only, location-scoped Standard API access without
  a sandbox; [Analytics access](https://doc.toasttab.com/doc/devguide/apiAnalyticsAccessOverview.html)
  is a separate reporting entitlement. Confirm the actual scopes and capability
  before selecting an extraction path; the [access guide](https://doc.toasttab.com/doc/devguide/devApiAccessUserGuide.html)
  describes the options.
- Agree whether the pilot asks for recorded item quantity, completed item sales,
  revenue or another target. Decide which decisions a forecast may support and
  who will review it. Inventory actions require separate recipe, stock and unit
  evidence; this pilot does not inherit those semantics from takeaway.
- Keep API credentials in an approved server-side secret store with restricted
  access and rotation, following [Toast authentication guidance](https://doc.toasttab.com/doc/devguide/authentication.html).
  Never put secrets in docs, issue comments, frontend code or exported reports.
  Sushant specifies a private, approved transfer path if any data is later
  authorized. No credentials or source records belong in this repository.

**Gate outcome:** proceed only after the owner and backend lead record the scope,
access and target decisions below. Until then, use synthetic fixtures solely for
software design checks; do not query or inspect live Toast records.

## Gate 1: narrow data proof

1. Sushant requests the minimum approved read-only sample for one permitted
   location and agreed dates, using the confirmed access type. Do not expand to
   other locations or history without a scope decision. Keep source identity and
   storage isolated from the existing takeaway model and registry.
2. Define the same business dates and report filters on both sides of a manual
   reconciliation. Toast's [reporting guide](https://doc.toasttab.com/doc/cookbook/apiHowToReporting.html)
   uses order `businessDate` for restaurant business reporting, with cutoff and
   daylight-saving behavior. Order `startDate`/`endDate` filters use modification
   times; they are not interchangeable with business dates. Do not hardcode a
   cutoff or infer one from UTC calendar dates.
3. Reconcile item quantities and revenue separately against owner-approved
   Toast reports. Resolve order and item status, voids, refunds, modifiers,
   tax/tip treatment and any late changes before naming a training target.
   Payment paid, void and refund business dates can differ. A refunded payment
   alone does not prove an item was never prepared or sold. The owner must agree
   the operational target independently of the finance reconciliation.
4. Determine location/item availability, closure periods, export completeness
   and late-update policy. A proven open, complete day with no eligible orders
   can be zero; a missing or incomplete day remains unknown. Record the
   evidence for both. Define stable source identity, pagination/retry handling,
   watermarks and idempotent updates before any repeated extraction. Do not map
   source keys to database IDs by matching names or numeric values.

**Gate outcome:** Swagat and Sushant review a sanitized reconciliation record
showing definitions, dates, counts/amount differences and unresolved cases. No
source rows, customer or payment details are needed in the ML evidence. If the
target, business dates or completeness cannot be established, stop before model
work and document the gap.

## Gate 2: model evaluation and service decision

- Swagat proposes a separate Toast model only after approved, sufficient
  location-specific history exists. Define training target, eligibility,
  coverage and minimum usable history before fitting. Keep the takeaway model
  and its registry identity unchanged.
- Agree the evaluation plan and acceptance criteria *before* viewing holdout
  results: chronological training/validation/holdout periods; a seasonal or
  simple trailing-history baseline; MAE, WAPE and coverage; per-item and
  high-volume/low-volume slices; and a refusal rule for gaps or unsupported
  items. Define how zero-denominator WAPE cases are reported. No accuracy level
  or improvement is guaranteed.
- Evaluate on a held-out later period without tuning on it. Compare against the
  baseline and document drift, closures, menu changes and data exclusions.
  Require owner review before describing any result as useful for operations.
- If service is warranted, Sushant and Swagat agree an independent backend
  identity, authorization, immutable generation and error contract. Test
  read-only historical parity and unavailable states before frontend use.
  Samir presents source, date, target, coverage and limitations without turning
  missing predictions into zero. Ronish reviews any agent/tool consumption so
  research output cannot silently trigger stock or threshold writes.

## Decision and evidence register

Fill this table only with approved facts. The pending cells are intentionally
blank of IDs, dates, record counts and predictions.

| Decision / evidence | Responsible owner | State / reference |
| --- | --- | --- |
| Owner permission, purpose, locations, history and retention | Restaurant owner; Sushant records | Pending |
| Toast access type, scopes, reporting entitlement and secret custody | Sushant | Pending |
| Quantity/revenue target and order/refund/modifier rules | Restaurant owner, Sushant, Swagat | Pending |
| Business-date cutoff, timezone, completeness and availability evidence | Sushant with restaurant owner | Pending |
| Minimal sample reconciliation and approved storage | Sushant; Swagat reviews | Pending |
| Evaluation thresholds and holdout plan | Swagat with restaurant owner | Pending |
| Backend API and artifact-generation acceptance | Sushant and Swagat | Pending; issue #139 is not acceptance |
| Frontend and agent consumption scope | Samir and Ronish | Pending |

Completion means the relevant owner signs off each gate with a dated evidence
reference. A planning checklist, existing takeaway software tests or a historical
API parity pass cannot establish Toast data rights, model accuracy or pilot
deployment readiness.
