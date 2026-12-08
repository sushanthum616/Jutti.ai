# Normalized POS records

Status: Phase A pure contracts, no provider adapter or importer. Executable source:
`backend/app/contracts/pos.py`. `parse_pos_record` recursively rejects unknown fields
and applies feature gates. Direct model construction is not a privacy-admitted API.
All IDs below are opaque operational references, never personal/payment credentials.

## Shared structures

- SourceScope: restaurant_id, provider, environment, external_merchant_id,
  external_location_id. Restaurant is trusted execution scope, not a grant from JSON.
- SourceIdentity: SourceScope plus object_kind, external_object_id, parent_object_id
  (required ONLY for a line, its order ID), fact_subtype (required ONLY for refund/void).
- SourceRevision: source_version (explicit null if unavailable), source_updated_at,
  comparable_sequence (optional provider-proven integer ordering).
- Money: supported currency plus nonnegative integer minor_units, never float.
  Explicit exponent registry: USD/CAD/EUR/GBP/AUD/NZD/NPR/INR=2, JPY/KRW=0,
  KWD/BHD/OMR=3. Unsupported currencies require an explicit contract update.
- PosQuantity: positive Decimal/plain decimal text, at most six decimal places,
  bounded below 100000000. Whole local-order projection remains a separate gate.
- OrderAmounts: subtotal BEFORE discount, discount, tax, service_charge, tip, total.
  All six Money components have one currency; total must reconcile exactly.
- AppliedModifier: modifier_id, quantity, optional amount. No raw descriptions/notes.

Every source fact contains identity and revision. Required null fields represent
unknown/not supplied facts; no zero, currency, time or completed status is invented.

## Exact per-record field allowlist

| Record | Fields in addition to identity/revision | Meaning / restrictions |
| --- | --- | --- |
| RestaurantLocation | name, timezone, currency | Location object ID must equal its location scope ID. |
| CatalogCategory | name, active, parent_category_id | Parent hierarchy is optional and feature-gated. |
| CatalogItem | name, active, category_ids | Category references are unique and bounded; empty is explicit. |
| CatalogVariant | item_id, name, active, price | Optional price requires catalog_prices. |
| Modifier | name, active, group_id, price | Requires modifiers; optional price also needs catalog_prices. |
| ExternalOrder | status, created_at, closed_at, amounts | Completed requires closing time; optional amounts require sales_amounts. |
| ExternalOrderLine | order_id, item_id, variant_id, quantity, unit_price, line_total, modifiers | Line parent must match order_id. Modifiers preserve quantities; money needs sales_amounts. |
| TransactionFact | order_id, check_id, status, amount, occurred_at | Requires transaction_status; no tender/card/customer details. |
| RefundVoidFact | kind, status, order_id, transaction_id, amount, occurred_at | Requires refunds_voids; kind matches identity subtype; refund amount is positive. |
| SyncMetadata | scope, run_id, query_contract_id, checkpoint_reference, started_at, completed_at, window_start, window_end, coverage_complete, records_imported, records_skipped, duplicates_prevented, error_code | Not a PosFact: has run scope, not source object identity/revision; errors are an enum and checkpoint is only a reference. |

## Gates, serialization and bundle consistency

Optional Feature values: catalog_prices, catalog_hierarchy, modifiers,
sales_amounts, transaction_status, refunds_voids. A disabled field with nonempty
content is rejected; disabled null/empty optional content stays unknown/absent.
Unknown status is preserved and cannot become completed sales by default.

Safe parser errors contain only pos_record_rejected/sync_metadata_rejected.
Never serialize a raw provider exception or raw Pydantic error data. Valid JSON
round trips contain only allowlisted fields, explicit decimal strings and normalized
UTC timestamps. Public fingerprint/replay helpers revalidate model copies/forgeries.

validate_order_bundle checks restaurant/provider/environment/merchant/location,
parent order references, unique object keys and available currency agreement.
It is not proof of source completeness, payment settlement or recipe mapping.
FinancialState and allocation guards in operational-state-contracts.md handle the
separate monetary lifecycle. Later persistence must lock the payment allocation
budget across orders and enforce sum allocations <= authoritative payment amount.

legacy_line_projection_allowed only checks a narrow integer/two-decimal/unmodified
line representation. It does not establish item ownership, complete order mapping,
financial report parity, recipe eligibility or permission to deduct stock.

Source versions and object identities are not idempotency credentials. Scope,
current permission and connection generation must still be checked on every retry.
A sanitized simulator fixture is a contract example, not a fake production response.

## Modifier and line amount meaning

AppliedModifier.quantity is the TOTAL selected modifier quantity across the complete
parent line, not per one parent item. AppliedModifier.amount, when enabled, is the
TOTAL extended modifier charge across that line before tax and discounts, not a
per-unit price. Adapters must aggregate repeated provider selections explicitly.
Recipe expansion must not multiply this quantity by the parent quantity again.

ExternalOrderLine.unit_price is the base item's pre-discount, pre-tax unit price,
excluding modifier charges. line_total is the source's extended net item subtotal
including modifiers and allocated discounts, EXCLUDING tax, tips and service charges.
If a provider cannot produce that exact meaning, leave it null and require review;
do not rename a tax-inclusive total as this subtotal. Full order money remains
separate, explicitly reconciled components. Partial refund quantities are not inferred
from a monetary amount; a stock return is always a separate reviewed fact.

Category references and selected modifier entries are defined as unordered sets
with unique IDs in these normalized contracts. Validators canonicalize their order
before fingerprinting. This does not sort or reinterpret recipe steps, menu hierarchy
or any provider collection whose ordering carries business meaning.
