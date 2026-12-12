# Proposal: reference observations and parent-governed order snapshots

Status: **location-only offline increment implemented after user continuation;
aggregate design remains deferred.** See the
[implementation and verification](phase-b-location-observations.md).
The proposal below records the approved location scope and deferred aggregate design;
it does not authorize live provider access or aggregate implementation.

This is the bounded resolution proposal for the
[verified Square revision incompatibility](phase-b-square-schema-incompatibility.md).
It does not remove that stop gate. Approval of this document would authorize only
the specified offline contract/verification amendment, not live provider access,
capability activation, application wiring, persistence or Phase C.

Baseline: main 916cafca87737666e9eb79edcde9cf95904c25e9; existing Phase B code
88895c68f452374355e81f4f87e9659586851581; incompatibility documentation
01bbfafe6ba25c43075f186dc086744b00e2812d. Remote main was fetched and still
matches this baseline when this proposal was prepared.

## Decision requested

Recommended decision: approve **location observations first**, and defer aggregate
implementation until the provider evidence gate is resolved. This document designs
two additive, provider-neutral preview paths but requests implementation of only
the first increment:

1. **Location observation — requested offline increment:** record what the provider
   returned during an identified local read, without claiming when it last changed.
2. **Parent-governed order snapshot — design only, implementation deferred:** a
   versioned parent owns its complete child values, with no invented line timestamps.
   This mode may remain unusable for Square; a separate implementation approval
   is required after provider clarification. Do not build it merely to claim progress.

Keep existing independently revisioned records and their current validation intact.
Do not introduce a universal revision union or make source timestamps nullable.

This addresses the schema mismatch without claiming Square supports either
mapping yet. Runtime evidence and provider semantics remain separate gates.

## What stays strict

The existing [Phase A contracts](../../backend/app/contracts/pos.py),
including SourceRevision, PosFact, RestaurantLocation, ExternalOrderLine,
assess_revision and strict extra-field rejection, retain their current meaning.
Existing simulator fixtures, independent-line windows and replay tests remain valid.

All new paths reuse the existing source scope and stable identity namespace:
restaurant, provider, environment, merchant, location, object kind, object ID and,
for lines, parent order ID. They reuse bounded identifiers, UTC times, quantities
and currency rules. Provider names, display names and email addresses are never
identity keys or tenant authorization.

No customer/contact/address, card/payment/tender/bank, employee, note or arbitrary
metadata fields are added. Optional price/modifier/financial data remains gated
by existing Phase A features; the initial aggregate proposal keeps those features
off. No inventory, order-completion, finance or account-access effect is permitted.

## A. Location observations

### Separate contract and read semantics

A proposed LocationObservation is a strict reference snapshot, not PosFact and
not a RestaurantLocation with a fabricated revision. Its content is limited to
the existing location identity, name, timezone and currency allowlist. Required
values must be present and valid; missing values do not acquire defaults.

A separate reference query/page path has an explicit observation mode and
projection profile, exact trusted source binding and a bounded read for the
selected location. It has no source-update window, source version or claim of
incremental coverage. A local collection interval may be recorded as observation
metadata, clearly separated from provider data.

Content digests are computed from validated, canonically normalized allowlisted
values. They detect equal/different observations, not source ordering. Caller
digests are never trusted as validation or authorization.

### Trusted, same-process collection order

A private in-memory coordinator issues read slots bound to its session, source
generation, exact scope and profile before the request. Only one slot is active
for that selected-location stream. The coordinator verifies issued state; an
integer or identifier in a page is not sufficient proof of issuance.

- An exact replay of an accepted slot and canonical content is harmless.
- Different content under the same slot is a conflict; state is unchanged.
- Unknown, cancelled, obsolete, prior-generation or prior-session slots are rejected.
- A new slot may be issued after acceptance or cancellation. A late response from
  a cancelled slot cannot overwrite the current accepted observation.
- A later valid slot may update the **latest accepted observation**. If its content
  is unchanged, only collection evidence advances; there is no new business fact.
- A failed/partial read preserves prior preview state. Bounds are checked before
  committing any observation or advancing continuation.

A later read could return older or cached provider values. Collection order
therefore does not prove source freshness, a source change time or monotonic
provider state. It must not drive automatic stock, purchasing or deletion actions.

Missing locations in a list do not mean deletion. No list-wide replacement,
merchant-wide coverage, restaurant activation or access grant follows from this
path. The initial path handles only its deliberately bound location.

The coordinator and its limits remain same-process and bounded by the existing
verification scale (at most 1,000 issued/retained slots per session). A process
restart starts a new session with no authority inferred from old slots. There is
no durable checkpoint, distributed lease, production audit log or client-issued
ordering authority in this amendment.

## B. Parent-governed order snapshots

### Explicit aggregate contract

A proposed OrderAggregateSnapshot contains:

- The existing strict ExternalOrder parent, with genuine source revision evidence.
- A bounded, complete set of strict OrderLineSnapshot children.
- Explicit parent-governed mode, profile and completeness evidence.
- A computed canonical digest of the entire allowed parent/child content.

