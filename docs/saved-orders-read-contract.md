# Authenticated saved-order read

Status: implemented for the bounded read pilot; hosted verification is reported
on the accompanying pull request. This is not a Toast connector or sales report.

## Supported contract

`GET /api/v1/restaurants/{restaurant_id}/orders/saved`

Requires a verified Cognito access token and a freshly resolved active local
account/link. Only an owner or manager of the requested restaurant may read.
An authenticated foreign-restaurant request returns generic 403 before order
lookup. Each request, including each continuation page, rechecks eligibility.
Authorization is evaluated at request admission, not continuously during a read.

Parameters:

- `restaurant_id`: positive signed 32-bit integer.
- `limit`: 1–100, default 50.
- `before_order_id`: optional positive signed 32-bit integer; exclusive boundary.
- Unknown or repeated query parameters return sanitized 422 after authorization.
  Request bodies do not select scope or filters and are ignored.

Response:

```json
{
  "restaurant_id": 11,
  "orders": [
    {
      "id": 300,
      "status": "open",
      "created_at": "2026-01-15T20:00:00Z",
      "completed_at": null
    }
  ],
  "limit": 1,
  "next_before_order_id": 300
}
```

The example is synthetic. The continuation is present only if an additional
validated row exists. An empty saved page has `orders: []` and a null cursor;
it does not establish zero POS sales or complete source history.

Results contain saved operational records in descending **saved order ID** order.
IDs do not certify event chronology. The cursor is a numeric boundary, not a
lookup or proof that an order exists. A page queries at most `limit + 1` rows,
always with the admitted restaurant predicate. There is no total-count query.
The lookahead row is validated before being omitted from the returned page.
Malformed, duplicate, wrongly ordered, out-of-scope or out-of-boundary rows fail
closed rather than being silently filtered.

Timestamps are timezone-aware and serialized in UTC. Status is the saved local
`open`, `completed` or `cancelled` value. No staff identifiers, line items, prices,
revenue, physical stock, external POS IDs or completeness/freshness claim is
included. Pages use ordinary read-committed request semantics: subsequent pages
can see changes, and this is not an immutable export or synchronization feed.

## Errors and browser policy

Responses produced by the saved-order handler use `Cache-Control: no-store`.
Framework 404/405 and CORS responses have their own behavior.

| Status | Meaning |
| --- | --- |
| 401 | Missing, malformed or invalid credential; Bearer challenge |
| 403 | Ineligible role/account/link or different restaurant |
| 422 | Invalid supported path/query input after authentication/scope |
| 500 | Internal read or stored-result inconsistency; sanitized response |
| 503 | Authentication/context dependency unavailable or cleanup failure |

The route is registered in the normal, configured and explicit legacy factories
at its own distinct path. The old anonymous `/orders` route remains confined to
the explicit legacy development factory. No order writes are added to the normal
app. Do not deploy the legacy factory to make missing workflows available.

Browser Bearer preflight requires the independent `CORS_ORDER_READS_ENABLED=true`
and an explicitly allowed origin. The flag defaults to false; only this bounded
GET path receives its policy. Existing account/stock/history flags are unchanged.
CORS never authorizes a caller. No frontend changes are part of this slice.

## Verification and next integration gate

Pure tests cover bounded-page integrity and response privacy. Offline HTTP tests
forbid database/network connections and include real synthetic RS256 tokens,
concurrent two-restaurant requests, fresh account checks and failure recovery.
Guarded PostgreSQL tests exercise actual scoped SQL, keyset behavior with a newer
insert between pages, unchanged application rows/sequences on reads and signed
HTTP with database-backed context. They require the existing empty, migrated
`restropilot_seed_test_*` database guard; absence of local authorization/config
means those tests skip locally and must run in the isolated CI job.

For the December 5 Aagan expo, restaurant permission is confirmed and Toast API
access is pending (coordination: GitHub issue #180). Before any Toast retrieval or
import, establish the authorized location/access and first sample's dates,
processing/retention and reconciliation target. This saved-order API neither
changes that gate nor maps external orders to local orders. The existing order
completion service deducts ingredients and must not be reused as a POS importer.

Keep synthetic fixtures separate from restaurant data. Forecast eligibility and
recipe/stock evidence remain separate from POS sales. The unauthenticated,
server-configured agent process is not an account-scoped consumer yet.
