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

## Limits and integration

The model predicts recorded item quantities, not verified completed sales.
Missing days remain unknown. Source restaurant/item keys are not database IDs.
No recipes, stock, currency or timezone are inferred. The active model is the
project's research model, not a production deployment or an inventory instruction.

- [Cleaning and dataset specification](../docs/ml-takeaway-dataset.md)
- [Experiment and results](../docs/ml-takeaway-experiment.md)
- [Backend handoff](../docs/ml-takeaway-backend-handoff.md)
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
