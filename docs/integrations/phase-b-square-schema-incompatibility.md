# Square schema revision incompatibility — Phase B stop

Status: **STOP before operational query, mapper or Phase A contract changes.**
Metadata discovery succeeded; full Phase B remains incomplete.

The [bounded revision proposal](phase-b-revision-amendment-proposal.md) is now
available for review. Its [location-only offline increment](phase-b-location-observations.md)
is now implemented. This does not lift the Square mapping stop or approve aggregate work.
The [location-focused schema preparation](phase-b-location-schema-probe.md) is a
separate pure diagnostic increment; it makes no provider requests or mapping claims.

## Verified by RestroPilot

On December 8, 2026 (America/Los_Angeles), the owner ran two reviewed,
fixed, metadata-only queries against
https://connect.squareupsandbox.com/public/graphql using a hidden token prompt.
The first returned 849 type names/kinds; the second inspected 32 selected types.
No business root was called and no restaurant/order/payment data was requested.
Tokens were not saved by the diagnostics. Receipts contain projected schema
metadata, not raw business responses.

The owner reported using Harbor Kitchen's OAuth authorization with
ORDERS_READ, ITEMS_READ and MERCHANT_PROFILE_READ. Introspection does not
independently prove that scope set, merchant identity or restaurant binding.

Evidence from the private schema-field receipt:

- Kind: square-sandbox-schema-fields-v1.
- Captured at: 2026-12-09T07:31:50.869877+00:00.
- Receipt: schema-fields-0ad6c4fbdfd64e35b90c306022f7c2a0.json.
- Receipt SHA-256: 95261b34ec876fc38d5343967a0e83deb06122e28b3b0dcfe99205332cf6fa07.
- Query SHA-256: 69b4d61fce7646078571f6b55daf0e3bc611ff3ee34107e2f42b989f5dc78341.
- Earlier index receipt: schema-index-2b82db464f2a4d15a56cddbd1d5e866d.json.

These receipts are private temporary discovery artifacts, not committed payload
archives or production audit storage. Hashes identify the inspected artifacts;
they do not attest provider behavior or guarantee future availability.

## Confirmed schema facts and consequences

| Type | Returned relevant fields/types | Missing evidence / consequence |
| --- | --- | --- |
| Location | id: ID!; name: String; timezone: TimeZone; currency: Currency; createdAt: DateTime; status: LocationStatus | Complete returned field list has no updatedAt or version. No direct authoritative source update time for a normalized location. |
| Order | id: ID; updatedAt: DateTime; version: Int; lineItems: [OrderLineItem]; location: Location | These fields are nullable. Real non-null values, revision semantics and complete line snapshots remain unverified. |
| OrderLineItem | uid: UID; quantity: Decimal; itemVariation: CatalogItemVariation | No updatedAt or version. Independent line revisions cannot be mapped directly. |
| CatalogObject and inspected item/variation/category types | updatedAt: DateTime; version: JsonSafeLong!; isDeleted: Boolean | Revision candidates exist. Nullable timestamps, lifecycle/presence meaning, values and ordering still require verification. |

Field names and GraphQL types are schema evidence only. They do not prove
usable records, completeness, active-state semantics, pagination consistency,
quantity interpretation or monotonic versions.

## Conflict with authoritative contracts

[SourceRevision and normalized facts](../../backend/app/contracts/pos.py)
require a source_updated_at on every PosFact, including RestaurantLocation
and ExternalOrderLine. Source version may be null; source update time may not.
The [adapter page boundary](../../backend/app/integrations/pos/boundary.py)
also requires every fact's source update time inside its declared half-open
source-update window.

The location schema therefore establishes a direct-mapping incompatibility
with this contract. It does not prove that no other Square source could ever
supply an appropriate revision. Any alternative source would need separate
field-selection, privacy and semantic review.

For lines, the schema establishes that independent revision fields are absent.
Using the parent order's revision is a possible aggregate design, not verified
provider behavior or an approved mapping. The existing
[projection rules](phase-b-square-projection.md) forbid guessed parent timestamps.

Do not substitute fetch time, now(), creation time, a content hash, or an
unreviewed parent timestamp for a provider's source update time. A content hash
can detect a changed observation but does not establish source revision order.
Do not make all update timestamps nullable or silently weaken replay/window rules.

## Recommended decision before implementation

Prepare a separate, bounded provider-neutral revision proposal for review:

1. Distinguish observed location/reference snapshots from records with a
   provider-authoritative update time. Specify observation ordering, stale data,
   changed content, replay and coverage semantics explicitly. Do not present
   an observation time as a provider update time.
2. Evaluate parent-order revision ownership for complete line snapshots.
   Require verified parent revision semantics, stable line identity and
   complete snapshots; specify child changes, removed lines, stale parents and
   exact replays. Reject nullable/missing required evidence.
3. Keep catalog/order revision validation strict. Review nullable source
   fields, active/present state and pagination without inventing defaults.
4. Review the proposal with Astra and obtain explicit approval before altering
   Phase A or the page boundary. Then privacy-review a minimal business query
   and verify actual Sandbox responses before enabling any mapping.

This document proposes no contract amendment itself. No runtime implementation,
provider business query, Phase C work or expanded scope is authorized by it.

## Review and validation

Astra confirmed the direct-mapping blockers and the documentation-only stop.
No Phase A contracts, application code, database, migration, credential store,
frontend or runtime behavior changed during this assessment.
No business-data request was made. SquarePosAdapter remains unavailable.

The previously verified offline baseline remains 649 Phase A + 109 Phase B =
758 tests passed with warnings treated as errors, plus 215 targeted existing
tests passed. Those are earlier results, not a new run for this documentation
assessment. No full database suite was rerun here.
