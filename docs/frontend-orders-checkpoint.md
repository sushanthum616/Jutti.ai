# Live orders frontend checkpoint

## Live Orders UI — October 24, 2026

Branch: `feature/live-orders-ui`. Continues the existing read adapters with
`/orders/live`; `/orders` remains a clearly labeled demo. Sidebar navigation
separates Live orders from Orders demo.

The live page loads restaurants, then scoped orders only after selection. Selecting
an order loads its item lines. It preserves captured two-place unit prices,
repeated menu IDs as separate saved lines, status, nullable recorder IDs and saved
timestamps displayed in the restaurant timezone. Missing values are explicit;
there are no invented customer/menu names, channels, totals or public write actions.
Refresh and restaurant/order changes remove stale details and cancel pending reads.
Loading, empty success, HTTP failure and explicit retry have separate states.

Validation: TypeScript, ESLint, Prettier and production build passed. All 361
unit/component/contract tests passed on rerun; an earlier concurrent run timed out
in an existing inventory workflow test. Ten Orders component tests cover exact
prices, zero price, repeated lines, timezone display, nullable records, list/item
failures, retry, removal of selected restaurants and late-response cancellation.
The 44 existing desktop/mobile browser checks passed. All four new Orders
browser checks passed after stabilizing theme transitions before contrast scans;
light/dark accessibility, keyboard use and horizontal fit are covered. Desktop
light and mobile dark screenshots were inspected. Browser tests use controlled
responses, not live database evidence.

**Still required for live acceptance:** an approved running backend/database,
restaurant returned by that environment, and independent expected order/item facts.
The local port 8000 health check was unavailable during this checkpoint. Verify
list/detail values and unavailable/retry behavior with the backend owner. No data
import, migration, dependency installation or database modification was performed.
The dataset hold and deferred configured-low-stock acceptance remain in force.

Takeover preservation: unfinished inventory work from another task is retained in
three named Git stashes (report adapters/shared scope, report page, report tests).
It is not included in this Orders PR. To resume that work, review those stashes on
a separate feature branch, restore the reports route/import and sidebar entry for
`/inventory/reports`, and validate contracts before claiming acceptance.

The older adapter checkpoint below is historical; its statement that no browser UI
changed describes that earlier delivery, not this UI slice.

## Synchronization — October 3, 2026

Pulled main `256d5d0` after review PR #55 and internal order-completion PR #56
merged, then merged it into `feature/live-orders-adapter` without conflicts or
rewriting history. The two existing adapter/documentation commits were preserved.
The read schemas/routes remain unchanged. [Internal order completion](order-completion-contract.md)
is now implemented, but no public completion route is registered; this frontend
slice still performs only reads. The full frontend quality checks below were
rerun after synchronization and passed again.

## Adapter delivery — September 29, 2026

Branch: `feature/live-orders-adapter`, based on main `8886b61`.
The separate documentation review PR #55 was still open when this implementation
started; it was preserved on its own branch.

[The new adapters](../frontend/src/features/orders/liveApi.ts) implement:

- `getRestaurantOrders(restaurantId, signal)` for
  `GET /api/v1/restaurants/{restaurant_id}/orders`.
- `getOrderItems(restaurantId, orderId, signal)` for
  `GET /api/v1/restaurants/{restaurant_id}/orders/{order_id}/items`.

They validate strict six-field records, positive Int32 identifiers and quantities,
matching restaurant/order scope, distinct row IDs, lowercase statuses, required
nullable fields, UTC timestamps and exact two-place captured unit sale prices.
Repeated menu IDs remain separate order lines. Returned order is preserved.
No totals, names, channels, lifecycle state changes or current menu-price
substitution are introduced. Legacy status/timestamp combinations remain valid
when permitted by the existing backend read contract.

The adapters use the shared HTTP client, 15-second timeout and caller cancellation.
Explicit missing restaurant and missing order responses have separate guidance;
generic 404s remain endpoint/resource failures. 422 responses request refreshed
selection. Other errors retain safe shared-client messages; unsuccessful reads
never become empty lists or demo data. Empty successful lists remain valid.

Canonical contracts: [orders](order-api-contract.md),
[order items](order-item-api-contract.md). Existing demo `features/orders/api.ts`
and `/orders` UI are unchanged; these new adapters always use the real scoped
routes regardless of demo mode.

## Verification

[72 new tests](../frontend/tests/liveOrderApi.test.ts) passed; **316 tests across
11 files passed** in the full frontend suite. Formatting, ESLint, TypeScript and
production build also passed.

Coverage includes exact request paths/methods, no body or invented filters,
invalid IDs before HTTP, saved null fields and microsecond timestamps, all statuses,
zero/maximum captured prices, repeated menus, duplicate row IDs, mismatched scopes,
malformed/extra/missing fields, missing parent versus generic 404, 422/500,
malformed JSON, network failure, retry, cancellation and timeout.

These tests use controlled responses. No live order API/database integration is
claimed yet. No browser UI changed, so the browser suite was not rerun locally.
No services were started, dependencies installed, databases changed, or backend,
ML, agents, shared HTTP client or `AGENTS.md` modified in this adapter checkpoint.
GitHub CI for the pushed head is separate evidence.

## Next frontend step and acceptance

Add a separate live orders route with shared restaurant selection, a saved-order
list and an explicit selected-order detail view. Fetch items only for the selected
order; clear/cancel stale details on restaurant/order changes or refresh. Preserve
empty, loading, unavailable and retry states separately.

Display status, saved timestamps in the restaurant timezone and nullable recorder
IDs without inventing user names. Preserve quantities and captured unit prices
with the restaurant currency. If scoped menu reads enrich names, label them current
names and keep missing names explicit. Never replace captured `sale_price` with
current menu `price`; do not calculate an official order/line total in React.

Component/browser checks must cover selection, refresh, missing/empty/error/retry,
late responses, repeated menu lines, exact prices, keyboard use and desktop/mobile
layout. Real verification should inspect the agreed demo independently: its
completed order has two units at 11.50 and one at 4.00, while the separate sales
summary is USD 27.00. Resolve actual IDs, verify CORS and unchanged database state,
and label controlled tests separately from live evidence.

Backend coordination remains required for any richer response, server pagination,
filters, totals or public order-completion route. Existing endpoints have none of
those capabilities. The implemented internal completion service does not itself
provide a frontend write contract. Team review of the inventory slice remains
separate from this next frontend task.