OrderLineSnapshot is a new child value contract outside PosFact. It reuses
line identity, parent-order coherence, quantity and approved optional-value rules;
it has no independent source_updated_at or source_version. It cannot be passed
to assess_revision or masquerade as an ExternalOrderLine.

Each child has the full matching source scope and a stable non-null UID scoped
to its parent. Duplicate/missing IDs, wrong parents, mixed scopes, invalid
quantities and unknown/prohibited fields reject the whole snapshot.

For an initial Square profile, required parent ID, updated time and version must
be non-null and valid. A version becomes comparable_sequence only after its
ordering semantics are verified. Presence of GraphQL Int alone is insufficient.
No fallback switches between versioned and timestamp-only ordering.

### Complete snapshot means proved complete

A caller boolean such as complete=true does not establish completeness. The
reviewed provider projection/parser must prove that all children of this parent
are present, with no partial GraphQL errors, truncation or unconsumed child page.

An explicit empty child set can be accepted only when proved complete. Null,
missing, malformed or partial line collections are not empty snapshots.
If completeness or internal parent/child consistency cannot be established,
the adapter stays unavailable for aggregate normalization.

### Atomic revision and replay rules

Validate the full snapshot before changing any accepted state. Use the existing
parent revision comparison rules, plus the full canonical aggregate digest:

| Parent evidence | Full allowed payload | Proposed outcome |
| --- | --- | --- |
| First accepted parent | Valid complete snapshot | Accept preview only |
| Same revision | Identical parent and child content | Replay; no duplicate effect |
| Same revision | Any parent or child content differs | Conflict; preserve prior state |
| Stale parent | Any valid payload | Do not overwrite, remove or restore current lines |
| Proven newer parent | Full payload differs | Replace complete current preview atomically |
| Proven newer parent | Full payload unchanged | Advance revision evidence without a content-change claim |

A parent-only ADVANCED_NO_EFFECT result does not settle the aggregate outcome:
changed child quantity, identity or membership makes the aggregate changed.
Canonical line ordering alone does not change its digest.

An advanced complete snapshot retires absent lines only from the current preview;
prior normalized snapshot evidence remains bounded and retained. Reappearance
requires a newer accepted parent revision. A stale or conflicting parent cannot
restore removed lines. A malformed last child leaves all prior state untouched.

Child evidence is identified by parent revision plus scoped line identity, not a
synthetic child version. New parent revisions may carry unchanged child values.
No child is independently advanced by copying a parent timestamp into SourceRevision.

### Window and continuation rules

The bounded half-open source-update window applies once to the parent order.
A complete parent carries its entire allowed child set regardless of whether a
child last changed in that window; no child time is asserted.

This is a new mode. **No exception is added to the existing independent-line mode.**
Its current per-record window limitation remains unchanged at both page admission
and checkpoint restore. A separate future amendment would be needed to change it.

New pages and private same-process checkpoints must bind mode, profile, full
source scope, generation, window, features and query identity. Cross-mode/profile
pages, cursors or checkpoints are rejected. No automatic v1 state conversion or
reuse of old aggregate digests occurs. Existing page, object, history and
continuation bounds remain ceilings, not promises of provider snapshot isolation.

## C. Catalog joins must not rewrite order history

GraphQL itemVariation is a joined catalog object. Introspection does not establish
that its values or identifiers describe the catalog at order time.

Do not include current catalog names, prices, active state or other mutable joined
attributes in a parent-revision-governed order snapshot. A catalog-only edit must
not silently change historical order facts under the same order revision.

Historical reference IDs also require semantic evidence. A fixed approved profile
may omit unverified optional item/variant references as null, explicitly meaning
unavailable, but must then omit them consistently. Do not populate them opportunistically
when a join happens to resolve. Do not match by product name.

If usable historical references remain unavailable, catalog-to-order linkage is
unavailable; do not claim recipe mapping or ingredient usage from these orders.
Introducing verified reference fields later requires a separately reviewed profile
and a new verification session, with no cross-profile replay/checkpoint reuse.

Catalog records themselves keep genuine source timestamps/versions and explicit
lifecycle/presence validation. Nullable updatedAt or isDeleted does not justify
inventing an update time or defaulting active=true.

## Proposed implementation boundary after approval

All names below are provisional design names, not implemented APIs. The table
shows the potential design surface; the requested first increment includes only
location-observation contracts, query/page/session behavior and their pure tests.
Order-aggregate types and verifier paths are deferred, not included in that approval.

| Area | Bounded change proposed |
| --- | --- |
| New backend/app/contracts/pos_snapshots.py | Add strict location-observation and order-aggregate value contracts using existing primitives |
| New snapshot boundary/verification modules under backend/app/integrations/pos/ | Separate typed query/page/session paths; no weakening of the existing v1 paths |
| New pure backend tests | Exercise the acceptance matrix and privacy/replay/isolation rules below |
| Existing Phase A and Phase B implementation | Preserve existing public meanings and independent-mode behavior |
| Square adapter | Remains unavailable until separate evidence and privacy gates pass |
| docs/integrations/ | Document approved semantics and evidence status |

