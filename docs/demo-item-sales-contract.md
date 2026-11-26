# Sales per menu item (development-data demo)

A read-only report for the **labelled takeaway demo**: completed sales per saved
menu item for a date range, best sellers first. For "top dishes" on the dashboard,
the assistant's "which dish sold most?", and later Menu performance. Agreed on
issue #180 as a demo-only addition, alongside [daily sales](demo-daily-sales-contract.md).

**Where it exists:** only in `create_legacy_development_app()`. The supported
authenticated app (`create_app()`) does not expose it (a test checks for 404), and
nothing falls back to it from signed-in mode. It is not a Toast/Aagan report and
must be labelled as replayed demo data wherever it is shown.

## Request

`GET /api/v1/restaurants/{restaurant_id}/sales/items?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&limit=10`

The [dashboard summary](dashboard-summary-api-contract.md)'s date rules (inclusive
restaurant-local days, at most 366), plus optional `limit` (1–500, default 10).
Repeated or unknown query keys are 422.

## Response

```json
{
  "start_date": "2026-11-29",
  "end_date": "2026-12-05",
  "limit": 2,
  "restaurant_id": 1,
  "currency": "USD",
  "timezone": "America/Los_Angeles",
  "completed_order_count": 102,
  "sales_revenue": "3411.90",
  "items_sold": 136,
  "items": [
    {"menu_item_id": 189, "name": "Plain Papadum", "units_sold": 91, "order_count": 33, "sales_revenue": "72.80"},
    {"menu_item_id": 187, "name": "Pilau Rice", "units_sold": 45, "order_count": 34, "sales_revenue": "132.75"}
  ]
}
```

Real values from Takeaway R1 on the demo database. Field meanings:

- `items`: at most `limit` items, sorted by `units_sold`, then `sales_revenue`, then
  `menu_item_id`. Only items with completed sales in the range appear.
- `units_sold`: summed saved quantity. `order_count`: completed orders containing
  the item. `sales_revenue`: saved quantity × captured sale price (exact,
  two-decimal string), not today's menu price. `name`: the item's saved name.
- `completed_order_count`, `sales_revenue` and `items_sold` cover **the whole
  range**, not just the returned items, and always equal `/dashboard/summary` for
  the same range.
- Same counting rules as the summary: completed orders on their local completion
  date; any inconsistent stored row (or a sold item with no saved menu name)
  fails the report rather than being skipped.

## Errors

| Status | Meaning |
| --- | --- |
| 404 | Restaurant not found |
| 422 | Invalid dates or limit, or repeated/unknown query parameters |
| 500 | Inconsistent stored data or a failed read; fixed message, no details |

## Verification

On the takeaway demo database for Nov 29 – Dec 5, 2026, totals equal the ML demo
sales report (R1 102 orders / 3,411.90 / 736 units; R2 132 / 4,593.15 / 956), and
the report's 10 top items per restaurant match unit for unit. About 1 s locally
with `limit=500`.
