# Square projection evidence and unresolved schema gate

Status: metadata-only Sandbox schema inspection now identifies direct revision
mapping blockers. See the [schema incompatibility assessment](phase-b-square-schema-incompatibility.md).
The remainder below records the earlier offline baseline; its UNVERIFIED items
are not all resolved by introspection. No operational query or mapper is authored,
and no Phase A contract has been changed.

## Official public evidence reviewed

- [Square GraphQL](https://developer.squareup.com/docs/devtools/graphql): Sandbox
  endpoint https://connect.squareupsandbox.com/public/graphql; bearer authentication;
  query-only operation; caller-selected fields; schema/API parity can differ; errors
  and partial data can coexist. Current schema must be treated as authoritative.
- [Query examples](https://developer.squareup.com/docs/graphql/query-examples): examples
  show orders filtered by merchant/state/closed time, first/after pagination and
  nodes/pageInfo. Public examples show id, createdAt, state and nested lineItems
  quantity and itemVariation, but do not establish every required field/type.
- [GraphQL basics](https://developer.squareup.com/docs/graphql/basics) and
  [first query](https://developer.squareup.com/docs/graphql/build-your-first-query):
  selected nested fields and currentMerchant discovery examples.
- [GraphQL Explorer](https://developer.squareup.com/docs/devtools/graphqlexplorer):
  signed-in Documentation Explorer is the field/type/nullability source. Sandbox
  selection does not itself prove a least-privilege authorization.

## Exact fields requested

NONE. The adapter has no transport/query execution. The following are REQUIRED
selection intentions, not certified GraphQL spellings or a ready-to-run query:

| Required facts | Public evidence / gap |
| --- | --- |
| Merchant/location IDs, business name, timezone, currency | currentMerchant/id and location examples exist; exact location metadata/revision fields and nullability not fully verified |
| Category/item/variation IDs, names, active state, source version/update time | Catalog graph documented; full exact selection and lifecycle semantics require current schema inspection |
| Order ID, location, state, creation/update/closing time and version | Some fields/filter examples public; exact update/version types and ordering guarantees unverified |
| Stable line ID, parent order, catalog references and decimal quantity | Quantity/reference examples public; UID, nullability and source revision semantics unverified |
| Optional modifier identity/quantity/meaning | Names in examples are insufficient; no display-name identity or invented quantity |
| first/after, hasNextPage/endCursor, filters/sort | Public pagination pattern exists; exact root/filter types, nullability, error and consistency behavior still need authenticated schema/response verification |

## Privacy selection rule

Never select customer/contact/address, card/tender/payment, banking, employee,
free-form note or arbitrary metadata fields. No PAYMENTS_READ is needed for the
first location/catalog/order/line objective. Optional modifiers are off until their
mapping and Phase A meaning are proved. No full REST Order/Payment fallback.

`inspect_graphql_envelope` only classifies envelope shape/failures and returns no
raw data. A shape with data and no errors is NOT field/schema/privacy approval.
Nonempty GraphQL errors fail the page even when data exists. Error messages and
extensions are never returned or retained in an adapter error. Unknown envelope
keys and oversized/malformed JSON are refused. No operational Square parser exists
until the source selection is verified; do not mistake this helper for a mapper.

## Required incompatibility register

| Phase A invariant | Current status | Required action |
| --- | --- | --- |
| Source update time on every fact | Exposed timestamps for location/catalog/lines unverified | Prove an authoritative source revision rule; never use now(), fetch time or guessed parent timestamps |
| Stable object/line identity | Exact current catalog/line IDs unverified | Verify IDs and parent namespace; never use product/display names |
| Explicit active state | Current graph lifecycle/deleted-state mapping unverified | Missing/null cannot become active=True |
| Fixed version/sequence ordering mode | Version type and monotonicity unverified | Prove semantics; never switch modes silently |
| Modifier total quantity/extended amount | Provider meaning unverified | Keep feature unavailable until reviewed |
| Complete order snapshots | Null/partial/connection behavior unverified | Prove completeness before retiring old lines |

These are missing-evidence risks, not proven Phase A defects. If the real schema
proves a genuine incompatibility, STOP and document it before changing any contract.
A caller-supplied checklist/approval boolean cannot enable network access.