The existing read capabilities may describe these additional modes only through
a reviewed fixed profile. No new business capability is added. Caller flags,
manifests, credentials or model-valid payloads cannot enable Square support.
Do not duplicate the existing parser's authoritative primitive validation or
broaden its allowlists.

## Required tests before the amendment can be accepted

These are future required tests, not completed verification:

- Observation slot issuance, forged/unknown/cancelled/late slots, exact replay,
  conflicting reuse and session/generation/scope/profile isolation.
- Later collection explicitly makes no source-freshness or source-coverage claim.
- Invalid/partial location reads preserve prior observation; missing entries
  never imply deletion or account authorization.
- Same parent revision with changed quantity or added/removed line conflicts.
- New parent revision with changed children but unchanged parent content is revised.
- New parent revision with identical full content advances evidence only.
- Stale parents cannot remove, overwrite or restore children; reappearance needs
  a newer complete parent.
- Canonical reordering replay; duplicate/missing line UID and wrong-parent rejection.
- Empty complete set versus null/missing/truncated/partial set.
- Null/missing parent ID/update/version, regressed time and changed ordering mode.
- Child inclusion by parent window; no synthetic child revision fields.
- Catalog-only changes cannot mutate accepted order history; fixed nullable
  reference policy and profile transitions are enforced.
- Atomic rollback on invalid final child, page error or capacity failure.
- Continuation loops, changed mode/profile/window/scope and private restart.
- Recursive unknown/prohibited-field rejection and sanitized errors.
- No network, domain-service, database, inventory, finance or account-access effects.
- Unchanged Phase A and independent-mode regression tests still pass.

## Current official-source review and unresolved conflict

Sources were inspected while preparing this proposal, not through authenticated
provider requests:

- [Square Order API reference](https://developer.squareup.com/reference/square/objects/Order)
  describes a server-side last-update time and committed-update version increments.
  It also notes that orders not created through the API can lack a version.
  This does not establish usable versions for every real POS order.
- A [Square-hosted developer forum reply from October 28, 2026](https://developer.squareup.com/forums/t/does-order-line-item-changes-updates-the-updated-at-value-of-parent-order/28349)
  states that line changes do not update the parent version or update time.
  Treat this as contrary evidence needing clarification, not a binding GraphQL
  specification or proof of author affiliation.
- [Square GraphQL documentation](https://developer.squareup.com/docs/devtools/graphql)
  warns that GraphQL and the corresponding APIs can differ. Neither REST wording
  nor the forum reply establishes the exact inspected GraphQL semantics.
- [OrderLineItem reference](https://developer.squareup.com/reference/square/objects/OrderLineItem)
  describes UID uniqueness within an order; it does not settle identity continuity
  across all edits or recreation.
- [Retrieve Orders](https://developer.squareup.com/docs/orders-api/manage-orders/retrieve-orders)
  explains historical catalog lookup using both an object ID and catalog version.
  The inspected GraphQL line relation does not expose that same historical version
  evidence. No REST payload fallback is proposed.

**Square parent-governed normalization remains blocked.** A successful first read,
non-null version or repeated identical response does not resolve this conflict.
Before enabling it, obtain provider clarification applicable to the exact GraphQL
projection and permitted controlled evidence for relevant child edits, removals
and identity behavior. Such edits/provider writes are outside this proposal and
need separate authorization; no request or mutation is authored here.

If line changes can occur without parent revision advancement, do not use this
aggregate revision mode for Square. Report that limitation and propose a distinct
observational/reconciliation approach separately. Do not fabricate a parent version,
pretend a digest orders revisions, or silently accept changed same-version content.
The generic aggregate contract can still be tested offline with clearly labelled
fixtures for providers that satisfy its prerequisites.

## Evidence and approval gates

Verified now: schema field availability/nullability and current contract/code
behavior described in the incompatibility assessment. Explorer checked the
affected code paths; Astra reviewed the approach before writing and gave GO for
the proposal document after review, with no unresolved critical/high findings.
That result is not implementation or provider-access approval.

Not established: real merchant/location binding, populated required source values,
stable historical line IDs, parent version advancement for relevant child changes,
complete internally consistent GraphQL snapshots, comparable version ordering,
historical meaning of catalog joins or pagination consistency.

Current official Square documentation can inform that review; REST object
descriptions alone do not establish GraphQL behavior. No new authenticated
provider request was performed while preparing this proposal.

Approval sequence:

1. Review/approve the bounded location-observation offline increment only.
2. Implement only its additive pure contracts and preview verification path;
   leave aggregate implementation deferred.
3. Run its new tests plus unchanged Phase A/B regressions; obtain Astra final review.
4. Separately review remaining schema needs and the exact minimal business
   projection with safe private credential handling.
5. Verify permitted Sandbox response semantics. Missing guarantees keep the
   relevant mapping unavailable; documentation approval cannot substitute for proof.
6. Request separate approval for any aggregate implementation after resolving its
   provider evidence gate, then review implementing/admitting the Square mapper
   within Phase B. No aggregate work follows automatically from location approval.

No database/migrations, credential storage, workers, webhooks, synchronization,
frontend/agent runtime work, application routes, imported business effects,
Toast changes or Phase C work is included. No automatic merge is authorized.
