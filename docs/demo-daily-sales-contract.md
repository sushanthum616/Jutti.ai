# Daily sales (development-data demo)

A read-only report for the **labelled takeaway demo**: completed sales per
restaurant-local day, for the dashboard's "Net sales" chart and later the
assistant. Agreed on issue #180 as a demo-only addition.

**Where it exists:** only in `create_legacy_development_app()`. The supported
authenticated app (`create_app()`) does not expose it (a test checks for 404),
and nothing falls back to it from signed-in mode. It is not a Toast/Aagan report
and must be labelled as replayed demo data wherever it is shown.

## Request

`GET /api/v1/restaurants/{restaurant_id}/sales/daily?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`

Same query rules as the legacy [dashboard summary](dashboard-summary-api-contract.md):
both dates required, canonical `YYYY-MM-DD`, inclusive restaurant-local days,
`end_date` on or after `start_date`, at most 366 days. Repeated or unknown query
keys are 422.

## Response

```json
{
  "start_date": "2026-12-04",
  "end_date": "2026-12-05",
  "restaurant_id": 1,
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "days": [
    {"date": "2026-12-04", "completed_order_count": 12, "sales_revenue": "598.55"},
    {"date": "2026-12-05", "completed_order_count": 24, "sales_revenue": "720.65"}
  ]
}
```

- `days` lists **every** date in the range, in order. A day with no qualifying
  orders is `0` and `"0.00"`: no saved completed orders, not proof the
  restaurant was closed.
- Each day uses the dashboard summary's rules: completed orders only, counted
  on their completion date in the restaurant's timezone; revenue is saved
  quantity times captured sale price, exact, as a two-decimal string.
- The days of a range always add up to `/dashboard/summary` for the same range
  (unit test over a DST change, plus a PostgreSQL test).

## Errors

| Status | Meaning |
| --- | --- |
| 404 | Restaurant not found |
| 422 | Invalid or repeated query parameters |
| 500 | Stored data is inconsistent (e.g. a completed order with no items) or the read failed; fixed message, no details |

## Verification

On the takeaway demo database, Nov 29 – Dec 5, 2026 adds up to the ML demo sales
report exactly: R1 102 orders / 3,411.90, R2 132 orders / 4,593.15. A 366-day
range returns in under a second locally.
