# ML: supplied takeaway order data

The project's active ML dataset is the four supplied takeaway order/catalogue
CSVs. The active model is `takeaway-observed-rf-v1`, selected in
[`active-model.json`](active-model.json) and bound to its exact SHA-256 checksum.
The synthetic generators, synthetic training pipelines, old inference interface
and local synthetic model/dataset outputs have been removed. Small invented unit
test fixtures remain for deterministic software tests; they are not project data.

## Environment

Use Python 3.12 and the repository `.venv`:

```sh
source .venv/bin/activate
python -m pip install -r ml/requirements-dev.txt
```

For a fresh environment: `python3.12 -m venv .venv`. In VS Code, select this
`.venv` as the Python interpreter. No PostgreSQL or Docker is needed for this
local ML workflow.

## Current coordination status

The existing offline ML delivery is complete. As of November 12, 2026,
[issue #78](https://github.com/sushanthum616/RestroPilot/issues/78) is closed and
[successor issue #139](https://github.com/sushanthum616/RestroPilot/issues/139)
remains open without a backend response. The document-only approval and merge of
[PR #122](https://github.com/sushanthum616/RestroPilot/pull/122) did not approve a
final HTTP contract, API implementation, data access or artifact transfer. New
dataset inspection, mapping, import, replacement and retraining remain on hold
pending explicit scoped approval.
The commands below document reproducibility; do not rerun the project data stages
as part of routine status checks. Software tests use temporary invented fixtures.
See the [backend handoff acceptance checklist](../docs/ml-takeaway-backend-handoff.md#integration-acceptance-checklist-pending-approval-and-implementation)
for the inputs and verification required after approval.
For a prospective restaurant pilot, see the
[Toast readiness plan](../docs/ml-toast-pilot-readiness.md); restaurant owner
permission, API access and location scope are unconfirmed.

## Prepare and train from the supplied files

Run from the repository root. Use new output directories when rerunning; each
stage refuses to overwrite existing results.

```sh
python -m ml.src.data.clean_takeaway /Users/swagat/Desktop/Datasets \
  --output-dir ml/reports/indian-takeaway-clean-v1
python -m ml.src.data.analyze_takeaway ml/reports/indian-takeaway-clean-v1 \
  --output-dir ml/reports/takeaway-exploration-v1
python -m ml.src.training.train_takeaway ml/reports/indian-takeaway-clean-v1 \
  --output-dir ml/reports/takeaway-experiment-v1
python -m ml.src.active_model \
  ml/reports/takeaway-experiment-v1/takeaway-observed-rf-v1.joblib
```

These stages are already completed in the current local workspace. Source data,
model binaries and reports remain local and gitignored. On a fresh clone, supply
licensed source files and reproduce the model, then activate that local artifact.
The registry fails closed for a missing/changed artifact; there is no synthetic
fallback. Load only trusted locally trained joblib files.

## Experiment v2: widened item set and demo sales report

> **Status: proposed local experiments, pending approval.** v2, v3, the demo
> recipe table, stock snapshot and readiness report were produced locally from
> the existing cleaned takeaway delivery. Retraining and new data remain on hold
> under [issue #139](https://github.com/sushanthum616/RestroPilot/issues/139);
> nothing here changes the active model, the database or the API. See the
> [forecast and readiness handoff](../docs/ml-forecast-readiness-handoff.md).

v1 treats every item-day without a recorded line as unknown, so only three items
had enough complete history. v2 (`takeaway-active-rf-v2`) adds one stated
assumption: on a day the restaurant recorded any order, an item with no recorded
line sold zero. Days with no restaurant records stay unknown. Items are the top 20
per restaurant by 2018 units that sold on at least half of 2018's active days
(39 items; restaurant 1 has only 19 that qualify). Splits, lags, baseline and
validation-only model selection are unchanged from v1.

```sh
python -m ml.src.training.train_takeaway_v2 \
  ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset \
  --output-dir ml/reports/takeaway-experiment-v2 --top-n 20
python -m ml.src.demo_sales_report --output-dir ml/reports/demo-sales-report-v2
```

Test (April-July 2019, 4,758 item-days): MAE 1.93 units vs 2.52 for the
same-weekday-last-week baseline (23.4% lower); the model beats the baseline on
all 39 items. These scores include zero-sale days and are not comparable with
v1's. v2 is a research experiment: it does not change `active-model.json`, the
frontend export or the inference service.

The demo sales report replays the real history with every date shifted forward
by whole weeks (default: the last source day, Saturday 2019-08-03, shows as
Saturday 2026-12-05, the demo expo day). Weekdays are preserved; months and seasons are not. The
report states this on every output, models are still trained and scored on the
real dates, and amounts stay in the unstated source currency.

## Experiment v3: 1-7 days ahead and next week's forecast

v1 and v2 need the previous day's sales, so they cannot forecast Saturday from
Thursday. v3 (`takeaway-horizon-rf-v3`) builds every feature at a forecast
origin day using only sales up to that day, and predicts each of the next 7
days with one model (horizon is a feature). Same 39 items, active-day zero
assumption and splits as v2; rows belong to a split by target date. Target days
are assumed to be opening days.

```sh
python -m ml.src.training.train_takeaway_horizon \
  ml/reports/indian-takeaway-clean-v1/clean_takeaway_dataset \
  --output-dir ml/reports/takeaway-experiment-v3
```

Test (April-July 2019 targets): MAE about 1.94 units at every horizon from 1 to 7
days vs 2.52 for the same-weekday-last-week baseline (about 23% lower). Error
barely grows with the horizon because same-weekday history predicts much better
than yesterday's sales in this data. Saturday targets are harder (MAE about 3.0,
about 15% lower than the baseline). For 7-day totals per item, MAE is 5.76 units
vs 7.20.

`forward_forecast.csv` forecasts the 7 days after the source ends (display dates
2026-12-06 to 2026-12-12, including Saturday). Those days have no actual values.
v3 is a research experiment; it does not change `active-model.json`.

## Ingredient needs from the forecast

The illustrative demo recipe table in
[`data/demo/recipe-table-v1`](../data/demo/recipe-table-v1/README.md) maps the 39
forecast items to 21 dishes with grams per portion. This validates it and turns
the v3 forward forecast into expected ingredient amounts per restaurant and day:

```sh
python -m ml.src.data.recipe_table --output-dir ml/reports/ingredient-requirements-v1
```

The recipe amounts are authored demo data, and the 39 items cover only part of
each menu (about 37-41% of 2018 sales amount), so the totals are partial.

## "Are we prepared for Saturday?" readiness report

```sh
python -m ml.src.demo_readiness --output-dir ml/reports/readiness-v1
```

Combines the v3 forward forecast, the recipe table, the illustrative
[demo stock snapshot](../data/demo/stock-snapshot-v1/README.md) and ONS 2019
retail prices. For each restaurant and ingredient it reports forecast use through
the target day (default: the forecast Saturday), the day stock runs out, a status
(`short`, `tight` with under 20% to spare, or `ok`), a suggested order rounded up
to 0.5 kg and its cost where priced. It assumes no deliveries before the target
day and never places orders; a missing stock row is an error, not zero.

## Predict using the active model

```sh
python -m ml.src.inference ml/reports/takeaway-experiment-v1/demo_history.csv \
  --restaurant-key takeaway_r2 \
  --item-key takeaway_r2:item:1bc816b892e21700 --date 2019-07-30
```

The bundled snapshot replays a historical evaluation day. For another request,
provide the daily recorded-quantity CSV with 28 consecutive records through the
previous day. The source ends in 2019; it cannot support today's forecast.
Plain Papadum is blocked because it has no eligible validation examples.

The Python interface remains `TakeawayExperimentService` in
`ml.src.takeaway_inference`; obtain its model path with `active_model_path()`.
The retired numeric-ID `ForecastService` is not compatible with these source keys.

## View the new dataset results in the app

```sh
python -m ml.src.export_takeaway
cd frontend
npm run dev
```

Open `/forecast` (Takeaway model) in the app. The export binds the cleaned-source
manifest and evaluation to the active artifact, then recomputes historical
predictions from that artifact. It shows measured errors and missing-day coverage,
not a synthetic week-ahead forecast or invented confidence intervals.

### Demo expo: v3 next-7-days forecast

For the demo, export the v3 research experiment instead (it writes the same file,
so run one exporter or the other):

```sh
python -m ml.src.export_takeaway_v3
```

`/forecast` then shows "Next 7 days" (Dec 6-12 with the default dates) for the 39
v3 items, with the weekly baseline beside each day. The chart and score cards use
the 1-day-ahead test predictions (Apr-Jul 2019, MAE 1.95 vs 2.52 baseline); the
export computes those scores on exactly the rows it charts. The page labels v3 as
a research forecast, not the active model: `active-model.json` is unchanged and
the forecast days have no actuals. Run v3 training first (see above) so its
`forward_forecast.csv` uses the same `--display-end` as the demo database.

The local file `frontend/public/takeaway/summary.json` is gitignored. Missing or
invalid exports show an unavailable state; no sample-data fallback is used.
It is copied into a local frontend build by Vite, so do not publish that build
with derived data until redistribution rights are confirmed. Other inventory,
finance and operations demo views remain separately labeled fixtures; the supplied
CSV files do not provide the fields needed to replace those views truthfully.

## Limits and integration

The model predicts recorded item quantities, not verified completed sales.
Missing days remain unknown. Source restaurant/item keys are not database IDs.
No recipes, stock, currency or timezone are inferred. The active model is the
project's research model, not a production deployment or an inventory instruction.

- [Cleaning and dataset specification](../docs/ml-takeaway-dataset.md)
- [Experiment and results](../docs/ml-takeaway-experiment.md)
- [Backend handoff](../docs/ml-takeaway-backend-handoff.md)
- [Toast pilot readiness](../docs/ml-toast-pilot-readiness.md)
- [Synthetic retirement and migration](../docs/ml-takeaway-migration.md)

## Checks

```sh
python -m pytest ml/tests -q
ruff check ml
ruff format --check ml
```

The separate completed-sales validator and seasonal baseline utilities remain
available for future verified backend exports; they do not generate data or select
an active model. Their contract is not silently imposed on the takeaway CSVs.
