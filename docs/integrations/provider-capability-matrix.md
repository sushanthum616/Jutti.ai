# Provider capability and privacy evidence

Reviewed December 8, 2026. Official documentation only. This describes provider
features, NOT an implemented RestroPilot adapter. All real RestroPilot capabilities
remain UNVERIFIED/not admitted until a selected source projection passes review.
No authenticated provider schema/account request was made in Phase A.

| Requirement | Square documented behavior | Toast documented behavior | RestroPilot decision |
| --- | --- | --- | --- |
| Auth | Seller-specific OAuth access; Sandbox test tokens are separate | Client ID/secret with OAuth client-credentials | Separate auth strategies, no universal OAuth redirect assumption |
| Sandbox | Test sellers and permission-scoped OAuth; GraphQL Sandbox endpoint | Partner sandbox follows approval/onboarding; team access not confirmed | Square Sandbox candidate; no provider enabled |
| Scopes | ORDERS_READ; add ITEMS_READ or MERCHANT_PROFILE_READ only for selected fields; optional PAYMENTS_READ/INVENTORY_READ | orders:read; menus:read; restaurants:read; optional stock:read | Exact query-specific read scopes, no write/customer/guest scopes |
| Locations | Explicit location filters and merchant identity | Restaurant external-ID header plus client/location authorization | Bind verified remote location to authenticated local restaurant server-side |
| Catalog/menu | Catalog graph/API, items and variants | Menus V2 groups/items/options; V3 ordering-channel access differs | IDs and explicitly approved product fields only |
| Modifiers | Catalog/order representations | Menu option groups and order selections | Preserve selected quantity; never infer recipe effect from name alone |
| Orders/lines | Orders API and GraphQL; REST search defaults to complete objects | Orders include checks, selections, payments and discounts | GraphQL projection candidate; Toast safe order projection unverified |
| Transaction status | Payment graph/API exists; PAYMENTS_READ when enabled | Payment state within orders | Minimum status/amount/reference only; source privacy gate required |
| Refunds/voids | Read refund facts under PAYMENTS_READ; issuing refunds is a different write permission | Payment/refund and void fields exist | Read facts only after exact shape review; never issue refunds |
| Inventory | Inventory counts, separate from catalog; INVENTORY_READ | Stock API covers menu/modifier availability | Neither proves raw-ingredient balances or recipes |
| Incremental/recovery | Updated-time filters/pagination; graph filters need current schema review | Order retrieval/pagination and provider update semantics | Fixed window/cutoff and checkpoint contract; don't claim cursor parity |
| Webhooks | Selected event subscriptions; payment example carries card detail | Order webhook sends full order; menu/stock events also exist | Payment/full-order webhooks not admitted; verify each event shape first |
| Field selection | GraphQL caller-selected fields, query-only, Sandbox supported; graph/API parity differs | No suitable order field-exclusion mechanism found in public docs | Upstream exclusion required; downstream filtering is insufficient |
| Privacy conflict | Whole REST order/payment bodies may include unnecessary fields | Payment includes first6Digits/last4Digits and sometimes cardPaymentId | No broad detail fetch or raw payload archive |
| Production access | Correct production application, seller OAuth and approved scopes | Standard customer access requirements or partner approval/certification | No production access assumed from restaurant permission or Sandbox success |

## Official references and important limits

- [Square GraphQL](https://developer.squareup.com/docs/devtools/graphql): caller-selected
  fields, Sandbox, read-query support; current schema is authoritative and graph
  coverage can differ from REST. GraphQL partial data plus errors is not full sync.
- [Square permissions](https://developer.squareup.com/docs/oauth-api/square-permissions):
  ITEMS_READ for catalog, ORDERS_READ for orders, PAYMENTS_READ for read payment/refund
  facts. No PAYMENTS_WRITE in this read-only integration.
- [Square OAuth](https://developer.squareup.com/docs/oauth-api/overview) and
  [Sandbox](https://developer.squareup.com/docs/devtools/sandbox/overview): environment
  separation and seller consent. A broad personal test token is not least privilege.
- [Square SearchOrders](https://developer.squareup.com/reference/square/orders-api/search-orders):
  return_entries yields IDs/location/version, insufficient for item history;
  full objects can contain extra data. Offline uploads can be delayed.
- [Square order-created event](https://developer.squareup.com/reference/square/orders-api/webhooks/order.created)
  and [payment-created event](https://developer.squareup.com/reference/square/payments-api/webhooks/payment.created):
  payloads differ. Do not assume order.updated matches order.created or that all
  webhooks are privacy-safe. No webhook verifier is implemented here.
- [Toast authentication](https://doc.toasttab.com/doc/devguide/authentication.html)
  and [client accounts](https://doc.toasttab.com/doc/devguide/apiClientAccounts.html):
  client credentials and restaurant access are distinct from RestroPilot Cognito.
- [Toast scopes](https://doc.toasttab.com/doc/devguide/apiScopes.html) and
  [restaurant metadata](https://doc.toasttab.com/doc/devguide/apiRestaurantInfo.html):
  restaurants:read differs from config:read; menu and stock scopes are separate.
- [Toast order scopes](https://doc.toasttab.com/doc/devguide/apiOrdersGetScopes.html):
  omitting guest.pi:read and delivery_info.address:read excludes specified guest
  information. This does not prove every payment/card field is omitted.
- [Toast Payment schema](https://doc.toasttab.com/openapi/orders/tag/Data-definitions/schema/Payment/)
  and [order webhook](https://doc.toasttab.com/doc/devguide/devOrdersWebhookRef.html):
  documented card fragments conflict with our strict no-retrieval boundary.
- [Toast menus](https://doc.toasttab.com/doc/devguide/apiGettingMenuInformationFromTheMenusAPI.html)
  and [stock](https://doc.toasttab.com/doc/devguide/apiStock.html): POS sellable
  item availability must not become ingredient stock automatically.
- [Toast standard access](https://doc.toasttab.com/doc/devguide/devApiAccessRequirements.html)
  and [partner process](https://doc.toasttab.com/doc/devguide/integrationDevProcess.html):
  account entitlement, authorized access and/or partner review remain external gates.

## Next safe decision

Phase B should first verify a minimal Square Sandbox GraphQL query against the
current documented schema and sanitized fixtures, then separately approved Sandbox
calls. Check all selected fields/scopes, order-line coverage, filters, pagination,
source revisions and errors. No customer/payment graph unless needed and reviewed.
Toast order ingestion remains blocked pending a supported upstream omission path;
menus alone could be separately reviewed but do not satisfy a live forecast goal.
No Clover/Lightspeed capability research or support is claimed in this phase.
