# First learned demand model

This experiment adds a reproducible Random Forest regressor to the offline ML
pipeline. It does not add a backend endpoint or claim real restaurant accuracy.

## Features available before the target day

The target remains daily units sold for each restaurant/menu item. The input
contract is unchanged. Dates must be consecutive within each series.

| Feature | Meaning |
| --- | --- |
| Restaurant and menu item | One-hot encoded identifiers, not ordinal numbers |
| Weekday | One-hot encoded day of the target date, known in advance |
| `lag_1`, `lag_7`, `lag_14`, `lag_28` | Sales 1, 7, 14 and 28 days before the target |
| `mean_previous_7` | Mean sales for t-7 through t-1 |
| `mean_previous_28` | Mean sales for t-28 through t-1 |
| `mean_previous_4_same_weekdays` | Mean sales on t-7, t-14, t-21 and t-28 |

Current-day sales are only the label. `is_synthetic`, prices and future sales are
not model features. Grouped shifts and rolling means are isolated by restaurant
and item; rows are sorted before calculation. The first 28 days of each series
cannot have a full feature vector, so they supply history but are not training
labels. Holdout rows are never dropped to make a comparison look better.

## Experiment fixed before evaluation

Both candidates have 100 trees, seed 42 and one worker for reproducibility:

| Configuration | Maximum depth | Minimum samples per leaf |
| --- | ---: | ---: |
| `depth6-leaf3` | 6 | 3 |
| `depth12-leaf7` | 12 | 7 |

The encoder and regressor fit only on the initial historical period. The candidate
with the lowest validation MAE wins; ties favor the first listed candidate.
There is no refit on validation or test. The selected pipeline remains frozen
when scoring test dates. A model that fails to improve validation MAE is still
reported honestly and is not automatically promoted for production use.

The default 2025 synthetic experiment uses:

- Raw historical data: January 1 through September 10.
- Training labels after warm-up: January 29 through September 10, 1,125 rows.
- Validation: September 11 through November 5, 280 item-days.
- Test: November 6 through December 31, 280 item-days.

These holdouts are identical to the previous-week baseline. Both methods use
rolling daily evaluation: sales observed earlier in a holdout may become lag
features for later dates, but target-day and future sales cannot be used. This
does not evaluate a multi-week forecast made at a single fixed origin.

The training command requires at least 28 usable training days per series in
addition to the 28-day feature history. For the default 112 holdout days, each
complete series therefore needs at least 168 total days. Unknown restaurant/menu
categories are rejected; there is no cold-start policy yet.

## Run and inspect

From the repository root:

```sh
source .venv/bin/activate
python -m ml.src.training.train_demand data/sample/generated/synthetic_daily_sales.csv
python -m pytest ml/tests -q
ruff check ml
ruff format --check ml
```

Existing output is protected. Pass `--overwrite` to intentionally replace it, or
use `--output-dir` and `--model-path` for another run. Holdout sizes can be set
with `--validation-days` and `--test-days`.

Outputs (all local/gitignored):

- `ml/reports/first-model/report.md`: readable pooled and per-item comparison.
- `ml/reports/first-model/report.json`: full metrics, candidate scores, feature
  list/version, selected settings, training/holdout dates, dependency versions,
  source-file hash, generation timestamp and limitations.
- `ml/reports/first-model/predictions.csv`: paired baseline/model predictions,
  actual sales, date, restaurant/item, split and forecast origin.
- `ml/models/demand-random-forest-v1.joblib`: fitted preprocessing/model pipeline
  and metadata. The command reloads its own saved artifact and verifies inference
  parity. Load only trusted joblib artifacts because loading can execute code.

Predictions are unrounded, nonnegative expected sales quantities. No arbitrary
integer rounding is applied before evaluation. They are not purchase quantities,
and the model does not yet estimate prediction intervals.

## Interpretation and next integration step

MAE and WAPE have the same definitions as the baseline report; lower is better.
Relative MAE reduction is reported only when baseline MAE is nonzero. Per-item
metrics should be inspected as well as pooled results. All-zero actual totals
have undefined WAPE and retain a meaningful MAE.

The dataset is synthetic with weekly patterns deliberately built into its
generator. Better scores here establish that the experiment works; they do not
establish usefulness on real restaurant sales or account for unmet demand caused
by stockouts. Do not repeatedly tune choices against the test results.

A [local inference interface](ml-inference.md) now loads the artifact, constructs
a target day's features from completed historical sales, and returns a versioned
forecast without retraining. Agree integration with the backend owner before
wiring the production API. Real-data evaluation remains required.
