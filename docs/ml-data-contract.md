> **Scope update:** The active dataset is now the supplied takeaway recorded-order
> dataset described in [the cleaning guide](ml-takeaway-dataset.md). It does not
> satisfy this older completed-sales contract. Synthetic generators and model
> paths mentioned in this historical proposal have been retired; use
> [the current ML commands](../ml/README.md). The validator below remains for
> future verified completed-sales exports, not for relabeling takeaway records.

# Proposed ML daily sales contract v0.1

Status: local ML development proposal, pending agreement with the backend owner.
This does not change the database schema or establish a production API contract.

## First prediction task

Predict the next day's **units sold for each menu item** at one restaurant.
This is menu-item quantity, not the number of orders, revenue, or ingredient units.
This data foundation supports an offline baseline and a first trained model.
Saved-model inference is available locally; backend integration is not implemented yet.

Observed sales are a proxy for demand. Stockouts, closures and unavailable items
can suppress sales; a sales-only dataset cannot reveal unmet demand. Real-data
integration will need availability context before interpreting forecasts as demand.

## CSV fields

One row represents one restaurant, menu item and local calendar date.

| Column | Type | Meaning |
| --- | --- | --- |
| `restaurant_id` | Positive integer | Restaurant identifier |
| `menu_item_id` | Positive integer | Menu item identifier within the restaurant context |
| `date` | `YYYY-MM-DD` | Completed sales' calendar date in the restaurant's timezone |
| `quantity_sold` | Nonnegative integer | Total completed-sale units for the menu item that day |
| `is_synthetic` | `true` or `false` | Whether this observation was generated for demonstration |

IDs and quantities are represented as integer text in CSV, not decimal or
scientific notation, and must fit signed 64-bit integers. Extra columns are
ignored by validation and are not implicitly approved model features.

## Proposed mapping from the backend

1. Join `OrderItem` to `Order`, keeping only `Order.status == 'completed'`.
2. Require a valid `completed_at`; convert that UTC timestamp to the restaurant's
   timezone and take its calendar date. Do not substitute `created_at` silently.
3. Verify the order, menu item and line item all belong to the same restaurant.
4. Sum `OrderItem.quantity` by restaurant, menu item and local date.
5. Establish the reporting coverage and menu-item availability with the backend
   owner. Add a zero only when a complete day's source data confirms zero sales
   for an offered item. Do not turn missing exports or unknown history into zeros.

The current code validates an already aggregated CSV; it does not implement this
database join, independently verify the aggregation, or connect to PostgreSQL.
Handling refunds, stockouts, menu launch/retirement dates, closures and a business
day that ends after midnight remains to be agreed for real data.

## Validation behavior

- Reject empty datasets, missing required columns/values, invalid dates, invalid
  IDs, negative/fractional quantities and duplicate restaurant/item/date keys.
- Check for missing calendar days inside each restaurant-item's observed range.
  Reject gaps for investigation; do not impute them automatically.
- Accept explicit zero-sales observations and unordered input rows.
- Require consistent synthetic/real labeling; reject mixed datasets.
- Produce a JSON report and return a nonzero exit code on invalid input.
- Report rows, range, series count, quantity total, zero-sales rows and date gaps.

Validation checks structure and values, not truthfulness of provenance or source
completeness. It cannot detect an entirely absent item, missing dates before/after
an item's observed range, or source records omitted before aggregation. Those
checks need a menu catalog and an independently established coverage window.

## Synthetic demonstration assumptions

The generator's defaults are seed 42, restaurant 1, five fictional menu items
(IDs 1-5), and 365 dates from 2025-01-01 through 2025-12-31. IDs do not refer to
existing database records. Every item is offered every day with unlimited stock.

Arbitrary item-level sales rates are adjusted by weekday multipliers, a gradual
10% trend over the generated interval, and seeded Poisson randomness. These
parameters exist to exercise the pipeline. There are no real customer records,
actual orders, prices, weather inputs, holidays or restaurant-specific findings.
Changing the requested duration also changes the synthetic trend.

Reproducibility is defined for the same arguments and installed dependency
versions. Synthetic patterns are intentionally simple; forecast scores on this
dataset must never be presented as evidence of real restaurant accuracy.

## Evaluation status and next milestone

The offline previous-week baseline now has chronological evaluation, described
in [the baseline guide](ml-baseline.md). Team agreement on the data contract is
still needed before backend integration. A [first learned model](ml-first-model.md)
now uses historical lag/rolling features and compares model error with the baseline
on identical held-out dates. Both evaluators use MAE and WAPE, with explicit
handling of zero-sales totals. A [reusable inference interface](ml-inference.md)
now loads the artifact without retraining. It does not yet expose a production
forecast API; backend integration is next.

The Engineering Standard's intended production interface remains
`forecast_demand(date, menu_item_id) -> ForecastResult`, with `menu_item_id`, `date`,
`predicted_quantity` and `model_version`. The local inference service returns
these fields; backend API wiring remains to be agreed with its owner.
