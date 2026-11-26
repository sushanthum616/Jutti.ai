# Authenticated saved-sales summary

A bounded operational read for the supported app. This is not a Toast connector,
reconciled POS report, forecast, or assertion of complete sales history.

## Request and admission

`GET /api/v1/restaurants/{restaurant_id}/sales/saved-summary`

Bearer access-token verification and a fresh local account/link resolution precede
reporting-input validation. Requires an active owner/manager in the requested
restaurant. A foreign restaurant is generic 403; no reporting query is performed.
Every request rechecks eligibility. Authorization is evaluated at admission, not
continuously during the reporting snapshot.

Exactly two required query parameters:

| Parameter | Contract |
| --- | --- |
| `start_date` | Canonical `YYYY-MM-DD`, inclusive restaurant-local calendar day |
| `end_date` | Canonical `YYYY-MM-DD`, inclusive, on/after start; at most 31 days |

The path ID is a positive signed 32-bit integer. Duplicate/unknown query keys,
invalid calendar dates, unsupported ranges and unrepresentable candidate-window
arithmetic are sanitized 422 after authorization. GET bodies are ignored and
cannot override scope or dates.

## Response and meaning

Synthetic example:

```json
{
  "restaurant_id": 11,
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "start_date": "2026-01-15",
  "end_date": "2026-01-15",
  "completed_order_count": 2,
  "sales_revenue": "30.00",
  "calculation_basis": "saved_completed_order_items",
  "source_coverage": "not_established"
}
```

Count distinct saved completed orders by their saved completion instant converted
to the restaurant's current reporting timezone. Revenue is the exact sum of
saved item quantity times captured sale price, serialized as a decimal string
with two fractional digits. Current menu prices do not replace captured prices.
Open/cancelled orders are excluded. Tax, tips, discounts, refunds, POS business-day
cutoffs and external-provider revenue definitions are not inferred.

A zero `completed_order_count` means no qualifying saved orders in the window.
Revenue may also be zero for qualifying free/zero-price orders. Neither result
proves the restaurant was open, ingestion complete, or zero sales in Toast. Neither snapshot
read time nor database timestamps certify source freshness. No customer/payment
information, staff identifiers or item-level data is returned.

The takeaway demo merged separately uses replayed historical dates and assumed
completion status/currency/timezone. Its recipes and stock are illustrative.
This report does not turn those assumptions into real Aagan/Toast observations.

## Snapshot, integrity and work bounds

After authorization, end the admission transaction. The service owns a fresh
PostgreSQL read-only, repeatable-read transaction and always rolls it back.
Reporting currency/timezone and sales rows come from that same snapshot. The
service rejects borrowed/in-progress/dirty sessions and non-PostgreSQL engines.

A scoped `LIMIT 1` probe checks for completed orders with no completion timestamp.
Any such own-restaurant record fails closed, including outside the requested
window; foreign-restaurant corruption does not affect this report.

The candidate query uses the admitted restaurant predicate, completed status and
a conservative half-open UTC envelope: one day before the first requested day
through one day after the exclusive end. The existing calculator then applies
exact restaurant-local dates. This avoids assumptions about ambiguous/nonexistent
IANA local midnights and supports DST and skipped civil dates.

At most **10,001 joined rows** are materialized. More than **10,000 candidates**
is an explicit 503 capacity refusal, even when some candidates belong to the
conservative envelope outside the requested local days. No truncated totals or
plausible zero is returned. Narrow the request or investigate capacity.

Outer joins preserve missing or wrongly owned children/menu links so applicable
corruption fails rather than silently reducing totals. Parent scope/status is
validated before calling the existing calculator. Monetary arithmetic remains
in the established exact-Decimal calculator; the legacy implementation is unchanged.

The reporting transaction sets **5-second per-statement timeout** and **1-second
lock timeout**. These are not a total HTTP deadline, and do not bound the preceding
identity lookup, thread-pool wait or network delivery. Settings are transaction-local;
rollback releases the snapshot and restores pooled connection behavior.

## Errors and browser policy

Responses produced by the saved-sales handler use `Cache-Control: no-store`.
Framework 404/405 and CORS responses have their own behavior.

| Status | Meaning |
| --- | --- |
| 401 | Missing/malformed/invalid credential; Bearer challenge |
| 403 | Ineligible account/link/role or different restaurant |
| 422 | Unsupported path/date input after admission |
| 500 | Stored metadata/link inconsistency or internal reporting error |
| 503 | Authentication dependency/cleanup unavailable, capacity, statement or lock timeout |

Errors contain fixed safe detail text, with no SQL, provider token or raw stored
records. Timeout/capacity failure does not fall back to legacy or synthetic data.

Independent `CORS_SAVED_SALES_ENABLED=true` plus an explicit allowed origin enables
GET/Bearer browser preflight for this exact path. Default is off. Other route flags
are unchanged; CORS grants no restaurant authorization.

## Agent handoff and verification

Ronish must adapt the authenticated consumer deliberately: the old agent schema
forbids extra fields, uses the legacy `/dashboard/summary` route and permits up to
366 days. This new contract requires the distinct route, 31-day bound and both
provenance fields. Tokens and restaurant context must remain request-local; the
backend reauthorizes each read. This backend change does not implement agent
authentication or modify frontend/agent files.

Offline tests cover real synthetic RS256 signatures, concurrent tenant isolation,
fresh role/account checks, strict periods/provenance, civil-date boundaries and
read-transaction ownership. Guarded PostgreSQL tests exercise scoped SQL, exact
local totals, corruption refusal, coherent concurrent updates, capacity handling
and recovery from an actual statement timeout. They require an empty, migrated
local `restropilot_seed_test_*` database; full PostgreSQL proof comes from isolated
CI when no authorized local scratch database is selected.

No migration, account activation, existing-database change, live Toast retrieval
or source mapping is included. Aagan access and sample reconciliation gates in
issue #180 remain separate.
