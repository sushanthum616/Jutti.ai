# Previous-week baseline evaluation

## Purpose

Establish an understandable benchmark before training a more complex model.
For restaurant `r`, menu item `i` and target date `t`:

```text
forecast(r, i, t) = quantity_sold(r, i, t - 7 calendar days)
```

If 35 units of an item sold last Saturday, the baseline predicts 35 for the next
Saturday. It has no fitted parameters, training algorithm or randomness.
The version is `seasonal-naive-7d-v1`.

## Chronological evaluation

The default synthetic dataset produces these windows:

| Role | Dates | Days |
| --- | --- | ---: |
| Initial historical data | 2025-01-01 through 2025-09-10 | 253 |
| Validation | 2025-09-11 through 2025-11-05 | 56 |
| Test | 2025-11-06 through 2025-12-31 | 56 |

Dates are split globally, so every item uses the same windows. This evaluator
requires each item series to cover both holdouts and at least seven days before
validation. Missing history or incomplete coverage produces an explicit error;
the evaluator does not silently drop difficult items or fill missing sales.

This is **rolling one-day-ahead evaluation**. For each target day, the forecast
origin is the end of the preceding local calendar day. We assume prior daily
sales have been finalized and are available. Source observations are matched by
restaurant, menu item and exact date seven days earlier, never by unsorted row
position.

An actual observed early in a holdout can be used for a later prediction once it
is in the past. This is not leakage under this daily protocol. It would be invalid
to describe the results as a forecast for all 56 days generated at the start of
the holdout. Multi-day forecasts and delayed source data need a separate protocol.

For subsequent learned models, fit parameters on the historical training period,
choose features/hyperparameters using validation, then freeze the choices before
test evaluation. The fixed baseline's test score is already visible; do not use
it to guide repeated test-driven model selection.

## Metrics

- **MAE:** `sum(abs(actual - predicted)) / number_of_item_days`. The unit is menu
  items sold. MAE 6 means the forecast misses by six units per item-day on average.
- **WAPE:** `100 * sum(abs(actual - predicted)) / sum(actual)`. Unlike per-row MAPE,
  zero-sales days can contribute errors without dividing by zero individually.
  WAPE is undefined (`null` in JSON) when all actual sales in the group are zero;
  MAE is still reported. WAPE emphasizes higher-volume items and can exceed 100%.

WAPE is an error percentage, not an accuracy percentage. Do not describe
`100 - WAPE` as model accuracy. Reports contain both pooled and per-item results
to make variation across low- and high-volume items visible.

## Reproduce and inspect

From the repository root:

```sh
source .venv/bin/activate
python -m ml.src.evaluation.baseline data/sample/generated/synthetic_daily_sales.csv
python -m pytest ml/tests -q
ruff check ml
ruff format --check ml
```

Use `--overwrite` for an intentional repeat run. Reports are written under
`ml/reports/baseline/` and remain local/gitignored. JSON records full-precision
metrics, source-file SHA-256, generation time, model version, split boundaries and
runtime versions. CSV output allows inspection of every scored forecast. The
source CSV is not modified.

The sample is entirely synthetic. Its predictable weekly patterns are deliberately
built into the generator. These results establish functioning evaluation code,
not expected accuracy on a real restaurant. Historical sales also cannot reveal
lost demand caused by stockouts.

This is an offline ML module. It does not change the team's proposed production
forecast contract, create a database migration or expose a backend endpoint.
